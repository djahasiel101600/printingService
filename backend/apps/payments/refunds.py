"""Refund requests, provider processing, and confirmed money movement."""
from __future__ import annotations

import logging
from datetime import timedelta
import uuid

import requests
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from apps.activitylog.services import log_activity, model_snapshot
from apps.common.metrics import increment_counter
from apps.common.observability import emit_event
from apps.orders.models import Order

from .models import Payment, Refund, SalesEntry
from .paymongo import PayMongoClient, PayMongoError

log = logging.getLogger(__name__)


TERMINAL_REFUND_STATUSES = {
    Refund.Status.SUCCEEDED,
    Refund.Status.FAILED,
    Refund.Status.CANCELED,
}
ACTIVE_REFUND_STATUSES = {
    Refund.Status.REQUESTED,
    Refund.Status.PROCESSING,
    Refund.Status.UNKNOWN,
}

REFUND_SNAPSHOT_FIELDS = (
    "amount", "method", "status", "gateway_refund_id", "error_code",
    "attempt_count", "request_id",
)


def _audit_refund(
    refund: Refund,
    action: str,
    *,
    before: dict,
    outcome: str = "success",
    error_code: str = "",
    actor=None,
    detail: str = "",
) -> None:
    after = model_snapshot(refund, REFUND_SNAPSHOT_FIELDS)
    if "refund" in before:
        after = {
            "refund": after,
            "payment_status": refund.payment.status,
            "order_amount_paid": refund.payment.order.amount_paid,
        }
    log_activity(
        actor or refund.requested_by,
        action,
        object_type="refund",
        object_id=refund.pk,
        object_repr=refund.gateway_refund_id or refund.idempotency_key,
        detail=detail or f"Refund {refund.amount / 100:.2f} PHP is {refund.status}.",
        changes={
            "before": before,
            "after": after,
            "refund_id": refund.pk,
            "payment_id": refund.payment_id,
            "order_id": refund.payment.order_id,
            "error_code": error_code or refund.error_code,
        },
        outcome=outcome,
        request_id=refund.request_id,
    )


def _enqueue_refund(refund_id: int) -> None:
    from .tasks import process_refund

    try:
        process_refund.delay(refund_id)
    except Exception:  # noqa: BLE001 - durable reconciliation retries broker failures
        log.exception("Could not enqueue refund %s; reconciliation will retry it", refund_id)
        emit_event("refund.enqueue_failed", level=logging.WARNING, refund_id=refund_id)


def request_refund(
    payment: Payment,
    *,
    reason: str = "",
    actor=None,
    amount: int | None = None,
    idempotency_key: str | None = None,
    request_id: str = "",
) -> Refund:
    """Audit rejected requests after rollback, then create or reuse a refund."""
    try:
        return _request_refund(
            payment,
            reason=reason,
            actor=actor,
            amount=amount,
            idempotency_key=idempotency_key,
            request_id=request_id,
        )
    except ValueError as exc:
        log_activity(
            actor,
            "refund.request",
            object_type="refund",
            object_id=getattr(exc, "refund_id", None),
            object_repr=idempotency_key or f"payment:{payment.pk}",
            detail=str(exc),
            changes={
                "before": {"payment_id": payment.pk, "amount": amount},
                "after": {"payment_id": payment.pk, "amount": amount},
                "error_code": str(exc)[:64],
            },
            outcome="failure",
            request_id=request_id[:64],
        )
        raise


def _request_refund(
    payment: Payment,
    *,
    reason: str = "",
    actor=None,
    amount: int | None = None,
    idempotency_key: str | None = None,
    request_id: str = "",
) -> Refund:
    """Create or reuse one refund and dispatch gateway work after commit."""
    with transaction.atomic():
        order = Order.all_objects.select_for_update().get(pk=payment.order_id)
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if locked.order_id != order.pk:
            raise ValueError("refund_payment_mismatch")
        key = idempotency_key
        if key:
            existing = Refund.objects.filter(idempotency_key=key).first()
            if existing is not None:
                if existing.payment_id != locked.pk:
                    raise ValueError("Refund idempotency key belongs to another operation.")
                if amount is not None and existing.amount != amount:
                    raise ValueError("Refund idempotency key belongs to another operation.")
                return existing

        succeeded_total = locked.refunds.filter(
            status=Refund.Status.SUCCEEDED,
        ).aggregate(total=Sum("amount"))["total"] or 0
        remaining = max(0, locked.amount - succeeded_total)
        succeeded = locked.refunds.filter(status=Refund.Status.SUCCEEDED).order_by("requested_at").first()
        if amount is None and remaining == 0 and succeeded is not None:
            return succeeded
        refund_amount = remaining if amount is None else amount
        active = locked.refunds.filter(status__in=ACTIVE_REFUND_STATUSES).order_by("requested_at").first()
        if active is not None:
            if active.amount != refund_amount:
                raise ValueError("A different refund is already in progress for this payment.")
            return active

        if not isinstance(refund_amount, int) or isinstance(refund_amount, bool):
            raise ValueError("Refund amount must be a whole number of centavos.")
        if refund_amount <= 0 or refund_amount > remaining:
            raise ValueError("Refund amount must be positive and cannot exceed the unrefunded payment balance.")

        refund = Refund.objects.create(
            payment=locked,
            amount=refund_amount,
            reason=reason[:255],
            method="cash" if locked.method == "cash" else "gateway",
            idempotency_key=key or f"refund:{locked.pk}:{uuid.uuid4().hex}",
            requested_by=actor if getattr(actor, "is_authenticated", False) else None,
            request_id=request_id[:64],
        )
        emit_event(
            "refund.requested",
            refund_id=refund.pk,
            payment_id=locked.pk,
            order_id=order.pk,
            amount=refund.amount,
            method=refund.method,
            actor_id=getattr(actor, "pk", None) if getattr(actor, "is_authenticated", False) else None,
        )
        _audit_refund(
            refund,
            "refund.request",
            before={"status": None, "amount": None, "gateway_refund_id": None},
            actor=actor,
            detail=f"Refund of {refund.amount / 100:.2f} PHP requested.",
        )
        if refund.method == "cash":
            return _complete_refund(refund)
        transaction.on_commit(lambda: _enqueue_refund(refund.pk))
        return refund


def _complete_refund(refund: Refund) -> Refund:
    with transaction.atomic():
        order = Order.all_objects.select_for_update().get(pk=refund.payment.order_id)
        payment = Payment.objects.select_for_update().get(pk=refund.payment_id)
        locked = Refund.objects.select_for_update().get(pk=refund.pk)
        if locked.payment_id != payment.pk or payment.order_id != order.pk:
            raise ValueError("refund_payment_mismatch")
        if locked.status == Refund.Status.SUCCEEDED:
            return locked
        if locked.status == Refund.Status.CANCELED:
            return locked
        before = {
            "refund": model_snapshot(locked, REFUND_SNAPSHOT_FIELDS),
            "payment_status": payment.status,
            "order_amount_paid": order.amount_paid,
        }
        completed_total = (
            payment.refunds.filter(status=Refund.Status.SUCCEEDED).exclude(pk=locked.pk)
            .aggregate(total=Sum("amount"))["total"] or 0
        ) + locked.amount
        if completed_total > payment.amount:
            raise ValueError("Completed refunds cannot exceed the original payment amount.")
        completed_at = timezone.now()
        locked.status = Refund.Status.SUCCEEDED
        locked.completed_at = completed_at
        locked.next_retry_at = None
        locked.error_code = ""
        locked.save(update_fields=[
            "status", "completed_at", "next_retry_at", "error_code",
        ])

        payment.status = (
            Payment.Status.REFUNDED
            if completed_total >= payment.amount else Payment.Status.PAID
        )
        payment.refund_status = (
            "succeeded" if completed_total >= payment.amount else "partially_refunded"
        )
        payment.save(update_fields=["status", "refund_status", "updated_at"])
        order.amount_paid = max(0, order.amount_paid - locked.amount)
        order.save(update_fields=["amount_paid", "updated_at"])
        SalesEntry.record_refund(locked, reason=locked.reason)
        _audit_refund(
            locked,
            "refund.complete",
            before=before,
            detail=f"Refund of {locked.amount / 100:.2f} PHP confirmed.",
        )
        emit_event(
            "refund.succeeded",
            refund_id=locked.pk,
            payment_id=payment.pk,
            order_id=order.pk,
            amount=locked.amount,
        )
        return locked


def process_refund_now(refund_id: int) -> Refund:
    """Submit one gateway refund and audit its durable processing outcome."""
    existing = Refund.objects.filter(pk=refund_id).first()
    if existing is None or existing.status in TERMINAL_REFUND_STATUSES:
        return existing
    before = model_snapshot(existing, REFUND_SNAPSHOT_FIELDS)
    try:
        refund = _process_refund_now(refund_id)
    except Exception as exc:  # noqa: BLE001 - preserve a safe failure trail, then retry/raise
        log.exception("Refund processing failed for %s", refund_id)
        increment_counter("printservice_refund_failures_total")
        emit_event(
            "refund.process_failed",
            level=logging.WARNING,
            refund_id=refund_id,
            error_code="refund_processing_error",
            exception_type=type(exc).__name__,
        )
        _audit_refund(
            existing,
            "refund.process",
            before=before,
            outcome="failure",
            error_code="refund_processing_error",
            detail=f"Refund processing failed safely ({type(exc).__name__}).",
        )
        raise
    if refund is not None and refund.status != before["status"] and refund.status != Refund.Status.SUCCEEDED:
        outcome = (
            "failure" if refund.status in (Refund.Status.FAILED, Refund.Status.CANCELED)
            else "unknown" if refund.status == Refund.Status.UNKNOWN
            else "pending"
        )
        _audit_refund(
            refund,
            "refund.process",
            before=before,
            outcome=outcome,
            error_code=refund.error_code,
        )
    if refund is not None:
        failed_attempt = (
            refund.status in {Refund.Status.FAILED, Refund.Status.CANCELED, Refund.Status.UNKNOWN}
            or refund.error_code == "refund_provider_unavailable"
        )
        if failed_attempt:
            increment_counter("printservice_refund_failures_total")
        emit_event(
            "refund.process_failed" if failed_attempt else "refund.processed",
            level=logging.WARNING if failed_attempt else logging.INFO,
            refund_id=refund.pk,
            payment_id=refund.payment_id,
            order_id=refund.payment.order_id,
            status=refund.status,
            error_code=refund.error_code,
            attempt=refund.attempt_count,
        )
    return refund


def _process_refund_now(refund_id: int) -> Refund:
    """Submit one gateway refund; only a confirmed success moves money."""
    refund = Refund.objects.filter(pk=refund_id).first()
    if refund is None or refund.status in TERMINAL_REFUND_STATUSES:
        return refund
    with transaction.atomic():
        order = Order.all_objects.select_for_update().get(pk=refund.payment.order_id)
        payment = Payment.objects.select_for_update().get(pk=refund.payment_id)
        refund = Refund.objects.select_for_update().get(pk=refund_id)
        if refund.status in TERMINAL_REFUND_STATUSES:
            return refund
        if refund.payment_id != payment.pk or payment.order_id != order.pk:
            raise ValueError("refund_payment_mismatch")
        if refund.method == "cash":
            return _complete_refund(refund)

        refund.status = Refund.Status.PROCESSING
        refund.attempt_count = F("attempt_count") + 1
        refund.next_retry_at = None
        refund.save(update_fields=["status", "attempt_count", "next_retry_at"])
        refund.refresh_from_db(fields=["attempt_count"])
        payment_id = payment.payment_id

        if not payment_id or payment_id.startswith("manual_") or payment_id.startswith("cash_"):
            refund.status = Refund.Status.FAILED
            refund.error_code = "gateway_payment_missing"
            refund.completed_at = timezone.now()
            refund.save(update_fields=["status", "error_code", "completed_at"])
            return refund

        client = PayMongoClient(idempotency_key=refund.idempotency_key)
        try:
            result = client.create_refund(
                payment_id=payment_id,
                amount=refund.amount,
                reason=refund.reason or "requested_by_shop",
            )
        except (requests.RequestException, PayMongoError) as exc:
            transient = isinstance(exc, requests.RequestException) or (
                isinstance(exc, PayMongoError)
                and (exc.status_code in (408, 429) or (exc.status_code or 0) >= 500)
            )
            if transient:
                refund.status = Refund.Status.REQUESTED
                refund.next_retry_at = timezone.now() + timedelta(
                    seconds=min(300, 30 * 2 ** min(refund.attempt_count, 5))
                )
                refund.error_code = "refund_provider_unavailable"
                refund.save(update_fields=["status", "next_retry_at", "error_code"])
                return refund
            refund.status = Refund.Status.FAILED
            refund.error_code = "refund_rejected"
            refund.completed_at = timezone.now()
            refund.save(update_fields=["status", "error_code", "completed_at"])
            return refund

        gateway_id = str(result.get("id") or "") or None
        status = str(result.get("status") or "").lower()
        if result.get("amount") not in (None, refund.amount):
            refund.status = Refund.Status.UNKNOWN
            refund.error_code = "refund_amount_mismatch"
            refund.next_retry_at = timezone.now() + timedelta(minutes=5)
            refund.save(update_fields=["status", "error_code", "next_retry_at"])
            return refund
        currency = str(result.get("currency") or payment.currency).upper()
        if currency != payment.currency.upper():
            refund.status = Refund.Status.UNKNOWN
            refund.error_code = "refund_currency_mismatch"
            refund.next_retry_at = timezone.now() + timedelta(minutes=5)
            refund.save(update_fields=["status", "error_code", "next_retry_at"])
            return refund
        if gateway_id and Refund.objects.filter(gateway_refund_id=gateway_id).exclude(pk=refund.pk).exists():
            refund.status = Refund.Status.CANCELED
            refund.error_code = "duplicate_gateway_refund"
            refund.completed_at = timezone.now()
            refund.save(update_fields=["status", "error_code", "completed_at"])
            return refund
        if gateway_id:
            refund.gateway_refund_id = gateway_id
        if status in {"succeeded", "success", "completed"}:
            refund.save(update_fields=["gateway_refund_id"])
            return _complete_refund(refund)
        if status in {"pending", "processing"}:
            refund.status = Refund.Status.PROCESSING
            refund.next_retry_at = timezone.now() + timedelta(minutes=5)
        elif status in {"failed", "canceled", "cancelled"}:
            refund.status = Refund.Status.FAILED if status == "failed" else Refund.Status.CANCELED
            refund.error_code = "refund_failed"
            refund.completed_at = timezone.now()
        else:
            refund.status = Refund.Status.UNKNOWN
            refund.error_code = "refund_status_unknown"
            refund.next_retry_at = timezone.now() + timedelta(minutes=5)
        refund.save(update_fields=[
            "gateway_refund_id", "status", "error_code", "next_retry_at", "completed_at",
        ])
        return refund


def apply_refund_event(refund: Refund, event_type: str, resource: dict) -> str:
    """Apply a signed provider refund webhook without assuming success."""
    with transaction.atomic():
        order = Order.all_objects.select_for_update().get(pk=refund.payment.order_id)
        payment = Payment.objects.select_for_update().get(pk=refund.payment_id)
        locked = Refund.objects.select_for_update().get(pk=refund.pk)
        if locked.payment_id != payment.pk or payment.order_id != order.pk:
            raise ValueError("refund_payment_mismatch")
        amount = resource.get("amount")
        currency = str(resource.get("currency") or "").upper()
        if amount is not None and (not isinstance(amount, int) or isinstance(amount, bool) or amount != locked.amount):
            raise ValueError("refund_amount_mismatch")
        if currency and currency != payment.currency.upper():
            raise ValueError("refund_currency_mismatch")
        resource_id = str(resource.get("id") or "")
        if resource_id and locked.gateway_refund_id and resource_id != locked.gateway_refund_id:
            raise ValueError("refund_identity_mismatch")
        resource_payment_id = str(resource.get("payment_id") or "")
        if resource_payment_id and resource_payment_id != payment.payment_id:
            raise ValueError("refund_payment_mismatch")
        if locked.status == Refund.Status.SUCCEEDED:
            return "duplicate"
        if locked.status == Refund.Status.CANCELED:
            return "ignored"
        before = model_snapshot(locked, REFUND_SNAPSHOT_FIELDS)
        if event_type == "refund.succeeded":
            if resource_id and not locked.gateway_refund_id:
                locked.gateway_refund_id = resource_id
                locked.save(update_fields=["gateway_refund_id"])
            _complete_refund(locked)
            return "applied"
        if event_type in {"refund.pending", "refund.processing"}:
            locked.status = Refund.Status.PROCESSING
            locked.next_retry_at = timezone.now() + timedelta(minutes=5)
        elif event_type == "refund.failed":
            locked.status = Refund.Status.FAILED
            locked.error_code = "refund_failed"
            locked.completed_at = timezone.now()
            locked.next_retry_at = None
        elif event_type in {"refund.canceled", "refund.cancelled"}:
            locked.status = Refund.Status.CANCELED
            locked.completed_at = timezone.now()
            locked.next_retry_at = None
        else:
            return "ignored"
        locked.save(update_fields=["status", "error_code", "next_retry_at", "completed_at"])
        outcome = (
            "failure" if locked.status in (Refund.Status.FAILED, Refund.Status.CANCELED)
            else "pending"
        )
        _audit_refund(
            locked,
            "refund.webhook",
            before=before,
            outcome=outcome,
            error_code=locked.error_code,
        )
        failed = locked.status in {Refund.Status.FAILED, Refund.Status.CANCELED}
        if failed:
            increment_counter("printservice_refund_failures_total")
        emit_event(
            "refund.failed" if failed else "refund.webhook_applied",
            level=logging.WARNING if failed else logging.INFO,
            refund_id=locked.pk,
            payment_id=payment.pk,
            order_id=order.pk,
            status=locked.status,
            error_code=locked.error_code,
        )
        return "applied"


def reconcile_refund_now(refund_id: int) -> Refund:
    """Retrieve a previously created gateway refund instead of duplicating it."""
    refund = Refund.objects.filter(pk=refund_id).first()
    if refund is None or refund.status in TERMINAL_REFUND_STATUSES:
        return refund
    if refund.method == "cash":
        return _complete_refund(refund)
    if not refund.gateway_refund_id:
        return process_refund_now(refund_id)

    result = PayMongoClient().retrieve_refund(refund.gateway_refund_id)
    status = str(result.get("status") or "").lower()
    resource = {
        "id": str(result.get("id") or refund.gateway_refund_id),
        "amount": result.get("amount", refund.amount),
        "currency": result.get("currency", refund.payment.currency),
        "payment_id": result.get("payment_id", refund.payment.payment_id),
    }
    if status in {"succeeded", "success", "completed"}:
        apply_refund_event(refund, "refund.succeeded", resource)
        refund.refresh_from_db()
        return refund
    if status in {"pending", "processing"}:
        apply_refund_event(refund, "refund.processing", resource)
    elif status in {"failed", "canceled", "cancelled"}:
        event_type = "refund.failed" if status == "failed" else "refund.canceled"
        apply_refund_event(refund, event_type, resource)
    else:
        with transaction.atomic():
            locked = Refund.objects.select_for_update().get(pk=refund_id)
            locked.status = Refund.Status.UNKNOWN
            locked.error_code = "refund_status_unknown"
            locked.next_retry_at = timezone.now() + timedelta(minutes=5)
            locked.save(update_fields=["status", "error_code", "next_retry_at"])
    refund.refresh_from_db()
    if refund.status == Refund.Status.UNKNOWN:
        increment_counter("printservice_refund_failures_total")
        emit_event(
            "refund.reconcile_unknown",
            level=logging.WARNING,
            refund_id=refund.pk,
            error_code=refund.error_code,
        )
    return refund


def refund_order(order: Order, *, reason: str, actor=None, request_id: str = "") -> int:
    """Request the remaining refund for every paid payment; safe to call repeatedly."""
    count = 0
    with transaction.atomic():
        Order.all_objects.select_for_update().get(pk=order.pk)
        payments = list(Payment.objects.select_for_update().filter(
            order_id=order.pk, status=Payment.Status.PAID,
        ))
        for payment in payments:
            request_refund(payment, reason=reason, actor=actor, request_id=request_id)
            count += 1
    return count
