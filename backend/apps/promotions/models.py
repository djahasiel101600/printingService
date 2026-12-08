from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.text import slugify

from apps.common.criteria import validate_validation_criteria


class Promotion(models.Model):
    class BenefitType(models.TextChoices):
        PERCENTAGE = "percentage", "Percentage discount"
        FIXED_AMOUNT = "fixed_amount", "Fixed amount discount"
        FREE_PRODUCT = "free_product", "Free catalogue product"
        BUY1TAKE1 = "buy1take1", "Buy 1 Take 1"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"
        ENDED = "ended", "Ended"

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, editable=False)
    description = models.TextField(blank=True)
    benefit_type = models.CharField(max_length=20, choices=BenefitType.choices)
    value = models.PositiveIntegerField(
        default=0,
        help_text="Percentage points or discount centavos, depending on benefit type.",
    )
    free_product = models.ForeignKey(
        "catalogue.Product", null=True, blank=True, on_delete=models.PROTECT,
        related_name="free_product_promotions",
    )
    free_quantity = models.PositiveSmallIntegerField(default=1)
    b1t1_quantity_threshold = models.PositiveSmallIntegerField(
        default=1,
        help_text=(
            "Buy 1 Take 1 only: how many pieces a customer buys to earn the same number "
            "free (1 = buy one, get one free). The free pieces are added on top of the "
            "ordered quantity, so the shop prints them and the customer pays for what "
            "they asked for."
        ),
    )
    eligible_product = models.ForeignKey(
        "catalogue.Product", null=True, blank=True, on_delete=models.PROTECT,
        related_name="eligible_promotions",
    )
    eligible_category = models.CharField(max_length=80, blank=True)
    min_spend = models.PositiveIntegerField(default=0, help_text="Centavos before discount.")
    min_quantity = models.PositiveSmallIntegerField(default=1)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    total_redemption_limit = models.PositiveIntegerField(null=True, blank=True)
    per_customer_limit = models.PositiveIntegerField(
        default=1,
        help_text=(
            "Orders one customer may claim for this offer; 0 means unlimited. For Buy 1 "
            "Take 1 it also caps the free pieces themselves, so a limit of 2 gives away "
            "at most 2 pieces however many the customer buys in one order or several."
        ),
    )
    budget_amount = models.PositiveIntegerField(null=True, blank=True, help_text="Centavos.")
    requires_code = models.BooleanField(default=False)
    requires_email_verified = models.BooleanField(default=False)
    is_featured = models.BooleanField(default=False)
    landing_title = models.CharField(max_length=160, blank=True)
    landing_message = models.TextField(blank=True)
    banner_text = models.CharField(max_length=180, blank=True)
    terms_text = models.TextField(blank=True)
    cta_label = models.CharField(max_length=60, default="Claim this offer")
    validation_criteria = models.JSONField(
        default=list,
        blank=True,
        validators=[validate_validation_criteria],
        help_text=(
            "Extra pre-order rules applied when this promotion is used, merged with the "
            "product's own rules (strictest bound wins). An empty list adds no requirements."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_featured", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(benefit_type="percentage") | Q(value__gte=1, value__lte=100),
                name="promotion_percentage_range",
            ),
            models.CheckConstraint(
                condition=~Q(benefit_type="fixed_amount") | Q(value__gte=1),
                name="promotion_fixed_amount_positive",
            ),
            models.CheckConstraint(
                condition=~Q(benefit_type="buy1take1") | Q(b1t1_quantity_threshold__gte=1),
                name="promotion_b1t1_threshold_positive",
            ),
            models.CheckConstraint(
                condition=Q(ends_at__isnull=True) | Q(starts_at__isnull=True) | Q(ends_at__gt=models.F("starts_at")),
                name="promotion_schedule_ordered",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:120] or "offer"
            candidate = base
            suffix = 2
            while Promotion.objects.filter(slug=candidate).exists():
                candidate = f"{base}-{suffix}"
                suffix += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    def b1t1_earned_free_units(self, paid_quantity: int) -> int:
        """Extra pieces a buyer earns for *buying* ``paid_quantity`` pieces.

        This is the advertised reading of Buy 1 Take 1: order one ID picture and a
        second one is printed for free, order four and four more come along. Only
        whole blocks of ``threshold`` bought pieces count, so a Buy 2 Take 2 offer
        gives nothing away on a single-piece order and two free ones on two.
        """
        if self.benefit_type != self.BenefitType.BUY1TAKE1:
            return 0
        threshold = max(1, self.b1t1_quantity_threshold or 1)
        paid = max(0, int(paid_quantity))
        return (paid // threshold) * threshold

    def b1t1_bonus_units(self, paid_quantity: int, *, max_quantity=None, allowance=None) -> int:
        """Gifted pieces an order actually gets, after every cap that applies.

        ``allowance`` is the free-unit budget left to that customer. It bounds the
        giveaway on its own, independently of how many pieces they bought, so a
        "1 per customer" offer cannot be turned into five free prints by typing a
        larger quantity. Passing ``None`` leaves the offer uncapped.
        """
        paid = max(0, int(paid_quantity))
        bonus = self.b1t1_earned_free_units(paid)
        if allowance is not None:
            bonus = min(bonus, max(0, int(allowance)))
        if max_quantity is not None:
            bonus = max(0, min(bonus, int(max_quantity) - paid))
        return max(0, bonus)

    def b1t1_delivered_quantity(self, paid_quantity: int, *, max_quantity=None, allowance=None) -> int:
        """Pieces the shop must produce for ``paid_quantity`` bought ones.

        ``max_quantity`` clamps the giveaway so a product's own upper bound still
        holds once the free pieces are added, and ``allowance`` clamps it to what
        the customer has left; neither ever removes a piece they paid for.
        """
        paid = max(0, int(paid_quantity))
        return paid + self.b1t1_bonus_units(paid, max_quantity=max_quantity, allowance=allowance)

    def b1t1_free_units(self, quantity: int) -> int:
        """Free pieces inside a delivered basket of ``quantity`` pieces.

        A block is ``threshold`` bought pieces plus ``threshold`` free ones, so the
        gifted share of any basket is always half of it: the discount can never make
        an order free, whatever the customer typed into the quantity field. Orders
        that hold no complete block return 0, which is also what makes them
        ineligible. Bought pieces convert to this delivered quantity in
        :meth:`b1t1_delivered_quantity`.
        """
        if self.benefit_type != self.BenefitType.BUY1TAKE1:
            return 0
        threshold = max(1, self.b1t1_quantity_threshold or 1)
        return (max(0, int(quantity)) // (threshold * 2)) * threshold

    @property
    def is_live(self) -> bool:
        now = timezone.now()
        return (
            self.status == self.Status.ACTIVE
            and (self.starts_at is None or self.starts_at <= now)
            and (self.ends_at is None or now < self.ends_at)
        )

    @property
    def redemption_count(self) -> int:
        return self.redemptions.filter(status__in=["reserved", "redeemed"]).count()

    @property
    def budget_used(self) -> int:
        return self.redemptions.filter(status__in=["reserved", "redeemed"]).aggregate(
            total=Sum("reserved_budget_amount"),
        )["total"] or 0


class PromotionCode(models.Model):
    promotion = models.ForeignKey(Promotion, on_delete=models.CASCADE, related_name="codes")
    code = models.CharField(max_length=32, unique=True)
    is_active = models.BooleanField(default=True)
    is_public = models.BooleanField(
        default=True,
        help_text=(
            "Shown on the offer landing page and carried into checkout so the customer can "
            "redeem it without being told. Untick for codes handed out privately: they stay "
            "redeemable but are never listed for visitors."
        ),
    )
    max_redemptions = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper().replace(" ", "")
        super().save(*args, **kwargs)

    @property
    def redemption_count(self) -> int:
        return self.redemptions.filter(status__in=["reserved", "redeemed"]).count()


class PromotionRedemption(models.Model):
    class Status(models.TextChoices):
        RESERVED = "reserved", "Reserved"
        REDEEMED = "redeemed", "Redeemed"
        RELEASED = "released", "Released"

    promotion = models.ForeignKey(Promotion, on_delete=models.PROTECT, related_name="redemptions")
    code = models.ForeignKey(
        PromotionCode, null=True, blank=True, on_delete=models.SET_NULL, related_name="redemptions",
    )
    order = models.OneToOneField("orders.Order", on_delete=models.PROTECT, related_name="promotion_redemption")
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="promotion_redemptions",
    )
    customer_email = models.EmailField(blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RESERVED)
    discount_amount = models.PositiveIntegerField(default=0)
    # Pieces handed away by this claim. The per-customer Buy 1 Take 1 budget is spent
    # in pieces, not in orders, so the number has to survive on the row that carries
    # the status: releasing a claim has to give the very same pieces back.
    free_units = models.PositiveIntegerField(default=0)
    reserved_budget_amount = models.PositiveIntegerField(default=0)
    reserved_at = models.DateTimeField(default=timezone.now)
    redeemed_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    release_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-reserved_at"]
        indexes = [
            models.Index(fields=["promotion", "status"], name="promo_redemption_status_idx"),
            models.Index(fields=["customer_email", "promotion"], name="promo_customer_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.promotion.slug} / {self.order.tracking_id} / {self.status}"


class OrderPromotion(models.Model):
    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="promotions")
    promotion = models.ForeignKey(Promotion, on_delete=models.PROTECT, related_name="order_snapshots")
    code = models.ForeignKey(
        PromotionCode, null=True, blank=True, on_delete=models.SET_NULL, related_name="order_snapshots",
    )
    name_snapshot = models.CharField(max_length=120)
    benefit_type_snapshot = models.CharField(max_length=20)
    value_snapshot = models.PositiveIntegerField(default=0)
    discount_amount = models.PositiveIntegerField(default=0)
    snapshot = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["order"], name="order_promotion_one_per_order")]

    def __str__(self) -> str:
        return f"{self.name_snapshot} / {self.order.tracking_id}"


class PromotionEvent(models.Model):
    class EventType(models.TextChoices):
        VIEW = "view", "Landing page view"
        SIGNUP = "signup", "Signup"
        ORDER = "order", "Order"
        RESERVED = "reserved", "Redemption reserved"
        REDEEMED = "redeemed", "Redemption redeemed"
        RELEASED = "released", "Redemption released"
        REJECTED = "rejected", "Redemption rejected"

    promotion = models.ForeignKey(
        Promotion, null=True, blank=True, on_delete=models.SET_NULL, related_name="events",
    )
    order = models.ForeignKey(
        "orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="promotion_events",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="promotion_events",
    )
    event_type = models.CharField(max_length=16, choices=EventType.choices)
    utm_source = models.CharField(max_length=80, blank=True)
    utm_medium = models.CharField(max_length=80, blank=True)
    utm_campaign = models.CharField(max_length=120, blank=True)
    utm_content = models.CharField(max_length=120, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["promotion", "event_type"], name="promo_event_type_idx"),
        ]
