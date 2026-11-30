"""Celery tasks for durable payment webhooks and gateway refunds."""
from __future__ import annotations

import logging
from datetime import timedelta

import requests
from celery import shared_task
from django.utils import timezone

from apps.common.metrics import increment_counter
from apps.common.observability import emit_event

from .models import Refund, WebhookEvent
from .paymongo import PayMongoError
from .refunds import process_refund_now
from .webhook import process_webhook_event as apply_webhook_event


@shared_task(bind=True, max_retries=5, default_retry_delay=30)
def process_webhook_event(self, event_id: int):
    try:
        return apply_webhook_event(event_id)
    except Exception as exc:  # noqa: BLE001 - retain task failure diagnostics
        increment_counter("printservice_webhook_failures_total")
        emit_event(
            "webhook.task_failed",
            level=logging.WARNING,
            event_id=event_id,
            exception_type=type(exc).__name__,
        )
        raise


@shared_task(bind=True, max_retries=5, default_retry_delay=30)
def process_refund(self, refund_id: int):
    try:
        return process_refund_now(refund_id)
    except requests.RequestException:
        increment_counter("printservice_refund_failures_total")
        emit_event(
            "refund.task_retry",
            level=logging.WARNING,
            refund_id=refund_id,
            error_code="refund_provider_unavailable",
        )
        raise self.retry(countdown=min(300, 30 * 2 ** self.request.retries))


@shared_task
def reconcile_webhooks():
    cutoff = timezone.now() - timedelta(minutes=5)
    events = WebhookEvent.objects.filter(
        status__in=(WebhookEvent.Status.RECEIVED, WebhookEvent.Status.PROCESSING),
        received_at__lte=cutoff,
    )
    queued = 0
    for event in events.order_by("received_at")[:200]:
        process_webhook_event.delay(event.pk)
        queued += 1
    return queued


@shared_task
def reconcile_refunds():
    now = timezone.now()
    refunds = Refund.objects.filter(
        status__in=(Refund.Status.REQUESTED, Refund.Status.PROCESSING, Refund.Status.UNKNOWN),
    ).filter(next_retry_at__isnull=True) | Refund.objects.filter(
        status__in=(Refund.Status.REQUESTED, Refund.Status.PROCESSING, Refund.Status.UNKNOWN),
        next_retry_at__lte=now,
    )
    queued = 0
    for refund in refunds.order_by("requested_at")[:200]:
        if refund.gateway_refund_id:
            reconcile_refund.delay(refund.pk)
        else:
            process_refund.delay(refund.pk)
        queued += 1
    return queued


@shared_task(bind=True, max_retries=5, default_retry_delay=60)
def reconcile_refund(self, refund_id: int):
    from .refunds import reconcile_refund_now

    try:
        return reconcile_refund_now(refund_id)
    except (requests.RequestException, PayMongoError) as exc:
        transient = isinstance(exc, requests.RequestException) or (
            isinstance(exc, PayMongoError)
            and (exc.status_code in (408, 429) or (exc.status_code or 0) >= 500)
        )
        increment_counter("printservice_refund_failures_total")
        emit_event(
            "refund.reconcile_failed",
            level=logging.WARNING,
            refund_id=refund_id,
            error_code="refund_provider_unavailable" if transient else "refund_rejected",
            exception_type=type(exc).__name__,
        )
        if transient:
            raise self.retry(countdown=min(300, 60 * 2 ** self.request.retries))
        raise
