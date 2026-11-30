"""Durable email enqueueing; SMTP is only touched by Celery workers."""
from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common.observability import emit_event

from .models import EmailOutbox

log = logging.getLogger(__name__)
SENSITIVE_CONTEXT_KEYS = (
    "authorization", "cookie", "password", "passwd", "secret",
    "access_token", "refresh_token", "token", "csrf", "api_key", "credential",
)


def safe_context(value, *, _depth=0):
    if _depth > 4:
        return "<omitted>"
    if isinstance(value, dict):
        result = {}
        for key, item in list(value.items())[:80]:
            normalized = str(key).lower()
            result[str(key)[:80]] = (
                "[REDACTED]"
                if any(part in normalized for part in SENSITIVE_CONTEXT_KEYS)
                else safe_context(item, _depth=_depth + 1)
            )
        return result
    if isinstance(value, (list, tuple)):
        return [safe_context(item, _depth=_depth + 1) for item in value[:100]]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:1000]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (Decimal, UUID)):
        return str(value)[:255]
    # Never serialize model instances, request objects, files, or credentials.
    return "<omitted>"


def enqueue_email(*, deduplication_key: str, template: str, recipient: str,
                  subject: str, context: dict) -> EmailOutbox | None:
    if not settings.EMAIL_NOTIFICATIONS_ENABLED or not recipient:
        return None
    outbox, created = EmailOutbox.objects.get_or_create(
        deduplication_key=deduplication_key[:255],
        defaults={
            "template": template[:100], "recipient": recipient[:254],
            "subject": subject[:255], "context": safe_context(context),
            "next_retry_at": timezone.now(),
        },
    )
    if created:
        emit_event("email.enqueued", outbox_id=outbox.pk, template=outbox.template)
        transaction.on_commit(lambda: dispatch_email(outbox.pk))
    return outbox


def dispatch_email(outbox_id: int) -> None:
    from .tasks import deliver_email

    try:
        deliver_email.delay(outbox_id)
    except Exception:  # noqa: BLE001 - the durable outbox is reconciled by beat
        log.exception(
            "Could not enqueue email outbox=%s; reconciliation will retry it",
            outbox_id,
            extra={"event": "email.enqueue_failed", "outbox_id": outbox_id},
        )


def retry_delay(attempts: int) -> int:
    return min(60 * 60, 2 ** min(attempts, 6) * 30)
