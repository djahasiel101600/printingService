"""Audited post-payment price corrections and their related money movement."""
from __future__ import annotations

import uuid

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.activitylog.services import log_activity
from apps.orders.models import Order, OrderStatusHistory
from apps.payments.models import FinancialAdjustment, Payment, Refund


class AdjustmentRejected(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _remaining_refundable(payment: Payment) -> int:
    succeeded = payment.refunds.filter(status=Refund.Status.SUCCEEDED).aggregate(
        total=Sum("amount"),
    )["total"] or 0
    return max(0, payment.amount - succeeded)


def adjust_order_price(
    order: Order,
    *,
    delta: int,
    reason: str,
    actor,
    request_id: str = "",
    collect_cash: bool = False,
) -> FinancialAdjustment:
    """Apply one signed subtotal adjustment while holding the order row lock."""
    if not getattr(actor, "is_authenticated", False) or not actor.is_shop_admin:
        raise AdjustmentRejected("admin_required", "Only a shop admin can adjust an order price.")
    reason = (reason or "").strip()
    if not reason:
        raise AdjustmentRejected("reason_required", "An adjustment reason is required.")
    if not isinstance(delta, int) or isinstance(delta, bool) or delta == 0:
        raise AdjustmentRejected("invalid_delta", "Adjustment delta must be a non-zero whole number of centavos.")

    with transaction.atomic():
        locked = Order.all_objects.select_for_update().get(pk=order.pk)
        if locked.deleted_at is not None:
            raise AdjustmentRejected("order_deleted", "Deleted orders cannot be adjusted.")
        if locked.pricing_locked_at is None and locked.amount_paid == 0:
            raise AdjustmentRejected(
                "pricing_not_locked",
                "Use the normal pricing workflow before payment; adjustments are for paid or locked orders.",
            )
        if locked.payments.filter(refunds__status__in=(
            Refund.Status.REQUESTED,
            Refund.Status.PROCESSING,
            Refund.Status.UNKNOWN,
        )).exists():
            raise AdjustmentRejected(
                "refund_in_progress",
                "Wait for pending refunds to finish before adjusting this order.",
            )

        old_subtotal = locked.subtotal
        old_gross_subtotal = locked.gross_subtotal
        old_amount_paid = locked.amount_paid
        old_balance_due = locked.balance_due
        new_gross_subtotal = old_gross_subtotal + delta
        new_subtotal = new_gross_subtotal - locked.discount_total
        if new_gross_subtotal < locked.discount_total:
            raise AdjustmentRejected("invalid_subtotal", "An adjustment cannot reduce the gross subtotal below its discount.")
        if new_subtotal < 0:
            raise AdjustmentRejected("invalid_subtotal", "An adjustment cannot reduce the subtotal below zero.")
        if collect_cash and delta < 0:
            raise AdjustmentRejected("invalid_collection", "Cash can only be collected for a positive adjustment.")
        if collect_cash and old_balance_due != 0:
            raise AdjustmentRejected(
                "existing_balance",
                "Settle the existing balance before collecting an additional adjustment charge.",
            )

        locked.gross_subtotal = new_gross_subtotal
        locked.subtotal = new_subtotal
        if locked.pricing_locked_at is None:
            locked.pricing_locked_at = timezone.now()
        locked.save(update_fields=["gross_subtotal", "subtotal", "pricing_locked_at", "updated_at"])

        payment = None
        refund = None
        if collect_cash:
            from apps.payments.lifecycle import record_cash_payment

            payment_key = f"adjustment-cash:{locked.pk}:{uuid.uuid4().hex}"
            record_cash_payment(locked, actor=actor, idempotency_key=payment_key)
            payment = Payment.objects.get(idempotency_key=payment_key)
            locked.refresh_from_db()

        overpayment = max(0, locked.amount_paid - new_subtotal)
        if overpayment:
            candidates = list(
                Payment.objects.select_for_update().filter(
                    order=locked, status=Payment.Status.PAID,
                ).order_by("id")
            )
            selected = next(
                (
                    candidate for candidate in candidates
                    if _remaining_refundable(candidate) >= overpayment
                    and not candidate.refunds.filter(status__in=(
                        Refund.Status.REQUESTED,
                        Refund.Status.PROCESSING,
                        Refund.Status.UNKNOWN,
                    )).exists()
                ),
                None,
            )
            if selected is None:
                raise AdjustmentRejected(
                    "refund_allocation_required",
                    "The reduction requires a refund, but no single payment has enough unrefunded balance. "
                    "Reconcile or split the refund before adjusting this order.",
                )
            from apps.payments.refunds import request_refund

            refund = request_refund(
                selected,
                amount=overpayment,
                reason=reason[:255],
                actor=actor,
                idempotency_key=f"adjustment-refund:{locked.pk}:{uuid.uuid4().hex}",
                request_id=request_id,
            )
            locked.refresh_from_db()

        adjustment = FinancialAdjustment.objects.create(
            order=locked,
            actor=actor,
            reason=reason,
            delta=delta,
            old_subtotal=old_subtotal,
            new_subtotal=new_subtotal,
            payment=payment,
            refund=refund,
        )
        locked.quote_breakdown = list(locked.quote_breakdown or []) + [{
            "label": f"Price adjustment: {reason}",
            "kind": "adjustment",
            "color_mode": None,
            "pages": None,
            "copies": None,
            "unit_price": delta,
            "unit_price_peso": delta / 100,
            "sides": None,
            "amount": delta,
            "amount_peso": delta / 100,
            "adjustment_id": adjustment.pk,
        }]
        locked.save(update_fields=["quote_breakdown", "updated_at"])
        note = f"Price adjusted by {delta / 100:+.2f} PHP: {reason}"
        OrderStatusHistory.objects.create(
            order=locked,
            from_status=locked.status,
            to_status=locked.status,
            note=note,
            actor=actor,
        )
        log_activity(
            actor,
            "order.financial_adjustment",
            object_type="order",
            object_repr=locked.tracking_id,
            object_id=locked.pk,
            detail=note,
            changes={
                "before": {
                    "subtotal": old_subtotal,
                    "gross_subtotal": old_gross_subtotal,
                    "amount_paid": old_amount_paid,
                    "balance_due": old_balance_due,
                },
                "after": {
                    "subtotal": locked.subtotal,
                    "gross_subtotal": locked.gross_subtotal,
                    "amount_paid": locked.amount_paid,
                    "balance_due": locked.balance_due,
                },
                "adjustment_id": adjustment.pk,
                "delta": delta,
                "reason": reason,
                "payment_id": payment.pk if payment else None,
                "refund_id": refund.pk if refund else None,
            },
            request_id=request_id,
        )
        return adjustment
