"""Checkout + webhook orchestration for PayMongo QR Ph payments."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.orders.models import Order

from .models import Payment
from .paymongo import PayMongoError

log = logging.getLogger(__name__)


def parse_expiry(value) -> datetime | None:
    """Normalise a PayMongo QR expiry into an aware ``datetime``.

    Live PayMongo returns ``next_action.code.expires_at`` as an **ISO-8601
    string** (e.g. ``"2026-10-03T08:17:56.000Z"``), while mock mode (and some
    older API versions) use a Unix timestamp — an int, or occasionally a
    numeric string. ``datetime.fromtimestamp`` only accepts the numeric form,
    so passing the live string straight through raised ``TypeError: 'str'
    object cannot be interpreted as an integer`` and turned every live checkout
    into a 502 *after* PayMongo had already generated the QR. Accept every
    shape and degrade to ``None`` rather than failing the checkout on an
    unknown format.
    """
    if value is None or value == "" or isinstance(value, bool):
        return None

    seconds: float | None = None
    if isinstance(value, (int, float)):
        seconds = value
    elif isinstance(value, str):
        try:
            seconds = float(value)
        except ValueError:
            parsed = parse_datetime(value.strip())
            if parsed is None:
                log.warning("Unrecognised PayMongo QR expiry value: %r", value)
                return None
            if timezone.is_naive(parsed):
                parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
            return parsed
    else:
        log.warning("Unrecognised PayMongo QR expiry type: %r", type(value))
        return None

    try:
        return datetime.fromtimestamp(seconds, tz=timezone.get_current_timezone())
    except (OverflowError, OSError, ValueError) as exc:
        log.warning("Could not interpret PayMongo QR expiry %r: %s", value, exc)
        return None


def create_checkout(order: Order, payment_type: str) -> Payment:
    """Compatibility wrapper for the locked checkout service."""
    from .checkout import get_or_create_checkout_intent

    return get_or_create_checkout_intent(order, payment_type)


def choose_pay_on_pickup(order: Order) -> None:
    """Compatibility wrapper for pickup selection and intent supersession."""
    from .checkout import choose_pay_on_pickup as choose

    choose(order)


def record_manual_payment(order: Order, actor=None, *, idempotency_key: str | None = None) -> int:
    """Compatibility wrapper for the transactional cash-payment service."""
    from .lifecycle import record_cash_payment

    return record_cash_payment(order, actor=actor, idempotency_key=idempotency_key)


def mark_payment_paid(payment: Payment, paymongo_payment_id: str = "") -> None:
    """Apply a trusted local simulation through the same lifecycle rules."""
    from .lifecycle import apply_payment_event

    apply_payment_event(
        payment,
        "payment.paid",
        {
            "id": paymongo_payment_id,
            "amount": payment.amount,
            "currency": payment.currency,
        },
    )


def mark_payment_failed(payment: Payment, status_value: str) -> None:
    """Apply a failure/expiry without regressing paid or refunded state."""
    from .lifecycle import apply_payment_event

    apply_payment_event(payment, status_value, {})


def refund_payment(
    payment: Payment, reason: str = "requested_by_customer", *, request_id: str = "",
) -> bool:
    """Request a refund; gateway completion is confirmed asynchronously."""
    from .refunds import request_refund

    request_refund(payment, reason=reason, request_id=request_id)
    return True


def refund_order(
    order: Order, reason: str, actor=None, *, request_id: str = "",
) -> int:
    """Request refunds for all paid payments on an order."""
    from .refunds import refund_order as request_order_refunds

    return request_order_refunds(order, reason=reason, actor=actor, request_id=request_id)
