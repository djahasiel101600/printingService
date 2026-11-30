"""Transactional, idempotent QR Ph checkout operations."""
from __future__ import annotations

import logging
import uuid
from datetime import timedelta

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common.observability import emit_event
from apps.orders.models import Order
from apps.orders.services.lifecycle import transition_order
from apps.pricing.models import PricingSettings

from .models import Payment, PaymentSettings
from .paymongo import PayMongoClient, PayMongoError
from .services import parse_expiry


class OrderNotPayable(Exception):
    """The locked order cannot start a new checkout."""


def _ensure_checkout_ready(order: Order) -> None:
    if (
        order.status not in (Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT)
        or order.processing_status != "ready"
    ):
        raise OrderNotPayable("This order is not payable.")


def _checkout_amount(order: Order, payment_type: str) -> int:
    balance = order.balance_due
    if payment_type == Order.PaymentType.PARTIAL:
        minimum = order.subtotal * PricingSettings.get_solo().min_partial_percent // 100
        return min(balance, max(minimum, 100))
    return balance


def _failure_code(exc: Exception) -> str:
    if isinstance(exc, requests.RequestException):
        return "payment_unavailable"
    if isinstance(exc, PayMongoError):
        if exc.status_code in (408, 429) or (exc.status_code or 0) >= 500:
            return "payment_unavailable"
        return "checkout_rejected"
    return "checkout_unavailable"


def _emit_checkout_completed(payment: Payment, payment_type: str, *, reused: bool) -> None:
    emit_event(
        "checkout.completed",
        order_id=payment.order_id,
        payment_id=payment.pk,
        payment_type=payment_type,
        amount=payment.amount,
        reused=reused,
    )


def _expire_stale_intents(order: Order, now) -> None:
    active = Payment.objects.filter(
        order=order, status=Payment.Status.PENDING, method="qrph",
        superseded_at__isnull=True,
    )
    for payment in active:
        expires_at = payment.checkout_expires_at or payment.created_at + timedelta(minutes=30)
        if expires_at <= now:
            payment.status = Payment.Status.EXPIRED
            payment.gateway_status = "expired"
            payment.save(update_fields=["status", "gateway_status", "updated_at"])


def get_or_create_checkout_intent(order: Order, payment_type: str) -> Payment:
    """Return one durable, reusable QR Ph checkout operation.

    The local payment row and its idempotency key are committed before the
    first provider call. Provider work then runs while the order/payment rows
    are locked again. If a response is lost, the next request retries the same
    row with the same provider key instead of creating another payable intent.
    """
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        _ensure_checkout_ready(locked)

        amount = _checkout_amount(locked, payment_type)
        if amount <= 0:
            raise PayMongoError("Nothing to pay for this order.")

        now = timezone.now()
        _expire_stale_intents(locked, now)
        active = Payment.objects.filter(
            order=locked, status=Payment.Status.PENDING, method="qrph",
            superseded_at__isnull=True,
        ).order_by("-created_at").first()
        if active is not None and active.amount != amount:
            active.superseded_at = now
            active.save(update_fields=["superseded_at", "updated_at"])
            active = None
        reused = active is not None

        if active is None:
            active = Payment.objects.create(
                order=locked,
                idempotency_key=f"checkout:{locked.pk}:{uuid.uuid4().hex}",
                amount=amount,
                currency="PHP",
                method="qrph",
                status=Payment.Status.PENDING,
            )

        locked.payment_type = payment_type
        locked.payment_method = Order.PaymentMethod.QRPH
        locked.save(update_fields=["payment_type", "payment_method", "updated_at"])
        payment_pk = active.pk

    # The row is durable at this point. Keep provider calls serialized with
    # other checkout/webhook mutations and persist every provider resource ID
    # as soon as it is known so each step can be retried independently.
    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(pk=order.pk)
        payment = Payment.objects.select_for_update().get(pk=payment_pk)
        if (
            locked_order.status not in (Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT)
            or locked_order.processing_status != "ready"
            or payment.status != Payment.Status.PENDING
            or payment.superseded_at is not None
            or payment.amount != _checkout_amount(locked_order, payment_type)
        ):
            raise OrderNotPayable("This checkout is no longer active.")

        now = timezone.now()
        expires_at = payment.checkout_expires_at or payment.created_at + timedelta(minutes=30)
        if payment.qr_image_url and expires_at > now:
            _emit_checkout_completed(payment, payment_type, reused=reused)
            return payment
        if expires_at <= now:
            payment.status = Payment.Status.EXPIRED
            payment.gateway_status = "expired"
            payment.failure_code = "checkout_expired"
            payment.save(update_fields=["status", "gateway_status", "failure_code", "updated_at"])
            raise OrderNotPayable("This checkout expired. Please start a new checkout.")

        client = PayMongoClient(idempotency_key=payment.idempotency_key)
        checkout_error = None
        try:
            resources = dict(payment.raw_response or {})
            intent = resources.get("intent") or {}
            if not intent.get("id"):
                intent = client.create_payment_intent(
                    amount=payment.amount,
                    description=f"{'Down' if payment_type == Order.PaymentType.PARTIAL else 'Full'} "
                                f"payment for order {locked_order.tracking_id}",
                )
                if not intent.get("id"):
                    raise PayMongoError("PayMongo returned no payment intent ID.")
                if intent.get("amount") != payment.amount:
                    raise PayMongoError("PayMongo returned a mismatched payment amount.")
                resources["intent"] = intent
                payment.raw_response = resources
                payment.payment_intent_id = str(intent["id"])[:64]
                payment.gateway_status = str(intent.get("status") or "")[:32]
                payment.save(update_fields=[
                    "payment_intent_id", "gateway_status", "raw_response", "updated_at",
                ])

            payment_method = resources.get("payment_method") or {}
            if not payment_method.get("id"):
                payment_method = client.create_payment_method(
                    amount=payment.amount,
                    name=locked_order.client_display_name,
                    email=locked_order.contact_email,
                    phone=(
                        locked_order.guest_contact_value
                        if locked_order.guest_contact_method == Order.ContactMethod.PHONE else ""
                    ),
                    expiry_seconds=1800,
                )
                if not payment_method.get("id"):
                    raise PayMongoError("PayMongo returned no payment method ID.")
                resources["payment_method"] = payment_method
                payment.raw_response = resources
                payment.save(update_fields=["raw_response", "updated_at"])

            attached = client.attach_payment_method(
                intent_id=str(intent["id"]),
                payment_method_id=str(payment_method["id"]),
                client_key=str(intent.get("client_key") or ""),
                return_url=f"{settings.FRONTEND_URL}/track",
            )
            qr_image_url = attached.get("image_url") or ""
            if not qr_image_url:
                raise PayMongoError("PayMongo returned no QR Ph image.")
            resources["attach"] = attached
            payment.qr_image_url = qr_image_url
            payment.checkout_expires_at = parse_expiry(attached.get("expires_at"))
            payment.gateway_status = str(attached.get("status") or payment.gateway_status)[:32]
            payment.raw_response = resources
            payment.failure_code = ""
            payment.save(update_fields=[
                "qr_image_url", "checkout_expires_at", "gateway_status",
                "raw_response", "failure_code", "updated_at",
            ])
        except Exception as exc:  # noqa: BLE001 - keep the operation retryable
            payment.failure_code = _failure_code(exc)[:64]
            payment.save(update_fields=["failure_code", "updated_at"])
            emit_event(
                "checkout.failed",
                level=logging.WARNING,
                order_id=locked_order.pk,
                payment_id=payment.pk,
                payment_type=payment_type,
                error_code=payment.failure_code,
            )
            checkout_error = exc

        if checkout_error is None:
            if locked_order.status == Order.Status.DRAFT:
                transition_order(
                    locked_order,
                    Order.Status.AWAITING_PAYMENT,
                    note="QR Ph checkout generated",
                    audit_action="order.checkout",
                )
            else:
                transition_order(
                    locked_order,
                    Order.Status.AWAITING_PAYMENT,
                    note="QR Ph checkout generated",
                    audit_action="order.checkout",
                    record_same_status=True,
                )
    if checkout_error is not None:
        raise checkout_error
    _emit_checkout_completed(payment, payment_type, reused=reused)
    return payment


def choose_pay_on_pickup(order: Order) -> None:
    """Select pickup and supersede every still-active QR Ph intent."""
    if not PaymentSettings.get_solo().allow_pay_on_pickup:
        raise PayMongoError("Pay upon pickup is currently disabled by the shop.")
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        _ensure_checkout_ready(locked)
        now = timezone.now()
        Payment.objects.filter(
            order=locked, status=Payment.Status.PENDING, method="qrph",
            superseded_at__isnull=True,
        ).update(superseded_at=now, updated_at=now)
        locked.payment_method = Order.PaymentMethod.PICKUP
        locked.save(update_fields=["payment_method", "updated_at"])
        if locked.status in (Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT):
            balance = locked.balance_due
            transition_order(
                locked,
                Order.Status.PENDING_REVIEW,
                note=(
                    "Customer chose to pay upon pickup; "
                    f"balance PHP {balance / 100:.2f} due on collection"
                ),
                audit_action="order.checkout",
            )
    emit_event("checkout.pickup_selected", order_id=locked.pk)
