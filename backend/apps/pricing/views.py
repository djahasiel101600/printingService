from rest_framework import permissions, serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.activitylog.services import log_activity, model_snapshot

from .models import PriceRule, PricingSettings
from .serializers import PriceRuleSerializer


class IsShopAdmin(permissions.BasePermission):
    """Owner-level access: shop admin/superuser only.

    This guards configuration (pricing, printer credentials, staff accounts),
    not the order review queue — that is ``IsShopStaff``.
    """

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_shop_admin)


class IsShopStaff(permissions.BasePermission):
    """Order-review access: shop admins *and* approvers.

    Added with the approver role so a second person can approve submitted print
    orders without being able to change prices, credentials or staff.
    """

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.can_review_orders)


class PriceRuleViewSet(viewsets.ModelViewSet):
    queryset = PriceRule.objects.all()
    serializer_class = PriceRuleSerializer
    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]
    SNAPSHOT_FIELDS = (
        "media_size", "media_type", "color_mode", "print_quality",
        "price_per_page", "effective_date", "is_active",
    )

    def _audit_failure(self, exc, *, instance=None):
        request = self.request
        action = "update" if self.action == "partial_update" else self.action
        log_activity(
            request.user, f"pricing_rule.{action}", object_type="price_rule",
            object_id=instance.pk if instance else None,
            object_repr=str(instance) if instance else "New price rule",
            detail="Price rule validation failed.",
            changes={
                "before": model_snapshot(instance, self.SNAPSHOT_FIELDS) if instance else None,
                "errors": exc.detail,
            },
            outcome="failure", request_id=str(getattr(request, "request_id", "") or ""),
        )

    def handle_exception(self, exc):
        if isinstance(exc, serializers.ValidationError) and getattr(self.request.user, "is_shop_admin", False):
            instance = None
            pk = self.kwargs.get("pk")
            if pk:
                instance = self.queryset.filter(pk=pk).first()
            self._audit_failure(exc, instance=instance)
        return super().handle_exception(exc)

    def perform_create(self, serializer):
        rule = serializer.save()
        log_activity(
            self.request.user, "pricing_rule.create", object_type="price_rule",
            object_id=rule.pk, object_repr=str(rule),
            changes={"before": None, "after": model_snapshot(rule, self.SNAPSHOT_FIELDS)},
            request_id=str(getattr(self.request, "request_id", "") or ""),
        )

    def perform_update(self, serializer):
        before = model_snapshot(serializer.instance, self.SNAPSHOT_FIELDS)
        rule = serializer.save()
        log_activity(
            self.request.user, "pricing_rule.update", object_type="price_rule",
            object_id=rule.pk, object_repr=str(rule),
            changes={"before": before, "after": model_snapshot(rule, self.SNAPSHOT_FIELDS)},
            request_id=str(getattr(self.request, "request_id", "") or ""),
        )

    def perform_destroy(self, instance):
        before = model_snapshot(instance, self.SNAPSHOT_FIELDS)
        object_id = instance.pk
        object_repr = str(instance)
        instance.delete()
        log_activity(
            self.request.user, "pricing_rule.delete", object_type="price_rule",
            object_id=object_id, object_repr=object_repr,
            changes={"before": before, "after": None},
            request_id=str(getattr(self.request, "request_id", "") or ""),
        )

class PricingSettingsView(APIView):
    """Public read / admin-only write for the shop's global pricing knobs.

    Mirrors payments.PaymentSettingsView: quoting runs for guests (no auth),
    so GET is public; writes require a shop admin. Values live in the DB
    (PricingSettings, seeded from the legacy env vars by migration 0002) so
    the shop can edit them at runtime from the admin Pricing page.
    """

    permission_classes = [permissions.AllowAny]

    def get_permissions(self):
        if self.request.method == "PUT":
            return [permissions.IsAuthenticated(), IsShopAdmin()]
        return [permissions.AllowAny()]

    @staticmethod
    def _payload(knob: PricingSettings) -> dict:
        return {
            "duplex_discount_factor": knob.duplex_discount_factor,
            "min_partial_percent": knob.min_partial_percent,
            "fallback_price_per_side": knob.fallback_price_per_side,
            "fallback_price_per_side_peso": knob.fallback_price_per_side / 100,
            "updated_at": knob.updated_at,
        }

    def get(self, request):
        return Response(self._payload(PricingSettings.get_solo()))

    def put(self, request):
        knob = PricingSettings.get_solo()
        request_id = str(getattr(request, "request_id", "") or "")
        before = model_snapshot(knob, (
            "duplex_discount_factor", "min_partial_percent", "fallback_price_per_side",
        ))
        data = request.data
        updates = {}

        def reject(field, detail, code):
            log_activity(
                request.user, "pricing_settings.update", object_type="pricing_settings",
                object_id=knob.pk, object_repr="Pricing settings", detail=detail,
                changes={"before": before, "field": field, "error_code": code},
                outcome="failure", request_id=request_id,
            )
            return Response({field: detail}, status=400)

        if "duplex_discount_factor" in data:
            try:
                factor = float(data["duplex_discount_factor"])
            except (TypeError, ValueError):
                return reject("duplex_discount_factor", "Must be a number between 0.0 and 1.0.",
                              "invalid_number")
            if not 0.0 <= factor <= 1.0:
                return reject("duplex_discount_factor", "Must be between 0.0 and 1.0.",
                              "out_of_range")
            updates["duplex_discount_factor"] = factor

        if "min_partial_percent" in data:
            try:
                percent = int(data["min_partial_percent"])
            except (TypeError, ValueError):
                return reject("min_partial_percent", "Must be a whole number between 0 and 100.",
                              "invalid_number")
            if not 0 <= percent <= 100:
                return reject("min_partial_percent", "Must be between 0 and 100.", "out_of_range")
            updates["min_partial_percent"] = percent

        if "fallback_price_per_side" in data:
            try:
                price = int(data["fallback_price_per_side"])
            except (TypeError, ValueError):
                return reject("fallback_price_per_side",
                              "Must be a whole number of centavos (≥ 1).", "invalid_number")
            if price < 1:
                return reject("fallback_price_per_side", "Must be at least 1 centavo.", "out_of_range")
            updates["fallback_price_per_side"] = price

        for field, value in updates.items():
            setattr(knob, field, value)
        knob.save(update_fields=[*updates.keys(), "updated_at"])
        log_activity(
            request.user, "pricing_settings.update", object_type="pricing_settings",
            object_id=knob.pk, object_repr="Pricing settings",
            changes={"before": before, "after": model_snapshot(knob, before.keys())},
            request_id=request_id,
        )
        return Response(self._payload(knob))
