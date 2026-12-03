"""Shared logic for the API and the worker: storage, record sink, filters, statistics."""

import logging
import uuid
from pathlib import Path
from datetime import datetime, timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db.models import Avg, Count, Max, Min, OuterRef, Q, Subquery
from django.db.models.functions import ExtractHour, TruncDay, TruncHour, TruncMinute
from django.utils import timezone

from anpr import registry
from anpr.recorder import Sink
from anpr.text import key

from .models import InstalledModel, ModelProfile, Record, WatchEntry

log = logging.getLogger("traffic")


# ---------- model store ----------
# Built-in models are manifests in MODELS_DIR. Uploaded models are rows of
# InstalledModel with their zip in file storage; every process unpacks them
# into its own MODEL_CACHE_DIR (checked by SHA-256), so an API and workers on
# different machines see the same models without a shared folder.

def model_dirs():
    return [settings.MODELS_DIR, settings.MODEL_CACHE_DIR]


def sync_models():
    """Unpack uploaded models missing or outdated in this machine's cache; drop removed ones."""
    import fcntl
    cache = Path(settings.MODEL_CACHE_DIR)
    cache.mkdir(parents=True, exist_ok=True)
    with open(cache / ".lock", "w") as lock:       # API and workers may share this folder
        fcntl.flock(lock, fcntl.LOCK_EX)
        _sync(cache, {m.slug: m for m in InstalledModel.objects.all()})


def _sync(cache, wanted):
    import shutil
    import tempfile
    import zipfile
    for d in cache.iterdir():
        if d.is_dir() and d.name not in wanted:
            shutil.rmtree(d, ignore_errors=True)
            registry.forget(d.name)
    for slug, m in wanted.items():
        stamp = cache / slug / ".sha256"
        if stamp.is_file() and stamp.read_text() == m.sha256:
            continue
        with tempfile.TemporaryDirectory(dir=cache) as tmp, default_storage.open(m.package) as fh:
            zipfile.ZipFile(fh).extractall(tmp)
            src = next(Path(tmp).rglob("model.yaml")).parent
            shutil.rmtree(cache / slug, ignore_errors=True)
            shutil.move(str(src), cache / slug)
        stamp.write_text(m.sha256)
        registry.forget(slug)


def available_models():
    sync_models()
    return registry.scan(model_dirs())


# ---------- model profiles ----------
def ensure_default_profile(**kwargs):
    """Create a default profile from the built-in models after migrating."""
    if ModelProfile.objects.exists():
        return
    models = registry.scan(settings.MODELS_DIR)
    pick = lambda kind: next((s for s, i in models.items() if i.kind == kind), "")
    ModelProfile.objects.create(
        name="Default (Latin plates)", description="Built-in models", is_default=True,
        plate_detector=pick("plate_detector"), ocr=pick("ocr"), vehicle_detector=pick("vehicle_detector"),
        attributes=pick("vehicle_attributes"))


def default_profile():
    return ModelProfile.objects.filter(is_default=True).first() or ModelProfile.objects.first()


def engine_for(profile):
    sync_models()
    return registry.engine(model_dirs(), *profile.slugs())


# ---------- files ----------
def save_bytes(folder, suffix, data):
    day = timezone.now().strftime("%Y/%m/%d")
    return default_storage.save(f"{folder}/{day}/{uuid.uuid4().hex[:12]}{suffix}", ContentFile(data))


def delete_files(*names):
    for n in names:
        if n:
            try:
                default_storage.delete(n)
            except Exception:                 # already gone
                pass


# ---------- records ----------
class DjangoSink(Sink):
    """Stores the engine's records for one job."""

    def __init__(self, job):
        self.job, self.profile = job, job.profile.name if job.profile else ""

    def _fields(self, row):
        return {**{k: ("" if v is None and k in ("direction", "vehicle_type", "colour", "make") else v)
                   for k, v in row.items()}, "plate_key": key(row.get("plate"))}

    def insert(self, row, plate_jpg, vehicle_jpg):
        r = Record.objects.create(job=self.job, profile=self.profile, **self._fields(row),
                                  plate_image=save_bytes("plates", ".jpg", plate_jpg) if plate_jpg else "",
                                  vehicle_image=save_bytes("vehicles", ".jpg", vehicle_jpg) if vehicle_jpg else "")
        self._alert(r)
        return r.id

    def update(self, rid, row, plate_jpg=None, vehicle_jpg=None):
        r = Record.objects.get(id=rid)
        for k, v in self._fields(row).items():
            setattr(r, k, v)
        if vehicle_jpg is not None:
            delete_files(r.plate_image, r.vehicle_image)
            r.plate_image = save_bytes("plates", ".jpg", plate_jpg) if plate_jpg else ""
            r.vehicle_image = save_bytes("vehicles", ".jpg", vehicle_jpg)
        r.save()
        self._alert(r)

    @staticmethod
    def _alert(r):
        if r.plate_key and WatchEntry.objects.filter(plate_key=r.plate_key, kind="block").exists():
            log.warning("ALERT: blacklisted plate %s recorded (%s)", r.plate, r.source)


def records():
    """Records with their watchlist list (allow/block) attached."""
    w = WatchEntry.objects.filter(plate_key=OuterRef("plate_key"))
    return Record.objects.annotate(watch=Subquery(w.values("kind")[:1]), watch_note=Subquery(w.values("note")[:1]))


def _dt(text, end=False):
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            d = datetime.strptime(text, fmt)
            if end:
                d += timedelta(minutes=1) if "T" in text else timedelta(days=1)
            return timezone.make_aware(d)
        except (TypeError, ValueError):
            pass
    return None


def filtered(f):
    """Apply record filters: q (words; plate part, colour, make, type, direction, status),
    type, status, source, job, watch, profile, since, until, sort."""
    qs = records()
    for word in (f.get("q") or "").split():
        qs = qs.filter(Q(plate__icontains=word) | Q(plate_key__icontains=key(word)) | Q(make__istartswith=word)
                       | Q(colour__iexact=word) | Q(vehicle_type__iexact=word) | Q(direction__iexact=word)
                       | Q(status__iexact=word) | Q(source__icontains=word))
    for name, field in (("type", "vehicle_type"), ("status", "status"), ("source", "source"),
                        ("job", "job_id"), ("watch", "watch"), ("profile", "profile")):
        v = f.get(name)
        if v:
            qs = qs.filter(**{field: "" if v == "none" else v})
    if f.get("reviewed") == "yes":
        qs = qs.filter(reviewed_by__isnull=False)
    elif f.get("reviewed") == "no":
        qs = qs.filter(reviewed_by__isnull=True)
    if (d := _dt(f.get("since"))):
        qs = qs.filter(time__gte=d)
    if (d := _dt(f.get("until"), end=True)):
        qs = qs.filter(time__lt=d)
    order = ("time", "id") if f.get("sort") == "oldest" else ("-time", "-id")
    return qs.order_by(*order)


def stats(f):
    qs = filtered(f).order_by()
    by = lambda field: {(r[field] or "unknown"): r["n"] for r in qs.values(field).annotate(n=Count("id")).order_by("-n")}
    total = qs.count()
    status = by("status")
    read = status.get("recognized", 0) + status.get("review", 0)
    return {
        "total": total, "unique_plates": qs.exclude(plate_key="").values("plate_key").distinct().count(),
        "status": status, "types": by("vehicle_type"), "direction": by("direction"), "sources": by("source"),
        "profiles": {p["profile"] or "unknown": {"n": p["n"], "read": p["read"], "conf": round(p["conf"] or 0, 1)}
                     for p in qs.values("profile").annotate(
                         n=Count("id"), read=Count("id", filter=~Q(status="unrecognized")),
                         conf=Avg("confidence", filter=~Q(status="unrecognized")))},
        "read_rate": round(100 * read / total, 1) if total else 0,
        "avg_confidence": round(qs.exclude(status="unrecognized").aggregate(a=Avg("confidence"))["a"] or 0, 1),
        "hours": {r["h"]: r["n"] for r in qs.annotate(h=ExtractHour("time")).values("h").annotate(n=Count("id"))},
        "watch": by("watch"),
    }


def trend(f):
    """Records over time by vehicle type; bucket size follows the span."""
    qs = filtered(f).order_by()
    span = qs.aggregate(a=Min("time"), b=Max("time"))
    if not span["a"]:
        return {"bucket": "hour", "points": []}
    width = span["b"] - span["a"]
    bucket, trunc = (("minute", TruncMinute) if width <= timedelta(hours=2) else
                     ("hour", TruncHour) if width <= timedelta(days=3) else ("day", TruncDay))
    rows = qs.annotate(t=trunc("time")).values("t", "vehicle_type").annotate(n=Count("id")).order_by("t")
    points = {}
    for r in rows:
        points.setdefault(r["t"], {})[r["vehicle_type"] or "unknown"] = r["n"]
    return {"bucket": bucket, "points": [{"t": t, "counts": c} for t, c in sorted(points.items())]}
