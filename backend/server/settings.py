"""Settings from environment variables (see .env.example). Defaults run locally."""

import os
from pathlib import Path

env = os.environ.get
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
ROOT = Path(__file__).resolve().parent.parent.parent          # repository root
DEBUG = env("DEBUG", "1") == "1"
SECRET_KEY = env("SECRET_KEY") or ("dev-only-not-secret" if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY must be set when DEBUG=0")
ALLOWED_HOSTS = env("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
CSRF_TRUSTED_ORIGINS = [o for o in env("CSRF_TRUSTED_ORIGINS", "http://localhost:5173").split(",") if o]

# ---------- app settings ----------
DATA_DIR = Path(env("DATA_DIR", ROOT / "data"))
MODELS_DIR = Path(env("MODELS_DIR", ROOT / "models"))      # built-in model manifests (read-only)
MODEL_CACHE_DIR = Path(env("MODEL_CACHE_DIR", DATA_DIR / "model-cache"))  # uploaded models, unpacked per machine
TESTSET_DIR = Path(env("TESTSET_DIR", ROOT / "testset"))
LIVE_DIR = Path(env("LIVE_DIR", DATA_DIR / "live"))        # latest live frame per job (shared)
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID", "")
ADMIN_EMAILS = {e.strip().lower() for e in env("ADMIN_EMAILS", "").split(",") if e.strip()}
DEV_LOGIN = DEBUG and env("DEV_LOGIN", "0") == "1"         # local sign-in without Google
MAX_UPLOAD_MB = int(env("MAX_UPLOAD_MB", "2048"))

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "accounts", "traffic",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "server.urls"
WSGI_APPLICATION = "server.wsgi.application"
AUTH_USER_MODEL = "accounts.User"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.template.context_processors.request",
                                                 "django.contrib.auth.context_processors.auth",
                                                 "django.contrib.messages.context_processors.messages"]}}]

# ---------- database: PostgreSQL when configured, else SQLite ----------
if env("POSTGRES_DB"):
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": env("POSTGRES_DB"),
                             "USER": env("POSTGRES_USER", "postgres"), "PASSWORD": env("POSTGRES_PASSWORD", ""),
                             "HOST": env("POSTGRES_HOST", "localhost"), "PORT": env("POSTGRES_PORT", "5432"),
                             "CONN_MAX_AGE": 60}}
else:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": DATA_DIR / "db.sqlite3",
                             "OPTIONS": {"timeout": 30, "transaction_mode": "IMMEDIATE",
                                         "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;"}}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------- files: local folder, or S3-compatible storage when S3_BUCKET is set ----------
MEDIA_ROOT = Path(env("MEDIA_ROOT", DATA_DIR / "media"))
STORAGES = {"staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"}}
if env("S3_BUCKET"):
    STORAGES["default"] = {"BACKEND": "storages.backends.s3.S3Storage", "OPTIONS": {
        "bucket_name": env("S3_BUCKET"), "endpoint_url": env("S3_ENDPOINT_URL") or None,
        "access_key": env("S3_ACCESS_KEY"), "secret_key": env("S3_SECRET_KEY"),
        "region_name": env("S3_REGION") or None, "default_acl": "private",
        "querystring_auth": True, "querystring_expire": 600, "file_overwrite": False}}
STATIC_URL = "/django-static/"
STATIC_ROOT = DATA_DIR / "static"
FILE_UPLOAD_TEMP_DIR = None
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# ---------- security ----------
SESSION_COOKIE_AGE = 14 * 24 * 3600
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_SECONDS = int(env("HSTS_SECONDS", "0"))   # e.g. 31536000 once HTTPS works on the domain
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
# Caddy (or another proxy) redirects HTTP to HTTPS before requests reach Django
SILENCED_SYSTEM_CHECKS = ["security.W008"] + ([] if SECURE_HSTS_SECONDS else ["security.W004"])
X_FRAME_OPTIONS = "DENY"

def _system_tz():
    try:                                   # e.g. /usr/share/zoneinfo/Asia/Kathmandu
        return str(Path("/etc/localtime").resolve()).split("zoneinfo/", 1)[1]
    except (IndexError, OSError):
        return "UTC"


LANGUAGE_CODE, TIME_ZONE, USE_I18N, USE_TZ = "en-us", env("TIME_ZONE") or _system_tz(), False, True
LOGGING = {"version": 1, "disable_existing_loggers": False,
           "handlers": {"console": {"class": "logging.StreamHandler"}},
           "root": {"handlers": ["console"], "level": "INFO"},
           "loggers": {"django.server": {"level": "WARNING"}, "httpx": {"level": "WARNING"},
                       "huggingface_hub": {"level": "WARNING"}, "open_image_models": {"level": "WARNING"},
                       "fast_plate_ocr": {"level": "WARNING"}}}
