#import "@preview/charged-ieee:0.1.4": ieee

#show link: it => {
  set text(blue)
  if type(it.dest) != str {
    it
  }
  else {
    underline(it)
  }
}

#show raw.where(block: true): set text(size: 7pt)

#show: ieee.with(
  title: [AI-Based Automatic Vehicle Number Plate Detection and Recognition System],
  abstract: [
    This project turns traffic videos into searchable vehicle records in a web application. An approved user (signed in with Google) uploads a video or connects a live camera; the system detects and tracks every vehicle, finds and reads its number plate, and stores one record per vehicle with the date and time, the time in the video, the plate text and confidence, the vehicle type and tracking ID, a recognition status, and photos of the plate and the vehicle.

    Four small neural networks run locally on an ordinary CPU. Vehicles are tracked with ByteTrack; each plate is read many times and the readings are combined by a vote, and uncertain results are marked for review instead of being trusted. A Django REST backend with a separate worker stores records in SQLite or PostgreSQL and photos in file or S3 storage; a React dashboard built with shadcn/ui offers upload with progress and annotated playback, a searchable records table with review and CSV export, analytics, live cameras, a whitelist/blacklist, and admin pages for users and models. Models are described by manifests and grouped in profiles, so models trained for other countries can be swapped in without code changes. On 14 test videos all 15 readable plates were read exactly, with no false or duplicate plate records, at about 9 frames per second.
  ],
  authors: (
    (
      name: "Spandan Guragain",
      email: "spandan@3o14.com"
    ),
  ),
  index-terms: ("Number plate recognition", "OCR", "ByteTrack", "Django", "React", "Web application"),
  figure-supplement: [Fig.],
)

#outline()

= Introduction

Automatic number plate recognition (ANPR) is used for parking, access control and traffic monitoring. The system has to find vehicles and their small plates in a busy picture, read the characters despite blur, shadows and odd angles, record each vehicle once, and say honestly when it is not sure.

This report describes a complete, deployable web application built to the internship assignment. It is a separate *backend* (Python, Django REST API and a processing worker) and *frontend* (React with shadcn/ui), signed in with Google, with admin approval of users, a database and file storage that can run on one computer or on a server, and models that can be retrained for other countries and swapped without changing code. Two companion documents go with it: *Administration and Deployment* (`docs/operations.pdf`) covers roles and permissions, Google sign-in setup, deployment, backups and security, and *Training and Swapping Models* (`docs/training.pdf`) explains how to train and test new models.

== What the system does

+ An approved user uploads a traffic video (MP4, AVI, MOV, MKV, WebM); it is checked and queued.
+ The worker detects and tracks vehicles (ByteTrack), detects plates separately, links them to their vehicle, crops and reads them (OCR), and votes over many readings.
+ One record is stored per vehicle with its photos; uncertain readings are marked "requires review".
+ The dashboard shows progress, the annotated video, the records (search, filters, sort, review, CSV export), statistics and charts.
+ Second phase: live cameras, a whitelist/blacklist with alerts, and Google sign-in with admin approval.

= Requirements Coverage

#figure(
  table(
    columns: (auto, 1fr),
    align: (left, left),
    stroke: 0.5pt,
    inset: 4pt,
    [*Requirement*], [*Implementation*],
    [A. Upload], [Drag-and-drop with type and size checks in the browser and on the server; upload progress; every file is test-decoded and corrupted ones are rejected with a reason; queue with status and progress; annotated video playable in the browser.],
    [B. Vehicles], [RF-DETR detects cars, motorcycles, buses, trucks (vans via CLIP); boxes and tracking IDs drawn; ByteTrack; duplicate merging.],
    [C. Plates], [Separate plate detector; crop; contrast enhancement when unsure; OCR; confidence; voting; recognized / requires review / unrecognized.],
    [D. Logging], [All listed fields in a relational database (SQLite or PostgreSQL), photos in file or S3 storage; kept across restarts.],
    [E. Dashboard], [Dashboard, Uploads, Traffic records, Analytics with charts, CSV export; plus Live, Watchlist, Models, Users.],
    [3. Table], [All eight columns; search by full or partial plate; filters by type, status, source, date range; newest/oldest; evidence photos; CSV of the filtered records.],
    [4. Stack], [Python, OpenCV, Django REST (Django Ninja), React, SQLite/PostgreSQL, Recharts via shadcn charts; deviations in @tab:stack.],
    [6. Testing], [`manage.py evaluate` with manually verified plates; backend tests (@sec:results).],
    [Phase 2], [Live cameras with reconnecting; whitelist/blacklist with alerts; Google sign-in with admin approval.],
  ),
  caption: [Requirements and how they are met.],
) <tab:req>

= Architecture

The system is split into parts that only talk through clear interfaces (@tab:parts), so each can be changed or scaled on its own.

#figure(
  table(
    columns: (auto, 1fr),
    align: (left, left),
    stroke: 0.5pt,
    inset: 4pt,
    [*Part*], [*Role*],
    [`frontend/`], [React + TypeScript single-page app (Vite, shadcn/ui, TanStack Query). Talks to the API only.],
    [`backend/server`, `accounts`, `traffic`], [Django project: REST API (Django Ninja, OpenAPI docs at `/api/docs`), sign-in, users, records, jobs, cameras, watchlist, model profiles.],
    [Worker (`manage.py worker`)], [Separate process: runs uploads one at a time and every enabled camera; writes records through the database and storage.],
    [`backend/anpr`], [The recognition engine: plain Python, no web code. Detectors, OCR, ByteTrack, plate tracking and voting, recorder, evaluation.],
    [`models/`], [Model store: one folder per model with a `model.yaml` manifest.],
    [Database], [SQLite locally, PostgreSQL in deployment (same code, Django ORM and migrations).],
    [Storage], [Photos, uploads and annotated videos: a local folder, or S3-compatible object storage.],
  ),
  caption: [Parts of the system.],
) <tab:parts>

The engine does not know about Django: the worker gives it a video and a *sink*, and the engine hands every record (fields and photos) to the sink, which saves them in the database and storage. The same engine runs in `manage.py evaluate` with an in-memory sink. The API never runs models except to check an uploaded video can be decoded; the slow work happens in the worker, which can run on another machine sharing the database, storage and model store.

= Models

Four kinds of neural network are used (@tab:models). Every model is a folder in the model store with a manifest naming its *kind* and the *adapter* that runs it; adapters are the only code that knows a model's file format. A *model profile* (managed on the *Models* page) chooses one model of each kind, and every upload and camera uses a profile. A model trained for another country or script is therefore installed (as a zip, from the dashboard) and selected in a profile; the application code stays the same. Each record stores the profile that produced it, so profiles can be compared in *Analytics* and with `manage.py evaluate`.

#figure(
  table(
    columns: (auto, 1fr, auto),
    align: (left, left, right),
    stroke: 0.5pt,
    inset: 4pt,
    [*Kind*], [*Built-in model and licence*], [*Size*],
    [Plate detector], [YOLOv9-t 512 px, `open-image-models` (MIT; YOLOv9 design GPL-3.0)], [8 MB],
    [OCR], [CCT-S v2 global (Latin) plate OCR, `fast-plate-ocr` (MIT)], [5 MB],
    [Vehicle detector], [RF-DETR nano 384 px, COCO (Apache-2.0)], [115 MB],
    [Attributes (optional)], [MobileCLIP-B (LT), 8-bit (Apple, research use only)], [150 MB],
  ),
  caption: [Built-in models.],
) <tab:models>

*Licences.* The MobileCLIP weights may only be used for non-commercial research; leave the attributes slot of a profile empty for other uses (vehicle type still works). The plate detector is based on the YOLOv9 design, whose original code is GPL-3.0; for a commercial product, train a plate detector with RF-DETR (Apache-2.0) as described in the training document.

== Choices against the suggested stack

#figure(
  table(
    columns: (auto, auto, 1fr),
    align: (left, left, left),
    stroke: 0.5pt,
    inset: 4pt,
    [*Part*], [*Suggested*], [*Used, and why*],
    [Backend], [Flask / FastAPI], [Django with Django Ninja: typed REST and OpenAPI like FastAPI, plus ORM, migrations, sessions, CSRF and an admin site.],
    [Vehicles], [YOLO], [RF-DETR nano: Apache-2.0 (Ultralytics YOLO is AGPL), no PyTorch needed.],
    [OCR], [PaddleOCR / EasyOCR], [A plate-specific OCR model: 5 MB, a few ms per plate, and retrainable for any alphabet.],
    [Charts], [Chart.js], [Recharts through shadcn/ui charts, matching the rest of the UI.],
    [Tracking, DB, video], [ByteTrack, SQLite, OpenCV], [As suggested; PostgreSQL in deployment.],
  ),
  caption: [Suggested and used technology.],
) <tab:stack>


= Processing a Video

Every frame passes through the steps in @fig:pipeline.

#figure(
  table(
    columns: (auto, 1fr),
    align: (center, left),
    stroke: 0.5pt,
    inset: 4pt,
    [*\#*], [*Step*],
    [1], [Read a frame],
    [2], [Every 3rd frame: detect vehicles; every frame: ByteTrack predicts and updates the vehicle tracks],
    [3], [Detect plates; follow each plate with the plate tracker],
    [4], [Link each plate to the vehicle box that contains it],
    [5], [Read plates (OCR), retry on an enhanced crop when unsure; vote],
    [6], [Tracks that ended go to the recorder (background)],
    [7], [Draw boxes, IDs and readings; write the annotated video; update the live view and progress],
  ),
  caption: [Processing steps for each frame.],
) <fig:pipeline>

== Vehicle detection and tracking

RF-DETR finds every car, motorcycle, bus and truck in the frame. It takes about 100 ms, so it runs on every third frame of a video (every second frame of a live stream, which already skips frames).

ByteTrack gives each vehicle a stable *tracking ID*. A Kalman filter predicts where each vehicle will be in the next frame, so the boxes move smoothly on the frames without detection. Detections are matched to the predictions by box overlap in two rounds: confident detections first, then weak detections (often a vehicle that is partly hidden) to the tracks still unmatched, which keeps a hidden vehicle's ID instead of starting a new one. New tracks start only from confident detections, and a lost track is kept for 30 frames before it ends.

COCO has no van class. When a record is made, CLIP decides between "car/truck" and "van" and renames the type when it is at least 70% sure.

== Plate detection and reading

The plate detector is a separate model, as the assignment requires. Its boxes are followed across frames by a simple tracker (box overlap or close centres), and each plate is linked to the vehicle box that contains its centre.

Each plate is cut out with a small margin and read by the OCR model, which returns the characters and how sure it is about each. *Preprocessing where necessary*: if the model is less than 80% sure (blur, shadow, a small or angled plate), the crop is enlarged if it is small, its contrast is evened out (CLAHE on brightness only) and it is sharpened, then read again; the better reading is kept. Clear plates are not changed.

A single frame can be blurred, or the car still far away. The system keeps the 12 most confident readings of each plate and votes: the most common text length wins, then for each position the character with the highest total confidence. For example `KR154K`, `KR154GK`, `KR154GK` give `KR154GK`. The *agreement* is the share of characters, over all readings, that match the voted text.

== Recognition status

Instead of trusting every reading, each record gets a status:

- *Recognized*: read at least 4 times, voted confidence at least 90% and agreement at least 85%.
- *Requires review*: a plausible plate (at least 2 readings, 4--10 characters, agreement at least 60%) that misses one of those limits. A person should check it in the dashboard, where the text can be corrected and the record marked as checked.
- *Unrecognized*: the plate was detected at least 8 times but never read reliably (its photo is kept), or the vehicle passed without its plate ever being seen.

Vehicles without a plate in view are recorded only if they move (at least 8% of the frame, so parked cars are skipped) and come close (at least 10% of the frame area, so cars on a far road are skipped).

== Duplicates

Consecutive frames of one vehicle must give one record. The trackers already join frames into one track per vehicle and plate; the recorder then merges records of one run that belong together:

- the same vehicle tracking ID (a plate and its vehicle);
- the same plate text within 30 seconds (a plate track broken by an obstacle);
- the same type and colour and either mostly the same plate text (e.g. a far-away partial reading `01KN` and the full `KR701KN`), or one plate inside the other's vehicle box at the same moment;
- the same type and colour, and a vehicle track that starts within 3 seconds near where the other ended (hidden for a moment).

The best record is kept: recognized before review before unrecognized, then the more confident reading.

== Direction

The first and last boxes of a track are compared: a plate or vehicle that grows by 15% or moves down the picture by 5% comes towards the camera ("in"); one that shrinks or moves up goes away ("out"); otherwise the direction is left empty. `TOWARDS_CAMERA` in `backend/anpr/settings.py` swaps them for a camera facing the exit.

= Storage and API

== Database

Django's ORM keeps the same code on SQLite (local, one file, write-ahead logging) and PostgreSQL (deployment); the schema is created and upgraded by migrations. The main tables are `Record` (@tab:schema), `Job` (uploads and camera sessions with status, progress, speed, live view state and errors), `Camera`, `WatchEntry`, `ModelProfile` and `User`.

#figure(
  table(
    columns: (1fr, 1fr),
    align: (left, left),
    stroke: 0.5pt,
    inset: 4pt,
    [*Column*], [*Meaning*],
    [`id`, `time`], [Record ID; when the record was made],
    [`video_time`, `source`, `job`], [Seconds into the video; file or camera; its job],
    [`plate`, `plate_key`], [Plate text (Unicode); normalised for matching],
    [`vehicle_type`, `track_id`], [car, van, motorcycle, bus, truck; ByteTrack ID],
    [`confidence`, `readings`], [OCR confidence 0--100; readings voted],
    [`status`, `reviewed_by`], [recognized / review / unrecognized; who checked it],
    [`plate_image`, `vehicle_image`], [Photo names in storage],
    [`direction`, `colour`, `make`, `profile`], [Extra details; model profile used],
  ),
  caption: [Main columns of the `Record` table.],
) <tab:schema>

== Files

Photos, uploaded videos and annotated videos (WebM, which browsers play) are written through Django's storage layer: a local folder by default, or any S3-compatible service (AWS S3, MinIO, Cloudflare R2, ...) when `S3_BUCKET` is set. Files are never public: the API serves them only to approved users (with seeking for videos), and with S3 it redirects to a link that expires after ten minutes.

== API

The REST API is under `/api`; interactive documentation is at `/api/docs`. @tab:api lists the main endpoints. Every endpoint except sign-in requires an approved user; changing users, cameras, profiles and models requires an admin. Writes need the CSRF token.

#figure(
  table(
    columns: (1fr, 1fr),
    align: (left, left),
    stroke: 0.5pt,
    inset: 4pt,
    [*Endpoint*], [*Purpose*],
    [`/auth/google`, `/auth/me`, `/auth/logout`], [Sign in with a Google ID token; current user],
    [`POST /uploads`], [Upload a video (with a model profile)],
    [`/jobs`, `/jobs/{id}/cancel`, `/jobs/{id}/live.mjpg`], [Status and progress; stop; live view],
    [`/records`, `/records/{id}`], [Search, filter, sort, page; correct any field (originals kept); delete],
    [`/records/similar`], [Closest plates to a search with no exact match],
    [`/records/export.csv`, `/records/export-training.zip`], [Filtered records as CSV; corrected records as training data (OCR, detector, vehicle labels)],
    [`/stats`, `/stats/trend`, `/stats/processing`], [Statistics],
    [`/cameras`, `/watchlist`, `/alerts`], [Cameras; lists; blacklist alerts],
    [`/models`, `/profiles`, `/users`], [Models (built-in, or uploaded: database + file storage), profiles, user approval],
    [`/media/{name}`], [Photos and videos (approved users only)],
  ),
  caption: [Main API endpoints.],
) <tab:api>

= Dashboard

The frontend is a React single-page app with shadcn/ui components, a collapsible sidebar, and light and dark themes (following the system, or chosen in the header). Its pages are:

- *Dashboard*: records, recognized, requiring review and unreadable plates, read rate and average confidence, latest records, vehicle types, what is processing now.
- *Live* (@fig:live): the annotated video of a running upload or camera with what is in view; cameras are added, switched on and off here (admins).
- *Uploads*: drag-and-drop upload with progress and the model profile to use; processing results with status, progress, speed, length, records, the annotated video, cancel and delete.
- *Traffic records* (@fig:records): all eight required columns; search by full or partial plate; filters for vehicle type, status, source and date range; newest or oldest first; pages of 50; CSV export of exactly the filtered records. A row opens the evidence photos, all details and the review tools (correct the plate, change the status, add to a list, delete).
- *Analytics*: vehicles, read rate, confidence, speed; traffic over time by type; vehicles by category; recognition status; traffic by hour of day; a comparison of model profiles; records per source.
- *Watchlist*: whitelist and blacklist; a newly recorded blacklisted plate raises an alert for every signed-in user.
- *Models* (admins): profiles, installed models with kind, language and licence, and installing a model package.
- *Users* (admins): approve, disable and make admins.

#figure(image("figures/dashboard_records.jpg", width: 100%), caption: [Traffic records.]) <fig:records>
#figure(image("figures/dashboard_live.jpg", width: 100%), caption: [Live view of the test-video loop camera.]) <fig:live>

= Sign-in and Access

Users sign in only with Google. The browser gets an ID token from Google Identity Services and sends it to the API, which checks its signature against Google's keys, the audience (our client ID), the issuer and that the email is verified, then starts a session (an HTTP-only cookie). New users are *pending* and see a waiting page until an admin approves them. Admins are set at deployment: every email in `ADMIN_EMAILS` becomes an admin and is approved automatically on first sign-in; admins can make other admins. Disabled users cannot sign in. Members add information (uploads, reviews, watchlist entries); admins also remove it and manage users, cameras and models. The full permission table is in the administration document.

Other protections: CSRF tokens on every change, secure cookies over HTTPS, files only through the API, uploads checked by type, size and decoding, model packages checked for unsafe paths and actually loaded before installing, and the data folder readable only by its owner. For local work without a Google client, `DEV_LOGIN=1` allows signing in with any email, but only while `DEBUG=1`.

= Second Phase

*Live cameras.* A camera is an RTSP/HTTP stream URL, a webcam number (`0`), or `testset://`, which plays the test videos in a loop like a camera. Enabled cameras run in the worker in real time (a reader keeps only the newest frame), reconnect every 5 seconds when the stream drops, and show "connecting", "running" or "reconnecting".

*Whitelist and blacklist.* Plates are compared after removing spaces and punctuation and treating easily confused characters as equal; lists apply to old records too.

*Authentication.* As above.

= Running Locally

== Requirements

A 64-bit Linux, macOS or Windows computer (no GPU needed), about 2 GB of disk space for packages and models plus space for data, internet for the first run, and:

- `uv` (installs Python 3.12 and the backend packages);
- Node.js 20 or newer with npm (builds the frontend).

No other system packages are needed: OpenCV includes FFmpeg, SQLite is part of Python. Optional: `typst` to rebuild the documents.

== Steps

+ Install `uv` (`curl -LsSf https://astral.sh/uv/install.sh | sh`) and Node.js.
+ Copy the settings and edit them: `cp .env.example .env`. Put your Gmail address in `ADMIN_EMAILS`. For Google sign-in, create an OAuth client ID of type *Web application* in Google Cloud Console with `http://localhost:5173` as an authorised JavaScript origin and put it in `GOOGLE_CLIENT_ID`; or keep `DEV_LOGIN=1` to sign in without Google while developing.
+ Start everything: `scripts/dev.sh`. It installs the packages, prepares the database, and runs the API (port 8000), the worker and the frontend (port 5173).
+ Open `http://localhost:5173` and sign in. The first processing run downloads the models (about 280 MB).
+ Optional: `cd backend && uv run python manage.py test` runs the backend tests; `uv run python manage.py evaluate` measures a model profile.

== Dependencies

@tab:deps lists the packages used directly; exact versions are locked in `backend/uv.lock` and `frontend/package-lock.json`.

#figure(
  table(
    columns: (1fr, 1fr),
    align: (left, left),
    stroke: 0.5pt,
    inset: 4pt,
    [*Package*], [*Used for*],
    [`django`, `django-ninja`], [Web framework, ORM, sessions; typed REST API],
    [`pyjwt[crypto]`], [Checking Google ID tokens],
    [`fast-alpr[onnx]`], [Plate detector and OCR runtime (brings `onnxruntime`, `open-image-models`, `fast-plate-ocr`)],
    [`opencv-python-headless`, `numpy`], [Video, images, maths],
    [`pyyaml`, `tokenizers`, `huggingface-hub`], [Model manifests; CLIP text input and download],
    [`gunicorn`, `psycopg`, `django-storages[s3]`], [Deployment only: server, PostgreSQL, S3],
    [`react`, `react-router`, `@tanstack/react-query`], [Frontend app, pages, data fetching],
    [`tailwindcss`, shadcn/ui (`radix-ui`, `lucide-react`, `recharts`, `sonner`)], [Components, icons, charts, notifications],
  ),
  caption: [Packages.],
) <tab:deps>

= Deployment

`docker-compose.yml` runs four containers: PostgreSQL, the API (Gunicorn; it applies migrations on start), the worker (same image), and Caddy, which serves the built frontend, proxies `/api`, and obtains HTTPS certificates automatically.

+ On a server with Docker, copy the repository and `.env`. Set `DEBUG=0`, a long random `SECRET_KEY`, `DOMAIN`, `POSTGRES_PASSWORD`, `ADMIN_EMAILS` and `GOOGLE_CLIENT_ID` (add `https://<domain>` to the OAuth client's origins). For object storage set the `S3_*` values; otherwise files stay in a Docker volume.
+ `docker compose up -d --build`, then open `https://<domain>`.
+ Back up the `pgdata` and `data` volumes (or the S3 bucket). The `models/` folder is mounted from the host, so installed models survive rebuilds.

The worker can be scaled to another machine with a GPU by running the same image there with the same database, storage and model store. The Docker files were written for this setup but could not be run on the development machine, which has no Docker; they should be tried on a staging server first.


= Testing and Evaluation <sec:results>

== Test data and method

The test set is 14 short videos (1280×720, 25 fps, about 20 s each, 7084 frames) recorded at a car park gate, showing Polish (Kraków, `KR`) plates in daylight. The file names (`agh_src*_hrc0`) suggest they come from a video quality test set of AGH University in Kraków; the exact source and its terms of use should be confirmed before the videos are shared further. The ground truth (`testset/ground_truth.csv`) lists the 15 vehicles whose plate a person can read in the video. Each plate was read by eye from the video frames and the saved plate photos (@fig:plates); three were marked *difficult* (low resolution, leaves, deep shadow). Other vehicles pass sideways behind the gate without a visible plate; these are not in the ground truth.

`manage.py evaluate` processes every video with a model profile, without writing to the database, and compares the records with the ground truth. The full run below was made with the same engine before it was moved into the web application; after the move it was re-checked on single videos with identical readings. The figures below are from that run on a 16-thread CPU without a GPU.

== Results

#figure(
  table(
    columns: (1fr, auto),
    align: (left, right),
    stroke: 0.5pt,
    inset: 4pt,
    [*Measure*], [*Result*],
    [Vehicles tracked, correct type], [15 / 15],
    [Plate detected], [15 / 15],
    [Exact plate match, all], [15 / 15 (100%)],
    [#h(1em) clear plates], [12 / 12],
    [#h(1em) difficult plates], [3 / 3],
    [Status "recognized" for these], [15 / 15],
    [False plate records (wrong text)], [0],
    [Duplicate plate records], [0],
    [Records in total], [45],
    [#h(1em) unrecognized (no readable plate)], [30],
    [Average speed (uploaded files)], [8.7 fps],
  ),
  caption: [Evaluation on the 14 test videos.],
) <tab:results>

All 15 plates were read exactly and marked recognized, with no wrong plate text and no duplicate plate records. Before the voting and merging steps, the same videos gave a far-away partial reading (`01KN`) and several broken tracks; these were merged into the correct records. The only plate below 100% confidence was the difficult `KR803LG` (93%). All 45 records of this run, with their photos, are included as samples in `docs/samples` (`records.csv`).

#figure(
  image("figures/plates_read.jpg", width: 100%),
  caption: [Successful readings: the 15 saved plate photos with the recognised text.],
) <fig:plates>

*Vehicles without a readable plate.* The other 30 records are vehicles recorded as unrecognized: 22 passed sideways with no plate in view, and 8 had a plate that was detected but never readable (@fig:unreadable; a person cannot read them either). All 30 photos show real vehicles, so no record was made for something that is not a vehicle. Two of them are duplicates (@fig:failures): a black car on `src7` that stood near the edge while people walked past was recorded twice, and a white van on `src20` was most likely recorded twice, once as a truck and once as a car, because its type and colour changed between the two photos. The duplicate rate among the plate-less records is therefore about 2 in 30.

#figure(
  image("figures/plates_unreadable.jpg", width: 100%),
  caption: [Plates detected but not readable (motion blur, distance); recorded as unrecognized.],
) <fig:unreadable>

#figure(
  image("figures/failures.jpg", width: 100%),
  caption: [Failure cases: duplicate records and wrong type or colour.],
) <fig:failures>

*Vehicle details.* Colour was right for most vehicles but is fooled by objects in the crop (the yellow barrier post made a white van "yellow"). No vehicle was renamed "van", although two white vans appear in the videos: the zero-shot van check is too cautious at its 70% threshold. Makes were given only when the model was at least 50% sure; most given makes were right, but some were wrong (for example a Mazda named Opel), so make should be treated as a hint.

*Speed.* @tab:speed shows the measured time per step. The 14 videos took 819 s in total (8.7 frames per second, 5.5--12.2 depending on the video): a 20-second video takes 40--90 s. Speed varied with the number of vehicles in view and with other load on the machine; re-running two of the slower videos alone gave 7--8 fps. Live cameras run at about 12 fps and simply skip frames to stay current.

#figure(
  table(
    columns: (1fr, auto),
    align: (left, right),
    stroke: 0.5pt,
    inset: 4pt,
    [*Step*], [*Time*],
    [Plate detection], [≈ 30 ms / frame],
    [OCR (per plate read)], [≈ 3--7 ms],
    [Vehicle detection], [≈ 80--130 ms, every 3rd frame],
    [Annotated video (own thread)], [≈ 65 ms / frame],
    [Colour, make (once per record)], [≈ 65 ms],
  ),
  caption: [Measured processing time.],
) <tab:speed>

*Dashboard and database.* The workflow was tested in a browser (Chromium, light and dark themes): development sign-in, a second user waiting for approval and being approved (without admin pages), uploading a video with progress, the live view, records, the evidence dialog, analytics, the models page, and a `testset://` camera. A model package was installed through the API (from local files instead of the hub), used in a new profile, and read the plate of a test video correctly. Eight backend tests cover sign-in and approval, permissions, CSRF, upload checks (wrong type, corrupted file, real video), review, watchlist matching, CSV export, profile checks and Unicode plate text; all pass.

#figure(image("figures/dashboard_overview.jpg", width: 100%), caption: [Dashboard.]) <fig:dash>

= Limitations and Future Work

- *Test data.* 14 short daytime videos from one site with Polish plates. Night, rain, heavy traffic and other countries were not tested; the numbers should not be read as general accuracy.
- *Other scripts.* The application handles any Unicode plate text, but a model for another script still has to be trained and measured (see the training document).
- *Speed.* About 8--11 frames per second on a CPU; a 20-second video takes about a minute. A GPU or a second worker would be faster.
- *Vehicles without a plate* passing sideways are recorded as unrecognized; vans are rarely recognised; make and colour are zero-shot guesses and their model is research-only.
- *Deployment* files are untested on this machine (no Docker).

= Conclusion

The system covers the whole workflow of the assignment, from uploading a traffic video to searchable, exportable records with evidence photos, and adds live cameras, a watchlist and Google sign-in with admin approval. The recognition engine, the API and the dashboard are separate parts with clear interfaces, models are described by manifests and chosen by profile, so new models for other countries can be trained, installed, measured and switched to without changing code, and the same code runs on one computer with SQLite or on a server with PostgreSQL and object storage.
