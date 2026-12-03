#set document(title: "Administration and Deployment")
#set page(paper: "a4", margin: (x: 2.2cm, y: 2.2cm), numbering: "1")
#set text(font: "New Computer Modern", size: 10.5pt)
#set par(justify: true)
#set heading(numbering: "1.1")
#show raw.where(block: true): it => block(fill: luma(245), inset: 8pt, radius: 4pt, width: 100%, text(size: 8.5pt, it))
#show link: it => text(blue, underline(it))
#let yes = text(green.darken(30%))[✓]
#let no = text(luma(150))[–]

#align(center)[
  #text(18pt, weight: "bold")[Administration and Deployment] \
  #v(2pt)
  #text(11pt)[Number Plate Recognition system] \
  #v(4pt)
  #text(9pt, fill: luma(90))[Who can do what, how accounts are managed, how to set up Google sign-in, and how to deploy, back up, update and secure the system.]
]

#outline(depth: 2)

= Roles

Everyone signs in with a Google account; there are no passwords. Each account has one of these roles:

- *Pending*: signed in, not yet approved. Sees only a "waiting for approval" page and can sign out. Every new account starts here.
- *Member*: approved by an admin. Uses the system day to day: uploads videos, watches live views, works with records, uses the watchlist and analytics.
- *Admin*: a member who also manages the system: users, cameras, models and profiles, and deleting records.
- *Disabled*: an account an admin switched off. Cannot sign in.

There is also an *operations superuser* for the Django admin site (`/django-admin/`), a low-level database editor for the person running the server. It is the only account with a password and is created on the server (@sec:superuser); day-to-day administration happens in the dashboard instead.

== Permissions

@tab:perm is enforced by the API on every request (the dashboard only hides buttons a user cannot use). Pending and disabled accounts can do nothing beyond signing in and out.

#figure(
  table(
    columns: (1fr, auto, auto),
    align: (left, center, center),
    stroke: 0.5pt, inset: 4.5pt,
    [*Action*], [*Member*], [*Admin*],
    table.cell(colspan: 3, fill: luma(240))[*Records and analytics*],
    [View dashboard, records, photos, annotated videos, analytics], yes, yes,
    [Search, filter, export CSV], yes, yes,
    [Review a record (correct the plate, change the status)], yes, yes,
    [Delete a record and its photos], no, yes,
    table.cell(colspan: 3, fill: luma(240))[*Videos and cameras*],
    [Upload videos, choose the model profile], yes, yes,
    [Cancel or delete *own* uploads], yes, yes,
    [Cancel or delete other people's uploads], no, yes,
    [Watch live views of uploads and cameras], yes, yes,
    [Add, edit, switch on/off, remove cameras; stop a camera job], no, yes,
    table.cell(colspan: 3, fill: luma(240))[*Watchlist*],
    [See the lists and receive blacklist alerts], yes, yes,
    [Add a plate to the blacklist or whitelist], yes, yes,
    [Remove a plate from a list], no, yes,
    table.cell(colspan: 3, fill: luma(240))[*Models*],
    [See installed models and profiles; use a profile for an upload], yes, yes,
    [Install or delete models; create, edit, delete profiles; set the default], no, yes,
    table.cell(colspan: 3, fill: luma(240))[*Users*],
    [Approve, disable, re-enable users; make or remove admins], no, yes,
  ),
  caption: [What members and admins can do.],
) <tab:perm>

The rules follow one idea: members *add* information (uploads, reviews, watchlist entries), admins *remove* it and change how the system runs. A member therefore cannot silently delete evidence, stop a camera, or take a plate off the blacklist. Every review records who made it, and every upload who started it.

= Managing accounts

== The first admin

Admins come from the deployment, not from the database: the server setting `ADMIN_EMAILS` lists one or more Gmail addresses. When one of these accounts signs in it is made an admin and approved automatically, *at every sign-in*. This means:

- the first admin needs no manual setup: put your address in `ADMIN_EMAILS` and sign in;
- an admin who loses access can always recover it, and an `ADMIN_EMAILS` admin cannot be locked out by another admin (removing their admin role or disabling them in the dashboard is undone at their next sign-in; remove them from `ADMIN_EMAILS` and restart to take it away for good);
- further admins can be made in the dashboard (*Users* → Admin switch); they stay admins until an admin removes it.

Keep `ADMIN_EMAILS` short: only the people responsible for the deployment.

== Everyday tasks

- *Approve a new user*: they sign in once and wait; open *Users*, press *Approve*. The *Users* page shows how many are waiting.
- *Remove someone's access*: *Users* → *Disable*. Their session stops working at the next request. *Approve* re-enables them.
- *Make an admin*: switch *Admin* on in *Users*. You cannot remove your own access or admin role (so the last admin cannot lock themselves out).

== The operations superuser <sec:superuser>

For direct database repairs only:

```
docker compose exec api python manage.py createsuperuser     # deployment
cd backend && uv run python manage.py createsuperuser        # locally
```

Sign in at `https://<domain>/django-admin/` with that username and password. Changes made there bypass the dashboard's checks; use it rarely.

= Google sign-in setup

== Create the OAuth client <sec:oauth-origin>

+ Open #link("https://console.cloud.google.com/")[Google Cloud Console], create or choose a project.
+ *APIs & Services → OAuth consent screen* (or *Google Auth Platform → Branding*): app name, support email. User type *External* (any Google account) or *Internal* (only your Google Workspace organisation). Only the basic scopes are used (email, profile), so Google does not need to review the app.
+ *Audience*: while the app is in *Testing*, only the Google accounts listed under *Test users* can sign in. For real use, press *Publish app* (status *In production*). The approval step of this system still decides who may use it.
+ *Credentials → Create credentials → OAuth client ID*, type *Web application*.
+ Under *Authorised JavaScript origins* add every address the dashboard is opened at, exactly, without a path or trailing slash:
  - local: `http://localhost:5173` (and `http://localhost`);
  - deployment: `https://<your-domain>`.
  No *redirect URIs* are needed.
+ Copy the *Client ID* into `GOOGLE_CLIENT_ID` in `.env` and restart. The *client secret* is not used by this system (it checks Google's signed ID token instead); keep it private, and reset it if it was ever shared.

== If sign-in fails

#table(
  columns: (auto, 1fr),
  stroke: 0.5pt, inset: 5pt,
  [*Message*], [*Fix*],
  [`Error 400: origin_mismatch` / "origin is not allowed"], [The address in the browser is not in *Authorised JavaScript origins*. Add it exactly (`http://localhost:5173` is different from `http://127.0.0.1:5173` and from `https://`). Changes can take 5--10 minutes to apply; use a private window to retry.],
  [`access_denied`, "app is being tested"], [The consent screen is in *Testing* and the account is not a test user: add it, or publish the app.],
  [Waiting-for-approval page], [Working as intended: an admin approves the account on *Users*.],
  [No Google button], [`GOOGLE_CLIENT_ID` is empty or the server was not restarted after changing `.env`.],
  ["Google sign-in failed: audience"], [The client ID in `.env` differs from the one the button used; restart both servers.],
)

= Deployment

== What runs

`docker-compose.yml` starts four containers:

#table(
  columns: (auto, 1fr),
  stroke: 0.5pt, inset: 5pt,
  [*Container*], [*Role*],
  [`web`], [Caddy: serves the dashboard, forwards `/api` to the API, gets and renews HTTPS certificates (Let's Encrypt) automatically.],
  [`api`], [Django REST API (Gunicorn). Applies database migrations when it starts.],
  [`worker`], [Processes uploads and cameras (same image as the API).],
  [`db`], [PostgreSQL 17.],
)

Data lives in Docker volumes: `pgdata` (database), `data` (photos, uploads, annotated videos, live frames), `cache` (downloaded model weights), `caddy` (certificates). The `models/` folder of the repository is mounted into the API and worker, so installed models live on the host.

== Server

- A Linux server or VM with a public IP. For one camera or a steady flow of uploads: 4+ CPU cores (8 is comfortable), 8 GB RAM, 50 GB disk plus storage for videos and photos. No GPU is needed.
- Docker Engine with the Compose plugin (`docker compose version`).
- A domain name with an *A record* pointing to the server, and ports 80 and 443 open (needed for the HTTPS certificate).

== Steps

+ Get the code onto the server:
  ```
  git clone <repository-url> anpr && cd anpr
  cp .env.example .env
  ```
+ Edit `.env`:
  #table(
    columns: (auto, 1fr),
    stroke: 0.5pt, inset: 4pt,
    [*Setting*], [*Value*],
    [`DEBUG`], [`0`],
    [`SECRET_KEY`], [a long random string: `openssl rand -base64 48`],
    [`DOMAIN`], [e.g. `anpr.example.com` (Caddy gets its certificate)],
    [`ALLOWED_HOSTS`], [the same domain],
    [`POSTGRES_PASSWORD`], [a strong password],
    [`GOOGLE_CLIENT_ID`], [from @sec:oauth-origin (add `https://<domain>` as an origin)],
    [`ADMIN_EMAILS`], [the admins' Gmail addresses],
    [`DEV_LOGIN`], [`0` (it is ignored when `DEBUG=0` anyway)],
    [`TIME_ZONE`], [e.g. `Asia/Kathmandu` (used for dates and hourly statistics)],
    [`S3_*`], [optional, see @sec:s3],
    [`MAX_UPLOAD_MB`], [largest upload, default 2048],
    [`HSTS_SECONDS`], [`0` at first; `31536000` once HTTPS works on the domain (browsers then refuse plain HTTP)],
  )
+ Start it:
  ```
  docker compose up -d --build
  docker compose ps                       # all four "running"/"healthy"
  docker compose logs -f api worker       # watch the first start
  curl https://<domain>/api/health        # {"ok": true}
  ```
+ Open `https://<domain>`, sign in with an `ADMIN_EMAILS` account, and approve the other users as they sign in.
+ The first video downloads the models (about 280 MB) into the `cache` volume; later starts are offline. To check the setup end to end, upload a test video or add a camera with the URL `testset://` only if the `testset/` folder is on the server.

== File storage <sec:s3>

By default photos and videos are stored in the `data` volume. For large deployments or easier backups use S3-compatible object storage (AWS S3, Cloudflare R2, MinIO, Backblaze B2, ...): create a *private* bucket and an access key with read/write rights to it, then set `S3_BUCKET`, `S3_ENDPOINT_URL` (not needed for AWS), `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION`. Files stay private: the API checks the user and then sends a link that expires after 10 minutes. Live frames always stay in the `data` volume.

== Model storage <sec:models>

There are two kinds of models:

- *Built-in*: folders in `models/` (each with a `model.yaml`), shipped with the code and mounted read-only into the containers. Change them by updating the code; they cannot be deleted from the dashboard.
- *Uploaded*: zips installed by an admin on the *Models* page. The server checks the zip and loads the model once, then stores the *zip* in file storage (`models/<name>-<hash>.zip`, local volume or S3) and a row in the database (name, kind, manifest, SHA-256, size, who uploaded it, when).

Each process (API, every worker, on any machine) unpacks the uploaded zips it needs into its own cache (`MODEL_CACHE_DIR`, default `data/model-cache`) and checks the hash, so a new or deleted model reaches all workers without copying files by hand, and a lost cache is rebuilt by itself. Because models live in the database and file storage, the normal backup (below) covers them. A model used by a profile cannot be deleted: change the profile first.

== Backups and restore

Back up the database and the files, e.g. daily from cron:

```
docker compose exec -T db pg_dump -U anpr anpr | gzip > backup-$(date +%F).sql.gz
docker run --rm -v anpr_data:/data -v "$PWD":/out alpine tar czf /out/data-$(date +%F).tgz -C /data media
```

(The volume name is `<folder>_data`; see `docker volume ls`.) With S3 storage, back up the bucket instead of `data`. Also keep `.env` and any models you installed (the `models/` folder). To restore on a new server: copy the repository, `.env` and `models/`, start only the database, load the dump, restore the files, then start everything:

```
docker compose up -d db
gunzip -c backup.sql.gz | docker compose exec -T db psql -U anpr anpr
docker run --rm -v anpr_data:/data -v "$PWD":/in alpine tar xzf /in/data.tgz -C /data
docker compose up -d --build
```

== Updates

```
git pull
docker compose up -d --build       # the API applies new migrations on start
```

Jobs that were processing when the worker restarted are marked as interrupted; upload them again if needed. Back up first before larger updates.

== More processing power

The worker is the part that needs CPU. Run additional *upload-only* workers, for example on a machine with a GPU, with the same `.env`, database, storage and `models/` folder:

```
python manage.py worker --no-cameras
```

Uploads are shared between workers safely (each job is claimed once). Cameras must run on exactly one worker (the one without `--no-cameras`). The live view of a job reads its frames from the `data` volume, so a worker on another machine needs that folder shared (for example over NFS) for its live view; records and photos work without it.

= Security checklist

- `DEBUG=0`, a unique `SECRET_KEY`, and a strong `POSTGRES_PASSWORD`; never commit `.env`.
- HTTPS only (Caddy does this); cookies are then marked secure automatically. Once the site works over HTTPS, set `HSTS_SECONDS=31536000`.
- The OAuth consent screen published, and only your domain in the authorised origins.
- `ADMIN_EMAILS` limited to the responsible people; review the *Users* page regularly and disable accounts of people who leave.
- The database port is not published; only ports 80 and 443 are open on the server.
- Photos and videos contain personal data (registration plates, people). Keep them in private storage, back them up encrypted, and delete old data according to your retention rules (delete jobs and records in the dashboard, or old files in storage).
- Use only camera footage you are authorised to process.
- The colour/make model is licensed for non-commercial research only; leave it out of profiles for commercial use (see the training guide).

= Troubleshooting

#table(
  columns: (auto, 1fr),
  stroke: 0.5pt, inset: 5pt,
  [*Problem*], [*What to check*],
  [Site not reachable / no certificate], [DNS A record points to the server; ports 80 and 443 open; `docker compose logs web`.],
  ["CSRF check failed"], [Reload the page. In deployment `CSRF_TRUSTED_ORIGINS` is set from `DOMAIN`; open the site at exactly that address.],
  [Upload fails: too large], [Raise `MAX_UPLOAD_MB` and restart (`docker compose up -d`).],
  [Jobs stay "queued"], [The worker is not running: `docker compose ps`, `docker compose logs worker`.],
  [First job fails with a download error], [The server needs internet once to download the models.],
  [Live view stays black], [The job finished, or the worker runs on another machine without the shared `data` folder.],
  [Camera "reconnecting"], [The stream URL, credentials and network from the server: `docker compose exec worker python -c "import cv2; print(cv2.VideoCapture('rtsp://...').isOpened())"`.],
  [A model will not install], [The message says why (missing `model.yaml`, wrong kind, file not found, file does not load); see the training guide.],
)

= Running locally

For development and testing on one computer (no Docker): install `uv` and Node.js, copy `.env.example` to `.env`, set `ADMIN_EMAILS` and `GOOGLE_CLIENT_ID` (origin `http://localhost:5173`) or keep `DEV_LOGIN=1`, then run `scripts/dev.sh` and open `http://localhost:5173`. Data is kept in the `data/` folder (SQLite and files); delete it to start fresh.
