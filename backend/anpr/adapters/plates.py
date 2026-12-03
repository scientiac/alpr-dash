"""Plate models: a detector that finds plate boxes, and an OCR model that reads one plate.

Adapters
  plate_detector / yolo_v9, rf_detr   ONNX detectors run by open-image-models
  plate_detector / ultralytics        YOLOv8 / YOLO11 exported to ONNX by Ultralytics
  ocr / fast_plate_ocr                ONNX + plate_config.yaml from fast-plate-ocr
"""

import cv2
import numpy as np
import onnxruntime as ort
from fast_plate_ocr import LicensePlateRecognizer
from open_image_models import create_detector

from .. import settings
from ..text import LATIN_CONFUSED, clean


def session_options(threads=settings.THREADS):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = threads
    opts.inter_op_num_threads = 1
    return opts


def detector(info, conf, threads=settings.THREADS):
    """open-image-models detector from local files or the model hub."""
    path = info.file("model")
    if info.adapter == "ultralytics":
        from .ultralytics import UltralyticsDetector
        if not path:
            raise ValueError("ultralytics models need files: {model: ...onnx}")
        return UltralyticsDetector(path, info.manifest.get("labels") or ["license_plate"], conf,
                                   info.manifest.get("iou", 0.5), session_options(threads))
    if path:
        labels = info.manifest.get("labels") or ["license_plate"]
        return create_detector(path, backend=info.adapter, class_labels=labels,
                               conf_thresh=conf, sess_options=session_options(threads))
    return create_detector(info.manifest["hub"], conf_thresh=conf, sess_options=session_options(threads))


class PlateDetector:
    def __init__(self, info):
        self.info = info
        self._model = detector(info, info.manifest.get("conf", 0.4))

    def detect(self, frame):
        """Plate boxes (x1, y1, x2, y2)."""
        h, w = frame.shape[:2]
        boxes = []
        for d in self._model.predict(frame):
            b = d.bounding_box
            x1, y1, x2, y2 = max(0, int(b.x1)), max(0, int(b.y1)), min(w, int(b.x2)), min(h, int(b.y2))
            if x2 - x1 > 4 and y2 - y1 > 2:
                boxes.append((x1, y1, x2, y2))
        return boxes


class PlateReader:
    """Reads plate text. The manifest's `plate:` section gives the rules of
    the plates this model is for (length, look-alike characters)."""

    def __init__(self, info):
        m = info.manifest
        model, config = info.file("model"), info.file("plate_config")
        if model and config:
            self._ocr = LicensePlateRecognizer(onnx_model_path=model, plate_config_path=config,
                                               device="cpu", sess_options=session_options())
        else:
            self._ocr = LicensePlateRecognizer(m["hub"], device="cpu", sess_options=session_options())
        rules = m.get("plate") or {}
        self.min_len, self.max_len = rules.get("min_len", 4), rules.get("max_len", 10)
        self.confused = rules.get("confusable", LATIN_CONFUSED)
        self.pad = self._ocr.config.pad_char if hasattr(self._ocr, "config") else "_"

    def read(self, frame, box):
        """(text, confidence 0-1) or None. Unsure readings are retried on an
        enhanced crop and the better one is kept."""
        x1, y1, x2, y2 = box
        mx, my = int(0.04 * (x2 - x1)), int(0.10 * (y2 - y1))
        h, w = frame.shape[:2]
        crop = frame[max(0, y1 - my):min(h, y2 + my), max(0, x1 - mx):min(w, x2 + mx)]
        if crop.size == 0:
            return None
        first = self._read(crop)
        if first and first[1] >= settings.ENHANCE_BELOW:
            return first
        second = self._read(enhance(crop))
        return second if first is None or (second and second[1] > first[1]) else first

    def _read(self, crop):
        res = self._ocr.run_one(crop, return_confidence=True, remove_pad_char=False)
        text = res.plate if hasattr(res, "plate") else res[0]
        probs = res.char_probs if hasattr(res, "char_probs") else None
        if probs is None:
            probs = [1.0] * len(text)
        probs = np.ravel(probs)
        kept = [(ch, float(p)) for ch, p in zip(text, probs) if ch != self.pad and clean(ch)]
        if not kept:
            return None
        return clean("".join(c for c, _ in kept)), float(np.mean([p for _, p in kept]))


_CLAHE = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))


def enhance(crop):
    """Enlarge small crops, even out contrast (brightness only), sharpen."""
    h, w = crop.shape[:2]
    if h < 40:
        crop = cv2.resize(crop, (round(w * 40 / h), 40), interpolation=cv2.INTER_CUBIC)
    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB)
    lab[..., 0] = _CLAHE.apply(lab[..., 0])
    out = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    return cv2.addWeighted(out, 1.6, cv2.GaussianBlur(out, (0, 0), 1.2), -0.6, 0)
