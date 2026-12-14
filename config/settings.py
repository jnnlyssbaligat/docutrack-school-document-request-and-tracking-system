"""
DocuTrack settings.

BACKEND: move SECRET_KEY and the e-mail / SMS credentials to environment variables (.env)
before deploying. See BACKEND_HANDOFF.md.
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "channels",
    "portal",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "portal.auth.PortalUserMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "portal.context.site",
    ]},
}]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

REDIS_URL = os.environ.get("REDIS_URL", "").strip()
if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL]},
        }
    }
elif DEBUG:
    CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    }
else:
    raise ImproperlyConfigured(
        "Set REDIS_URL to a Redis instance when DEBUG is disabled."
    )

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = []
LOGOUT_REDIRECT_URL = "/"
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---- Sessions: stored on disk so no database tables are needed for the front end -------------
DATA_DIR = BASE_DIR / "data"
MEDIA_ROOT = BASE_DIR / "media"
DATA_DIR.mkdir(exist_ok=True)
MEDIA_ROOT.mkdir(exist_ok=True)
(DATA_DIR / "sessions").mkdir(exist_ok=True)
SESSION_ENGINE = "django.contrib.sessions.backends.file"
SESSION_FILE_PATH = str(DATA_DIR / "sessions")
SESSION_COOKIE_AGE = 60 * 60 * 8          # 8 hours
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

# ---- E-mail: Mailgun's API is used for OTPs, notifications, and receipts ----------------------
EMAIL_BACKEND = os.environ.get("DJANGO_EMAIL_BACKEND", "portal.mailgun_backend.MailgunEmailBackend")
MAILGUN_API_KEY = os.environ.get("MAILGUN_API_KEY", "")
MAILGUN_DOMAIN = os.environ.get(
    "MAILGUN_DOMAIN",
    "sandbox095eb7503c974d59a3d2fd606584725c.mailgun.org",
)
MAILGUN_REGION = os.environ.get("MAILGUN_REGION", "us")
DEFAULT_FROM_EMAIL = os.environ.get(
    "DEFAULT_FROM_EMAIL",
    "Mailgun Sandbox <postmaster@sandbox095eb7503c974d59a3d2fd606584725c.mailgun.org>",
)

# ---- TextBee: send request confirmations through the connected Android phone ------------------
TEXTBEE_API_KEY = os.environ.get("TEXTBEE_API_KEY", "")
TEXTBEE_BASE_URL = os.environ.get("TEXTBEE_BASE_URL", "https://api.textbee.dev/api/v1")

# ---- Uploads ---------------------------------------------------------------------------------
UPLOAD_MAX_BYTES = 5 * 1024 * 1024
UPLOAD_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png")
DATA_UPLOAD_MAX_MEMORY_SIZE = 30 * 1024 * 1024

# ---- Business rules --------------------------------------------------------------------------
PAYMENT_WINDOW_DAYS = 7          # unpaid requests are cancelled after this many days
OTP_MINUTES = 10

# ---- Names and contact details shown on the site ---------------------------------------------
SYSTEM_NAME = "DocuTrack"
INSTITUTION_NAME = "Sample Institution"
CONTACT = {
    "office": "Office of the Registrar",
    "address": "Ground Floor, Administration Building, Main Campus",
    "email": "registrar@example.edu",
    "phone": "(02) 8123 4567",
    "hours": "Monday to Friday, 8:00 AM to 5:00 PM",
}
SOCIAL_LINKS = [   # set the real pages; remove an entry to hide its icon
    {"name": "Facebook", "url": "https://www.facebook.com/"},
    {"name": "YouTube", "url": "https://www.youtube.com/"},
    {"name": "Instagram", "url": "https://www.instagram.com/"},
]
