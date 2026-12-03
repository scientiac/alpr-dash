"""Run YOLOv8 / YOLO11 detectors exported to ONNX by Ultralytics.

    yolo export model=best.pt format=onnx imgsz=640          # raw output, NMS done here
    yolo export model=best.pt format=onnx imgsz=640 nms=True # NMS inside the model

Only onnxruntime, OpenCV and numpy are used here; Ultralytics itself is
needed only where the model is trained and exported (e.g. Kaggle or Colab).
"""

from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort


@dataclass
class _Box:
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass
class _Detection:                     # same fields as open-image-models' results
    label: str
    confidence: float
    bounding_box: _Box


class UltralyticsDetector:
    def __init__(self, path, labels, conf=0.25, iou=0.5, sess_options=None):
        self._sess = ort.InferenceSession(str(path), sess_options, providers=["CPUExecutionProvider"])
        inp = self._sess.get_inputs()[0]
        self._input = inp.name
        h, w = inp.shape[2], inp.shape[3]
        self.size = (int(h) if isinstance(h, int) else 640, int(w) if isinstance(w, int) else 640)
        self.labels = list(labels.values()) if isinstance(labels, dict) else list(labels)
        self.conf, self.iou = conf, iou

    def _letterbox(self, img):
        """Resize keeping the aspect ratio and pad to the model size (grey 114), like Ultralytics."""
        h, w = img.shape[:2]
        th, tw = self.size
        r = min(th / h, tw / w)
        nh, nw = round(h * r), round(w * r)
        top, left = (th - nh) // 2, (tw - nw) // 2
        canvas = np.full((th, tw, 3), 114, np.uint8)
        canvas[top:top + nh, left:left + nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32).transpose(2, 0, 1)[None] / 255.0
        return x, r, left, top

    def predict(self, frame):
        x, r, left, top = self._letterbox(frame)
        out = self._sess.run(None, {self._input: x})[0][0]
        if out.shape[1] == 6:
            # exported with nms=True: rows of x1, y1, x2, y2, score, class
            boxes, scores, classes = out[:, :4], out[:, 4], out[:, 5].astype(int)
            keep = scores >= self.conf
            boxes, scores, classes = boxes[keep], scores[keep], classes[keep]
        else:
            # raw: (4 + classes) x anchors; cx, cy, w, h then one score per class
            p = out.T
            cls_scores = p[:, 4:]
            classes = cls_scores.argmax(1)
            scores = cls_scores[np.arange(len(p)), classes]
            keep = scores >= self.conf
            p, scores, classes = p[keep], scores[keep], classes[keep]
            boxes = np.stack([p[:, 0] - p[:, 2] / 2, p[:, 1] - p[:, 3] / 2,
                              p[:, 0] + p[:, 2] / 2, p[:, 1] + p[:, 3] / 2], 1)
            if len(boxes):
                xywh = np.stack([boxes[:, 0], boxes[:, 1], boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1]], 1)
                idx = cv2.dnn.NMSBoxesBatched(xywh.tolist(), scores.tolist(), classes.tolist(), self.conf, self.iou)
                idx = np.array(idx).reshape(-1)
                boxes, scores, classes = boxes[idx], scores[idx], classes[idx]
        boxes = (boxes - [left, top, left, top]) / r          # back to frame pixels
        out = []
        for (x1, y1, x2, y2), s, c in zip(boxes, scores, classes):
            label = self.labels[c] if 0 <= c < len(self.labels) else str(c)
            out.append(_Detection(label, float(s), _Box(x1, y1, x2, y2)))
        return out
