"""Package a trained model as a .zip to install on the Models page.

    python package.py ocr      NAME ocr.onnx plate_config.yaml   [--title ...] [--language devanagari]
    python package.py detector NAME best.onnx --labels license_plate [--title ...]

The zip holds a folder NAME/ with model.yaml and the files. For a YOLO
detector, export it first:  yolo export model=best.pt format=onnx imgsz=640
"""

import argparse
import shutil
import tempfile
from pathlib import Path

import yaml


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=["ocr", "detector", "vehicles"])
    ap.add_argument("name", help="model name: lowercase letters, digits and dashes, e.g. ocr-nepali-v1")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--title", default="")
    ap.add_argument("--language", default="")
    ap.add_argument("--labels", nargs="*", default=["license_plate"])
    ap.add_argument("--min-len", type=int, default=4)
    ap.add_argument("--max-len", type=int, default=16)
    ap.add_argument("--conf", type=float, default=0.4)
    ap.add_argument("--description", default="")
    a = ap.parse_args()

    tmp = Path(tempfile.mkdtemp())
    folder = tmp / a.name
    folder.mkdir()
    if a.kind == "ocr":
        model, config = a.files
        shutil.copy(model, folder / "ocr.onnx")
        shutil.copy(config, folder / "plate_config.yaml")
        manifest = {"name": a.title or a.name, "kind": "ocr", "adapter": "fast_plate_ocr",
                    "files": {"model": "ocr.onnx", "plate_config": "plate_config.yaml"},
                    "language": a.language, "plate": {"min_len": a.min_len, "max_len": a.max_len, "confusable": {}}}
    else:
        shutil.copy(a.files[0], folder / "model.onnx")
        manifest = {"name": a.title or a.name, "kind": "plate_detector" if a.kind == "detector" else "vehicle_detector",
                    "adapter": "ultralytics", "files": {"model": "model.onnx"}, "labels": a.labels, "conf": a.conf}
    manifest["description"] = a.description
    (folder / "model.yaml").write_text(yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False))
    zip_path = shutil.make_archive(a.name, "zip", tmp, a.name)
    shutil.rmtree(tmp)
    print("made", zip_path, "- install it on the Models page")


if __name__ == "__main__":
    main()
