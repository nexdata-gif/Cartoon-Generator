"""
Django settings for the Cartoon Generator.

Every secret and knob is read from the .env file in the project root.
See .env.example for the full list. The Gemini API key is only ever used
server-side and is never rendered into a template or sent to the browser.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_str(name, default=""):
    return os.environ.get(name, default).strip()


def env_bool(name, default=False):
    return env_str(name, str(default)).lower() in {"1", "true", "yes", "on"}


def env_float(name, default):
    try:
        return float(env_str(name, str(default)))
    except ValueError:
        return float(default)


def env_int(name, default):
    try:
        return int(env_str(name, str(default)))
    except ValueError:
        return int(default)


# --- Core -------------------------------------------------------------------
SECRET_KEY = env_str("DJANGO_SECRET_KEY") or "dev-only-insecure-key-change-me-in-.env"
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in env_str("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]

INSTALLED_APPS = [
    "cartoons",  # first, so its runserver (auto-migrate) wins
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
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

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 20},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = env_str("TIME_ZONE", "America/New_York")  # monthly budget resets on the 1st in this zone
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATA_UPLOAD_MAX_MEMORY_SIZE = 15 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 15 * 1024 * 1024

# --- Gemini -----------------------------------------------------------------
GEMINI_API_KEY = env_str("GEMINI_API_KEY")
GEMINI_TIMEOUT_SECONDS = env_int("GEMINI_TIMEOUT_SECONDS", 180)

# Price = estimated USD per generated image (output). Source: Gemini API pricing page, Nov 2026.
# image_size is only sent to models that support it (Gemini 3 Pro Image: "1K"/"2K" cost the same).
# To add a model, add one entry here; it shows up in the UI dropdown automatically.
GEMINI_MODELS = {
    "gemini-2.5-flash-image": {
        "label": "Fast · Gemini 2.5 Flash Image (~$0.039)",
        "price_per_image": 0.039,
        "image_size": None,
    },
    "gemini-3.1-flash-lite-image": {
        "label": "Fast (newer) · Gemini 3.1 Flash Lite Image (~$0.034)",
        "price_per_image": 0.0336,
        "image_size": None,
    },
    "gemini-3-pro-image": {
        "label": "Quality · Gemini 3 Pro Image (~$0.134)",
        "price_per_image": 0.134,
        "image_size": "2K",
    },
}
DEFAULT_MODEL = env_str("DEFAULT_MODEL", "gemini-2.5-flash-image")
if DEFAULT_MODEL not in GEMINI_MODELS:
    DEFAULT_MODEL = "gemini-2.5-flash-image"

# Output shapes offered in the UI. Gemini supports 1:1, 2:3, 3:2, 3:4, 4:3, 4:5, 5:4, 9:16, 16:9, 21:9.
IMAGE_SIZES = {
    "portrait": {"label": "Portrait", "aspect_ratio": env_str("PORTRAIT_ASPECT_RATIO", "4:5")},
    "square": {"label": "Square", "aspect_ratio": "1:1"},
    "landscape": {"label": "Landscape", "aspect_ratio": env_str("LANDSCAPE_ASPECT_RATIO", "3:2")},
}
DEFAULT_SIZE = "portrait"

# Appended to every new-image prompt.
GUARDRAIL_SUFFIX = "Cartoonish, exaggerated expressions, no photorealism, all text spelled correctly."
MAX_STYLE_REFERENCES = 3

# --- Guardrails -------------------------------------------------------------
MONTHLY_BUDGET_USD = env_float("MONTHLY_BUDGET_USD", 20)
BUDGET_WARNING_RATIO = 0.8
MAX_GENERATIONS_PER_HOUR = env_int("MAX_GENERATIONS_PER_HOUR", 30)
MAX_UPLOAD_MB = 10

# --- Logging (cost log goes to logs/costs.log as well as the database) ------
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
        "costfile": {
            "class": "logging.FileHandler",
            "filename": str(LOG_DIR / "costs.log"),
            "formatter": "plain",
        },
    },
    "loggers": {
        "cartoons": {"handlers": ["console"], "level": "INFO"},
        "cartoons.costs": {"handlers": ["costfile", "console"], "level": "INFO", "propagate": False},
    },
}
