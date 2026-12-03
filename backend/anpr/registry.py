"""Model registry: every model is a folder with a `model.yaml` manifest.

    models/<slug>/model.yaml
    models/<slug>/<files named in the manifest>

A manifest says what the model does (`kind`) and which adapter runs it
(`adapter`). Adapters are the only code that knows a model's format, so a
retrained model (e.g. OCR for another script) is used by dropping in a new
folder and picking it in a profile; nothing else changes. See docs/training.
"""

import threading
from dataclasses import dataclass, field
from pathlib import Path

import yaml

KINDS = ("plate_detector", "ocr", "vehicle_detector", "vehicle_attributes")


@dataclass
class ModelInfo:
    slug: str
    kind: str
    adapter: str
    name: str
    path: Path
    manifest: dict = field(repr=False)

    def file(self, key):
        """Path of a file named in `files:`, or None if not given or missing."""
        name = (self.manifest.get("files") or {}).get(key)
        p = self.path / name if name else None
        return p if p and p.is_file() else None

    def public(self):
        m = self.manifest
        return {"slug": self.slug, "kind": self.kind, "adapter": self.adapter, "name": self.name,
                "description": m.get("description", ""), "language": m.get("language", ""),
                "licence": m.get("licence", ""), "source": "hub" if m.get("hub") else "files"}


def _adapters():
    from .adapters.plates import PlateDetector, PlateReader
    from .adapters.vehicles import Describer, VehicleDetector
    return {("plate_detector", "yolo_v9"): PlateDetector, ("plate_detector", "rf_detr"): PlateDetector,
            ("plate_detector", "ultralytics"): PlateDetector, ("vehicle_detector", "ultralytics"): VehicleDetector,
            ("ocr", "fast_plate_ocr"): PlateReader,
            ("vehicle_detector", "rf_detr"): VehicleDetector, ("vehicle_detector", "yolo_v9"): VehicleDetector,
            ("vehicle_attributes", "clip_zero_shot"): Describer}


def read(folder) -> ModelInfo:
    """Read and check one model folder. Raises ValueError with a readable reason."""
    folder = Path(folder)
    f = folder / "model.yaml"
    if not f.is_file():
        raise ValueError("model.yaml is missing")
    try:
        m = yaml.safe_load(f.read_text()) or {}
    except yaml.YAMLError as e:
        raise ValueError(f"model.yaml is not valid YAML: {e}")
    kind, adapter = m.get("kind"), m.get("adapter")
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    if (kind, adapter) not in _adapters():
        raise ValueError(f"no adapter '{adapter}' for {kind}")
    files = m.get("files") or {}
    if not m.get("hub") and not files:
        raise ValueError("give either `hub:` or `files:`")
    for key, name in files.items():
        if not (folder / name).is_file():
            raise ValueError(f"file for '{key}' not found: {name}")
    return ModelInfo(folder.name, kind, adapter, m.get("name", folder.name), folder, m)


def scan(models_dirs):
    """All valid models in one folder or a list of folders, by slug (later folders win)."""
    dirs = [models_dirs] if isinstance(models_dirs, (str, Path)) else list(models_dirs)
    out = {}
    for base in map(Path, dirs):
        for d in sorted(base.iterdir()) if base.is_dir() else []:
            if d.is_dir() and (d / "model.yaml").is_file():
                try:
                    info = read(d)
                    out[info.slug] = info
                except ValueError:
                    pass
    return out


def load(info: ModelInfo):
    return _adapters()[(info.kind, info.adapter)](info)


class Engine:
    """The loaded models of one profile."""

    def __init__(self, plates, ocr, vehicles, attributes=None):
        self.plates, self.ocr, self.vehicles, self.attributes = plates, ocr, vehicles, attributes


_cache, _lock = {}, threading.Lock()


def engine(models_dir, plate_detector, ocr, vehicle_detector, attributes=None):
    """Load (once, then cached) the engine for a set of model slugs."""
    key = (str(models_dir), plate_detector, ocr, vehicle_detector, attributes)
    with _lock:
        if key not in _cache:
            models = scan(models_dir)

            def get(slug, kind):
                if slug not in models or models[slug].kind != kind:
                    raise ValueError(f"{kind} model '{slug}' is not installed")
                return load(models[slug])
            _cache[key] = Engine(get(plate_detector, "plate_detector"), get(ocr, "ocr"),
                                 get(vehicle_detector, "vehicle_detector"),
                                 get(attributes, "vehicle_attributes") if attributes else None)
        return _cache[key]


def forget(slug=None):
    """Drop cached engines (after a model was replaced or removed)."""
    with _lock:
        for k in [k for k in _cache if slug is None or slug in k]:
            del _cache[k]
