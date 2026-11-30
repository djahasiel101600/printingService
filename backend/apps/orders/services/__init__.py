from django.db import transaction
from django.utils import timezone

from apps.activitylog.services import log_activity, model_snapshot
from apps.printing.models import PrintJob
from apps.payments.models import Refund

from ..models import Order


class DeletionBlocked(Exception):
    def __init__(self, detail: str, code: str = "deletion_blocked"):
        super().__init__(detail)
        self.detail = detail
        self.code = code


def soft_delete_order(
    order: Order,
    *,
    actor,
    reason: str,
    override_reason: str = "",
    request_id: str = "",
) -> Order:
    """Lock, refund when necessary, and soft-delete one order."""
    reason = (reason or "").strip()
    override_reason = (override_reason or "").strip()
    if not reason:
        raise ValueError("A deletion reason is required.")

    blocked = None
    snapshot_fields = (
        "status", "subtotal", "amount_paid", "deleted_at", "deleted_by", "deletion_reason",
    )
    with transaction.atomic():
        locked = Order.all_objects.select_for_update().get(pk=order.pk)
        before = model_snapshot(locked, snapshot_fields)
        in_flight = locked.print_jobs.filter(status__in=[
            PrintJob.JobStatus.CREATED,
            PrintJob.JobStatus.SUBMITTED,
            PrintJob.JobStatus.EXECUTED,
            PrintJob.JobStatus.PRINTING,
        ])
        if in_flight.exists():
            raise DeletionBlocked(
                "This order still has jobs in the printer queue. Wait for them to finish before deleting it.",
                "print_job_in_flight",
            )

        from apps.payments.services import refund_order

        refund_order(locked, reason="deleted_by_shop", actor=actor, request_id=request_id)
        blocking_refunds = Refund.objects.filter(
            payment__order=locked,
            status__in=(
                Refund.Status.REQUESTED,
                Refund.Status.PROCESSING,
                Refund.Status.UNKNOWN,
                Refund.Status.FAILED,
            ),
        )
        if blocking_refunds.exists() and not override_reason:
            blocked = DeletionBlocked(
                "Refunds for this order are still pending or failed. Wait for reconciliation "
                "or provide an explicit override reason.",
                "refund_unresolved",
            )
        else:
            locked.deleted_at = timezone.now()
            locked.deleted_by = actor if getattr(actor, "is_authenticated", False) else None
            locked.deletion_reason = reason
            locked.save(update_fields=["deleted_at", "deleted_by", "deletion_reason", "updated_at"])
            log_activity(
                actor,
                "order.delete",
                object_type="order",
                object_repr=locked.tracking_id,
                object_id=locked.pk,
                detail=reason,
                changes={
                    "before": before,
                    "after": model_snapshot(locked, snapshot_fields),
                    "override_reason": override_reason,
                },
                request_id=request_id,
            )
    if blocked is not None:
        raise blocked
    return locked