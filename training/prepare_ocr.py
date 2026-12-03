"""Make OCR training data from a character-box dataset.

Input: a dataset in YOLO format (Roboflow "YOLOv8" export, Kaggle, CVAT ...)
with one box per character, and optionally a box per plate:

    data.yaml                    names: [...]   (class names)
    train/images, train/labels   (also valid/ and test/ when present)

Output (what fast-plate-ocr trains on):

    out/crops/*.jpg              one image per plate
    out/train.csv, out/val.csv   image_path,plate_text
    out/plate_config.yaml        alphabet and longest plate, from the data

Characters are put in reading order: lines top to bottom (two-line plates),
left to right within a line. Class names are turned into text with a mapping
file (nepali_chars.yaml); unknown names are listed so you can add them.

    python prepare_ocr.py DATASET_DIR OUT_DIR [--map nepali_chars.yaml] [--plate-class plate]
"""

import argparse
import csv
import random
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import cv2
import yaml

PAD = "_"


def read_boxes(label_file, w, h):
    boxes = []
    for line in Path(label_file).read_text().splitlines():
        p = line.split()
        if len(p) >= 5:
            c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:5])
            boxes.append((c, (cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h))
    return boxes


def reading_order(chars):
    """Group character boxes into lines (top to bottom), each left to right."""
    if not chars:
        return []
    heights = sorted(b[4] - b[2] for b in chars)
    gap = 0.5 * heights[len(heights) // 2]
    lines = []
    for b in sorted(chars, key=lambda b: (b[2] + b[4]) / 2):
        cy = (b[2] + b[4]) / 2
        if lines and abs(cy - lines[-1][0]) <= gap:
            line = lines[-1]
            line[1].append(b)
            line[0] = sum((x[2] + x[4]) / 2 for x in line[1]) / len(line[1])
        else:
            lines.append([cy, [b]])
    return [b for _, line in lines for b in sorted(line, key=lambda b: b[1])]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset")
    ap.add_argument("out")
    ap.add_argument("--map", default=str(Path(__file__).with_name("nepali_chars.yaml")))
    ap.add_argument("--plate-class", default="plate", help="name of the plate class, if the dataset has one")
    ap.add_argument("--margin", type=float, default=0.08, help="extra border around each plate crop")
    ap.add_argument("--val", type=float, default=0.1, help="share for validation when no valid/ split exists")
    a = ap.parse_args()

    ds, out = Path(a.dataset), Path(a.out)
    meta = yaml.safe_load((ds / "data.yaml").read_text())
    names = meta["names"]
    names = [names[i] for i in sorted(names)] if isinstance(names, dict) else list(names)
    mapping = {str(k).lower(): str(v) for k, v in (yaml.safe_load(Path(a.map).read_text()) or {}).items()}
    plate_ids = {i for i, n in enumerate(names) if n.lower() in (a.plate_class.lower(), "license_plate", "number_plate", "plate")}

    unknown = Counter()
    rows = {"train": [], "val": []}
    (out / "crops").mkdir(parents=True, exist_ok=True)
    splits = [s for s in ("train", "valid", "val", "test") if (ds / s / "images").is_dir()]
    if not splits:
        sys.exit("No train/images folder found; export the dataset in YOLO format")
    for split in splits:
        target = "val" if split in ("valid", "val", "test") else "train"
        for img_path in sorted((ds / split / "images").iterdir()):
            label = ds / split / "labels" / (img_path.stem + ".txt")
            img = cv2.imread(str(img_path))
            if img is None or not label.exists():
                continue
            h, w = img.shape[:2]
            boxes = read_boxes(label, w, h)
            plates = [b for b in boxes if b[0] in plate_ids]
            chars = [b for b in boxes if b[0] not in plate_ids]
            if not plates:                          # whole image is one plate
                plates = [(None, min(b[1] for b in chars), min(b[2] for b in chars),
                           max(b[3] for b in chars), max(b[4] for b in chars))] if chars else []
            for k, p in enumerate(plates):
                inside = [b for b in chars if p[1] <= (b[1] + b[3]) / 2 <= p[3] and p[2] <= (b[2] + b[4]) / 2 <= p[4]]
                text, ok = "", bool(inside)
                for b in reading_order(inside):
                    name = names[b[0]]
                    if name.lower() not in mapping:
                        unknown[name] += 1
                        ok = False
                    else:
                        text += mapping[name.lower()]
                if not ok:
                    continue
                mx, my = a.margin * (p[3] - p[1]), a.margin * (p[4] - p[2])
                x1, y1 = max(0, int(p[1] - mx)), max(0, int(p[2] - my))
                x2, y2 = min(w, int(p[3] + mx)), min(h, int(p[4] + my))
                crop = img[y1:y2, x1:x2]
                if crop.size == 0:
                    continue
                name = f"{split}_{img_path.stem}_{k}.jpg"
                cv2.imwrite(str(out / "crops" / name), crop)
                rows[target].append((f"crops/{name}", unicodedata.normalize("NFC", text)))

    if not rows["val"]:                             # no validation split in the dataset
        random.seed(0)
        random.shuffle(rows["train"])
        n = max(1, int(len(rows["train"]) * a.val))
        rows["val"], rows["train"] = rows["train"][:n], rows["train"][n:]
    for split, rs in rows.items():
        with open(out / f"{split}.csv", "w", newline="", encoding="utf-8") as f:
            wr = csv.writer(f)
            wr.writerow(["image_path", "plate_text"])
            wr.writerows(rs)

    texts = [t for rs in rows.values() for _, t in rs]
    if not texts:
        sys.exit("No plates could be made. " + (f"Unknown class names: {dict(unknown)}" if unknown else ""))
    alphabet = "".join(sorted({c for t in texts for c in t})) + PAD
    longest = max(len(t) for t in texts)
    config = {"max_plate_slots": longest + 2, "alphabet": alphabet, "pad_char": PAD, "img_height": 64,
              "img_width": 128, "keep_aspect_ratio": False, "interpolation": "linear", "image_color_mode": "rgb"}
    (out / "plate_config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))

    print(f"plates: {len(rows['train'])} train, {len(rows['val'])} val; longest {longest} characters")
    print(f"alphabet ({len(alphabet) - 1}): {alphabet[:-1]}")
    print("examples:", ", ".join(t for _, t in rows["train"][:5]))
    if unknown:
        print("\nClass names not in the mapping (plates with them were skipped); add them to", a.map)
        for n, c in unknown.most_common():
            print(f"  {n}: \"?\"      # seen {c} times")


if __name__ == "__main__":
    main()
