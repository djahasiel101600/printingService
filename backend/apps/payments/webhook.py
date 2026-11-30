"""Durable PayMongo webhook receipt, parsing, and idempotent processing."""
from __future__ import annotations

import hashlib
import json
import logging

from django.db import transaction
from django.utils import timezone

from apps.common.metrics import increment_counter
from apps.common.observability import emit_event

from .lifecycle import PaymentEventError, apply_payment_event
from .models import Payment, Refund, WebhookEvent
from .refunds import apply_refund_event

log = logging.getLogger(__name__)


class WebhookPayloadConflict(ValueError):
    """A provider event ID was reused with a different signed payload."""


def _enqueue_event(event_id: int) -> None:
    from .tasks import process_webhook_event

    try:
        process_webhook_event.delay(event_id)
    except Exception:  # noqa: BLE001 - durable reconciliation retries broker failures
        log.exception("Could not enqueue webhook event %s; reconciliation will retry it", event_id)
        emit_event("webhook.enqueue_failed", level=logging.WARNING, event_id=event_id)


def parse_event(payload: dict) -> dict:
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    attributes = data.get("attributes", {}) if isinstance(data, dict) else {}
    resource_data = attributes.get("data", {}) if isinstance(attributes, dict) else {}
    resource = resource_data.get("attributes", {}) if isinstance(resource_data, dict) else {}
    return {
        "event_id": str(data.get("id") or "")[:128] if isinstance(data, dict) else "",
        "event_type": str(attributes.get("type") or "")[:64],
        "resource_type": str(resource_data.get("type") or "") if isinstance(resource_data, dict) else "",
        "resource": resource if isinstance(resource, dict) else {},
    }


def payload_hash(payload: dict, raw_body: bytes = b"") -> str:
    if raw_body:
        return hashlib.sha256(raw_body).hexdigest()
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(canonical).hexdigest()


def receive_webhook(payload: dict, *, raw_body: bytes = b"") -> tuple[WebhookEvent, bool]:
    """Persist and deduplicate an event before any payment mutation occurs."""
    parsed = parse_event(payload)
    digest = payload_hash(payload)
    with transaction.atomic():
        if parsed["event_id"]:
            event, created = WebhookEvent.objects.get_or_create(
                provider="paymongo",
                event_id=parsed["event_id"],
                defaults={
                    "event_type": parsed["event_type"],
                    "payload_hash": digest,
                    "payload": payload,
                },
            )
        else:
            event, created = WebhookEvent.objects.get_or_create(
                provider="paymongo",
                event_id="",
                payload_hash=digest,
                defaults={
                    "event_type": parsed["event_type"],
                    "payload": payload,
                },
            )
        if created:
            transaction.on_commit(lambda: _enqueue_event(event.pk))
        elif event.payload_hash != digest:
            increment_counter("printservice_webhook_failures_total")
            emit_event(
                "webhook.rejected",
                level=logging.WARNING,
                event_id=event.pk,
                error_code="payload_conflict",
            )
            raise WebhookPayloadConflict("webhook_event_payload_conflict")
    emit_event(
        "webhook.received" if created else "webhook.duplicate",
        event_id=event.pk,
        event_type=event.event_type,
        duplicate=not created,
    )
    return event, created


def process_webhook_event(event_id: int) -> str:
    """Apply one received event; safe under duplicate delivery and worker retry."""
    with transaction.atomic():
        event = WebhookEvent.objects.select_for_update().get(pk=event_id)
        if event.status in (WebhookEvent.Status.PROCESSED, WebhookEvent.Status.IGNORED):
            return event.status
        event.status = WebhookEvent.Status.PROCESSING
        event.attempt_count += 1
        event.save(update_fields=["status", "attempt_count"])

        parsed = parse_event(event.payload)
        event_type = parsed["event_type"]
        resource = parsed["resource"]
        try:
            if event_type.startswith("refund."):
                refund = Refund.objects.filter(
                    gateway_refund_id=str(resource.get("id") or ""),
                ).exclude(gateway_refund_id="").first()
                if refund is None:
                    payment = Payment.objects.filter(
                        payment_id=str(resource.get("payment_id") or ""),
                    ).exclude(payment_id="").first()
                    if payment is not None:
                        refund = payment.refunds.filter(
                            status__in=("requested", "processing", "unknown"),
                        ).first()
                if refund is None:
                    event.status = WebhookEvent.Status.IGNORED
                else:
                    apply_refund_event(refund, event_type, resource)
                    event.status = WebhookEvent.Status.PROCESSED
            elif event_type in {
                "payment.paid", "payment.failed", "qrph.expired",
            }:
                intent_id = str(resource.get("payment_intent_id") or "")
                if not intent_id and parsed["resource_type"] == "payment_intent":
                    intent_id = str(resource.get("id") or "")
                payment = Payment.objects.filter(payment_intent_id=intent_id).exclude(
                    payment_intent_id="",
                ).first()
                if payment is None:
                    event.status = WebhookEvent.Status.IGNORED
                else:
                    result = apply_payment_event(payment, event_type, resource)
                    event.status = (
                        WebhookEvent.Status.IGNORED
                        if result == "ignored" else WebhookEvent.Status.PROCESSED
                    )
            else:
                event.status = WebhookEvent.Status.IGNORED
        except PaymentEventError as exc:
            event.status = WebhookEvent.Status.FAILED
            event.error_code = exc.code[:64]
            log.warning("Rejected PayMongo event %s: %s", event.event_id or event.payload_hash[:12], exc.code)
        except ValueError as exc:
            event.status = WebhookEvent.Status.FAILED
            event.error_code = str(exc)[:64]
            log.warning("Rejected PayMongo refund event %s: %s", event.event_id or event.payload_hash[:12], exc)

        if event.status in (WebhookEvent.Status.PROCESSED, WebhookEvent.Status.IGNORED):
            event.processed_at = timezone.now()
            event.error_code = ""
        event.save(update_fields=[
            "status", "processed_at", "error_code", "attempt_count",
        ])
        if event.status == WebhookEvent.Status.FAILED:
            increment_counter("printservice_webhook_failures_total")
            emit_event(
                "webhook.failed",
                level=logging.WARNING,
                event_id=event.pk,
                event_type=event.event_type,
                error_code=event.error_code,
                attempt=event.attempt_count,
            )
        else:
            emit_event(
                "webhook.processed" if event.status == WebhookEvent.Status.PROCESSED else "webhook.ignored",
                event_id=event.pk,
                event_type=event.event_type,
                status=event.status,
                attempt=event.attempt_count,
            )
        return event.status
