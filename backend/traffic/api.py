import csv
import hashlib
import io
import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Count, Max, OuterRef, Subquery
from django.http import FileResponse, HttpResponse, HttpResponseRedirect, StreamingHttpResponse
from django.utils import timezone
from ninja import File, Form, Query, Router, Schema
from ninja.errors import HttpError
from ninja.files import UploadedFile

from accounts.api import admin_only, approved
from anpr import registry, settings as engine_settings
from anpr.sources import VideoError, probe
from anpr.text import clean, key

from . import exports, search, services
from .models import Camera, InstalledModel, Job, ModelProfile, Record, Setting, WatchEntry

router = Router(auth=approved)


def _get(model, pk):
    obj = model.objects.filter(pk=pk).first()
    if not obj:
        raise HttpError(404, f"{model.__name__} not found")
    return obj


# ====================== records ======================
class Filters(Schema):
    q: str = ""
    type: str = ""
    status: str = ""
    source: str = ""
    job: int | None = None
    watch: str = ""
    profile: str = ""
    since: str = ""
    until: str = ""
    reviewed: str = ""          # "yes": checked by a person, "no": not checked
    sort: str = "newest"


RECORD_FIELDS = ("id", "time", "video_time", "source", "job_id", "track_id", "plate", "confidence", "readings",
                 "status", "direction", "vehicle_type", "colour", "make", "profile", "plate_image",
                 "vehicle_image", "watch", "watch_note")


def _record(r):
    d = {k: getattr(r, k, None) for k in RECORD_FIELDS}
    d["reviewed_by"] = r.reviewed_by.email if r.reviewed_by_id else None
    d["reviewed_at"], d["original"], d["plate_box"] = r.reviewed_at, r.original, r.plate_box
    return d


@router.get("/records", tags=["records"])
def list_records(request, f: Query[Filters], limit: int = 50, offset: int = 0):
    qs = services.filtered(f.dict()).select_related("reviewed_by")
    limit = max(1, min(limit, 500))
    return {"total": qs.count(), "records": [_record(r) for r in qs[offset:offset + limit]]}


@router.get("/records/export.csv", tags=["records"])
def export_csv(request, f: Query[Filters]):
    def rows():
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(RECORD_FIELDS)
        for r in services.filtered(f.dict()).iterator(chunk_size=500):
            w.writerow(["" if v is None else v for v in (getattr(r, k, None) for k in RECORD_FIELDS)])
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate()
        yield buf.getvalue()
    resp = StreamingHttpResponse(rows(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="traffic-records-{timezone.now():%Y-%m-%d}.csv"'
    return resp


@router.get("/records/similar", tags=["records"])
def similar_records(request, f: Query[Filters], limit: int = 10):
    """Closest plates to the search `q` (when there is no exact match)."""
    filters = f.dict()
    q = filters.pop("q", "")
    rows = search.similar(services.filtered(filters), q, limit=max(1, min(limit, 50)))
    latest = {r.id: r for r in services.records().select_related("reviewed_by").filter(
        id__in=[x["latest_id"] for x in rows])}
    return [{"score": x["score"], "count": x["count"], "last_seen": x["last_seen"],
             "record": _record(latest[x["latest_id"]])} for x in rows if x["latest_id"] in latest]


@router.get("/records/export-training.zip", tags=["records"])
def export_training(request, f: Query[Filters], include: str = "checked"):
    """Training data (OCR, plate detector, vehicle labels) from the filtered records.
    include=checked: only records a person checked (default); include=all: every record."""
    filters = f.dict()
    if include != "all":
        filters["reviewed"] = "yes"
    fh, n = exports.build_file(services.filtered(filters).select_related(None), filters)
    if not n:
        fh.close()
        raise HttpError(404, "No records match: check some records first, or include all records")
    return FileResponse(fh, as_attachment=True, filename=f"training-data-{timezone.now():%Y-%m-%d}.zip",
                        content_type="application/zip")


@router.get("/records/{rid}", tags=["records"])
def get_record(request, rid: int):
    r = services.records().select_related("reviewed_by").filter(id=rid).first()
    if not r:
        raise HttpError(404, "Record not found")
    return _record(r)


class Review(Schema):
    """Corrections by a person. Every field is optional; send only what changes."""
    plate: str | None = None
    status: str | None = None
    vehicle_type: str | None = None
    colour: str | None = None
    make: str | None = None
    direction: str | None = None


REVIEWED_FIELDS = ("plate", "status", "vehicle_type", "colour", "make", "direction")


@router.patch("/records/{rid}", tags=["records"])
def review_record(request, rid: int, data: Review):
    r = _get(Record, rid)
    if r.original is None:                         # keep what the models said, for comparison
        r.original = {f: getattr(r, f) for f in REVIEWED_FIELDS}
    if data.plate is not None:
        plate = clean(data.plate)
        if len(plate) > 16:
            raise HttpError(400, "Plate is too long")
        r.plate, r.plate_key = plate, key(plate)
    if data.status is not None:
        if data.status not in dict(Record._meta.get_field("status").choices):
            raise HttpError(400, "Unknown status")
        r.status = data.status
    if data.direction is not None:
        if data.direction not in ("", "in", "out"):
            raise HttpError(400, "Direction must be in, out or empty")
        r.direction = data.direction
    for field, size in (("vehicle_type", 20), ("colour", 20), ("make", 40)):
        value = getattr(data, field)
        if value is not None:
            value = " ".join(value.split())
            if len(value) > size:
                raise HttpError(400, f"{field.replace('_', ' ').capitalize()} is too long")
            setattr(r, field, value.lower() if field != "make" else value)
    r.reviewed_by, r.reviewed_at = request.user, timezone.now()
    r.save()
    return get_record(request, rid)


@router.delete("/records/{rid}", tags=["records"], auth=admin_only)
def delete_record(request, rid: int):
    r = _get(Record, rid)
    services.delete_files(r.plate_image, r.vehicle_image)
    r.delete()
    return {"ok": True}


# ====================== statistics ======================
@router.get("/stats", tags=["stats"])
def stats(request, f: Query[Filters]):
    return services.stats(f.dict())


@router.get("/stats/trend", tags=["stats"])
def trend(request, f: Query[Filters]):
    return services.trend(f.dict())


@router.get("/stats/processing", tags=["stats"])
def processing_stats(request):
    done = Job.objects.filter(kind="upload", status="done", fps__isnull=False)
    jobs = list(done.order_by("-finished")[:50].values("id", "name", "fps", "frames", "duration", "profile__name"))
    return {"jobs": jobs, "avg_fps": round(sum(j["fps"] for j in jobs) / len(jobs), 1) if jobs else None,
            "queued": Job.objects.filter(status="queued").count(),
            "running": Job.objects.filter(status="processing").count()}


@router.get("/sources", tags=["records"])
def sources(request):
    return list(Record.objects.order_by("source").values_list("source", flat=True).distinct())


# ====================== uploads and jobs ======================
JOB_FIELDS = ("id", "kind", "name", "size", "camera_id", "status", "progress", "frames", "fps", "duration",
              "error", "output", "live", "created", "started", "finished")


def _job(j):
    d = {k: getattr(j, k) for k in JOB_FIELDS}
    d["profile"] = j.profile.name if j.profile_id else None
    d["created_by"] = j.created_by.email if j.created_by_id else None
    d["records"] = getattr(j, "n_records", None)
    return d


@router.get("/config", tags=["jobs"])
def app_config(request):
    return {"max_upload_mb": settings.MAX_UPLOAD_MB, "video_exts": sorted(engine_settings.VIDEO_EXTS),
            "user": request.user.public()}


@router.post("/uploads", tags=["jobs"])
def upload(request, file: File[UploadedFile], profile: Form[int | None] = None):
    name = Path(file.name or "video").name
    if Path(name).suffix.lower() not in engine_settings.VIDEO_EXTS:
        raise HttpError(415, f"Unsupported type. Use {', '.join(sorted(engine_settings.VIDEO_EXTS))}")
    if file.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HttpError(413, f"The file is larger than {settings.MAX_UPLOAD_MB} MB")
    prof = _get(ModelProfile, profile) if profile else services.default_profile()
    # Check the video can be decoded before accepting it
    with tempfile.NamedTemporaryFile(suffix=Path(name).suffix) as tmp:
        for chunk in file.chunks():
            tmp.write(chunk)
        tmp.flush()
        try:
            _, _, duration = probe(tmp.name)
        except VideoError:
            Job.objects.create(name=name, source="", size=file.size, profile=prof, status="failed",
                               created_by=request.user, finished=timezone.now(),
                               error="This file could not be opened as a video (corrupted or unsupported codec)")
            raise HttpError(422, "This file could not be opened as a video (corrupted or unsupported codec)")
        tmp.seek(0)
        stored = default_storage.save(f"uploads/{timezone.now():%Y/%m/%d}/{re.sub(r'[^A-Za-z0-9._-]+', '_', name)}", tmp)
    job = Job.objects.create(name=name, source=stored, size=file.size, profile=prof, duration=duration or None,
                             created_by=request.user)
    return _job(job)


@router.get("/jobs", tags=["jobs"])
def list_jobs(request, limit: int = 50, kind: str = ""):
    qs = Job.objects.select_related("profile", "created_by").order_by("-id")
    if kind:
        qs = qs.filter(kind=kind)
    return [_job(j) for j in qs.annotate(n_records=Count("records"))[:limit]]


@router.get("/jobs/{jid}", tags=["jobs"])
def get_job(request, jid: int):
    j = Job.objects.select_related("profile").annotate(n_records=Count("records")).filter(id=jid).first()
    if not j:
        raise HttpError(404, "Job not found")
    return _job(j)


def _own_job(request, jid):
    """Members may manage their own uploads; admins may manage every job (and cameras)."""
    j = _get(Job, jid)
    if not request.user.is_staff and (j.kind != "upload" or j.created_by_id != request.user.id):
        raise HttpError(403, "Only the uploader or an admin can change this job")
    return j


@router.post("/jobs/{jid}/cancel", tags=["jobs"])
def cancel_job(request, jid: int):
    j = _own_job(request, jid)
    if j.status == "queued":
        j.status, j.finished = "stopped", timezone.now()
    j.cancel_requested = True
    j.save()
    if j.camera_id:                                   # a camera stops for good
        Camera.objects.filter(id=j.camera_id).update(enabled=False)
    return {"ok": True}


@router.delete("/jobs/{jid}", tags=["jobs"])
def delete_job(request, jid: int):
    j = _own_job(request, jid)
    if j.status in ("queued", "processing"):
        raise HttpError(409, "Stop the job first")
    services.delete_files(j.output, j.source if j.kind == "upload" else "")
    j.delete()
    return {"ok": True}


@router.get("/jobs/{jid}/live.mjpg", tags=["jobs"])
def live_stream(request, jid: int):
    """The newest annotated frame of a running job, as MJPEG."""
    path = settings.LIVE_DIR / f"{jid}.jpg"

    def frames():
        last, idle = 0, 0
        while idle < 100:                      # stop ~10 s after frames stop coming
            try:
                m = path.stat().st_mtime
                if m != last:
                    last, idle = m, 0
                    data = path.read_bytes()
                    yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n%s\r\n" % (len(data), data)
                else:
                    idle += 1
            except FileNotFoundError:
                idle += 1
            time.sleep(0.1)
    return StreamingHttpResponse(frames(), content_type="multipart/x-mixed-replace; boundary=frame")


# ====================== cameras ======================
class CameraIn(Schema):
    name: str
    url: str
    profile: int | None = None


def _camera(c):
    job = c.job_set.filter(status="processing").order_by("-id").first()
    return {"id": c.id, "name": c.name, "url": c.url, "enabled": c.enabled,
            "profile": c.profile.name if c.profile_id else None, "profile_id": c.profile_id,
            "job": _job(job) if job else None}


def _check_url(url):
    if url.startswith("testset://"):
        if not Setting.get("allow_testset", False):
            raise HttpError(400, "testset:// streams are switched off; turn on Allow testset:// first")
        return
    if not (url.isdigit() or url.lower().startswith(engine_settings.STREAM_PREFIXES)):
        raise HttpError(400, "Use an rtsp:// or http(s):// stream address, or a device number such as 0")


class SettingsIn(Schema):
    allow_testset: bool | None = None


@router.get("/settings", tags=["settings"])
def get_settings(request):
    return {"allow_testset": bool(Setting.get("allow_testset", False))}


@router.patch("/settings", tags=["settings"], auth=admin_only)
def change_settings(request, data: SettingsIn):
    if data.allow_testset is not None:
        Setting.put("allow_testset", data.allow_testset)
    return get_settings(request)


@router.get("/cameras", tags=["cameras"])
def list_cameras(request):
    return [_camera(c) for c in Camera.objects.select_related("profile").order_by("id")]


@router.post("/cameras", tags=["cameras"], auth=admin_only)
def add_camera(request, data: CameraIn):
    _check_url(data.url.strip())
    c = Camera.objects.create(name=data.name.strip()[:80], url=data.url.strip(), created_by=request.user,
                              profile=_get(ModelProfile, data.profile) if data.profile else None)
    return _camera(c)


class CameraPatch(Schema):
    enabled: bool | None = None
    name: str | None = None
    url: str | None = None
    profile: int | None = None


@router.patch("/cameras/{cid}", tags=["cameras"], auth=admin_only)
def change_camera(request, cid: int, data: CameraPatch):
    c = _get(Camera, cid)
    if data.url is not None:
        _check_url(data.url.strip())
        c.url = data.url.strip()
    if data.name:
        c.name = data.name.strip()[:80]
    if data.profile is not None:
        c.profile = _get(ModelProfile, data.profile)
    if data.enabled is not None:
        c.enabled = data.enabled
    c.save()
    return _camera(c)


@router.delete("/cameras/{cid}", tags=["cameras"], auth=admin_only)
def delete_camera(request, cid: int):
    _get(Camera, cid).delete()
    return {"ok": True}


# ====================== watchlist ======================
class WatchIn(Schema):
    plate: str
    kind: str
    note: str = ""


@router.get("/watchlist", tags=["watchlist"])
def watchlist(request):
    recs = Record.objects.filter(plate_key=OuterRef("plate_key")).order_by().values("plate_key")
    qs = WatchEntry.objects.annotate(
        seen=Subquery(recs.annotate(n=Count("id")).values("n")[:1]),
        last_seen=Subquery(recs.annotate(m=Max("time")).values("m")[:1])).order_by("kind", "plate")
    return [{"id": w.id, "plate": w.plate, "kind": w.kind, "note": w.note, "seen": w.seen or 0,
             "last_seen": w.last_seen} for w in qs]


@router.post("/watchlist", tags=["watchlist"])
def add_watch(request, data: WatchIn):
    plate = clean(data.plate)
    if not 2 <= len(plate) <= 16 or data.kind not in ("allow", "block"):
        raise HttpError(400, "Give a plate and a list (allow or block)")
    WatchEntry.objects.update_or_create(plate_key=key(plate), defaults={
        "plate": plate, "kind": data.kind, "note": data.note[:200], "created_by": request.user})
    return {"ok": True}


@router.delete("/watchlist/{wid}", tags=["watchlist"], auth=admin_only)
def delete_watch(request, wid: int):
    WatchEntry.objects.filter(id=wid).delete()
    return {"ok": True}


@router.get("/alerts", tags=["watchlist"])
def alerts(request, after: int = 0):
    """Blacklisted plates recorded after a record id (the dashboard polls this)."""
    qs = services.records().filter(id__gt=after, watch="block").order_by("-id")[:20]
    latest = Record.objects.order_by("-id").values_list("id", flat=True).first() or 0
    return {"latest": latest, "alerts": [_record(r) for r in qs]}


# ====================== models and profiles ======================
@router.get("/models", tags=["models"])
def list_models(request):
    used = {}
    for p in ModelProfile.objects.all():
        for s in p.slugs():
            if s:
                used.setdefault(s, []).append(p.name)
    uploaded = {m.slug: m for m in InstalledModel.objects.select_related("uploaded_by")}
    out = []
    for m in services.available_models().values():
        row = {**m.public(), "profiles": used.get(m.slug, []), "builtin": m.slug not in uploaded}
        if m.slug in uploaded:
            u = uploaded[m.slug]
            row.update(source="uploaded", size=u.size, uploaded=u.uploaded,
                       uploaded_by=u.uploaded_by.email if u.uploaded_by_id else None)
        out.append(row)
    return out


@router.post("/models", tags=["models"], auth=admin_only)
def upload_model(request, file: File[UploadedFile], slug: Form[str]):
    """Install a model package: a .zip with model.yaml and the files it names.
    The zip is kept in file storage and recorded in the database, so every
    API and worker process can unpack the same model."""
    slug = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
    if not slug:
        raise HttpError(400, "Give the model a name (letters, digits, dashes)")
    if InstalledModel.objects.filter(slug=slug).exists() or (Path(settings.MODELS_DIR) / slug).exists():
        raise HttpError(409, "A model with this name exists; delete it first")
    with tempfile.TemporaryDirectory() as tmp:
        data = file.read()
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for n in z.namelist():
                    if n.startswith("/") or ".." in Path(n).parts:
                        raise HttpError(400, "Unsafe path in the zip")
                z.extractall(tmp)
        except zipfile.BadZipFile:
            raise HttpError(400, "Not a zip file")
        found = list(Path(tmp).rglob("model.yaml"))
        if len(found) != 1:
            raise HttpError(400, "The zip must contain exactly one model.yaml")
        try:
            info = registry.read(found[0].parent)
            registry.load(info)                     # proves the files actually load
        except Exception as e:
            raise HttpError(400, f"Model check failed: {e}")
    digest = hashlib.sha256(data).hexdigest()
    stored = default_storage.save(f"models/{slug}-{digest[:12]}.zip", ContentFile(data))
    InstalledModel.objects.create(slug=slug, kind=info.kind, adapter=info.adapter, name=info.name,
                                  manifest=info.manifest, package=stored, sha256=digest, size=len(data),
                                  uploaded_by=request.user)
    return services.available_models()[slug].public()


@router.delete("/models/{slug}", tags=["models"], auth=admin_only)
def delete_model(request, slug: str):
    m = InstalledModel.objects.filter(slug=slug).first()
    if not m:
        if slug in services.available_models():
            raise HttpError(400, "Built-in models cannot be deleted")
        raise HttpError(404, "Model not found")
    if any(slug in p.slugs() for p in ModelProfile.objects.all()):
        raise HttpError(409, "The model is used by a profile")
    services.delete_files(m.package)
    m.delete()
    services.sync_models()                          # removes it from this machine's cache
    return {"ok": True}


class ProfileIn(Schema):
    name: str
    description: str = ""
    plate_detector: str
    ocr: str
    vehicle_detector: str
    attributes: str = ""
    is_default: bool = False


def _profile(p):
    return {k: getattr(p, k) for k in ("id", "name", "description", "plate_detector", "ocr", "vehicle_detector",
                                       "attributes", "is_default", "created")}


@router.get("/profiles", tags=["models"])
def list_profiles(request):
    return [_profile(p) for p in ModelProfile.objects.order_by("-is_default", "name")]


def _save_profile(p, data):
    models = services.available_models()
    for field, kind in (("plate_detector", "plate_detector"), ("ocr", "ocr"),
                        ("vehicle_detector", "vehicle_detector"), ("attributes", "vehicle_attributes")):
        slug = getattr(data, field)
        if (slug or field != "attributes") and (slug not in models or models[slug].kind != kind):
            raise HttpError(400, f"'{slug}' is not an installed {kind} model")
    for k, v in data.dict().items():
        setattr(p, k, v)
    with transaction.atomic():
        if p.is_default:
            ModelProfile.objects.exclude(pk=p.pk).update(is_default=False)
        p.save()
    registry.forget()
    return _profile(p)


@router.post("/profiles", tags=["models"], auth=admin_only)
def add_profile(request, data: ProfileIn):
    if ModelProfile.objects.filter(name=data.name).exists():
        raise HttpError(409, "A profile with this name exists")
    return _save_profile(ModelProfile(), data)


@router.put("/profiles/{pid}", tags=["models"], auth=admin_only)
def change_profile(request, pid: int, data: ProfileIn):
    return _save_profile(_get(ModelProfile, pid), data)


@router.delete("/profiles/{pid}", tags=["models"], auth=admin_only)
def delete_profile(request, pid: int):
    p = _get(ModelProfile, pid)
    if p.is_default:
        raise HttpError(409, "Make another profile the default first")
    p.delete()
    return {"ok": True}


# ====================== media (photos, videos) ======================
@router.get("/media/{path:name}", tags=["media"])
def media(request, name: str):
    """Photos and videos are only served to approved users."""
    if ".." in Path(name).parts or not default_storage.exists(name):
        raise HttpError(404, "Not found")
    if not hasattr(default_storage, "path"):           # S3: short-lived signed URL
        return HttpResponseRedirect(default_storage.url(name))
    path = Path(default_storage.path(name))
    size = path.stat().st_size
    ctype = "video/webm" if name.endswith(".webm") else "image/jpeg"
    rng = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", ""))
    if rng and (rng[1] or rng[2]):                     # seeking in the video player
        start = int(rng[1]) if rng[1] else max(0, size - int(rng[2]))
        end = min(int(rng[2]) if rng[1] and rng[2] else size - 1, size - 1, start + (8 << 20) - 1)
        if start > end:
            resp = HttpResponse(status=416)
            resp["Content-Range"] = f"bytes */{size}"
            return resp
        with open(path, "rb") as fh:
            fh.seek(start)
            resp = HttpResponse(fh.read(end - start + 1), status=206, content_type=ctype)
        resp["Content-Range"] = f"bytes {start}-{end}/{size}"
    else:
        resp = FileResponse(open(path, "rb"), content_type=ctype)
    resp["Accept-Ranges"] = "bytes"
    resp["Cache-Control"] = "private, max-age=86400"
    return resp
