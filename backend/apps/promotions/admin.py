from django.contrib import admin
from django.utils.html import format_html

from apps.common.criteria import humanize_rules

from .models import OrderPromotion, Promotion, PromotionCode, PromotionEvent, PromotionRedemption


@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "status", "benefit_type", "starts_at", "ends_at"]
    list_filter = ["status", "benefit_type", "requires_code", "requires_email_verified"]
    search_fields = ["name", "slug"]
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ["criteria_summary"]

    def criteria_summary(self, obj):
        hints = humanize_rules(obj.validation_criteria if obj else [])
        if not hints:
            return "No extra pre-order requirements for this promotion."
        lines = "\n".join(f"- {hint}" for hint in hints)
        return format_html("<pre style='white-space:pre-wrap;margin:0'>{}</pre>", lines)

    criteria_summary.short_description = "Validation criteria (read-only summary)"


@admin.register(PromotionCode)
class PromotionCodeAdmin(admin.ModelAdmin):
    list_display = ["code", "promotion", "is_active", "is_public", "max_redemptions", "redemption_count"]
    list_filter = ["is_active", "is_public", "promotion"]
    search_fields = ["code", "promotion__name"]


@admin.register(PromotionRedemption)
class PromotionRedemptionAdmin(admin.ModelAdmin):
    list_display = ["promotion", "order", "customer_email", "status", "discount_amount", "reserved_at"]
    list_filter = ["status", "promotion"]
    search_fields = ["order__tracking_id", "customer_email"]
    readonly_fields = [field.name for field in PromotionRedemption._meta.fields]


@admin.register(OrderPromotion)
class OrderPromotionAdmin(admin.ModelAdmin):
    list_display = ["order", "promotion", "discount_amount", "created_at"]
    search_fields = ["order__tracking_id", "name_snapshot"]
    readonly_fields = [field.name for field in OrderPromotion._meta.fields]


@admin.register(PromotionEvent)
class PromotionEventAdmin(admin.ModelAdmin):
    list_display = ["promotion", "event_type", "utm_source", "created_at"]
    list_filter = ["event_type", "promotion"]
    search_fields = ["promotion__name", "utm_campaign", "user__email"]
    readonly_fields = [field.name for field in PromotionEvent._meta.fields]
