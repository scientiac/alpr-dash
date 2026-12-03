#set document(title: "Training and Swapping Models")
#set page(paper: "a4", margin: (x: 2.2cm, y: 2.2cm), numbering: "1")
#set text(font: "New Computer Modern", size: 10.5pt)
#set par(justify: true)
#set heading(numbering: "1.1")
#show raw.where(block: true): it => block(fill: luma(245), inset: 8pt, radius: 4pt, width: 100%, text(size: 8.5pt, it))
#show link: it => text(blue, underline(it))

#align(center)[
  #text(18pt, weight: "bold")[Training and Swapping Models] \
  #v(2pt)
  #text(11pt)[for the Number Plate Recognition system] \
  #v(4pt)
  #text(9pt, fill: luma(90))[How to train or fine-tune plate detection and OCR models for another country, language or script, package them, and test and use them without changing any code.]
]

#outline(depth: 2)

= How models plug in

The system never names a model in its code. Every model is a folder in the *model store* (`models/` in the repository, `/models` in Docker) with a `model.yaml` *manifest* that says what the model does and which *adapter* runs it:

```
models/
  ocr-devanagari-v1/
    model.yaml           what it is, which adapter, which files, plate rules
    ocr.onnx             the trained model
    plate_config.yaml    the OCR's alphabet and input size
```

There are four kinds of model; a *profile* picks one of each (the last is optional):

#table(
  columns: (auto, auto, 1fr),
  stroke: 0.5pt, inset: 5pt,
  [*Kind*], [*Adapters*], [*What it must do*],
  [`plate_detector`], [`yolo_v9`, `rf_detr`, `ultralytics`], [Return boxes around number plates in a frame.],
  [`ocr`], [`fast_plate_ocr`], [Read the characters of one cropped plate.],
  [`vehicle_detector`], [`rf_detr`, `yolo_v9`, `ultralytics`], [Return boxes and classes of vehicles (for tracking and vehicle type).],
  [`vehicle_attributes`], [`clip_zero_shot`], [Optional: colour, make and van from the vehicle photo.],
)

Profiles are made in the dashboard (*Models* page, admins only) and chosen per upload or camera, so two models can be compared on the same video side by side. Each record remembers the profile that produced it, and *Analytics* compares profiles. To support a new country you normally train only the *OCR*, and sometimes the *plate detector* (if the plates look very different, e.g. two-line plates); the vehicle detector is generic.

= Nepali plates <sec:nepal>

== Two kinds of plate

Nepal has two plate systems on the road at the same time (#link("https://en.wikipedia.org/wiki/Vehicle_registration_plates_of_Nepal")[Wikipedia]):

- *Painted Devanagari plates* (older, still the majority): zone or province, lot number, a class letter and a four-digit number in Devanagari, often on two lines, e.g. `बा २ च ४५६७` (Bagmati, lot 2, private car). Private vehicles have white letters on red.
- *Embossed plates* (issued since 2020): Latin letters in the FE-Schrift font, `PROVINCE X AB 0123`, black on white, with the province name in small letters at the top. Whether embossed plates should also use Devanagari has been debated by the government and the courts (#link("https://kathmandupost.com/national/2025/08/26/government-pushes-ahead-with-decision-to-enforce-embossed-number-plates-amid-confusion")[Kathmandu Post, 2025]), so check the rules that apply when you collect data.

The application handles both: plate text is stored in Unicode, Devanagari digits match `0-9` when comparing plates, and one profile can serve both kinds if its OCR was trained on both (see below).

== What already exists

These were found in December 2026; *check each licence on its page before use* (Roboflow pages could not be read automatically, so their licences are not listed here).

#table(
  columns: (1fr, 1.3fr, 1fr),
  stroke: 0.5pt, inset: 5pt,
  [*Resource*], [*What it is*], [*Use here*],
  [#link("https://huggingface.co/krishnamishra8848/Nepal_Vehicle_License_Plates_Detection_Version3")[Nepal plate detector] (Hugging Face)], [YOLOv8 plate detector trained on Nepali vehicles; model card says Apache-2.0 (trained with Ultralytics, AGPL-3.0).], [Convert to ONNX in the notebook, install with the `ultralytics` adapter.],
  [#link("https://universe.roboflow.com/college-fyp-ewmvi/license-plate-detection-system-nktef")[License Plate Detection System] (Roboflow)], [About 1,000 Nepali plate images with a box per Devanagari character.], [OCR training data (`prepare_ocr.py`).],
  [#link("https://universe.roboflow.com/nepalplatevision/npv-dgryf")[NepalPlateVision] and #link("https://universe.roboflow.com/license-plate-detection-system/license-plate-detection-system")[License Plate Detection System] (Roboflow)], [Further Nepali plate datasets (plate and/or character boxes).], [Detector or OCR data, depending on their boxes.],
  [Inspiring Lab character datasets (Kaggle / #link("https://github.com/InspiringLab/NCD")[GitHub])], [Tens of thousands of single Devanagari character images from Nepali plates.], [Not whole plates; useful for checking characters or making synthetic plates.],
  [#link("https://arxiv.org/abs/2606.28946")[Character Recognition of Nepali Number Plate] (2026) with #link("https://github.com/Satyasakhadka/Nepali-NumberPlate-Character-Recognition")[code]], [YOLO plate/character detection and a CNN for 34 characters.], [Reference for methods and data.],
)

No ready-made *Nepali OCR* exists in the format this system uses, so the plate reader has to be trained; the notebook does that.

== Recommended plan

+ *Make a Nepali test set first.* Record 10--20 short videos (more than the three in `testset/nepali/`; fill in `testset/nepali/ground_truth.csv`) (a phone on a tripod is enough) at the kind of place the cameras will be, by day and at dusk, with both plate kinds. Write their plates in a ground-truth CSV (@sec:test). Never train on these videos.
+ *Try the built-in models.* Upload a few test videos with the default profile and note what fails. In a first test with three phone videos (`testset/nepali/`), the built-in detector found every Nepali plate, both old zonal plates (`बा २४ प ३३२६`) and province plates (`प्रदेश …`), on one and two lines; the built-in Latin OCR could not read them, as expected. So for Devanagari plates the OCR is what needs training; the built-in Latin OCR may still read embossed plates.
+ *Train the Devanagari OCR on Colab or Kaggle* (@sec:colab) from a character-box dataset. To read both kinds with one model, also add embossed plate crops with their Latin text to the training data: the alphabet then holds both scripts.
+ *Only if the detector misses plates:* convert the Hugging Face Nepal detector, or train YOLO11 on a plate-box dataset, in the same notebook.
+ Install the zips, make a profile *Nepal*, run `manage.py evaluate` on the test set for the new and the default profile, and make *Nepal* the default when it wins.

= Training on a free GPU (Colab or Kaggle) <sec:colab>

You do not need a GPU of your own. The repository's `training/train_nepali.ipynb` notebook runs every step on a free cloud GPU and gives you zip files to install.

#table(
  columns: (auto, 1fr, 1fr),
  stroke: 0.5pt, inset: 5pt,
  [], [*Google Colab*], [*Kaggle*],
  [GPU], [Tesla T4 when available], [T4 ×2 or P100],
  [Free limits], [Not published; sessions up to about 12 h, stopped after ~90 min idle; GPU not guaranteed at busy times], [About 30 GPU hours per week (see your quota under Settings); 12 h per session],
  [Needs], [Google account], [Account with a verified phone number (for GPU and internet)],
  [Runs in background], [No: keep the tab open], [Yes: *Save Version → Save & Run All*],
)

Training a few thousand plates takes about an hour on either, well within the free limits. Kaggle is the better choice for long runs because it keeps running after you close the browser.

== Steps on Google Colab

+ Open #link("https://colab.research.google.com")[colab.research.google.com] → *File → Upload notebook* → choose `training/train_nepali.ipynb` from the repository.
+ *Runtime → Change runtime type → T4 GPU → Save*.
+ Get the data. On the dataset's Roboflow Universe page: *Download Dataset* → format *YOLOv8* → *Show download code*; copy the API key, workspace, project and version into the *EDIT* cell of step 1. (Or upload a dataset zip with the folder icon on the left, unzip it with `!unzip data.zip -d chars`, and set `CHARS = "chars"`.)
+ *Runtime → Run all*. Step 2 lists any character class names it does not know; add them to the `nepali_chars.yaml` cell, then run that cell and the following ones again.
+ When it finishes, the last cell downloads `ocr-nepali-v1.zip` (and the detector zip, if made) to your computer.

== Steps on Kaggle

+ #link("https://www.kaggle.com")[kaggle.com] → *Create → New Notebook* → *File → Import Notebook* → upload `train_nepali.ipynb`.
+ Right panel *Settings*: *Accelerator → GPU T4 x2*, *Internet → On*.
+ Data: either the Roboflow cell as above, or *Add Input* → find a Kaggle dataset → set `CHARS` to its folder under `/kaggle/input/` (the folder with `data.yaml`).
+ Run once interactively (*Run All*) to check the first steps, then *Save Version → Save & Run All (Commit)* to finish in the background; you can close the browser.
+ Open the saved version → *Output* → download the `.zip` files.

== After training

+ On the dashboard: *Models → Model package* → choose the zip → *Install*. The model is loaded and checked before it is accepted.
+ *New profile* → keep the default plate and vehicle detectors, choose the new OCR (and detector, if any) → name it *Nepal*.
+ Measure it on your Nepali test set (@sec:test), and compare it with the default profile.

== Tips

- Colab can disconnect: save the `runs/` folder to Google Drive (*Files → Mount Drive*) if you train for long.
- Training on Kaggle continues when you close the tab only after *Save & Run All*.
- The notebook trains the medium OCR size (`cct_s_v2`). For quick experiments use `cct_xs_v2.yaml` (smaller and faster to train), same commands.
- Only load `.pt` model files you trust; they can run code. Doing it in Colab/Kaggle keeps your own computer safe.
- The notebook is generated from `training/make_notebook.py`; regenerate it after changing the scripts.

= Plan the plates

Before collecting data, write down for the target country:

- *Alphabet*: every character that can appear. For Nepal in Devanagari this is the Devanagari consonants and vowel signs used on plates and the digits `०`–`९`; for embossed Latin plates it is `0-9A-Z`. Each Unicode code point is one character, so a letter with a vowel sign (e.g. `बा` = `ब` + `ा`) counts as two.
- *Longest plate* in characters (code points): this becomes `max_plate_slots`. Nepali province plates are long: `प्रदेश` alone is six code points, so a full plate is about 14--16.
- *Layouts*: one line or two lines, colours, fonts. Two-line plates are fine for the OCR (it reads the whole crop) if the training images include them.
- *Look-alike characters* the OCR may confuse (`O`/`0`, `I`/`1`), used only for matching against the watchlist and duplicates.

The application keeps any script: plate text is stored as Unicode, spaces and punctuation are removed, letters, digits and combining marks are kept, and digits of any script match `0-9` when comparing plates.

= Collect and label data

== Images

- Collect footage from the real cameras, or similar angles, times of day and weather. Several thousand plates are a good start for OCR; a few thousand frames for a detector.
- Keep a separate *test set*: a few short videos that are *never* used for training, with their plates written down by a person. This is what you will measure with (@sec:test).
- Use only footage you are allowed to use, and remove it when the permission ends.

== Plate crops for OCR

The system can make the training data for you (@sec:export). Otherwise the OCR training expects a CSV:

```
image_path,plate_text
crops/0001.jpg,बा२च४५६७
crops/0002.jpg,KR992ES
```

Split it 90/10 into `train.csv` and `val.csv`, by *video*, not by image, so the validation plates are not near-copies of training plates.

== From corrected records <sec:export>

The easiest source of training data is the system itself:

+ Process footage with the current profile (*Uploads* or a camera).
+ Open *Check records* (or *Check these* on Traffic records to keep its filters). It shows the unchecked records one at a time, oldest first, with the plate box drawn on the photo. Fix what is wrong (plate, status, vehicle type, colour, make, direction) and press *Enter*: it saves in the background and moves to the next. Keyboard: *E* edit the plate, *→* skip, *←* back, *U* unreadable, *1–5* vehicle type, *I* or *O* direction, *Esc* stop typing. The models' first values are kept on each record, so you can see later what they got wrong.
+ *Export → Training data → From checked records* (on either page; the current filters apply, e.g. one camera or one week). The zip has:
  - `ocr/`: plate crops, `train.csv`, `val.csv`, `plate_config.yaml` (alphabet made from the plates), ready for fast-plate-ocr;
  - `detector/`: vehicle photos with the plate box in YOLO format and `data.yaml`, for a plate detector;
  - `vehicles/`: vehicle photos and `labels.csv` (type, colour, make, direction), for vehicle classifiers or to measure the attribute model.

Records are split into training and validation by source video. In the Colab/Kaggle notebook set `OCR_EXPORT` to the unzipped folder (and `PLATES = f"{OCR_EXPORT}/detector"` for the detector). Retrain, install the new model, compare it with the old one on the test set (@sec:test), then process new footage and repeat: every round of corrections makes the next model better.

Plate boxes are saved for records made after this feature was added; older records give OCR and vehicle data only.

== Boxes for a plate detector

Label one box per plate with a tool such as Label Studio or CVAT, and export in *COCO* format (one class, e.g. `license_plate`), split into `train/`, `valid/` and `test/` folders each with `_annotations.coco.json`.

= Train the OCR

The OCR is trained with #link("https://github.com/ankandrew/fast-plate-ocr")[fast-plate-ocr] (MIT), the same library that runs it. The notebook (@sec:colab) runs all of this for you; this section explains the steps, for running them elsewhere (any machine with a GPU, or slowly on a CPU):

```
python -m venv train && . train/bin/activate
pip install "fast-plate-ocr[train,onnx]"
export KERAS_BACKEND=tensorflow       # exports to ONNX reliably; jax needs jax2onnx for export
```

If your dataset has a box per character (like the Roboflow Nepali datasets, exported as *YOLOv8*), `training/prepare_ocr.py` cuts out the plates, writes their text in reading order and the CSVs, and writes the plate config from the data:

```
python training/prepare_ocr.py path/to/dataset ocrdata      # dataset folder holds data.yaml
```

Otherwise write the plate config by hand. This file is also shipped with the model, so the app reads plates exactly as trained:

```yaml
# plate_config.yaml
max_plate_slots: 10          # longest plate, in characters
alphabet: "०१२३४५६७८९कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशसहािीुूेैोौंः_"
pad_char: "_"                # must be in the alphabet
img_height: 64
img_width: 128
keep_aspect_ratio: false
interpolation: linear
image_color_mode: rgb
```

Get an architecture config from the fast-plate-ocr repository (`cct_s_v2.yaml`, or the smaller `cct_xs_v2.yaml`), check the data, train and export:

```
wget https://raw.githubusercontent.com/ankandrew/fast-plate-ocr/master/models/cct_s_v2.yaml
```

```
fast-plate-ocr validate-dataset --annotations train.csv --plate-config-file plate_config.yaml
fast-plate-ocr train --model-config-file cct_s_v2.yaml --plate-config-file plate_config.yaml \
    --annotations train.csv --val-annotations val.csv --epochs 150 --batch-size 128 --output-dir runs/ocr
fast-plate-ocr export --model runs/ocr/<run>/best.keras --format onnx \
    --plate-config-file plate_config.yaml --save-dir export/
```

*Fine-tuning* needs far less data: add `--weights-path earlier.keras --lr 0.0003` to start from a model you trained before (layers that do not fit, such as the output for a changed alphabet, are skipped and learned anew). A new alphabet therefore works, but needs enough examples of every new character.

Watch the validation *plate accuracy* (whole plate right), not only the character accuracy. Check the failures with `fast-plate-ocr visualize-predictions` before exporting.

= Train a plate or vehicle detector

Train a new detector only if the existing one misses your plates (check first: process a few videos and look at the *Unrecognized* records without a plate photo). #link("https://github.com/roboflow/rf-detr")[RF-DETR] is Apache-2.0 licensed and fine-tunes well from a small dataset:

```
pip install rfdetr
python - <<'PY'
from rfdetr import RFDETRNano
model = RFDETRNano()
model.train(dataset_dir="plates-coco", epochs=50, batch_size=8, output_dir="runs/plates")
model.export(output_dir="export")     # writes an ONNX file
PY
```

Then use the `rf_detr` adapter in the manifest and list the class names in the order of the model's class IDs (`labels:`). A detector made with the YOLOv9 code (GPL-3.0) and exported as an *end-to-end* ONNX (boxes after NMS) uses the `yolo_v9` adapter; this is the format of the built-in plate detector. For a vehicle detector, `classes:` maps the model's labels to the vehicle types the app knows (`car`, `van`, `motorcycle`, `bus`, `truck`); labels not listed are ignored.

*YOLO (Ultralytics).* YOLOv8 and YOLO11 are the most common choice in tutorials and on Roboflow, and train quickly in the notebook. Export with `yolo export model=best.pt format=onnx imgsz=640` and use the `ultralytics` adapter (`training/package.py detector ...` writes the manifest). Ultralytics is AGPL-3.0: fine for study and internal use; for a product, check the licence or use RF-DETR.

Exports differ between versions of training libraries. If a model does not load, installing it in the dashboard fails with the reason, and nothing else is changed.

= Package and install

Write the manifest next to the exported files:

```yaml
# models/ocr-devanagari-v1/model.yaml
name: Plate OCR, Nepal (Devanagari) v1
kind: ocr
adapter: fast_plate_ocr
files: {model: ocr.onnx, plate_config: plate_config.yaml}
language: devanagari
plate:
  min_len: 5                  # shortest plausible reading (characters)
  max_len: 12
  confusable: {}              # look-alikes treated as equal when matching
licence: your licence
description: Trained on 8,000 plates from Kathmandu cameras, 2026-12.
```

```yaml
# models/plate-rfdetr-np-v1/model.yaml
name: Plate detector, Nepal v1
kind: plate_detector
adapter: rf_detr
files: {model: inference_model.onnx}
labels: [license_plate]
conf: 0.4
```

Install it either way:

- *Dashboard* (for deployments): zip the folder, open *Models*, give it a name and upload the zip. The server checks the manifest and loads the model before accepting it, then keeps the zip in file storage and its details in the database, so every worker gets it (see Model storage in the operations guide).
- *Files* (for development): copy the folder into `models/` in the code; it becomes a built-in model.

Then press *New profile* and choose the new model for its slot, keeping the other models (e.g. the existing vehicle detector).

= Test it in the system <sec:test>

Never switch the default before measuring. Write the test set's plates in a ground-truth CSV (the same format as `testset/ground_truth.csv`):

```
video,plate,vehicle_type,difficulty,note
gate1_0812.mp4,बा२च४५६७,car,clear,
gate1_0812.mp4,बा१ज१२३४,motorcycle,difficult,night
```

Run the new profile and the current one on the same videos; nothing is written to the database:

```
cd backend
uv run python manage.py evaluate --profile "Nepal v1" --truth /path/truth.csv --videos-dir /path/videos
uv run python manage.py evaluate --profile "Default (Latin plates)" --truth /path/truth.csv --videos-dir /path/videos
```

It prints the exact-match rate (for clear and difficult plates), plates found, wrong plate texts, duplicates and speed, and `--out results.json` keeps the details. For a visual check, upload one of the test videos with the new profile on the *Uploads* page, open its records and the annotated video, and compare the profiles on the *Analytics* page.

Make the new profile the default only when it is better on the test set; uploads and cameras that name a profile keep using theirs. Old records stay as they were, and each still names the profile that made it.

= Checklist

+ Alphabet, longest plate and layouts written down.
+ Test videos set aside and their plates typed by a person.
+ Training crops corrected by hand; train/validation split by video.
+ Model trained, exported to ONNX, `plate_config.yaml` kept with it.
+ `model.yaml` written; folder zipped and installed on the *Models* page.
+ Profile made; `manage.py evaluate` run for the new and the old profile.
+ Default switched only after the new profile wins on the test set.
