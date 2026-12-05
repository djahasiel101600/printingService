from rest_framework import serializers

from django.core.exceptions import ValidationError as DjangoValidationError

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

    class Meta:
        model = PromotionCode
        fields = ["id", "promotion", "code", "is_active", "max_redemptions", "redemption_count", "created_at"]
        read_only_fields = ["id", "promotion", "redemption_count", "created_at"]

    def validate_code(self, value):
        code = value.strip().upper().replace(" ", "")
        if not code:
            raise serializers.ValidationError("Enter a code.")
        queryset = PromotionCode.objects.filter(code=code)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("That code already exists.")
        return code


class PromotionSerializer(ValidationCriteriaMixin, serializers.ModelSerializer):
    is_live = serializers.SerializerMethodField()
    redemption_count = serializers.SerializerMethodField()
    budget_used = serializers.SerializerMethodField()
    remaining_budget = serializers.SerializerMethodField()
    codes = PromotionCodeSerializer(many=True, read_only=True)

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
            "is_live", "redemption_count", "budget_used", "remaining_budget", "codes",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "slug", "is_live", "redemption_count", "budget_used", "remaining_budget", "codes", "created_at", "updated_at"]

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
            codes = promotion.codes.filter(is_active=True) if promotion else PromotionCode.objects.none()
            if not codes.exists():
                raise serializers.ValidationError({"requires_code": "Add an active code before activating this offer."})
        return attrs


class PromotionPublicSerializer(serializers.ModelSerializer):
    is_live = serializers.SerializerMethodField()
    remaining = serializers.SerializerMethodField()

    class Meta:
        model = Promotion
        fields = [
            "id", "name", "slug", "description", "benefit_type", "value", "free_product",
            "free_quantity", "b1t1_quantity_threshold", "eligible_product", "eligible_category",
            "min_spend", "min_quantity",
            "starts_at", "ends_at", "requires_code", "requires_email_verified", "is_featured",
            "landing_title", "landing_message", "banner_text", "terms_text", "cta_label",
            "validation_criteria",
            "is_live", "remaining",
        ]
        read_only_fields = fields

    def get_is_live(self, obj) -> bool:
        return obj.is_live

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
