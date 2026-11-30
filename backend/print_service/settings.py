"""
Django settings for the On-Demand Print Service.

Reads configuration from environment variables (a .env file in the backend/
directory is loaded automatically). See .env.example for every knob.
"""
import os
from datetime import timedelta
from pathlib import Path

from celery.schedules import crontab
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DJANGO_ENV = os.getenv("DJANGO_ENV", "development").strip().lower()
PRODUCTION_MODE = DJANGO_ENV == "production"


def env_bool(name: str, default: str = "False") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-secret-key-change-me")
DEBUG = env_bool("DEBUG", "False" if PRODUCTION_MODE else "True")
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "127.0.0.1,localhost")

# ------------------------------------------------------------------ apps
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    # local
    "apps.accounts",
    "apps.catalogue",
    "apps.promotions",
    "apps.pricing",
    "apps.orders",
    "apps.payments",
    "apps.printing",
    "apps.activitylog",
    "apps.notifications",
]

MIDDLEWARE = [
    "print_service.middleware.RequestIdMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "print_service.urls"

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

WSGI_APPLICATION = "print_service.wsgi.application"

# ------------------------------------------------------------- database
# SQLite by default (zero-config, single file). Set DB_ENGINE=postgres to use a
# managed database instead — docker-compose.yml bundles an optional Postgres
# service behind the "postgres" profile.
if os.getenv("DB_ENGINE", "postgres" if PRODUCTION_MODE else "sqlite").strip().lower() == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("DB_NAME", "printservice"),
            "USER": os.getenv("DB_USER", "printservice"),
            "PASSWORD": os.getenv("DB_PASSWORD", ""),
            "HOST": os.getenv("DB_HOST", "printservice-db"),
            "PORT": os.getenv("DB_PORT", "5432"),
            "CONN_MAX_AGE": int(os.getenv("DB_CONN_MAX_AGE", "60")),
            "OPTIONS": {"connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "5"))},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            # Path override lets the container keep the DB on a persistent volume.
            "NAME": os.getenv("SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
            "OPTIONS": {"timeout": int(os.getenv("SQLITE_TIMEOUT", "20"))},
        }
    }

# ----------------------------------------------------------------- auth
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.AllowAny",),
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardPagination",
    "PAGE_SIZE": 50,
    "EXCEPTION_HANDLER": "apps.common.exceptions.customer_exception_handler",
    "DEFAULT_PARSER_CLASSES": (
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.FormParser",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "checkout": "20/hour", "tracking": "30/hour", "upload": "30/hour",
        "preview": "120/hour", "auth": "20/hour", "estimate": "60/min",
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

# Browser sessions use an in-memory access token plus this httpOnly refresh
# cookie. Bearer-token endpoints remain available for non-browser API clients.
AUTH_COOKIE_NAME = os.getenv("AUTH_COOKIE_NAME", "printservice.refresh")
AUTH_COOKIE_PATH = os.getenv("AUTH_COOKIE_PATH", "/api/auth/cookie/")
AUTH_COOKIE_SECURE = env_bool("AUTH_COOKIE_SECURE", "True" if PRODUCTION_MODE else "False")
AUTH_COOKIE_SAMESITE = os.getenv("AUTH_COOKIE_SAMESITE", "Lax")
AUTH_COOKIE_DOMAIN = os.getenv("AUTH_COOKIE_DOMAIN", "").strip() or None
# Required only while first-run setup is available. Setup consumes it once and
# then permanently disables the public bootstrap endpoint.
SETUP_TOKEN = os.getenv("SETUP_TOKEN", "").strip()

# --------------------------------------------------------------- i18n
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

# ------------------------------------------------------- static / media
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = Path(os.getenv(
    "MEDIA_ROOT",
    str(BASE_DIR / "media" / "private" if PRODUCTION_MODE else BASE_DIR / "media"),
))
PRIVATE_MEDIA_ROOT = MEDIA_ROOT

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------- CORS
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)

CORS_ALLOW_CREDENTIALS = True
CORS_EXPOSE_HEADERS = ["X-CSRFToken", "X-Request-ID"]

# Behind the Cloudflare tunnel / reverse proxy: cloudflared and nginx send
# X-Forwarded-Proto, so Django can build https absolute URLs and pass CSRF
# checks for the admin login. Empty by default — local development is unaffected.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")

# ------------------------------------------------------------ business
MIN_PARTIAL_PERCENT = int(os.getenv("MIN_PARTIAL_PERCENT", "50"))
DUPLEX_DISCOUNT_FACTOR = float(os.getenv("DUPLEX_DISCOUNT_FACTOR", "0.90"))

# ------------------------------------------------------- shared services
REDIS_URL = os.getenv(
    "REDIS_URL",
    "redis://redis:6379/0" if PRODUCTION_MODE else "redis://127.0.0.1:6379/0",
)
CACHE_REDIS_URL = os.getenv("CACHE_REDIS_URL", REDIS_URL)
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", REDIS_URL)
FIELD_ENCRYPTION_KEY = os.getenv("FIELD_ENCRYPTION_KEY", "")

CACHES = {
    "default": {
        "BACKEND": os.getenv(
            "CACHE_BACKEND",
            "django.core.cache.backends.redis.RedisCache"
            if PRODUCTION_MODE
            else "django.core.cache.backends.locmem.LocMemCache",
        ),
        "LOCATION": CACHE_REDIS_URL,
        "KEY_PREFIX": "printservice",
        "TIMEOUT": 300,
    }
}

CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
# Printer tasks are durable and idempotent at the database lease boundary. Redeliver
# them if a worker disappears instead of silently losing the only queue message.
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", "False")
CELERY_TASK_EAGER_PROPAGATES = env_bool("CELERY_TASK_EAGER_PROPAGATES", "False")
EPSON_UPLOAD_TIMEOUT_SECONDS = int(os.getenv("EPSON_UPLOAD_TIMEOUT_SECONDS", "300"))
# A worker must not be killed while it is still waiting for Epson's upload
# response. Clamp configured limits so an accidental low environment value
# cannot make durable upload recovery impossible.
CELERY_TASK_TIME_LIMIT = max(
    int(os.getenv("CELERY_TASK_TIME_LIMIT", "600")),
    EPSON_UPLOAD_TIMEOUT_SECONDS + 120,
)
CELERY_TASK_SOFT_TIME_LIMIT = min(
    max(
        int(os.getenv("CELERY_TASK_SOFT_TIME_LIMIT", "540")),
        EPSON_UPLOAD_TIMEOUT_SECONDS + 60,
    ),
    CELERY_TASK_TIME_LIMIT - 30,
)
CELERY_WORKER_MAX_TASKS_PER_CHILD = int(os.getenv("CELERY_WORKER_MAX_TASKS_PER_CHILD", "100"))
CELERY_WORKER_PREFETCH_MULTIPLIER = int(os.getenv("CELERY_WORKER_PREFETCH_MULTIPLIER", "1"))
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_RESULT_EXPIRES = int(os.getenv("CELERY_RESULT_EXPIRES", str(24 * 60 * 60)))
CELERY_BEAT_SCHEDULE = {
    "requeue-stalled-file-processing": {
        "task": "apps.orders.tasks.requeue_stalled_processing",
        "schedule": timedelta(minutes=5),
    },
    "cleanup-orphaned-files": {
        "task": "apps.orders.tasks.cleanup_orphans",
        "schedule": crontab(hour=3, minute=20),
        "kwargs": {"dry_run": False},
    },
    "purge-expired-order-files": {
        "task": "apps.orders.tasks.purge_expired_files",
        "schedule": crontab(hour=3, minute=40),
        "kwargs": {"dry_run": False},
    },
    "reconcile-epson-print-jobs": {
        "task": "apps.printing.tasks.reconcile_print_jobs",
        "schedule": timedelta(seconds=60),
    },
    "retry-pending-notifications": {
        "task": "apps.notifications.tasks.reconcile_email_outbox",
        "schedule": timedelta(minutes=2),
    },
    "reconcile-payment-webhooks": {
        "task": "apps.payments.tasks.reconcile_webhooks",
        "schedule": timedelta(minutes=5),
    },
    "reconcile-payment-refunds": {
        "task": "apps.payments.tasks.reconcile_refunds",
        "schedule": timedelta(minutes=5),
    },
}
GUEST_ACCESS_SECONDS = int(os.getenv("GUEST_ACCESS_SECONDS", str(30 * 60)))
GUEST_COOKIE_SECURE = env_bool("GUEST_COOKIE_SECURE", "True" if PRODUCTION_MODE else "False")
EPSON_MOCK_NAMESPACE = "epson:mock:jobs"
EPSON_MOCK_TTL_SECONDS = int(os.getenv("EPSON_MOCK_TTL_SECONDS", str(3 * 24 * 60 * 60)))
EPSON_TOKEN_LOCK_SECONDS = int(os.getenv("EPSON_TOKEN_LOCK_SECONDS", "30"))
EPSON_JOB_LEASE_SECONDS = int(os.getenv("EPSON_JOB_LEASE_SECONDS", "660"))
EPSON_MAX_STAGE_ATTEMPTS = int(os.getenv("EPSON_MAX_STAGE_ATTEMPTS", "6"))
EPSON_RETRY_BASE_SECONDS = int(os.getenv("EPSON_RETRY_BASE_SECONDS", "5"))
EPSON_RETRY_MAX_SECONDS = int(os.getenv("EPSON_RETRY_MAX_SECONDS", "300"))
EPSON_POLL_INTERVAL_SECONDS = int(os.getenv("EPSON_POLL_INTERVAL_SECONDS", "15"))
EPSON_STATUS_STALE_SECONDS = int(os.getenv("EPSON_STATUS_STALE_SECONDS", "120"))
EPSON_CAPABILITIES_CACHE_SECONDS = int(os.getenv("EPSON_CAPABILITIES_CACHE_SECONDS", "300"))
EMAIL_OUTBOX_LEASE_SECONDS = int(os.getenv("EMAIL_OUTBOX_LEASE_SECONDS", "120"))

# ---------------------------------------------------------------- Epson
EPSON_MOCK_MODE = env_bool("EPSON_MOCK_MODE", "False" if PRODUCTION_MODE else "True")
EPSON_API_BASE = os.getenv("EPSON_API_BASE", "https://api.epsonconnect.com/api/2")
EPSON_UPLOAD_BASE = os.getenv("EPSON_UPLOAD_BASE", "https://upload.epsonconnect.com")
EPSON_AUTH_BASE = os.getenv("EPSON_AUTH_BASE", "https://auth.epsonconnect.com")
EPSON_API_KEY = os.getenv("EPSON_API_KEY", "")
EPSON_CLIENT_ID = os.getenv("EPSON_CLIENT_ID", "")
EPSON_CLIENT_SECRET = os.getenv("EPSON_CLIENT_SECRET", "")
# Must byte-for-byte match the "Redirect URI" saved in the Epson app
# (tutorial §3). Defaults to <FRONTEND_URL>/epson/callback.
EPSON_REDIRECT_URI = os.getenv("EPSON_REDIRECT_URI", "")
# Only "refresh_token" (default) or the one-off "authorization_code" exchange
# make sense: API v2 has NO password grant, so "password" always fails with
# "unsupported_grant_type".
EPSON_DEVICE_GRANT = os.getenv("EPSON_DEVICE_GRANT", "refresh_token")
# Informational only (the printer's Email-Print address / portal login) — these
# are NOT used to obtain tokens; the device flow in Admin -> API Settings is.
EPSON_DEVICE_EMAIL = os.getenv("EPSON_DEVICE_EMAIL", "")
EPSON_DEVICE_PASSWORD = os.getenv("EPSON_DEVICE_PASSWORD", "")
EPSON_DEVICE_REFRESH_TOKEN = os.getenv("EPSON_DEVICE_REFRESH_TOKEN", "")
EPSON_AUTH_CODE = os.getenv("EPSON_AUTH_CODE", "")
EPSON_PRINTER_NAME = os.getenv("EPSON_PRINTER_NAME", "Shop Printer")

# ------------------------------------------------------------ PayMongo
PAYMONGO_MOCK_MODE = env_bool("PAYMONGO_MOCK_MODE", "False" if PRODUCTION_MODE else "True")
PAYMONGO_SIMULATION_ENABLED = env_bool("PAYMONGO_SIMULATION_ENABLED", "False")
PAYMONGO_SECRET_KEY = os.getenv("PAYMONGO_SECRET_KEY", "")
PAYMONGO_WEBHOOK_SECRET = os.getenv("PAYMONGO_WEBHOOK_SECRET", "")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")

# --------------------------------------------------------------- email
# Status + tracking-ID notifications. The console backend keeps a fresh install
# working (every email is printed to the server log); set EMAIL_HOST (and the
# credentials) to deliver real mail over SMTP.
_email_backend = os.getenv("EMAIL_BACKEND", "").strip()
EMAIL_BACKEND = _email_backend or (
    "django.core.mail.backends.console.EmailBackend"
    if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", "True")
# Bound SMTP calls made by notification workers.
EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "10"))
# Master switch — pause customer emails from the environment without a deploy.
EMAIL_NOTIFICATIONS_ENABLED = env_bool("EMAIL_NOTIFICATIONS_ENABLED", "True")
EMAIL_VERIFICATION_SECONDS = int(os.getenv("EMAIL_VERIFICATION_SECONDS", str(24 * 60 * 60)))
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "printshop@example.com")

# Uploaded files are purged after this many days post-completion (PRD §6).
FILE_RETENTION_DAYS = int(os.getenv("FILE_RETENTION_DAYS", "30"))
ORPHAN_MIN_AGE_HOURS = int(os.getenv("ORPHAN_MIN_AGE_HOURS", "24"))
ASYNC_PROCESSING_STALL_SECONDS = int(os.getenv("ASYNC_PROCESSING_STALL_SECONDS", "300"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
MAX_ORDER_FILES = int(os.getenv("MAX_ORDER_FILES", "10"))
MAX_ORDER_UPLOAD_MB = int(os.getenv("MAX_ORDER_UPLOAD_MB", "100"))
STAGING_ROOT = Path(os.getenv("STAGING_ROOT", str(MEDIA_ROOT.parent / "staging")))

# -------------------------------------------------------- production security
SECURE_SSL_REDIRECT = PRODUCTION_MODE
SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "31536000")) if PRODUCTION_MODE else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = PRODUCTION_MODE
SECURE_HSTS_PRELOAD = PRODUCTION_MODE
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_SECURE = PRODUCTION_MODE
CSRF_COOKIE_SECURE = PRODUCTION_MODE
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
# Internal HTTP probes and authenticated metrics scrapes must not be redirected
# to HTTPS before their dependency checks or token validation can run.
SECURE_REDIRECT_EXEMPT = [r"^api/health/", r"^api/metrics/$"]
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_ORDER_UPLOAD_MB * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_MB * 1024 * 1024

# Temporary migration switches; security checks never depend on these.
LEGACY_TRACKING_EXCHANGE_ENABLED = env_bool("LEGACY_TRACKING_EXCHANGE_ENABLED", "False")
LEGACY_BEARER_EXCHANGE_ENABLED = env_bool("LEGACY_BEARER_EXCHANGE_ENABLED", "True")
ASYNC_FILE_PROCESSING_ENABLED = env_bool("ASYNC_FILE_PROCESSING_ENABLED", "True" if PRODUCTION_MODE else "False")

# ------------------------------------------------------------ observability
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FORMAT = os.getenv("LOG_FORMAT", "json" if PRODUCTION_MODE else "text").lower()
METRICS_ENABLED = env_bool("METRICS_ENABLED", "True" if PRODUCTION_MODE else "False")
METRICS_TOKEN = os.getenv("METRICS_TOKEN", "").strip()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact": {"()": "print_service.logging.RedactingFilter"},
    },
    "formatters": {
        "json": {
            "()": "print_service.logging.JsonFormatter",
        },
        "standard": {
            "()": "print_service.logging.StandardFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s request_id=%(request_id)s %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact"],
            "formatter": "json" if LOG_FORMAT == "json" else "standard",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": LOG_LEVEL,
    },
    "loggers": {
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "django.request": {
            "handlers": ["console"], "level": "WARNING", "propagate": False},
        "django.security": {
            "handlers": ["console"], "level": "WARNING", "propagate": False},
        # SQL statements can contain customer names/contact snapshots. Operational
        # logs use explicit events instead of raw query logging.
        "django.db.backends": {"handlers": [], "level": "WARNING", "propagate": False},
        "print_service": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "apps": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "celery": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}

