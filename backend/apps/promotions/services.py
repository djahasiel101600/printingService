from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from apps.orders.models import Order

from .models import OrderPromotion, Promotion, PromotionCode, PromotionEvent, PromotionRedemption


class PromotionError(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


@dataclass
class PromotionEvaluation:
    promotion: Promotion
    code: PromotionCode | None
    discount_amount: int
    budget_hold: int
    snapshot: dict

    def as_dict(self) -> dict:
        payload = {
            "id": self.promotion.pk,
            "slug": self.promotion.slug,
            "name": self.promotion.name,
            "benefit_type": self.promotion.benefit_type,
            "discount_amount": self.discount_amount,
            "discount_peso": self.discount_amount / 100,
            "code": self.code.code if self.code else "",
        }
        # Pieces handed away, so checkout can say "2 free" next to the discount.
        if self.promotion.benefit_type == Promotion.BenefitType.BUY1TAKE1:
            payload["free_units"] = int(self.snapshot.get("b1t1_free_units") or 0)
            payload["b1t1_quantity_threshold"] = max(1, self.promotion.b1t1_quantity_threshold or 1)
        elif self.promotion.benefit_type == Promotion.BenefitType.FREE_PRODUCT:
            payload["free_units"] = int(self.promotion.free_quantity or 0)
        return payload


def record_event(*, promotion, event_type, order=None, user=None, utm=None, metadata=None):
    utm = utm or {}
    return PromotionEvent.objects.create(
        promotion=promotion,
        order=order,
        user=user if getattr(user, "is_authenticated", False) else None,
        event_type=event_type,
        utm_source=str(utm.get("utm_source", ""))[:80],
        utm_medium=str(utm.get("utm_medium", ""))[:80],
        utm_campaign=str(utm.get("utm_campaign", ""))[:120],
        utm_content=str(utm.get("utm_content", ""))[:120],
        metadata=metadata or {},
    )


def _customer_email(user=None, supplied="") -> str:
    email = (supplied or getattr(user, "email", "") or "").strip().lower()
    return email


def _resolve(identifier, code_value: str, *, lock: bool, allow_inactive_code: bool = False):
    code_value = (code_value or "").strip().upper().replace(" ", "")
    promotion = None
    code = None
    if identifier not in (None, ""):
        queryset = Promotion.objects.all()
        if lock:
            queryset = queryset.select_for_update()
        if str(identifier).isdigit():
            promotion = queryset.filter(pk=int(identifier)).first()
        else:
            promotion = queryset.filter(slug=str(identifier)).first()
        if promotion is None:
            raise PromotionError("promotion_not_found", "This promotion could not be found.")
    if code_value:
        code_queryset = PromotionCode.objects.select_for_update() if lock else PromotionCode.objects.all()
        if not allow_inactive_code:
            code_queryset = code_queryset.filter(is_active=True)
        code = code_queryset.filter(code=code_value).first()
        if code is None:
            raise PromotionError("invalid_code", "That promotion code is not valid.")
        if promotion is not None and code.promotion_id != promotion.pk:
            raise PromotionError("invalid_code", "That code belongs to a different promotion.")
        promotion = code.promotion
    if promotion is None:
        raise PromotionError("promotion_required", "Choose a promotion or enter a valid code.")
    if lock:
        promotion = Promotion.objects.select_for_update().get(pk=promotion.pk)
    return promotion, code


def _active_redemptions(promotion: Promotion, *, order=None):
    rows = promotion.redemptions.filter(status__in=["reserved", "redeemed"])
    if order is not None:
        rows = rows.exclude(order=order)
    return rows


def _customer_scope(*, user=None, email: str = "") -> Q:
    """Redemptions belonging to this shopper: by account, or by the address they gave.

    A guest and a signed-in customer are the same person as far as an offer's limits
    go when both orders carry the same contact address, so identity matches the email
    case-insensitively and the account id alongside it.
    """
    identity = Q(customer_email__iexact=email) if email else Q(pk__in=[])
    if user is not None and getattr(user, "is_authenticated", False):
        identity |= Q(customer=user)
    return identity


def b1t1_free_units_used(promotion: Promotion, *, user=None, customer_email: str = "", order=None) -> int:
    """Free pieces this customer already earned from ``promotion`` and still keeps.

    A released claim drops out of the tally, so cancelling an order hands its free
    pieces back to the customer's budget.
    """
    rows = _active_redemptions(promotion, order=order).filter(
        _customer_scope(user=user, email=_customer_email(user, customer_email)),
    )
    return rows.aggregate(total=Sum("free_units"))["total"] or 0


def b1t1_free_unit_allowance(promotion: Promotion, *, user=None, customer_email: str = "", order=None):
    """Free pieces the customer may still earn, or ``None`` when the offer is unlimited.

    ``per_customer_limit`` is written in claims, but one Buy 1 Take 1 claim can hand
    out several pieces at once, so the same number doubles as the piece budget: a
    "1 per customer" offer gives one free piece in total, not one per order however
    many pieces the customer buys in it.
    """
    if not promotion.per_customer_limit:
        return None
    used = b1t1_free_units_used(
        promotion, user=user, customer_email=customer_email, order=order,
    )
    return max(0, int(promotion.per_customer_limit) - used)


def _b1t1_paid_quantity(*, order=None, paid_quantity=None):
    """Pieces the customer asked to buy, or ``None`` when nobody can say.

    The quote and order views know it directly, and a stored order keeps it in
    ``product_paid_quantity``. A caller holding only a finished basket gets ``None``
    and falls back to the basket's own half, which is how historical orders and raw
    quantity quotes are priced.
    """
    if paid_quantity is not None:
        try:
            return max(0, int(paid_quantity))
        except (TypeError, ValueError):
            return None
    stored = getattr(order, "product_paid_quantity", None) if order is not None else None
    return None if stored is None else max(0, int(stored))


def _b1t1_shortfall(threshold: int, pieces: int) -> PromotionError:
    """Raised when too few pieces were bought for even one free block."""
    missing = (threshold - pieces) if pieces < threshold else (threshold * 2 - pieces)
    return PromotionError(
        "quantity_not_eligible",
        f"Buy {threshold} to get {threshold} free — add {missing} more "
        f"{'piece' if missing == 1 else 'pieces'} to unlock the free ones.",
    )


def _budget_spent() -> PromotionError:
    """Raised when the customer's remaining free-piece allowance is already gone."""
    return PromotionError(
        "already_redeemed", "You have already used the free pieces this offer allows.",
    )


def _frozen_b1t1_bonus(order):
    """Gift already reserved on an existing claim, so re-checking cannot re-price it.

    An order that was confirmed already promised the customer a number of free
    pieces. Running the budget again during re-verification would shrink or grow
    that gift merely because the allowance or the product caps moved since.
    """
    if order is None:
        return None
    row = OrderPromotion.objects.filter(order=order).first()
    if row is None or row.benefit_type_snapshot != Promotion.BenefitType.BUY1TAKE1:
        return None
    units = (row.snapshot or {}).get("b1t1_free_units")
    return None if units is None else max(0, int(units))


def _product_for(*, order=None, product=None):
    if product is not None:
        return product
    if order is not None and order.catalogue_product_id:
        return order.catalogue_product
    return None


def _quantity_for(*, order=None, product_quantity=None):
    if product_quantity is not None:
        return int(product_quantity)
    return int(order.product_quantity or 0) if order is not None else 0


def _unit_price_centavos(order, product) -> int:
    """What the shop charges for one piece, preferring the order's snapshot."""
    if order is not None and order.product_unit_price_snapshot is not None:
        return int(order.product_unit_price_snapshot)
    return int(product.price) if product is not None else 0


def _gift_piece_centavos(promotion: Promotion, order, product) -> int:
    """Price of one gifted piece.

    Buy 1 Take 1 can point ``free_product`` at a different catalogue item, in which
    case that product's price is what gets subtracted. Every other quantity-based
    benefit gives away the very piece the customer ordered.
    """
    if (
        promotion.benefit_type == Promotion.BenefitType.BUY1TAKE1
        and promotion.free_product_id is not None
        and promotion.free_product is not None
    ):
        return int(promotion.free_product.price)
    return _unit_price_centavos(order, product)


def _gift_units(promotion: Promotion, quantity: int, *, b1t1_bonus=None) -> int:
    """Pieces the quantity-based benefits hand out for a basket of ``quantity``.

    For Buy 1 Take 1 ``quantity`` is the *delivered* count — the bought pieces plus
    the free ones the views add through :func:`resolve_b1t1_delivered_quantity` —
    so exactly half of the basket is given away. When the caller can say how many
    pieces were bought, ``b1t1_bonus`` is that gift and it wins: a spent
    per-customer budget or a product cap can leave fewer free pieces than the
    shape of the basket would suggest.
    """
    if promotion.benefit_type == Promotion.BenefitType.BUY1TAKE1:
        if b1t1_bonus is not None:
            return max(0, int(b1t1_bonus))
        return promotion.b1t1_free_units(quantity)
    return int(promotion.free_quantity or 0)


def _gift_centavos(promotion: Promotion, order, product, quantity: int, *, b1t1_bonus=None) -> int:
    return _gift_units(promotion, quantity, b1t1_bonus=b1t1_bonus) * _gift_piece_centavos(
        promotion, order, product,
    )


def _budget_hold(
    promotion: Promotion, order: Order, *, product=None, quantity: int | None = None,
    b1t1_bonus=None,
) -> int:
    if promotion.budget_amount is None:
        return 0
    if promotion.benefit_type == Promotion.BenefitType.PERCENTAGE:
        return promotion.budget_amount
    if promotion.benefit_type == Promotion.BenefitType.FIXED_AMOUNT:
        return min(promotion.value, promotion.budget_amount)
    product = _product_for(order=order, product=product)
    quantity = _quantity_for(order=order, product_quantity=quantity)
    return min(
        _gift_centavos(promotion, order, product, quantity, b1t1_bonus=b1t1_bonus),
        promotion.budget_amount,
    )


def _evaluate_locked(
    promotion: Promotion,
    code: PromotionCode | None,
    *,
    order=None,
    user=None,
    customer_email="",
    gross_subtotal: int | None,
    product=None,
    product_quantity=None,
    paid_quantity=None,
    existing=False,
) -> PromotionEvaluation:
    now = timezone.now()
    if not existing and not promotion.is_live:
        raise PromotionError("promotion_inactive", "This promotion is not currently active.")
    if promotion.requires_code and code is None:
        raise PromotionError("code_required", "Enter the promotion code to use this offer.")
    if code is not None and not code.is_active and not existing:
        raise PromotionError("invalid_code", "That promotion code is not active.")
    if promotion.requires_email_verified:
        if user is None or not getattr(user, "is_authenticated", False):
            raise PromotionError("verification_required", "Sign in with a verified email to use this offer.")
        if not getattr(user, "email_verified", False):
            raise PromotionError("verification_required", "Verify your email address before using this offer.")

    product = _product_for(order=order, product=product)
    quantity = _quantity_for(order=order, product_quantity=product_quantity)
    if promotion.eligible_product_id and (product is None or product.pk != promotion.eligible_product_id):
        raise PromotionError("product_not_eligible", "This offer is not valid for that product.")
    if promotion.eligible_category and (
        product is None or product.category.casefold() != promotion.eligible_category.casefold()
    ):
        raise PromotionError("product_not_eligible", "This offer is not valid for that product category.")
    if promotion.benefit_type == Promotion.BenefitType.FREE_PRODUCT:
        if product is None or promotion.free_product_id != product.pk:
            raise PromotionError("product_not_eligible", "This offer applies only to the featured free product.")
        if quantity < promotion.free_quantity:
            raise PromotionError("quantity_not_eligible", "Add the qualifying quantity to use this offer.")
    b1t1_bonus = None
    if promotion.benefit_type == Promotion.BenefitType.BUY1TAKE1:
        # The gift is a per-piece one, so it needs a catalogue piece to price.
        if product is None:
            raise PromotionError(
                "product_not_eligible", "This offer applies to catalogue products priced per piece.",
            )
        threshold = max(1, promotion.b1t1_quantity_threshold or 1)
        allowance = None
        # A claim that already exists keeps the gift it was reserved with, so
        # re-verification cannot re-price it as the allowance or the caps move.
        b1t1_bonus = _frozen_b1t1_bonus(order) if existing else None
        # An offer gifting a *different* product prices that product instead of
        # printing extras, so its basket was never grown to hold the gift.
        alternate = bool(promotion.free_product_id and promotion.free_product_id != product.pk)
        if alternate:
            if quantity < threshold * 2:
                raise _b1t1_shortfall(threshold, quantity)
            if b1t1_bonus is None:
                allowance = b1t1_free_unit_allowance(
                    promotion, user=user, customer_email=customer_email, order=order,
                )
                earned = promotion.b1t1_free_units(quantity)
                b1t1_bonus = earned if allowance is None else min(earned, allowance)
                if b1t1_bonus <= 0:
                    raise _budget_spent()
        else:
            paid = _b1t1_paid_quantity(order=order, paid_quantity=paid_quantity)
            if paid is None:
                # Nothing can be given away below one block, and only the delivered
                # basket is known, so half of that basket is the gift.
                if quantity < threshold * 2:
                    raise _b1t1_shortfall(threshold, quantity)
            else:
                if b1t1_bonus is None:
                    if promotion.b1t1_earned_free_units(paid) <= 0:
                        # Short of one block, counted in the number the customer typed.
                        raise _b1t1_shortfall(threshold, paid)
                    allowance = b1t1_free_unit_allowance(
                        promotion, user=user, customer_email=customer_email, order=order,
                    )
                    b1t1_bonus = promotion.b1t1_bonus_units(
                        paid, max_quantity=product.max_quantity, allowance=allowance,
                    )
                # A claim can never discount more pieces than the basket actually
                # holds, and never one the customer is paying for.
                b1t1_bonus = min(b1t1_bonus, max(0, quantity - paid))
                if b1t1_bonus <= 0:
                    if allowance == 0:
                        raise _budget_spent()
                    raise PromotionError(
                        "quantity_not_eligible",
                        "This product's maximum quantity leaves no room for the free pieces.",
                    )
    if promotion.min_quantity > 1 and quantity < promotion.min_quantity:
        raise PromotionError("quantity_not_eligible", "The order does not meet the minimum quantity.")
    if gross_subtotal is not None and gross_subtotal < promotion.min_spend:
        raise PromotionError("minimum_spend", "The order does not meet the minimum spend for this offer.")

    email = _customer_email(user, customer_email)
    if not existing:
        active = _active_redemptions(promotion, order=order)
        if promotion.total_redemption_limit is not None and active.count() >= promotion.total_redemption_limit:
            raise PromotionError("promotion_exhausted", "This promotion has reached its redemption limit.")
        identity = _customer_scope(user=user, email=email)
        if promotion.per_customer_limit and active.filter(identity).count() >= promotion.per_customer_limit:
            raise PromotionError("already_redeemed", "You have already used this promotion.")
        if code is not None and code.max_redemptions is not None:
            code_uses = code.redemptions.filter(status__in=["reserved", "redeemed"])
            if order is not None:
                code_uses = code_uses.exclude(order=order)
            if code_uses.count() >= code.max_redemptions:
                raise PromotionError("code_exhausted", "This code has reached its redemption limit.")

    if gross_subtotal is None:
        discount = 0
        hold = _budget_hold(promotion, order, product=product, quantity=quantity, b1t1_bonus=b1t1_bonus)
    else:
        gross_subtotal = max(0, int(gross_subtotal))
        if promotion.benefit_type == Promotion.BenefitType.PERCENTAGE:
            discount = (gross_subtotal * promotion.value + 50) // 100
        elif promotion.benefit_type == Promotion.BenefitType.FIXED_AMOUNT:
            discount = promotion.value
        else:
            discount = _gift_centavos(promotion, order, product, quantity, b1t1_bonus=b1t1_bonus)
        discount = min(discount, gross_subtotal)
        hold = discount

    if promotion.budget_amount is not None:
        used = _active_redemptions(promotion, order=order).aggregate(
            total=Sum("reserved_budget_amount"),
        )["total"] or 0
        if used + hold > promotion.budget_amount:
            raise PromotionError("budget_exhausted", "This promotion no longer has enough budget remaining.")

    snapshot = {
        "benefit_type": promotion.benefit_type,
        "value": promotion.value,
        "free_product_id": promotion.free_product_id,
        "free_quantity": promotion.free_quantity,
        "b1t1_quantity_threshold": promotion.b1t1_quantity_threshold,
        # Frozen so the historical quote line can still name how many pieces were free.
        "b1t1_free_units": (
            b1t1_bonus if b1t1_bonus is not None else promotion.b1t1_free_units(quantity)
        ),
        "eligible_product_id": promotion.eligible_product_id,
        "eligible_category": promotion.eligible_category,
        "min_spend": promotion.min_spend,
        "min_quantity": promotion.min_quantity,
        "requires_email_verified": promotion.requires_email_verified,
    }
    return PromotionEvaluation(promotion, code, discount, hold, snapshot)


def evaluate_promotion(
    *,
    identifier=None,
    code="",
    order=None,
    user=None,
    customer_email="",
    gross_subtotal=0,
    product=None,
    product_quantity=None,
    paid_quantity=None,
):
    if identifier in (None, "") and not code:
        return None
    promotion, code_obj = _resolve(identifier, code, lock=False)
    return _evaluate_locked(
        promotion,
        code_obj,
        order=order,
        user=user,
        customer_email=customer_email,
        gross_subtotal=gross_subtotal,
        product=product,
        product_quantity=product_quantity,
        paid_quantity=paid_quantity,
    )


def resolve_b1t1_delivered_quantity(
    *,
    identifier=None,
    code="",
    product=None,
    paid_quantity=None,
    user=None,
    customer_email="",
) -> int:
    """Pieces to produce and price for a customer who bought ``paid_quantity``.

    Buy 1 Take 1 is the one benefit that changes *how many pieces the order
    contains*: the gifted prints are added on top of what the customer asked for,
    so the quote grows to ``paid + free`` and the discount line subtracts exactly
    the free half. That keeps the price they pay equal to the quantity they typed
    while the shop visibly prints more. Every other benefit type, and a Buy 1 Take
    1 whose free item is a *different* catalogue product, leaves the quantity
    untouched.

    The bonus is only applied when a trial evaluation of the grown basket passes,
    so an order can never end up inflated for a discount the promotion cannot give
    (inactive, budget spent, code required). The customer's remaining free-piece
    budget is part of that answer, so a "1 per customer" offer grows by one piece
    however large the typed quantity is. Failures are deliberately silent here
    because ``evaluate_promotion`` runs next on the same input and reports them.

    This allowance is read without holding the promotion's row lock, unlike the one
    inside :func:`reserve_order_promotion`. Two orders placed at the same moment can
    therefore both grow their basket, and the reservation then rejects whichever one
    cannot be honoured instead of quietly discounting a piece nobody paid for.
    """
    try:
        paid = int(paid_quantity)
    except (TypeError, ValueError):
        return 0
    if product is None or paid <= 0 or (identifier in (None, "") and not code):
        return max(0, paid)
    try:
        promotion, code_obj = _resolve(identifier, code, lock=False)
    except PromotionError:
        return paid
    if promotion.benefit_type != Promotion.BenefitType.BUY1TAKE1:
        return paid
    if promotion.free_product_id and promotion.free_product_id != product.pk:
        return paid
    delivered = promotion.b1t1_delivered_quantity(
        paid,
        max_quantity=product.max_quantity,
        allowance=b1t1_free_unit_allowance(
            promotion, user=user, customer_email=customer_email,
        ),
    )
    if delivered <= paid:
        return paid
    try:
        _evaluate_locked(
            promotion,
            code_obj,
            user=user,
            customer_email=customer_email,
            gross_subtotal=delivered * int(product.price),
            product=product,
            product_quantity=delivered,
            paid_quantity=paid,
        )
    except PromotionError:
        return paid
    return delivered


def _write_snapshot(order: Order, evaluation: PromotionEvaluation):
    snapshot, _ = OrderPromotion.objects.update_or_create(
        order=order,
        defaults={
            "promotion": evaluation.promotion,
            "code": evaluation.code,
            "name_snapshot": evaluation.promotion.name,
            "benefit_type_snapshot": evaluation.promotion.benefit_type,
            "value_snapshot": evaluation.promotion.value,
            "discount_amount": evaluation.discount_amount,
            "snapshot": evaluation.snapshot,
        },
    )
    return snapshot


def reserve_order_promotion(order: Order, *, gross_subtotal: int | None = None):
    if order.promotion_request_id is None:
        return None
    with transaction.atomic():
        locked = Order.all_objects.select_for_update().get(pk=order.pk)
        redemption = PromotionRedemption.objects.filter(order=locked).first()
        if redemption is not None and redemption.status == PromotionRedemption.Status.RELEASED:
            raise PromotionError("redemption_released", "This promotion reservation is no longer available.")
        if redemption is not None and redemption.status == PromotionRedemption.Status.REDEEMED:
            return redemption
        code_value = locked.promotion_code_input
        if redemption is not None and redemption.code_id is not None:
            code_value = redemption.code.code
        promotion, code = _resolve(
            locked.promotion_request_id,
            code_value,
            lock=True,
            allow_inactive_code=redemption is not None,
        )
        evaluation = _evaluate_locked(
            promotion,
            code,
            order=locked,
            user=locked.user,
            customer_email=locked.contact_email,
            gross_subtotal=gross_subtotal,
            existing=redemption is not None,
        )
        gifted = int(evaluation.snapshot.get("b1t1_free_units") or 0)
        if redemption is None:
            redemption = PromotionRedemption.objects.create(
                promotion=promotion,
                code=code,
                order=locked,
                customer=locked.user,
                customer_email=_customer_email(locked.user, locked.contact_email),
                status=PromotionRedemption.Status.RESERVED,
                discount_amount=evaluation.discount_amount,
                free_units=gifted,
                reserved_budget_amount=evaluation.budget_hold,
            )
            record_event(
                promotion=promotion,
                event_type=PromotionEvent.EventType.RESERVED,
                order=locked,
                user=locked.user,
            )
        else:
            redemption.discount_amount = evaluation.discount_amount
            redemption.free_units = gifted
            redemption.reserved_budget_amount = max(
                redemption.reserved_budget_amount,
                evaluation.budget_hold,
            ) if evaluation.discount_amount else redemption.reserved_budget_amount
            redemption.save(update_fields=["discount_amount", "free_units", "reserved_budget_amount"])
        _write_snapshot(locked, evaluation)
        locked.refresh_from_db()
        return redemption


def finalize_order_promotion(order: Order, *, gross_subtotal: int):
    try:
        return reserve_order_promotion(order, gross_subtotal=gross_subtotal)
    except PromotionError:
        release_order_promotion(order, reason="Promotion could not be applied after file processing.")
        raise


def mark_order_promotion_redeemed(order: Order):
    redemption = PromotionRedemption.objects.filter(order=order).first()
    if redemption is None or redemption.status != PromotionRedemption.Status.RESERVED:
        return redemption
    with transaction.atomic():
        redemption = PromotionRedemption.objects.select_for_update().get(pk=redemption.pk)
        if redemption.status != PromotionRedemption.Status.RESERVED:
            return redemption
        redemption.status = PromotionRedemption.Status.REDEEMED
        redemption.redeemed_at = timezone.now()
        redemption.save(update_fields=["status", "redeemed_at"])
        record_event(
            promotion=redemption.promotion,
            event_type=PromotionEvent.EventType.REDEEMED,
            order=order,
            user=order.user,
        )
    return redemption


def release_order_promotion(order: Order, *, reason: str):
    redemption = PromotionRedemption.objects.filter(order=order).first()
    if redemption is None or redemption.status == PromotionRedemption.Status.RELEASED:
        return redemption
    with transaction.atomic():
        redemption = PromotionRedemption.objects.select_for_update().get(pk=redemption.pk)
        if redemption.status == PromotionRedemption.Status.RELEASED:
            return redemption
        redemption.status = PromotionRedemption.Status.RELEASED
        redemption.released_at = timezone.now()
        redemption.release_reason = reason[:255]
        redemption.save(update_fields=["status", "released_at", "release_reason"])
        record_event(
            promotion=redemption.promotion,
            event_type=PromotionEvent.EventType.RELEASED,
            order=order,
            user=order.user,
            metadata={"reason": redemption.release_reason},
        )
    return redemption


def _discount_line_kind(benefit_type: str) -> str:
    """Quote-line kind. Buy 1 Take 1 gets its own so the UI can name the gift."""
    return "buy1take1" if benefit_type == Promotion.BenefitType.BUY1TAKE1 else "promotion"


def b1t1_label(threshold, free_units) -> str:
    threshold = max(1, int(threshold or 1))
    return f"Buy {threshold} Take {threshold} — {int(free_units or 0)} free"


def _b1t1_line_fields(benefit_type: str, snapshot: dict, name: str) -> tuple[str, str]:
    """``(kind, label)`` for a discount line, shared by live and historical quotes."""
    kind = _discount_line_kind(benefit_type)
    if kind != "buy1take1":
        return kind, f"Promotion: {name}"
    return kind, b1t1_label(
        (snapshot or {}).get("b1t1_quantity_threshold"),
        (snapshot or {}).get("b1t1_free_units"),
    )


def apply_snapshotted_promotions(order: Order, gross_subtotal: int) -> tuple[int, list[dict]]:
    remaining = max(0, int(gross_subtotal))
    lines = []
    for snapshot in order.promotions.all():
        applied = min(snapshot.discount_amount, remaining)
        remaining -= applied
        kind, label = _b1t1_line_fields(
            snapshot.benefit_type_snapshot, snapshot.snapshot, snapshot.name_snapshot,
        )
        lines.append({
            "label": label,
            "kind": kind,
            "pages": None,
            "copies": None,
            "sides": None,
            "color_mode": None,
            "quantity": None,
            "unit_label": None,
            "product_id": None,
            "unit_price": -applied,
            "unit_price_peso": -applied / 100,
            "amount": -applied,
            "amount_peso": -applied / 100,
            "promotion_id": snapshot.promotion_id,
            "promotion_slug": snapshot.promotion.slug,
        })
    return gross_subtotal - remaining, lines


def promotion_line(evaluation: PromotionEvaluation) -> dict:
    amount = -evaluation.discount_amount
    kind, label = _b1t1_line_fields(
        evaluation.promotion.benefit_type,
        evaluation.snapshot,
        evaluation.promotion.name,
    )
    return {
        "label": label,
        "kind": kind,
        "pages": None,
        "copies": None,
        "sides": None,
        "color_mode": None,
        "quantity": None,
        "unit_label": None,
        "product_id": None,
        "unit_price": amount,
        "unit_price_peso": amount / 100,
        "amount": amount,
        "amount_peso": amount / 100,
        "promotion_id": evaluation.promotion.pk,
        "promotion_slug": evaluation.promotion.slug,
    }
