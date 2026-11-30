"""Customer email notifications (PRD §2.1: email + on-site tracking page).

Three kinds of email, all persisted through the durable outbox:

* **Order placed** — the first transition into ``awaiting_payment`` (what
  ``OrderCreateView`` does the moment an order exists) sends the tracking ID.
  That ID is the only handle a guest has on their order, so it must reach them
  by email, not just on the confirmation screen.
* **Status update** — every other customer-visible status change sends the new
  status, the staff note when there is one, and the tracking link.
* **Payment receipt** — a newly applied QR payment or manual cash payment sends
  the amount, method, safe provider reference, and remaining balance.

Recipients come from ``Order.contact_email``: the account email for a signed-in
customer, the contact value when a guest picked email, and nobody when a guest
left only a phone/facebook handle (they already have the tracking page).

Notifications are best-effort by design: they are persisted in the durable
email outbox and delivered by Celery after transaction commit. Enqueue or mail
failures are logged and swallowed, so a dead broker/mail server can never fail an
order or a status transition. ``EMAIL_NOTIFICATIONS_ENABLED`` switches them off.
"""
from __future__ import annotations

import hashlib
import logging

from django.conf import settings
from django.core.validators import ValidationError, validate_email
from django.utils import timezone

from apps.notifications.services import enqueue_email

from apps.orders.models import Order

log = logging.getLogger(__name__)

# One message per customer-visible status, written the way a shop counter would
# say it. A status missing from this map still gets an email (with the neutral
# fallback below) so a new status can never silently stop notifying.
CLIENT_MESSAGES = {
    Order.Status.AWAITING_PAYMENT: "We've received your order. Please complete the payment to send it to print.",
    Order.Status.PENDING_REVIEW: "Your order is now in the review queue.",
    Order.Status.REVISION_REQUESTED: "Our staff requested a few changes to your order before we can print it.",
    Order.Status.APPROVED_QUEUED: "Your order was approved and is queued for printing.",
    Order.Status.PRINTING: "Your order is currently printing.",
    Order.Status.ON_HOLD: "Your order is temporarily on hold due to a printer issue. We're on it.",
    Order.Status.PRINT_CANCELLED: "The printer couldn't finish this job, so nothing was printed yet. Our staff will reprint it — nothing for you to do.",
    Order.Status.PRINTED_READY: "Your printouts are ready for pickup! Present your tracking ID.",
    Order.Status.REJECTED: "Unfortunately your order was rejected. Any paid amount will be refunded.",
    Order.Status.CANCELLED: "Your order was cancelled. Any paid amount will be refunded.",
    Order.Status.COMPLETED: "Your order is complete. Thank you for printing with us!",
}

# A draft is an internal working state: orders are created with it directly
# (without going through set_status), so there is nothing to announce.
SILENT_STATUSES = {Order.Status.DRAFT}


def notify_status_change(order: Order, old_status: str, new_status: str, note: str = "") -> bool:
    """Email the customer about this transition. Returns True when one was sent."""
    if new_status in SILENT_STATUSES:
        return False
    if old_status == new_status:
        # The same status re-applied (the checkout endpoint repeating
        # "awaiting payment", an admin re-saving a note): the history keeps the
        # audit trail, the customer's inbox does not get a duplicate.
        return False
    if not getattr(settings, "EMAIL_NOTIFICATIONS_ENABLED", True):
        log.info("Email notifications are disabled; skipped order %s", order.tracking_id)
        return False

    recipient = _recipient(order)
    if not recipient:
        log.info("No email address for order %s; notification skipped", order.tracking_id)
        return False

    context = _context(order, new_status, note)
    if new_status == Order.Status.PRINTED_READY and order.balance_due > 0:
        context["message"] = (
            "Your printouts are ready for pickup! Please settle the remaining "
            "balance at the counter and present your tracking ID."
        )
    if _is_placement(old_status, new_status) and order.subtotal == 0:
        context["message"] = (
            "Your free promotional order is confirmed and now in our review queue. "
            "No payment is required. We'll email you when it is ready for pickup."
        )
    if _is_placement(old_status, new_status):
        subject = f"Your print order is in — tracking ID {order.tracking_id}"
        template = "emails/order_placed"
    else:
        subject = f"Order {order.tracking_id} — {order.get_status_display()}"
        template = "emails/order_status"
    return _send(subject, template, context, recipient, order)


def notify_payment_received(payment, *, refund_pending: bool = False) -> bool:
    """Enqueue a receipt for a newly applied QR or manual cash payment."""

    if not getattr(settings, "EMAIL_NOTIFICATIONS_ENABLED", True):
        return False
    order = payment.order
    recipient = _recipient(order)
    if not recipient:
        return False
    method_labels = {
        "qrph": "QR Ph",
        "cash": "Cash at the shop",
        "pickup": "Pay upon pickup",
    }
    paid_at = timezone.localtime(payment.paid_at) if payment.paid_at else None
    context = _context(order, order.status, "")
    context.update({
        "amount": f"{payment.amount / 100:.2f}",
        "amount_paid_total": f"{order.amount_paid / 100:.2f}",
        "payment_method": method_labels.get(payment.method, payment.method),
        "gateway_reference": payment.payment_id if payment.method == "qrph" else "",
        "paid_at": paid_at.strftime("%b %d, %Y %I:%M %p") if paid_at else "",
        "refund_pending": refund_pending,
    })
    return _send(
        f"Payment receipt — order {order.tracking_id}",
        "emails/payment_receipt",
        context,
        recipient,
        order,
        deduplication_key=f"payment:{payment.pk}:emails/payment_receipt",
    )


def _is_placement(old_status: str, new_status: str) -> bool:
    """Placing an order is the first transition out of draft into processing."""
    return old_status in ("", None, Order.Status.DRAFT) and new_status in {
        Order.Status.AWAITING_PAYMENT,
        Order.Status.PENDING_REVIEW,
    }


def _recipient(order: Order) -> str:
    """The customer's email address, or "" when they cannot be emailed.

    Signed-in customers get their account address; guests only get one when the
    contact method they chose was email (a phone/facebook-only guest is reached
    through the tracking page instead).
    """
    email = (order.contact_email or "").strip()
    if not email:
        return ""
    try:
        validate_email(email)
    except ValidationError:
        log.warning(
            "Order %s has an unusable contact address (%r); notification skipped",
            order.tracking_id, email,
        )
        return ""
    return email


def _context(order: Order, status: str, note: str) -> dict:
    return {
        "order": order,
        "client_name": order.client_display_name,
        "tracking_id": order.tracking_id,
        "status_display": order.get_status_display(),
        "message": CLIENT_MESSAGES.get(status, "Your order has been updated."),
        "note": note or "",
        "subtotal": f"{order.subtotal / 100:.2f}",
        "balance_due": f"{order.balance_due / 100:.2f}",
        "file_count": order.files.count(),
        "track_url": f"{settings.FRONTEND_URL.rstrip('/')}/track",
    }


def _send(subject: str, template: str, context: dict, recipient: str, order: Order,
          *, deduplication_key: str | None = None) -> bool:
    """Persist a notification for asynchronous delivery."""
    try:
        order = context["order"]
        note = context.get("note", "")
        key = deduplication_key or (
            f"order:{order.pk}:{template}:{hashlib.sha256(note.encode()).hexdigest()[:16]}"
        )
        return enqueue_email(
            deduplication_key=key, template=template, recipient=recipient,
            subject=subject, context=context,
        ) is not None
    except Exception:  # noqa: BLE001 - notifications must never break orders
        log.exception(
            "Could not enqueue the '%s' email for order %s", context.get("status_display"),
            order.tracking_id,
        )
        return False
