from __future__ import annotations

import logging
import uuid
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db.models import F, Q
from django.template.loader import render_to_string
from django.utils import timezone

from apps.common.metrics import increment_counter
from apps.common.observability import emit_event

from .models import EmailOutbox
from .services import retry_delay

log = logging.getLogger(__name__)
MAX_DELIVERY_ATTEMPTS = 6


@shared_task(bind=True, max_retries=MAX_DELIVERY_ATTEMPTS, default_retry_delay=60)
def deliver_email(self, outbox_id: int):
    now = timezone.now()
    token = uuid.uuid4()
    lease_seconds = max(30, settings.EMAIL_OUTBOX_LEASE_SECONDS)
    available = (
        Q(status=EmailOutbox.Status.PENDING)
        | Q(status=EmailOutbox.Status.PROCESSING, lease_expires_at__lte=now)
        | Q(status=EmailOutbox.Status.PROCESSING, lease_expires_at__isnull=True)
    )
    claimed = EmailOutbox.objects.filter(pk=outbox_id).filter(available).update(
        status=EmailOutbox.Status.PROCESSING,
        attempts=F("attempts") + 1,
        lease_token=token,
        lease_expires_at=now + timedelta(seconds=lease_seconds),
        next_retry_at=None,
    )
    if not claimed:
        outbox = EmailOutbox.objects.filter(pk=outbox_id).only("status").first()
        return outbox.status if outbox else "missing"

    outbox = EmailOutbox.objects.get(pk=outbox_id)
    emit_event(
        "email.delivery_started",
        outbox_id=outbox.pk,
        template=outbox.template,
        attempt=outbox.attempts,
    )
    try:
        context = dict(outbox.context)
        context.setdefault("frontend_url", settings.FRONTEND_URL)
        message = EmailMultiAlternatives(
            subject=outbox.subject,
            body=render_to_string(f"{outbox.template}.txt", context),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[outbox.recipient],
        )
        message.attach_alternative(render_to_string(f"{outbox.template}.html", context), "text/html")
        message.send()
    except Exception as exc:  # noqa: BLE001 - delivery state must survive any mail/template error
        delay = retry_delay(outbox.attempts)
        terminal = outbox.attempts >= MAX_DELIVERY_ATTEMPTS
        status = EmailOutbox.Status.FAILED if terminal else EmailOutbox.Status.PENDING
        EmailOutbox.objects.filter(pk=outbox.pk, lease_token=token).update(
            status=status,
            last_error_code=type(exc).__name__[:64],
            next_retry_at=None if terminal else timezone.now() + timedelta(seconds=delay),
            lease_token=None,
            lease_expires_at=None,
        )
        increment_counter("printservice_email_delivery_failures_total")
        emit_event(
            "email.delivery_failed",
            level=logging.WARNING,
            outbox_id=outbox.pk,
            template=outbox.template,
            attempt=outbox.attempts,
            error_code=type(exc).__name__,
            terminal=terminal,
        )
        if terminal:
            return status
        raise self.retry(exc=exc, countdown=delay)

    updated = EmailOutbox.objects.filter(pk=outbox.pk, lease_token=token).update(
        status=EmailOutbox.Status.SENT,
        sent_at=timezone.now(),
        next_retry_at=None,
        last_error_code="",
        lease_token=None,
        lease_expires_at=None,
    )
    if not updated:
        emit_event(
            "email.delivery_lease_lost",
            level=logging.WARNING,
            outbox_id=outbox.pk,
            template=outbox.template,
        )
        return "lease_lost"
    emit_event(
        "email.delivered",
        outbox_id=outbox.pk,
        template=outbox.template,
        attempt=outbox.attempts,
    )
    return EmailOutbox.Status.SENT


@shared_task
def reconcile_email_outbox():
    """Requeue due deliveries and recover workers that died while holding a lease."""

    now = timezone.now()
    due = (
        Q(status=EmailOutbox.Status.PENDING, next_retry_at__lte=now)
        | Q(status=EmailOutbox.Status.PENDING, next_retry_at__isnull=True)
        | Q(status=EmailOutbox.Status.PROCESSING, lease_expires_at__lte=now)
        | Q(status=EmailOutbox.Status.PROCESSING, lease_expires_at__isnull=True)
    )
    rows = EmailOutbox.objects.filter(due).order_by("created_at")[:200]
    queued = 0
    for outbox_id in rows.values_list("pk", flat=True):
        try:
            deliver_email.delay(outbox_id)
            queued += 1
        except Exception:  # noqa: BLE001 - leave the row durable for the next pass
            log.exception(
                "Could not requeue email outbox=%s",
                outbox_id,
                extra={"event": "email.requeue_failed", "outbox_id": outbox_id},
            )
    emit_event("email.reconciled", queued=queued)
    return queued
