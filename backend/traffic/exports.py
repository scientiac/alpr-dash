"""Export records as training data, to retrain the models with corrected labels.

The zip holds three datasets, made from the same records:

    ocr/        crops/*.jpg, train.csv, val.csv, plate_config.yaml   (fast-plate-ocr)
    detector/   images/{train,val}/*.jpg, labels/{train,val}/*.txt, data.yaml   (YOLO plate boxes)
    vehicles/   images/*.jpg, labels.csv   (vehicle type, colour, make, direction)

Train/validation are split by source video (not by image), so near-identical
frames of one video never end up on both sides.
"""

import csv
import hashlib
import io
import tempfile
import zipfile

import cv2
import numpy as np
import yaml
from django.core.files.storage import default_storage

PAD = "_"

README = """Training data exported from the Plate Recognition system.

ocr/       Plate crops with their text, in the format of fast-plate-ocr.
           In training/train_nepali.ipynb set OCR_EXPORT to this folder's parent
           (the unzipped export) to skip the dataset preparation step, or run:
             fast-plate-ocr train --plate-config-file ocr/plate_config.yaml \\
               --annotations ocr/train.csv --val-annotations ocr/val.csv ...
detector/  Vehicle photos with the plate box in YOLO format (class 0 = license_plate).
           Train a YOLO plate detector with detector/data.yaml (PLATES in the notebook).
vehicles/  Vehicle photos with type, colour, make and direction in labels.csv,
           for training or checking vehicle classifiers.

Records included: {n}. Filters: {filters}
"""


def _read(name):
    with default_storage.open(name) as fh:
        return fh.read()


def _is_val(source, share=0.1):
    return int(hashlib.sha1(source.encode()).hexdigest(), 16) % 1000 < share * 1000


def build(records, filters, out):
    """Write the training-data zip for `records` to the open binary file `out`."""
    ocr_rows = {"train": [], "val": []}
    vehicles, texts, n = [], [], 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for r in records.iterator(chunk_size=200):
            split = "val" if _is_val(r.source) else "train"
            n += 1
            if r.plate and r.plate_image and r.status != "unrecognized":
                try:
                    z.writestr(f"ocr/crops/{r.id}.jpg", _read(r.plate_image))
                    ocr_rows[split].append((f"crops/{r.id}.jpg", r.plate))
                    texts.append(r.plate)
                except OSError:
                    pass
            if r.vehicle_image:
                try:
                    data = _read(r.vehicle_image)
                except OSError:
                    continue
                z.writestr(f"vehicles/images/{r.id}.jpg", data)
                vehicles.append([f"images/{r.id}.jpg", r.vehicle_type, r.colour, r.make, r.direction,
                                 r.plate, r.status, "yes" if r.reviewed_by_id else "no", r.source])
                if r.plate_box:
                    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                    if img is not None:
                        h, w = img.shape[:2]
                        x1, y1, x2, y2 = r.plate_box
                        z.writestr(f"detector/images/{split}/{r.id}.jpg", data)
                        z.writestr(f"detector/labels/{split}/{r.id}.txt",
                                   f"0 {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} "
                                   f"{(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}\n")

        for split, rows in ocr_rows.items():
            buf = io.StringIO()
            wr = csv.writer(buf)
            wr.writerow(["image_path", "plate_text"])
            wr.writerows(rows)
            z.writestr(f"ocr/{split}.csv", buf.getvalue())
        if texts:
            config = {"max_plate_slots": max(len(t) for t in texts) + 2,
                      "alphabet": "".join(sorted({c for t in texts for c in t})) + PAD, "pad_char": PAD,
                      "img_height": 64, "img_width": 128, "keep_aspect_ratio": False,
                      "interpolation": "linear", "image_color_mode": "rgb"}
            z.writestr("ocr/plate_config.yaml", yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
        z.writestr("detector/data.yaml", "train: images/train\nval: images/val\nnames: ['license_plate']\n")
        buf = io.StringIO()
        wr = csv.writer(buf)
        wr.writerow(["image_path", "vehicle_type", "colour", "make", "direction", "plate", "status",
                     "checked", "source"])
        wr.writerows(vehicles)
        z.writestr("vehicles/labels.csv", buf.getvalue())
        shown = ", ".join(f"{k}={v}" for k, v in filters.items() if v) or "none"
        z.writestr("README.txt", README.format(n=n, filters=shown))
    return n


def build_file(records, filters):
    """The export as an anonymous temporary file, rewound, and the record count."""
    fh = tempfile.TemporaryFile()
    n = build(records, filters, fh)
    fh.seek(0)
    return fh, n
