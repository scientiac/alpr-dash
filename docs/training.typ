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
  [`plate_detector`], [`yolo_v9`, `rf_detr`], [Return boxes around number plates in a frame.],
  [`ocr`], [`fast_plate_ocr`], [Read the characters of one cropped plate.],
  [`vehicle_detector`], [`rf_detr`, `yolo_v9`], [Return boxes and classes of vehicles (for tracking and vehicle type).],
  [`vehicle_attributes`], [`clip_zero_shot`], [Optional: colour, make and van from the vehicle photo.],
)

Profiles are made in the dashboard (*Models* page, admins only) and chosen per upload or camera, so two models can be compared on the same video side by side. Each record remembers the profile that produced it, and *Analytics* compares profiles. To support a new country you normally train only the *OCR*, and sometimes the *plate detector* (if the plates look very different, e.g. two-line plates); the vehicle detector is generic.

= Plan the plates

Before collecting data, write down for the target country:

- *Alphabet*: every character that can appear. For Nepal in Devanagari this is the Devanagari consonants and vowel signs used on plates and the digits `०`–`९`; for embossed Latin plates it is `0-9A-Z`. Each Unicode code point is one character, so a letter with a vowel sign (e.g. `बा` = `ब` + `ा`) counts as two.
- *Longest plate* in characters (code points): this becomes `max_plate_slots`.
- *Layouts*: one line or two lines, colours, fonts. Two-line plates are fine for the OCR (it reads the whole crop) if the training images include them.
- *Look-alike characters* the OCR may confuse (`O`/`0`, `I`/`1`), used only for matching against the watchlist and duplicates.

The application keeps any script: plate text is stored as Unicode, spaces and punctuation are removed, letters, digits and combining marks are kept, and digits of any script match `0-9` when comparing plates.

= Collect and label data

== Images

- Collect footage from the real cameras, or similar angles, times of day and weather. Several thousand plates are a good start for OCR; a few thousand frames for a detector.
- Keep a separate *test set*: a few short videos that are *never* used for training, with their plates written down by a person. This is what you will measure with (@sec:test).
- Use only footage you are allowed to use, and remove it when the permission ends.

== Plate crops for OCR

The system can make the crops for you: process your videos with the current profile, then export the plate photos (*Traffic records*, filter by source, *Export CSV*; the photos are in the media folder). Plates it could not read are useful too: they are the hard cases. Correct every text by hand. The OCR training expects a CSV:

```
image_path,plate_text
crops/0001.jpg,बा२च४५६७
crops/0002.jpg,KR992ES
```

Split it 90/10 into `train.csv` and `val.csv`, by *video*, not by image, so the validation plates are not near-copies of training plates.

== Boxes for a plate detector

Label one box per plate with a tool such as Label Studio or CVAT, and export in *COCO* format (one class, e.g. `license_plate`), split into `train/`, `valid/` and `test/` folders each with `_annotations.coco.json`.

= Train the OCR

The OCR is trained with #link("https://github.com/ankandrew/fast-plate-ocr")[fast-plate-ocr] (MIT), the same library that runs it. Use a separate environment with a GPU if possible:

```
python -m venv train && . train/bin/activate
pip install "fast-plate-ocr[train]" jax[cuda12]   # or tensorflow / torch as the Keras backend
export KERAS_BACKEND=jax
```

Write the plate config. This file is also shipped with the model, so the app reads plates exactly as trained:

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

Start from an architecture config shipped with fast-plate-ocr (e.g. `cct_s_v2.yaml`), check the data, train and export:

```
fast-plate-ocr validate-dataset --annotations train.csv --plate-config-file plate_config.yaml
fast-plate-ocr train --model-config-file cct_s_v2.yaml --plate-config-file plate_config.yaml \
    --annotations train.csv --val-annotations val.csv --epochs 150 --batch-size 128 --output-dir runs/ocr
fast-plate-ocr export --model runs/ocr/<run>/best.keras --format onnx \
    --plate-config-file plate_config.yaml --save-dir export/
```

*Fine-tuning* (when the new plates use the same alphabet as an existing model, e.g. Latin plates of another country) needs far less data: train with the same `plate_config.yaml` as the base model and a small learning rate, starting from its weights. A new alphabet needs a new model, because the output layer is the alphabet.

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

- *Dashboard*: zip the folder, open *Models*, give it a name and upload the zip. The server checks the manifest and actually loads the model before accepting it.
- *Files*: copy the folder into the model store (`models/` locally, the `./models` folder mounted into Docker); it appears in the list at once.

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
