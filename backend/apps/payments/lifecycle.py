"""Atomic payment lifecycle transitions shared by webhooks and staff actions."""
from __future__ import annotations

import uuid

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.orders.models import Order, OrderStatusHistory
from apps.orders.services.lifecycle import transition_order
from apps.orders.services.notifications import notify_payment_received

from .models import Payment, SalesEntry


class PaymentEventError(Exception):
    """A provider event is inconsistent with the local payment record."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _event_time(resource: dict) -> timezone.datetime:
    value = resource.get("created_at") or resource.get("paid_at")
    parsed = parse_datetime(value) if isinstance(value, str) else None
    return parsed or timezone.now()


def record_cash_payment(order: Order, actor=None, *, idempotency_key: str | None = None) -> int:
    """Lock an order and record exactly its current balance once."""
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        key = idempotency_key or f"cash:{locked.pk}:{uuid.uuid4().hex}"
        existing = Payment.objects.filter(idempotency_key=key).first()
        if existing is not None:
            if existing.order_id != locked.pk or existing.method != "cash":
                raise ValueError("Payment idempotency key belongs to another operation.")
            if existing.status != Payment.Status.PAID:
                raise ValueError("Payment idempotency operation is not complete.")
            return existing.amount

        amount = locked.balance_due
        if amount <= 0:
            return 0
        paid_at = timezone.now()
        payment = Payment.objects.create(
            order=locked,
            idempotency_key=key,
            payment_id=f"cash_{locked.pk}_{uuid.uuid4().hex}",
            amount=amount,
            currency="PHP",
            method="cash",
            status=Payment.Status.PAID,
            gateway_status="recorded_locally",
            paid_at=paid_at,
            raw_response={"recorded_by": getattr(actor, "email", "") or "staff"},
        )
        old_status = locked.status
        locked.amount_paid = min(locked.subtotal, locked.amount_paid + amount)
        locked.payment_method = Order.PaymentMethod.CASH
        if locked.pricing_locked_at is None:
            locked.pricing_locked_at = paid_at
        note = f"Payment of PHP {amount / 100:.2f} recorded at the shop"
        locked.save(update_fields=[
            "amount_paid", "payment_method", "pricing_locked_at", "updated_at",
        ])
        if old_status in (Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT):
            transition_order(
                locked,
                Order.Status.PENDING_REVIEW,
                note=note,
                actor=actor,
                audit_action="order.payment_status",
            )
        else:
            OrderStatusHistory.objects.create(
                order=locked,
                from_status=old_status,
                to_status=old_status,
                note=note,
                actor=actor if getattr(actor, "is_authenticated", False) else None,
            )
        SalesEntry.record_payment(payment)
        notify_payment_received(payment)
        return amount


def apply_payment_event(
    payment: Payment,
    event_type: str,
    resource: dict,
    *,
    event_time=None,
) -> str:
    """Validate and apply one provider payment event under row locks."""
    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(pk=payment.order_id)
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if locked.order_id != locked_order.pk:
            raise PaymentEventError("payment_order_mismatch")
        occurred_at = event_time or _event_time(resource)

        if event_type == "payment.paid":
            amount = resource.get("amount")
            currency = str(resource.get("currency") or "").upper()
            if not isinstance(amount, int) or isinstance(amount, bool) or amount != locked.amount:
                raise PaymentEventError("payment_amount_mismatch")
            if currency != locked.currency.upper():
                raise PaymentEventError("payment_currency_mismatch")
            if locked.status in (Payment.Status.PAID, Payment.Status.REFUNDED):
                return "duplicate"

            intent_id = str(resource.get("payment_intent_id") or "")
            if intent_id and intent_id != locked.payment_intent_id:
                raise PaymentEventError("payment_intent_mismatch")

            gateway_payment_id = str(resource.get("id") or "")
            if gateway_payment_id and Payment.objects.filter(
                payment_id=gateway_payment_id,
            ).exclude(pk=locked.pk).exists():
                raise PaymentEventError("duplicate_gateway_payment")

            locked.status = Payment.Status.PAID
            locked.paid_at = occurred_at
            locked.gateway_status = "paid"
            locked.last_gateway_event_at = occurred_at
            locked.failure_code = ""
            if gateway_payment_id:
                locked.payment_id = gateway_payment_id
            locked.save(update_fields=[
                "status", "paid_at", "gateway_status", "last_gateway_event_at",
                "failure_code", "payment_id", "updated_at",
            ])

            locked_order.amount_paid = min(locked_order.subtotal, locked_order.amount_paid + locked.amount)
            if locked_order.pricing_locked_at is None:
                locked_order.pricing_locked_at = occurred_at
            late_payment = bool(
                locked.superseded_at
                or locked_order.status == Order.Status.CANCELLED
                or locked_order.payment_method == Order.PaymentMethod.PICKUP
            )
            if late_payment:
                locked.failure_code = "unexpected_late_payment"
                locked.save(update_fields=["failure_code", "updated_at"])
                locked_order.save(update_fields=[
                    "amount_paid", "pricing_locked_at", "updated_at",
                ])
                OrderStatusHistory.objects.create(
                    order=locked_order,
                    from_status=locked_order.status,
                    to_status=locked_order.status,
                    note=(
                        f"Late payment of PHP {locked.amount / 100:.2f} recorded; "
                        "automatic refund requested"
                    ),
                )
            elif locked_order.status in (Order.Status.AWAITING_PAYMENT, Order.Status.DRAFT):
                balance = locked_order.balance_due
                note = (
                    "Payment received" if balance == 0
                    else f"Down payment received; balance due {balance / 100:.2f} PHP"
                )
                locked_order.save(update_fields=[
                    "amount_paid", "pricing_locked_at", "updated_at",
                ])
                transition_order(
                    locked_order,
                    Order.Status.PENDING_REVIEW,
                    note=note,
                    audit_action="order.payment_status",
                )
            else:
                locked_order.save(update_fields=["amount_paid", "pricing_locked_at", "updated_at"])
                OrderStatusHistory.objects.create(
                    order=locked_order,
                    from_status=locked_order.status,
                    to_status=locked_order.status,
                    note=f"Payment of PHP {locked.amount / 100:.2f} confirmed",
                )

            SalesEntry.record_payment(locked)
            locked.order = locked_order
            notify_payment_received(locked, refund_pending=late_payment)
            if late_payment:
                from .refunds import request_refund

                request_refund(
                    locked,
                    reason="unexpected_late_payment",
                    amount=locked.amount,
                    idempotency_key=f"late-refund:{locked.pk}",
                )
            return "applied"

        if event_type in ("payment.failed", "qrph.expired"):
            if locked.status in (Payment.Status.PAID, Payment.Status.REFUNDED):
                return "ignored"
            locked.status = (
                Payment.Status.FAILED
                if event_type == "payment.failed" else Payment.Status.EXPIRED
            )
            locked.gateway_status = event_type
            locked.last_gateway_event_at = occurred_at
            locked.failure_code = "payment_failed" if event_type == "payment.failed" else "checkout_expired"
            locked.save(update_fields=[
                "status", "gateway_status", "last_gateway_event_at",
                "failure_code", "updated_at",
            ])
            return "applied"

        return "ignored"
