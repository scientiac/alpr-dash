"""The processing worker: `manage.py worker`.

- Uploaded videos are processed one at a time, oldest first.
- Every enabled camera runs in its own thread and reconnects when its stream
  drops. The URL `testset://` plays the test videos in a loop, like a camera;
  `testset://nepali` plays only the videos in testset/nepali.
- The newest annotated frame of each running job is written to LIVE_DIR for
  the API's live view; progress and what is in view go to the job row.
"""

import os
import shutil
import tempfile
import threading
import time
import traceback
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import close_old_connections, connection, transaction
from django.utils import timezone

from anpr.pipeline import process
from anpr.recorder import Recorder
from anpr.sources import VideoError, testset

from ...models import Camera, Job, Setting
from ...services import DjangoSink, default_profile, engine_for

RECONNECT_S = 5


class Live:
    """Writes the newest frame of a job atomically and keeps its info."""

    def __init__(self, job_id):
        settings.LIVE_DIR.mkdir(parents=True, exist_ok=True)
        self.path = settings.LIVE_DIR / f"{job_id}.jpg"
        self.info = {}

    def __call__(self, jpeg, info):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(jpeg)
        os.replace(tmp, self.path)
        self.info = info

    def clear(self):
        self.path.unlink(missing_ok=True)


def _progress(job_id, live, stop):
    def report(fraction, frames, fps):
        Job.objects.filter(id=job_id).update(progress=round(fraction, 4), frames=frames, fps=round(fps, 1),
                                             live=live.info)
        if Job.objects.filter(id=job_id, cancel_requested=True).exists():
            stop.set()
    return report


def run_upload(job):
    """Process one uploaded video."""
    stop, live, tmpdir = threading.Event(), Live(job.id), tempfile.mkdtemp()
    try:
        profile = job.profile or default_profile()
        engine = engine_for(profile)
        if hasattr(default_storage, "path"):
            path = default_storage.path(job.source)
        else:                                          # remote storage: work on a local copy
            path = os.path.join(tmpdir, Path(job.source).name)
            with default_storage.open(job.source) as src, open(path, "wb") as dst:
                shutil.copyfileobj(src, dst)
        out = os.path.join(tmpdir, f"{job.id}.webm")
        rec = Recorder(DjangoSink(job), engine)
        try:
            r = process(path, engine, rec, name=job.name, job_id=job.id, live=live, stop=stop,
                        progress=_progress(job.id, live, stop), output=out)
        finally:
            rec.close()                                # every record stored before "done"
        output = ""
        if r["annotated"] and os.path.exists(out):
            with open(out, "rb") as fh:
                output = default_storage.save(f"videos/{job.id}.webm", File(fh))
        Job.objects.filter(id=job.id).update(
            status="stopped" if stop.is_set() else "done", progress=1 if not stop.is_set() else r["frames"] / max(r["total"], 1),
            frames=r["frames"], fps=round(r["fps"], 1), duration=round(r["duration"], 2), output=output,
            finished=timezone.now(), live={},
            error=(f"Stopped at frame {r['frames']} of {r['total']}: the rest could not be decoded"
                   if r["cut_short"] else ""))
    except VideoError as e:
        Job.objects.filter(id=job.id).update(status="failed", error=str(e)[:500], finished=timezone.now())
    except Exception as e:
        traceback.print_exc()
        Job.objects.filter(id=job.id).update(status="failed", error=f"Processing error: {e}"[:500],
                                             finished=timezone.now())
    finally:
        live.clear()
        shutil.rmtree(tmpdir, ignore_errors=True)
        connection.close()


def run_camera(cam, stop):
    """Process a camera until it is switched off; reconnect when the stream drops."""
    job = Job.objects.create(kind="camera", name=cam.name, source=cam.url, camera=cam,
                             profile=cam.profile or default_profile(), status="processing",
                             started=timezone.now(), created_by=cam.created_by)
    live, frames = Live(job.id), 0
    try:
        engine = engine_for(job.profile)
        rec = Recorder(DjangoSink(job), engine)
        report = _progress(job.id, live, stop)
        while not stop.is_set():
            looped = cam.url.startswith("testset://")
            sub = cam.url[len("testset://"):].strip("/") if looped else ""
            folder = (settings.TESTSET_DIR / sub).resolve()
            if looped and settings.TESTSET_DIR.resolve() not in (folder, *folder.parents):
                raise VideoError("testset:// may only name a folder inside the test set")
            sources = testset(folder) if looped else [cam.url]
            for src in sources:
                if stop.is_set():
                    break
                try:
                    name = f"{cam.name}: {Path(src).name}" if looped else cam.name
                    r = process(src, engine, rec, name=name, job_id=job.id, live=live, stop=stop,
                                realtime=looped,
                                progress=lambda f, n, fps: report(0, frames + n, fps))
                    frames += r["frames"]
                    note = "" if looped else "Stream ended; reconnecting"
                except VideoError as e:
                    note = f"{e}; retrying every {RECONNECT_S} s"
                Job.objects.filter(id=job.id).update(error=note[:500])
            if not looped:
                stop.wait(RECONNECT_S)
        rec.close()
        Job.objects.filter(id=job.id).update(status="stopped", error="", live={}, finished=timezone.now())
    except Exception as e:
        traceback.print_exc()
        Job.objects.filter(id=job.id).update(status="failed", error=f"Processing error: {e}"[:500],
                                             finished=timezone.now())
    finally:
        live.clear()
        connection.close()


class Command(BaseCommand):
    help = "Process uploaded videos and cameras"

    def add_arguments(self, parser):
        parser.add_argument("--no-cameras", action="store_true",
                            help="only process uploads (for extra workers; run cameras on one worker only)")

    def handle(self, *args, no_cameras=False, **opts):
        stale = Job.objects.filter(status="processing")
        if no_cameras:                       # other workers may be running cameras
            stale = stale.filter(kind="upload", started__lt=timezone.now() - timedelta(days=1))
        n = stale.update(
            status="failed", error="Interrupted when the worker stopped", finished=timezone.now())
        if n:
            self.stdout.write(f"Marked {n} interrupted job(s) as failed")
        self.stdout.write("Worker ready")
        upload_thread, cams = None, {}            # camera id -> (thread, stop, url, profile)
        try:
            while True:
                close_old_connections()
                if upload_thread is None or not upload_thread.is_alive():
                    job = self._claim()
                    if job:
                        self.stdout.write(f"Processing upload #{job.id}: {job.name}")
                        upload_thread = threading.Thread(target=run_upload, args=(job,), daemon=True)
                        upload_thread.start()
                enabled = {} if no_cameras else {
                    c.id: c for c in Camera.objects.filter(enabled=True).select_related("profile", "created_by")}
                if not Setting.get("allow_testset", False):        # test-video streams switched off
                    enabled = {i: c for i, c in enabled.items() if not c.url.startswith("testset://")}
                for cid, (th, stop, url, prof) in list(cams.items()):
                    c = enabled.get(cid)
                    if not th.is_alive() or c is None or (c.url, c.profile_id) != (url, prof):
                        stop.set()
                        if not th.is_alive():
                            del cams[cid]
                for cid, c in enabled.items():
                    if cid not in cams:
                        self.stdout.write(f"Starting camera {c.name}")
                        stop = threading.Event()
                        th = threading.Thread(target=run_camera, args=(c, stop), daemon=True)
                        th.start()
                        cams[cid] = (th, stop, c.url, c.profile_id)
                time.sleep(1)
        except KeyboardInterrupt:
            for th, stop, *_ in cams.values():
                stop.set()
            for th, *_ in cams.values():
                th.join(timeout=10)

    @staticmethod
    def _claim():
        with transaction.atomic():
            job = (Job.objects.select_for_update(skip_locked=True).select_related("profile")
                   .filter(status="queued", kind="upload").order_by("id").first())
            if job:
                job.status, job.started = "processing", timezone.now()
                job.save(update_fields=["status", "started"])
            return job
