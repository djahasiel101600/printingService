"""Fail-fast checks for production deployment configuration."""

from __future__ import annotations

import os
from urllib.parse import unquote, urlparse

from cryptography.fernet import Fernet
from django.conf import settings


DEVELOPMENT_SECRETS = {
    "dev-insecure-secret-key-change-me",
    "change-me",
    "secret",
    "insecure",
}
DEFAULT_DATABASE_PASSWORDS = {"", "printservice", "printservice-change-me", "postgres"}
DEFAULT_REDIS_PASSWORDS = {"", "redis", "password", "changeme"}


def validate_production_settings(*, force: bool = False) -> list[str]:
    """Return actionable configuration errors without exposing secret values."""

    if not settings.PRODUCTION_MODE and not force:
        return []

    errors: list[str] = []
    secret = os.getenv("SECRET_KEY", settings.SECRET_KEY)
    if secret in DEVELOPMENT_SECRETS:
        errors.append("SECRET_KEY must be replaced with a unique production secret.")
    elif len(secret) < 50 or len(set(secret)) < 12:
        errors.append("SECRET_KEY must be at least 50 characters long.")

    if settings.DEBUG:
        errors.append("DEBUG must be False in production.")

    engine = settings.DATABASES["default"]["ENGINE"]
    if engine != "django.db.backends.postgresql":
        errors.append("Production requires PostgreSQL; SQLite is development-only.")

    db_password = os.getenv("DB_PASSWORD", settings.DATABASES["default"].get("PASSWORD", ""))
    if db_password in DEFAULT_DATABASE_PASSWORDS:
        errors.append("DB_PASSWORD must be set to a strong non-default value.")

    if settings.PAYMONGO_MOCK_MODE:
        errors.append("PAYMONGO_MOCK_MODE must be False in production.")
    if settings.EPSON_MOCK_MODE:
        errors.append("EPSON_MOCK_MODE must be False in production.")

    if settings.PAYMONGO_SIMULATION_ENABLED:
        errors.append("PAYMONGO_SIMULATION_ENABLED must be False in production.")

    paymongo_key = os.getenv("PAYMONGO_SECRET_KEY", settings.PAYMONGO_SECRET_KEY)
    if not paymongo_key.startswith("sk_live_"):
        errors.append("PAYMONGO_SECRET_KEY must be a live PayMongo secret key.")
    webhook_secret = os.getenv("PAYMONGO_WEBHOOK_SECRET", settings.PAYMONGO_WEBHOOK_SECRET)
    if len(webhook_secret) < 16:
        errors.append("PAYMONGO_WEBHOOK_SECRET must be configured with at least 16 characters.")

    if not settings.EPSON_API_KEY or not settings.EPSON_CLIENT_ID or not settings.EPSON_CLIENT_SECRET:
        errors.append("Epson API key, client ID, and client secret are required in production.")

    redis_urls = (
        ("REDIS_URL", settings.REDIS_URL),
        ("CACHE_REDIS_URL", settings.CACHE_REDIS_URL),
        ("CELERY_BROKER_URL", settings.CELERY_BROKER_URL),
        ("CELERY_RESULT_BACKEND", settings.CELERY_RESULT_BACKEND),
    )
    for label, value in redis_urls:
        parsed = urlparse(value)
        if parsed.hostname is None:
            errors.append(f"{label} must be a valid Redis URL.")
            continue
        password = unquote(parsed.password or "")
        if password in DEFAULT_REDIS_PASSWORDS:
            errors.append(f"{label} must use a non-default Redis password.")

    if not settings.CELERY_BROKER_URL or not settings.CELERY_RESULT_BACKEND:
        errors.append("Celery broker and result backend must be configured.")

    try:
        Fernet(settings.FIELD_ENCRYPTION_KEY.encode())
    except (ValueError, TypeError, AttributeError):
        errors.append("FIELD_ENCRYPTION_KEY must be a valid Fernet key.")

    if not settings.METRICS_ENABLED:
        errors.append("METRICS_ENABLED must be True in production.")
    metrics_token = os.getenv("METRICS_TOKEN", settings.METRICS_TOKEN)
    if len(metrics_token) < 32 or metrics_token in DEVELOPMENT_SECRETS:
        errors.append("METRICS_TOKEN must be a unique random value of at least 32 characters.")

    if settings.EMAIL_NOTIFICATIONS_ENABLED and "smtp" in settings.EMAIL_BACKEND.lower():
        if not settings.EMAIL_HOST or settings.EMAIL_HOST == "localhost":
            errors.append("EMAIL_HOST must be configured for production SMTP delivery.")
        if not settings.DEFAULT_FROM_EMAIL or settings.DEFAULT_FROM_EMAIL.endswith("@example.com"):
            errors.append("DEFAULT_FROM_EMAIL must be a real shop address.")

    if not settings.ALLOWED_HOSTS:
        errors.append("ALLOWED_HOSTS must list the exact production hostnames.")
    if "*" in settings.ALLOWED_HOSTS:
        errors.append("ALLOWED_HOSTS cannot contain '*' in production.")
    if not settings.CORS_ALLOWED_ORIGINS or "*" in settings.CORS_ALLOWED_ORIGINS:
        errors.append("CORS_ALLOWED_ORIGINS must contain exact production origins.")
    if not settings.CSRF_TRUSTED_ORIGINS:
        errors.append("CSRF_TRUSTED_ORIGINS must contain exact production origins.")
    if any(not origin.startswith("https://") for origin in settings.CORS_ALLOWED_ORIGINS):
        errors.append("Production CORS origins must use HTTPS.")
    if any(not origin.startswith("https://") for origin in settings.CSRF_TRUSTED_ORIGINS):
        errors.append("Production CSRF origins must use HTTPS.")
    if not settings.FRONTEND_URL.startswith("https://"):
        errors.append("FRONTEND_URL must use HTTPS in production.")
    if not all((
        settings.SECURE_SSL_REDIRECT,
        settings.SECURE_HSTS_SECONDS >= 31536000,
        settings.SECURE_HSTS_INCLUDE_SUBDOMAINS,
        settings.SECURE_HSTS_PRELOAD,
        settings.SESSION_COOKIE_SECURE,
        settings.CSRF_COOKIE_SECURE,
        settings.AUTH_COOKIE_SECURE,
        settings.GUEST_COOKIE_SECURE,
    )):
        errors.append("HTTPS redirect, HSTS, and secure cookies must all be enabled.")

    return errors
