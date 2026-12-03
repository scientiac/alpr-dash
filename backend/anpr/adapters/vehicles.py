"""Vehicle models.

Adapters
  vehicle_detector / rf_detr, yolo_v9   finds vehicles; `classes:` maps model labels to types
  vehicle_attributes / clip_zero_shot   names colour, make and van by comparing the photo
                                        with text; the word lists are in the manifest
"""

from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from huggingface_hub.errors import LocalEntryNotFoundError
from tokenizers import Tokenizer

from .. import settings
from .plates import detector, session_options

MAKE_PROMPTS = ("a photo of a {make}.", "a photo of a {make} {kind}.", "a {make} {kind} on the road.")
COLOUR_PROMPT = "a photo of a {colour} {kind}."
VAN_PROMPTS = {"other": ("a photo of a car.", "a photo of a passenger car.", "a photo of a truck."),
               "van": ("a photo of a van.", "a photo of a delivery van.", "a photo of a minivan.")}
COCO = {"car": "car", "motorcycle": "motorcycle", "bus": "bus", "truck": "truck"}


@dataclass
class Vehicle:
    box: tuple | None = None
    type: str | None = None
    colour: str | None = None
    make: str | None = None


class VehicleDetector:
    def __init__(self, info):
        self.classes = info.manifest.get("classes") or COCO
        # A low threshold on purpose: ByteTrack also uses weak detections
        self._model = detector(info, settings.TRACK_LOW, settings.VEHICLE_THREADS)

    def detect(self, frame):
        """List of (box, confidence, type)."""
        h, w = frame.shape[:2]
        out = []
        for d in self._model.predict(frame):
            kind = self.classes.get(d.label)
            if kind:
                b = d.bounding_box
                box = (max(0, int(b.x1)), max(0, int(b.y1)), min(w, int(b.x2)), min(h, int(b.y2)))
                if box[2] - box[0] > 8 and box[3] - box[1] > 8:
                    out.append((box, float(d.confidence), kind))
        return out

    def find(self, frame, plate_box):
        """(box, type) of the innermost confident vehicle holding the plate, or (None, None)."""
        cx, cy = (plate_box[0] + plate_box[2]) / 2, (plate_box[1] + plate_box[3]) / 2
        best = None
        for box, conf, kind in self.detect(frame):
            if conf >= settings.TRACK_HIGH and box[0] <= cx <= box[2] and box[1] <= cy <= box[3]:
                area = (box[2] - box[0]) * (box[3] - box[1])
                if best is None or area < best[0]:
                    best = (area, box, kind)
        return (best[1], best[2]) if best else (None, None)


def _unit(x):
    return x / np.linalg.norm(x, axis=-1, keepdims=True)


def _file(info, key, repo_name):
    local = info.file(key)
    if local:
        return local
    repo = info.manifest["hub"]
    try:
        return hf_hub_download(repo, repo_name, local_files_only=True)
    except LocalEntryNotFoundError:
        return hf_hub_download(repo, repo_name)


class Describer:
    """Zero-shot colour, make and van from a CLIP-style image/text model."""

    def __init__(self, info):
        m = info.manifest
        hub_files = m.get("hub_files") or {}
        paths = {k: _file(info, k, hub_files.get(k, "")) for k in ("vision", "text", "tokenizer")}
        opts = session_options()
        self._vision = ort.InferenceSession(str(paths["vision"]), opts, providers=["CPUExecutionProvider"])
        self._text = ort.InferenceSession(str(paths["text"]), opts, providers=["CPUExecutionProvider"])
        self._tok = Tokenizer.from_file(str(paths["tokenizer"]))
        self.size = m.get("image_size", 224)
        self.make_min, self.van_min = m.get("make_min_conf", 0.5), m.get("van_min_conf", 0.7)
        colours, makes = m.get("colours") or [], m.get("makes") or {}
        kinds = ("car", "van", "motorcycle", "bus", "truck")
        self._colours = {k: (colours, self._labels(colours, [COLOUR_PROMPT], k)) for k in kinds} if colours else {}
        self._makes = {}
        for k in kinds:
            names = makes.get(k) or makes.get("car" if k == "van" else "")
            if names:
                self._makes[k] = (names, self._labels(names, MAKE_PROMPTS, k))
        self._van = (list(VAN_PROMPTS), np.stack([_unit(self._embed_text(p).mean(0)) for p in VAN_PROMPTS.values()]))

    def _embed_text(self, prompts):
        ids = np.zeros((len(prompts), 77), np.int64)
        for i, p in enumerate(prompts):
            t = self._tok.encode(p).ids[:77]
            ids[i, :len(t)] = t
        return _unit(self._text.run(None, {"input_ids": ids})[0])

    def _labels(self, names, prompts, kind):
        return np.stack([_unit(self._embed_text([p.format(make=n, colour=n, kind=kind) for p in prompts]).mean(0))
                         for n in names])

    def _embed_image(self, bgr):
        s = self.size
        h, w = bgr.shape[:2]
        k = s / min(h, w)
        img = cv2.resize(bgr, (max(s, round(w * k)), max(s, round(h * k))),
                         interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        y, x = (img.shape[0] - s) // 2, (img.shape[1] - s) // 2
        img = cv2.cvtColor(img[y:y + s, x:x + s], cv2.COLOR_BGR2RGB)
        return _unit(self._vision.run(None, {"pixel_values": (img.astype(np.float32) / 255).transpose(2, 0, 1)[None]})[0][0])

    @staticmethod
    def _pick(names, emb, img):
        p = np.exp(100 * (emb @ img))
        p /= p.sum()
        i = int(p.argmax())
        return names[i], float(p[i])

    def describe(self, frame, box, kind):
        x1, y1, x2, y2 = (int(v) for v in box)
        crop = frame[max(0, y1):y2, max(0, x1):x2]
        if crop.size == 0:
            return Vehicle(tuple(box), kind)
        img = self._embed_image(crop)
        if kind in ("car", "truck"):
            name, p = self._pick(*self._van, img)
            if name == "van" and p >= self.van_min:
                kind = "van"
        colour = self._pick(*self._colours[kind], img)[0] if kind in self._colours else None
        make = None
        if kind in self._makes:
            name, p = self._pick(*self._makes[kind], img)
            make = name if p >= self.make_min else None
        return Vehicle(tuple(box), kind, colour, make)
