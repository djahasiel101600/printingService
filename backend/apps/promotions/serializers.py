from rest_framework import serializers

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction

from apps.common.criteria import validate_validation_criteria

from .models import OrderPromotion, Promotion, PromotionCode, PromotionRedemption


class ValidationCriteriaMixin:
    """Shared ``validation_criteria`` payload validation for admin serializers."""

    def validate_validation_criteria(self, value):
        try:
            validate_validation_criteria(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return value


class PromotionCodeSerializer(serializers.ModelSerializer):
    redemption_count = serializers.IntegerField(read_only=True)
    # Declared explicitly so the model's `unique=True` validator is not attached: that
    # validator compares the *raw* input, while codes are stored normalised (upper-case,
    # no spaces), so it misses `welcome 20` vs `WELCOME20` and answers admins with
    # "promotion code with this code already exists.". ``validate_code`` below does the
    # same job against the normalised value, and the unique index stays the backstop.
    code = serializers.CharField(max_length=32)

    class Meta:
        model = PromotionCode
        fields = ["id", "promotion", "code", "is_active", "is_public", "max_redemptions", "redemption_count", "created_at"]
        read_only_fields = ["id", "promotion", "redemption_count", "created_at"]

    def validate_code(self, value):
        code = value.strip().upper().replace(" ", "")
        if not code:
            raise serializers.ValidationError("Enter a code.")
        queryset = PromotionCode.objects.filter(code=code)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("That code is already used by another offer.")
        return code


class PromotionSerializer(ValidationCriteriaMixin, serializers.ModelSerializer):
    """Admin view of a promotion.

    ``codes`` is the read side: the panel in the edit dialog renders it and manages
    each row through the dedicated code endpoints, which refuse to delete a code that
    has order history. ``new_codes`` is the write side and only ever *creates* rows,
    so a code-required offer can be launched in one save instead of having to be
    drafted, saved, reopened and filled in. Removal and toggling stay on the guarded
    endpoints; nothing here deletes a code.
    """

    is_live = serializers.SerializerMethodField()
    redemption_count = serializers.SerializerMethodField()
    budget_used = serializers.SerializerMethodField()
    remaining_budget = serializers.SerializerMethodField()
    codes = PromotionCodeSerializer(many=True, read_only=True)
    new_codes = PromotionCodeSerializer(many=True, required=False, write_only=True)

    class Meta:
        model = Promotion
        fields = [
            "id", "name", "slug", "description", "benefit_type", "value", "free_product",
            "free_quantity", "b1t1_quantity_threshold", "eligible_product", "eligible_category",
            "min_spend", "min_quantity",
            "starts_at", "ends_at", "status", "total_redemption_limit", "per_customer_limit",
            "budget_amount", "requires_code", "requires_email_verified", "is_featured",
            "landing_title", "landing_message", "banner_text", "terms_text", "cta_label",
            "validation_criteria",
            "is_live", "redemption_count", "budget_used", "remaining_budget", "codes", "new_codes",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "slug", "is_live", "redemption_count", "budget_used", "remaining_budget", "codes", "created_at", "updated_at"]

    def _write_codes(self, promotion, new_codes):
        """Create the codes queued on this request alongside their promotion."""
        for item in new_codes:
            PromotionCode.objects.create(promotion=promotion, **item)

    def validate_new_codes(self, value):
        """Reject a batch that repeats itself before it reaches the unique index.

        Each row is checked against the database on its own, so the same code typed
        twice in one save would pass validation and then raise an IntegrityError mid
        transaction, which the caller would only see as a generic 500.
        """
        seen = set()
        for item in value:
            code = item["code"]
            if code in seen:
                raise serializers.ValidationError(f"`{code}` is listed more than once.")
            seen.add(code)
        return value

    @transaction.atomic
    def create(self, validated_data):
        # `new_codes` is not a model field, so it has to leave the payload before the
        # promotion row is built. Both writes share one transaction.
        new_codes = validated_data.pop("new_codes", [])
        promotion = super().create(validated_data)
        self._write_codes(promotion, new_codes)
        return promotion

    @transaction.atomic
    def update(self, instance, validated_data):
        new_codes = validated_data.pop("new_codes", [])
        promotion = super().update(instance, validated_data)
        self._write_codes(promotion, new_codes)
        return promotion

    def get_is_live(self, obj) -> bool:
        return obj.is_live

    def get_redemption_count(self, obj) -> int:
        return obj.redemption_count

    def get_budget_used(self, obj) -> int:
        return obj.budget_used

    def get_remaining_budget(self, obj):
        return None if obj.budget_amount is None else max(0, obj.budget_amount - obj.budget_used)

    def validate(self, attrs):
        benefit = attrs.get("benefit_type", getattr(self.instance, "benefit_type", ""))
        value = attrs.get("value", getattr(self.instance, "value", 0))
        free_product = attrs.get("free_product", getattr(self.instance, "free_product", None))
        threshold = attrs.get(
            "b1t1_quantity_threshold", getattr(self.instance, "b1t1_quantity_threshold", 1),
        )
        if benefit == Promotion.BenefitType.PERCENTAGE and not 1 <= value <= 100:
            raise serializers.ValidationError({"value": "Percentage must be between 1 and 100."})
        if benefit == Promotion.BenefitType.FIXED_AMOUNT and value < 1:
            raise serializers.ValidationError({"value": "Enter a discount greater than zero."})
        if benefit == Promotion.BenefitType.FREE_PRODUCT and free_product is None:
            raise serializers.ValidationError({"free_product": "Choose the product given away by this offer."})
        if benefit == Promotion.BenefitType.BUY1TAKE1 and (threshold is None or threshold < 1):
            raise serializers.ValidationError(
                {"b1t1_quantity_threshold": "Buy 1 Take 1 needs a threshold of at least one piece."},
            )
        starts = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts and ends and ends <= starts:
            raise serializers.ValidationError({"ends_at": "The end must be after the start."})
        status = attrs.get("status", getattr(self.instance, "status", Promotion.Status.DRAFT))
        if status == Promotion.Status.ACTIVE and attrs.get("requires_code", getattr(self.instance, "requires_code", False)):
            promotion = self.instance
            has_code = promotion.codes.filter(is_active=True).exists() if promotion else False
            # A code created by this very request counts, so an admin can launch a
            # code-required offer in one save instead of draft -> add code -> activate.
            has_code = has_code or any(
                item.get("is_active", True) for item in attrs.get("new_codes", [])
            )
            if not has_code:
                raise serializers.ValidationError({"requires_code": "Add an active code before activating this offer."})
        return attrs


class PromotionPublicSerializer(serializers.ModelSerializer):
    is_live = serializers.SerializerMethodField()
    remaining = serializers.SerializerMethodField()
    public_codes = serializers.SerializerMethodField()

    class Meta:
        model = Promotion
        fields = [
            "id", "name", "slug", "description", "benefit_type", "value", "free_product",
            "free_quantity", "b1t1_quantity_threshold", "eligible_product", "eligible_category",
            "min_spend", "min_quantity",
            "starts_at", "ends_at", "requires_code", "requires_email_verified", "is_featured",
            "landing_title", "landing_message", "banner_text", "terms_text", "cta_label",
            "validation_criteria",
            "is_live", "remaining", "public_codes",
        ]
        read_only_fields = fields

    def get_is_live(self, obj) -> bool:
        return obj.is_live

    def get_public_codes(self, obj) -> list[str]:
        """Codes a visitor may redeem without being told one.

        Read off the prefetched ``codes`` relation (``.filter()`` would re-query per
        offer); anything the admin kept private stays out of the payload entirely.
        """
        return [code.code for code in obj.codes.all() if code.is_active and code.is_public]

    def get_remaining(self, obj):
        if obj.total_redemption_limit is None:
            return None
        return max(0, obj.total_redemption_limit - obj.redemption_count)


class OrderPromotionSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderPromotion
        fields = ["id", "promotion", "name_snapshot", "benefit_type_snapshot", "value_snapshot", "discount_amount", "snapshot", "created_at"]
        read_only_fields = fields


class PromotionRedemptionSerializer(serializers.ModelSerializer):
    order_tracking_id = serializers.CharField(source="order.tracking_id", read_only=True)

    class Meta:
        model = PromotionRedemption
        fields = [
            "id", "promotion", "code", "order", "order_tracking_id", "customer", "customer_email",
            "status", "discount_amount", "free_units", "reserved_budget_amount", "reserved_at", "redeemed_at",
            "released_at", "release_reason",
        ]
        read_only_fields = fields
