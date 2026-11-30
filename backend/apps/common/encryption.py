"""Django 5 compatible application-field encryption for stored credentials."""
from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models


def _crypter() -> MultiFernet:
    configured = getattr(settings, "FIELD_ENCRYPTION_KEY", "")
    keys = configured if isinstance(configured, (list, tuple)) else [configured]
    try:
        fernets = [Fernet(key.encode() if isinstance(key, str) else key) for key in keys if key]
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY must contain valid Fernet keys") from exc
    if not fernets:
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY is required to encrypt stored credentials")
    return MultiFernet(fernets)


class EncryptedTextField(models.TextField):
    """Encrypt non-empty text at rest while accepting legacy plaintext on read."""

    def _decrypt(self, value):
        if not value:
            return value
        try:
            return _crypter().decrypt(value.encode()).decode()
        except InvalidToken:
            # Existing rows remain readable during the encryption migration and
            # are encrypted the next time the credential is saved.
            return value

    def from_db_value(self, value, expression, connection):
        return self._decrypt(value)

    def to_python(self, value):
        return self._decrypt(value)

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value in (None, ""):
            return value
        return _crypter().encrypt(str(value).encode()).decode()

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        return name, "apps.common.encryption.EncryptedTextField", args, kwargs
