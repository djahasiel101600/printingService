"""Keep analysis, itemised quote lines and the order subtotal in sync."""
import logging

from django.db import transaction

from apps.catalogue.services import product_quote
from apps.orders.models import Order
from apps.pricing.quotation import compute_quote, line_quote_data
from apps.promotions.services import apply_snapshotted_promotions

from .color_analysis import effective_page_modes, ensure_order_file_analysis

log = logging.getLogger(__name__)

PRICING_EDITABLE_STATUSES = {
    Order.Status.DRAFT,
    Order.Status.AWAITING_PAYMENT,
    Order.Status.PENDING_REVIEW,
    Order.Status.REVISION_REQUESTED,
}

PAID_REPLACEMENT_STATUSES = {
    Order.Status.PENDING_REVIEW,
    Order.Status.REVISION_REQUESTED,
    Order.Status.ON_HOLD,
    Order.Status.PRINT_CANCELLED,
}


class PricingLocked(ValueError):
    """A mutation would change the price of a paid or locked order."""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _assert_pricing_editable(order: Order) -> None:
    if order.deleted_at is not None:
        raise PricingLocked("order_deleted", "Deleted orders cannot be repriced.")
    if order.pricing_locked_at is not None or order.amount_paid > 0:
        raise PricingLocked(
            "pricing_locked",
            "This order has been paid. Use an audited financial adjustment instead of repricing it.",
        )
    if order.status not in PRICING_EDITABLE_STATUSES:
        raise PricingLocked(
            "status_not_editable",
            "This order's status no longer allows price-affecting changes.",
        )


def lock_pricing_order(order: Order) -> Order:
    """Lock and validate an order before a price-affecting mutation.

    Callers must keep the surrounding ``transaction.atomic()`` open until both
    the mutation and ``reprice_order()`` have completed.
    """
    locked = Order.all_objects.select_for_update().get(pk=order.pk)
    _assert_pricing_editable(locked)
    return locked


def lock_file_replacement_order(order: Order) -> Order:
    """Lock an order for conversion/replacement without bypassing price locks.

    Paid orders may replace an unprintable source only before a new printer run
    and only when the replacement leaves the subtotal unchanged. The caller must
    verify that with ``quote_after_file_replacement`` before writing any files.
    """
    locked = Order.all_objects.select_for_update().get(pk=order.pk)
    if locked.deleted_at is not None:
        raise PricingLocked("order_deleted", "Deleted orders cannot change files.")
    if locked.pricing_locked_at is None and locked.amount_paid == 0:
        _assert_pricing_editable(locked)
        return locked
    if locked.status not in PAID_REPLACEMENT_STATUSES:
        raise PricingLocked(
            "status_not_editable",
            "This order's status no longer allows source-file replacement.",
        )
    if locked.print_jobs.filter(
        status__in=("created", "submitted", "executed", "printing"),
    ).exists():
        raise PricingLocked(
            "print_job_in_flight",
            "Wait for active print jobs before replacing the source file.",
        )
    return locked


def lock_paid_file_replacement_order(order: Order) -> Order:
    """Lock an order for a non-price-changing paid file or spec correction."""
    locked = Order.all_objects.select_for_update().get(pk=order.pk)
    if locked.deleted_at is not None:
        raise PricingLocked("order_deleted", "Deleted orders cannot change files.")
    if locked.pricing_locked_at is not None or locked.amount_paid > 0:
        if locked.status not in PAID_REPLACEMENT_STATUSES:
            raise PricingLocked(
                "status_not_editable",
                "This order's status no longer allows paid file or specification corrections.",
            )
        if locked.print_jobs.filter(
            status__in=("created", "submitted", "executed", "printing"),
        ).exists():
            raise PricingLocked(
                "print_job_in_flight",
                "Wait for active print jobs before changing a paid file or specification.",
            )
        return locked
    _assert_pricing_editable(locked)
    return locked


def quote_after_file_replacement(order: Order, order_file, *, page_count: int, analysis: dict):
    """Compute the prospective quote for a same-price source conversion."""
    if order.catalogue_product_id:
        return _calculate_quote(order, force_analysis=False)

    specs = []
    replacement_analysis = analysis or {}
    replacement_pages = replacement_analysis.get("pages") or []
    detected_replacement_modes = {
        int(entry["page"]): entry.get("mode", "color")
        for entry in replacement_pages
        if isinstance(entry, dict) and entry.get("page") is not None
    }
    for current in order.files.all():
        spec = getattr(current, "specification", None)
        selected_count = current.selected_page_count
        page_modes = [mode for _, mode in effective_page_modes(current, spec)]
        if current.pk == order_file.pk:
            selected_count = page_count
            page_modes = [
                detected_replacement_modes.get(page) or "color"
                for page in range(1, page_count + 1)
            ]
        specs.append({
            "label": current.file_name,
            "page_count": selected_count,
            "media_size": spec.media_size if spec else "ps_a4",
            "media_type": spec.media_type if spec else "pt_plainpaper",
            "color_mode": spec.color_mode if spec else "mono",
            "print_quality": spec.print_quality if spec else "normal",
            "sides": spec.sides if spec else "none",
            "copies": spec.copies if spec else 1,
            "page_modes": page_modes,
        })
    return compute_quote(specs)


def _calculate_quote(order: Order, *, force_analysis: bool):
    if order.catalogue_product_id:
        required = (
            order.product_name_snapshot, order.product_unit_price_snapshot,
            order.product_unit_label_snapshot, order.product_quantity,
            order.product_min_quantity_snapshot,
        )
        if any(value is None for value in required) or not order.product_name_snapshot:
            raise ValueError("Catalogue order is missing its pricing snapshot.")
        if order.product_quantity < order.product_min_quantity_snapshot:
            raise ValueError("Catalogue order quantity is below its snapshotted minimum.")
        if (order.product_max_quantity_snapshot is not None
                and order.product_quantity > order.product_max_quantity_snapshot):
            raise ValueError("Catalogue order quantity exceeds its snapshotted maximum.")
        return product_quote(
            name=order.product_name_snapshot,
            unit_price=order.product_unit_price_snapshot,
            unit_label=order.product_unit_label_snapshot,
            quantity=order.product_quantity,
            product_id=order.catalogue_product_id,
        )

    for order_file in order.files.all():
        try:
            ensure_order_file_analysis(order_file, force=force_analysis)
        except Exception as exc:  # noqa: BLE001 - quoting must remain available
            log.warning(
                "Could not analyse '%s' of order %s for repricing: %s",
                order_file.file_name, order.tracking_id, exc, exc_info=True,
            )
            # effective_page_modes() conservatively treats missing analysis as
            # color in Auto mode, so the customer is never undercharged.
    return compute_quote(order.quote_specs())


def recalculate_locked_quote(order: Order):
    """Recalculate metadata while refusing to persist a changed paid subtotal."""
    quote = _calculate_quote(order, force_analysis=False)
    if quote.subtotal != order.gross_subtotal:
        raise PricingLocked(
            "pricing_locked",
            "This change alters the paid order's price. Use an audited financial adjustment instead.",
        )
    _, promotion_lines = apply_snapshotted_promotions(order, quote.subtotal)
    order.quote_breakdown = [line_quote_data(line) for line in quote.lines] + promotion_lines
    order.save(update_fields=["quote_breakdown", "updated_at"])
    return quote


def reprice_order(order: Order, *, force_analysis: bool = False):
    """Recalculate and persist an editable order's quote under its row lock."""
    with transaction.atomic():
        locked = lock_pricing_order(order)
        quote = _calculate_quote(locked, force_analysis=force_analysis)
        discount, promotion_lines = apply_snapshotted_promotions(locked, quote.subtotal)
        locked.gross_subtotal = quote.subtotal
        locked.discount_total = discount
        locked.subtotal = quote.subtotal - discount
        locked.quote_breakdown = [line_quote_data(line) for line in quote.lines] + promotion_lines
        locked.save(update_fields=[
            "gross_subtotal", "discount_total", "subtotal", "quote_breakdown", "updated_at",
        ])
        order.gross_subtotal = locked.gross_subtotal
        order.discount_total = locked.discount_total
        order.subtotal = locked.subtotal
        order.quote_breakdown = locked.quote_breakdown
        order.updated_at = locked.updated_at
        return quote
