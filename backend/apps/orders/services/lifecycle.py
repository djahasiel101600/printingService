"""Locked order lifecycle transitions and explicit administrative reopening."""
from __future__ import annotations

import logging

from django.db import transaction
from django.utils import timezone

from apps.activitylog.services import log_activity
from apps.common.observability import emit_event

from ..models import Order, OrderStatusHistory

TERMINAL_STATUSES = {
    Order.Status.COMPLETED,
    Order.Status.REJECTED,
    Order.Status.CANCELLED,
}

ALLOWED_TRANSITIONS = {
    Order.Status.DRAFT: {
        Order.Status.AWAITING_PAYMENT,
        Order.Status.PENDING_REVIEW,
        Order.Status.CANCELLED,
    },
    Order.Status.AWAITING_PAYMENT: {
        Order.Status.PENDING_REVIEW,
        Order.Status.REJECTED,
        Order.Status.CANCELLED,
    },
    Order.Status.PENDING_REVIEW: {
        Order.Status.REVISION_REQUESTED,
        Order.Status.APPROVED_QUEUED,
        Order.Status.REJECTED,
        Order.Status.CANCELLED,
        Order.Status.COMPLETED,
    },
    Order.Status.REVISION_REQUESTED: {
        Order.Status.PENDING_REVIEW,
        Order.Status.CANCELLED,
    },
    Order.Status.APPROVED_QUEUED: {
        Order.Status.PRINTING,
        Order.Status.ON_HOLD,
        Order.Status.PRINT_CANCELLED,
        Order.Status.CANCELLED,
    },
    Order.Status.PRINTING: {
        Order.Status.ON_HOLD,
        Order.Status.PRINTED_READY,
        Order.Status.PRINT_CANCELLED,
        Order.Status.APPROVED_QUEUED,
        Order.Status.CANCELLED,
    },
    Order.Status.ON_HOLD: {
        Order.Status.APPROVED_QUEUED,
        Order.Status.PRINTING,
        Order.Status.PRINTED_READY,
        Order.Status.PRINT_CANCELLED,
        Order.Status.REJECTED,
        Order.Status.CANCELLED,
    },
    Order.Status.PRINTED_READY: {
        Order.Status.APPROVED_QUEUED,
        Order.Status.ON_HOLD,
        Order.Status.COMPLETED,
        Order.Status.CANCELLED,
    },
    Order.Status.PRINT_CANCELLED: {
        Order.Status.APPROVED_QUEUED,
        Order.Status.ON_HOLD,
        Order.Status.REJECTED,
        Order.Status.CANCELLED,
    },
    Order.Status.REJECTED: set(),
    Order.Status.CANCELLED: set(),
    Order.Status.COMPLETED: set(),
}


class TransitionRejected(ValueError):
    """A requested lifecycle action is not valid for the locked order state."""

    def __init__(self, code: str, detail: str, *, current_status: str = "", target_status: str = ""):
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.current_status = current_status
        self.target_status = target_status


def _reject(code: str, detail: str, order: Order, target_status: str) -> None:
    emit_event(
        "order.transition_rejected",
        level=logging.WARNING,
        order_id=order.pk,
        current_status=order.status,
        target_status=target_status,
        error_code=code,
    )
    raise TransitionRejected(
        code,
        detail,
        current_status=order.status,
        target_status=target_status,
    )


def _validate_target(order: Order, target_status: str) -> None:
    if target_status not in Order.Status.values:
        _reject("invalid_status", "The requested order status is invalid.", order, target_status)
    if order.deleted_at is not None:
        _reject("order_deleted", "Deleted orders cannot change status.", order, target_status)
    if order.status in TERMINAL_STATUSES:
        _reject(
            "terminal_order",
            "Completed, rejected, and cancelled orders must be reopened by an admin first.",
            order,
            target_status,
        )
    if target_status not in ALLOWED_TRANSITIONS.get(order.status, set()):
        _reject(
            "invalid_transition",
            f"Cannot move an order from '{order.status}' to '{target_status}'.",
            order,
            target_status,
        )
    if target_status == Order.Status.COMPLETED and order.balance_due > 0:
        _reject(
            "balance_due",
            "Record the remaining balance before completing this order.",
            order,
            target_status,
        )
    if target_status == Order.Status.COMPLETED and order.status == Order.Status.PENDING_REVIEW:
        if not order.catalogue_product_id or not order.files.exists() or any(
            not source.replaced_by_admin or not source.final_file
            for source in order.files.all()
        ):
            _reject(
                "catalogue_layout_required",
                "In-house completion requires a shop-prepared layout for every catalogue file.",
                order,
                target_status,
            )
    if target_status == Order.Status.PRINTED_READY:
        latest = order.print_jobs.order_by("-created_at", "-pk").first()
        if latest is None:
            _reject(
                "print_jobs_incomplete",
                "At least one completed print job is required before this order is ready.",
                order,
                target_status,
            )
        current_jobs = order.print_jobs.filter(run_id=latest.run_id)
        if not current_jobs.exists() or current_jobs.exclude(status="completed").exists():
            _reject(
                "print_jobs_incomplete",
                "All print jobs in the current run must complete before this order is ready.",
                order,
                target_status,
            )
        if order.print_jobs.filter(
            status__in=("created", "submitted", "executed", "printing"),
        ).exists():
            _reject(
                "print_jobs_incomplete",
                "Wait for every active print job to finish before this order is ready.",
                order,
                target_status,
            )


def _apply_transition(
    order: Order,
    target_status: str,
    *,
    note: str,
    actor,
    request_id: str,
    audit_action: str,
    changes: dict | None,
) -> Order:
    old_status = order.status
    now = timezone.now()
    order.status = target_status
    if target_status == Order.Status.APPROVED_QUEUED and order.approved_at is None:
        order.approved_at = now
    if target_status == Order.Status.COMPLETED:
        order.completed_at = now
    if target_status in TERMINAL_STATUSES and order.pricing_locked_at is None:
        order.pricing_locked_at = now
    order.save(
        update_fields=[
            "status",
            "approved_at",
            "completed_at",
            "pricing_locked_at",
            "updated_at",
        ]
    )
    from apps.promotions.services import mark_order_promotion_redeemed, release_order_promotion

    if old_status == Order.Status.DRAFT and target_status in {
        Order.Status.AWAITING_PAYMENT,
        Order.Status.PENDING_REVIEW,
    }:
        mark_order_promotion_redeemed(order)
    if target_status in {Order.Status.CANCELLED, Order.Status.REJECTED}:
        release_order_promotion(order, reason=f"Order {target_status}.")
    OrderStatusHistory.objects.create(
        order=order,
        from_status=old_status,
        to_status=target_status,
        note=note,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )
    audit_changes = {
        "before": {"status": old_status},
        "after": {"status": target_status},
        **(changes or {}),
    }
    log_activity(
        actor,
        audit_action,
        object_type="order",
        object_repr=order.tracking_id,
        object_id=order.pk,
        detail=note,
        changes=audit_changes,
        request_id=request_id,
    )
    from .notifications import notify_staff_of_placement, notify_status_change

    notify_status_change(order, old_status, target_status, note)
    # Staff get told the moment the order first enters the pipeline. The helper
    # itself decides whether this transition counts as a placement, so every
    # entry point (customer checkout, free promo order, admin-created order)
    # alerts exactly once without duplicating the state-machine rules here.
    notify_staff_of_placement(order, old_status, target_status, note)
    emit_event(
        "order.transition",
        order_id=order.pk,
        from_status=old_status,
        to_status=target_status,
        actor_id=getattr(actor, "pk", None) if getattr(actor, "is_authenticated", False) else None,
        audit_action=audit_action,
        audit_request_id=request_id[:64] or None,
    )
    return order


def record_operational_audit(
    action: str,
    *,
    order: Order,
    actor,
    request_id: str,
    outcome: str,
    detail: str,
    changes: dict | None = None,
) -> None:
    """Append the final outcome of an operation without changing lifecycle state."""
    if outcome not in {"success", "failure", "partial_failure"}:
        raise ValueError("Unsupported lifecycle audit outcome.")
    log_activity(
        actor,
        action,
        object_type="order",
        object_repr=order.tracking_id,
        object_id=order.pk,
        detail=detail,
        changes=changes or {},
        outcome=outcome,
        request_id=request_id,
    )


def transition_order(
    order: Order | int,
    new_status: str,
    *,
    note: str = "",
    actor=None,
    request_id: str = "",
    audit_action: str = "order.transition",
    changes: dict | None = None,
    expected_status: str | None = None,
    record_same_status: bool = False,
) -> Order:
    """Validate and apply one status transition while holding the order row lock.

    ``record_same_status`` is reserved for operational events such as a reprint
    that legitimately keeps the current status but still needs history and an
    audit entry. Customer notifications already suppress same-status events.
    """
    order_id = order.pk if isinstance(order, Order) else order
    with transaction.atomic():
        locked = Order.all_objects.select_for_update().get(pk=order_id)
        if expected_status is not None and locked.status != expected_status:
            _reject(
                "invalid_transition",
                f"Order status changed from '{expected_status}' to '{locked.status}' before the action completed.",
                locked,
                new_status,
            )
        if locked.status == new_status:
            if not record_same_status:
                return locked
            if locked.deleted_at is not None:
                _reject("order_deleted", "Deleted orders cannot record operational events.", locked, new_status)
            if locked.status in TERMINAL_STATUSES:
                _reject(
                    "terminal_order",
                    "Completed, rejected, and cancelled orders must be reopened by an admin first.",
                    locked,
                    new_status,
                )
            return _apply_transition(
                locked,
                new_status,
                note=note,
                actor=actor,
                request_id=request_id,
                audit_action=audit_action,
                changes=changes,
            )
        _validate_target(locked, new_status)
        return _apply_transition(
            locked,
            new_status,
            note=note,
            actor=actor,
            request_id=request_id,
            audit_action=audit_action,
            changes=changes,
        )


def reopen_order(
    order: Order | int,
    *,
    actor,
    reason: str,
    request_id: str = "",
) -> Order:
    """Admin-only terminal-state reopening without altering payment state."""
    if not getattr(actor, "is_authenticated", False) or not actor.is_shop_admin:
        raise TransitionRejected("admin_required", "Only a shop admin can reopen an order.")
    reason = (reason or "").strip()
    if not reason:
        raise TransitionRejected("reason_required", "A reopen reason is required.")
    order_id = order.pk if isinstance(order, Order) else order
    with transaction.atomic():
        locked = Order.all_objects.select_for_update().get(pk=order_id)
        if locked.deleted_at is not None:
            _reject("order_deleted", "Deleted orders cannot be reopened.", locked, Order.Status.PENDING_REVIEW)
        if locked.status not in TERMINAL_STATUSES:
            _reject(
                "not_terminal",
                "Only completed, rejected, or cancelled orders can be reopened.",
                locked,
                Order.Status.PENDING_REVIEW,
            )
        return _apply_transition(
            locked,
            Order.Status.PENDING_REVIEW,
            note=f"Reopened by admin: {reason}",
            actor=actor,
            request_id=request_id,
            audit_action="order.reopen",
            changes={"reason": reason},
        )
