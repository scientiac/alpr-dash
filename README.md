A License Plate Number Recognition Dashboard

![preview](./image.png)

Documentation: [report](./docs/main.pdf) · [administration and deployment](./docs/operations.pdf) · [training and swapping models](./docs/training.pdf) (PDF)

Upload traffic videos or connect cameras; the system detects and tracks vehicles, reads
their number plates and keeps searchable records with photos. Google sign-in, admin
approval, swappable models for other countries and scripts.

```
backend/    Django REST API + worker (Python)      frontend/  React + shadcn/ui (Vite)
backend/anpr/  recognition engine (no web code)    models/    built-in models (uploaded ones: DB + storage)
testset/    test videos + ground truth             docs/      report and guides
training/   notebook + scripts to train models on a free GPU (Colab / Kaggle)
```

## Run locally

Needs [uv](https://docs.astral.sh/uv/) and Node.js 20+. No GPU or other system packages.

```
cp .env.example .env        # set ADMIN_EMAILS and GOOGLE_CLIENT_ID (origin http://localhost:5173)
scripts/dev.sh              # API :8000, worker, frontend :5173
```

Open http://localhost:5173 and sign in with Google. Models (~280 MB) download on first use.
Every page has ? icons that explain it; their texts are in `frontend/src/lib/help.ts`.

```
cd backend
uv run python manage.py test                       # backend tests
uv run python manage.py evaluate --videos 2        # accuracy and speed of the default profile
```

Add a camera with the URL `testset://` to play the test videos in a loop.

## Train models (no GPU needed)

Open `training/train_nepali.ipynb` in Google Colab or Kaggle and run it; it trains a
Nepali plate OCR (and optionally a detector) and gives you zip files to install on the
Models page. Step by step: [training guide](./docs/training.pdf).

## Deploy

```
cp .env.example .env        # DEBUG=0, SECRET_KEY, DOMAIN, POSTGRES_PASSWORD, ADMIN_EMAILS, GOOGLE_CLIENT_ID
docker compose up -d --build
```

PostgreSQL, API, worker and Caddy (HTTPS); photos in a volume or S3 (`S3_*` settings).
