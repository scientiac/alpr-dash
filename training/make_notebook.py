"""Build train_nepali.ipynb (for Google Colab or Kaggle) from the scripts in this folder.

    python make_notebook.py

Run it again after changing prepare_ocr.py, package.py or nepali_chars.yaml.
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
cells = []


def md(text):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(True)})


def code(text):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                  "source": text.strip("\n").splitlines(True)})


md("""
# Train Nepali plate models on a free GPU

Makes two model packages for the Plate Recognition system:

* **OCR** that reads Nepali plates (Devanagari), trained with *fast-plate-ocr*;
* optionally a **plate detector** (YOLO11), if you have a dataset with plate boxes.

**Before running:** turn on a GPU.
*Colab:* Runtime → Change runtime type → **T4 GPU**.
*Kaggle:* Settings → Accelerator → **GPU T4 x2** (or P100), and Settings → **Internet on** (needs a verified phone number).

Then run the cells from top to bottom (Shift+Enter). Edit only the cells marked **EDIT**.
""")

code("""
!nvidia-smi -L || echo "No GPU: turn it on in the runtime settings, then restart"
import os
os.environ["KERAS_BACKEND"] = "tensorflow"     # TensorFlow trains on the GPU and exports to ONNX reliably
!pip -q install "fast-plate-ocr[train,onnx]" ultralytics roboflow
import tensorflow as tf
print("TensorFlow sees GPU:", tf.config.list_physical_devices("GPU"))
WORK = "/kaggle/working" if os.path.isdir("/kaggle/working") else "/content"
os.chdir(WORK)
print("working in", WORK)
""")

md("## Helper scripts\nThese cells write the same scripts that are in the repository's `training/` folder.")
for name in ("nepali_chars.yaml", "prepare_ocr.py", "package.py"):
    code(f"%%writefile {name}\n" + (HERE / name).read_text())

md("""
## 1. Get a character dataset — EDIT

You need images of Nepali plates with **one box per character** in YOLO format.
Choose **one** of the options below and set `CHARS` to the folder that contains `data.yaml`.

* **Roboflow:** open the dataset on universe.roboflow.com → *Download Dataset* → format **YOLOv8** → *Show download code*.
  Copy your API key, workspace, project and version from that code.
* **Kaggle:** *Add Input* → search the dataset → it appears under `/kaggle/input/...`.
* **Your own:** upload a zip (Colab: folder icon on the left) and unzip it.
* **Corrections from the dashboard:** export *Training data* on the Traffic records page, upload and unzip it, set `OCR_EXPORT`.
""")

code("""
# EDIT: option A, Roboflow
ROBOFLOW_API_KEY = ""                 # from roboflow.com → Settings → API keys
WORKSPACE, PROJECT, VERSION = "", "", 1

# EDIT: option B, a folder that already contains data.yaml (Kaggle input or an unzipped upload)
CHARS = ""

# EDIT: option C, a training-data export from the dashboard (Traffic records → Export → Training data),
# unzipped. It already holds plate crops with corrected text, so step 2 is skipped.
OCR_EXPORT = ""

if ROBOFLOW_API_KEY and not CHARS and not OCR_EXPORT:
    from roboflow import Roboflow
    ds = Roboflow(api_key=ROBOFLOW_API_KEY).workspace(WORKSPACE).project(PROJECT).version(VERSION).download(
        "yolov8", location=f"{WORK}/chars")
    CHARS = ds.location
print("character dataset:", CHARS or "(using the dashboard export)")
""")

md("""
## 2. Make OCR training data

Cuts out every plate and writes its text in reading order (two-line plates: top line first).
If it lists **class names not in the mapping**, add them to `nepali_chars.yaml` (cell above) with the
Devanagari text they stand for, run that cell again, then this one.
""")

code("""
if OCR_EXPORT:
    OCRDATA = f"{OCR_EXPORT}/ocr"                    # already prepared by the dashboard
else:
    !python prepare_ocr.py "{CHARS}" ocrdata
    OCRDATA = "ocrdata"
!head -5 "{OCRDATA}/train.csv"
""")

md("""
## 3. Train the OCR

`cct_s_v2` is the model size used by the built-in Latin OCR. 150 epochs on a T4 takes roughly
an hour for a few thousand plates; training stops early when it stops improving.
Watch **val_plate_acc** (whole plate right).
""")

code("""
!wget -q -O cct_s_v2.yaml https://raw.githubusercontent.com/ankandrew/fast-plate-ocr/master/models/cct_s_v2.yaml
!fast-plate-ocr train --model-config-file cct_s_v2.yaml --plate-config-file "{OCRDATA}/plate_config.yaml" \\
    --annotations "{OCRDATA}/train.csv" --val-annotations "{OCRDATA}/val.csv" \\
    --epochs 150 --batch-size 128 --early-stopping-patience 25 --output-dir runs/ocr
""")

code("""
import glob, os
best = sorted(glob.glob("runs/ocr/**/*.keras", recursive=True), key=os.path.getmtime)[-1]
print("best model:", best)
!fast-plate-ocr export --model "{best}" --format onnx --plate-config-file "{OCRDATA}/plate_config.yaml" --save-dir export/ocr
ONNX = sorted(glob.glob("export/ocr/*.onnx"))[-1]
print("exported:", ONNX)
""")

md("## 4. Check it on the validation plates")

code("""
import csv
from fast_plate_ocr import LicensePlateRecognizer
ocr = LicensePlateRecognizer(onnx_model_path=ONNX, plate_config_path=f"{OCRDATA}/plate_config.yaml", device="cpu")
rows = list(csv.DictReader(open(f"{OCRDATA}/val.csv", encoding="utf-8")))
right = 0
for r in rows:
    got = ocr.run_one(f"{OCRDATA}/" + r["image_path"]).plate.replace("_", "")
    right += got == r["plate_text"]
print(f"whole plate right: {right}/{len(rows)} = {100 * right / max(len(rows), 1):.1f}%")
for r in rows[:8]:
    print(r["plate_text"], "->", ocr.run_one(f"{OCRDATA}/" + r["image_path"]).plate.replace("_", ""))
""")

code("""
# EDIT the name and description if you like
!python package.py ocr ocr-nepali-v1 "{ONNX}" "{OCRDATA}/plate_config.yaml" --title "Plate OCR, Nepali (Devanagari) v1" --language devanagari --min-len 5 --max-len 16
""")

md("""
## 5. Plate detector (optional)

The system's built-in detector finds plates of most countries; try it on Nepali footage first.
Train your own only if it misses plates. You need a dataset with **one box per plate**
(e.g. a Roboflow plate-detection project exported as YOLOv8). Set `PLATES` like `CHARS` above.

Ultralytics (YOLO) is AGPL-3.0 licensed: fine for study and internal use; check the licence before selling a product.
""")

code("""
# EDIT: folder with data.yaml of a plate-box dataset (or use the Roboflow download as above).
# A dashboard export has one: PLATES = f"{OCR_EXPORT}/detector"
PLATES = ""

if PLATES:
    from ultralytics import YOLO
    model = YOLO("yolo11n.pt")                         # small model pretrained on COCO
    model.train(data=f"{PLATES}/data.yaml", epochs=60, imgsz=640, batch=16, project="runs", name="plates")
    best = "runs/plates/weights/best.pt"
    onnx = YOLO(best).export(format="onnx", imgsz=640, simplify=True)
    names = list(YOLO(best).names.values())
    !python package.py detector plate-nepali-v1 "{onnx}" --labels {" ".join(names)} --title "Plate detector, Nepal v1"
""")

md("""
### Or: convert a detector someone already trained

A `.pt` file is Python code as well as weights; only load ones you trust, and do it here in the cloud.
For example the Apache-2.0 Nepal plate detector on Hugging Face (trained with Ultralytics):
""")

code("""
CONVERT = False                                        # EDIT: True to run
if CONVERT:
    from huggingface_hub import hf_hub_download
    from ultralytics import YOLO
    pt = hf_hub_download("krishnamishra8848/Nepal_Vehicle_License_Plates_Detection_Version3", "best.pt")
    m = YOLO(pt)
    print("classes:", m.names)
    onnx = m.export(format="onnx", imgsz=640, simplify=True)
    !python package.py detector plate-nepal-community "{onnx}" --labels {" ".join(m.names.values())} --title "Plate detector, Nepal (community)"
""")

md("## 6. Download the packages\nInstall each .zip on the **Models** page, make a profile with it, and test it.")

code("""
import glob
zips = glob.glob("*.zip")
print(zips)
try:
    from google.colab import files               # Colab: downloads to your computer
    for z in zips:
        files.download(z)
except ImportError:
    print("Kaggle: open the Output panel on the right (/kaggle/working) and download the .zip files")
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                   "accelerator": "GPU", "colab": {"provenance": []}},
      "nbformat": 4, "nbformat_minor": 5}
(HERE / "train_nepali.ipynb").write_text(json.dumps(nb, indent=1, ensure_ascii=False))
print("wrote", HERE / "train_nepali.ipynb")
