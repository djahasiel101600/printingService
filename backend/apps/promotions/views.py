from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.activitylog.services import log_activity
from apps.common.criteria import validate_validation_criteria
from apps.pricing.views import IsShopAdmin

from .models import Promotion, PromotionCode, PromotionEvent, PromotionRedemption
from .serializers import (
    PromotionCodeSerializer,
    PromotionPublicSerializer,
    PromotionRedemptionSerializer,
    PromotionSerializer,
)
from .services import PromotionError, record_event


class PromotionEventThrottle(AnonRateThrottle):
    rate = "60/min"
    scope = "promotion_event"


class ValidationCriteriaInputSerializer(serializers.Serializer):
    """``{"validation_criteria": [...]}`` body for the criteria sub-resource."""

    validation_criteria = serializers.ListField(child=serializers.DictField(), allow_empty=True)

    def validate_validation_criteria(self, value):
        try:
            validate_validation_criteria(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return value


class AdminPromotionCriteriaView(APIView):
    """Focused CRUD for a promotion's pre-order validation criteria.

    ``PUT`` replaces the whole rule list; an empty list clears it. The same
    field is also writable through the full ``AdminPromotionDetailView``.
    """

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request, pk):
        promotion = get_object_or_404(Promotion, pk=pk)
        return Response({"validation_criteria": promotion.validation_criteria})

    def put(self, request, pk):
        promotion = get_object_or_404(Promotion, pk=pk)
        payload = ValidationCriteriaInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        before = {"validation_criteria": promotion.validation_criteria}
        promotion.validation_criteria = payload.validated_data["validation_criteria"]
        promotion.save(update_fields=["validation_criteria", "updated_at"])
        log_activity(
            request.user, "promotion.criteria_update", object_type="promotion",
            object_repr=promotion.name, object_id=promotion.pk,
            detail=f"Set {len(promotion.validation_criteria)} validation criteria.",
            changes={"before": before, "after": {"validation_criteria": promotion.validation_criteria}},
            request_id=str(getattr(request, "request_id", "") or ""),
        )
        return Response({"validation_criteria": promotion.validation_criteria})


class ActivePromotionsView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        now = timezone.now()
        promotions = Promotion.objects.filter(status=Promotion.Status.ACTIVE).filter(
            Q(starts_at__isnull=True) | Q(starts_at__lte=now),
            Q(ends_at__isnull=True) | Q(ends_at__gt=now),
        ).prefetch_related("codes").order_by("-is_featured", "-created_at")
        return Response(PromotionPublicSerializer(promotions, many=True).data)


class PromotionDetailView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, slug):
        promotion = get_object_or_404(
            Promotion.objects.prefetch_related("codes"),
            slug=slug,
            status__in=[Promotion.Status.ACTIVE, Promotion.Status.PAUSED, Promotion.Status.ENDED],
        )
        return Response(PromotionPublicSerializer(promotion).data)


class PromotionEventView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PromotionEventThrottle]

    def post(self, request, slug):
        promotion = get_object_or_404(
            Promotion,
            slug=slug,
            status__in=[Promotion.Status.ACTIVE, Promotion.Status.PAUSED, Promotion.Status.ENDED],
        )
        if request.data.get("event_type", "view") != "view":
            return Response({"detail": "Only landing-page views may be recorded here."}, status=400)
        record_event(
            promotion=promotion,
            event_type=PromotionEvent.EventType.VIEW,
            user=request.user if request.user.is_authenticated else None,
            utm=request.data.get("utm") if isinstance(request.data.get("utm"), dict) else request.data,
        )
        return Response({"recorded": True}, status=201)


class AdminPromotionListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request):
        search = request.query_params.get("search", "").strip()
        promotions = Promotion.objects.prefetch_related("codes").all()
        if search:
            promotions = promotions.filter(Q(name__icontains=search) | Q(slug__icontains=search))
        return Response(PromotionSerializer(promotions, many=True).data)

    def post(self, request):
        serializer = PromotionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        promotion = serializer.save()
        log_activity(
            request.user,
            "promotion.create",
            object_type="promotion",
            object_repr=promotion.name,
            object_id=promotion.pk,
            changes={"after": PromotionSerializer(promotion).data},
            request_id=str(getattr(request, "request_id", "") or ""),
        )
        return Response(PromotionSerializer(promotion).data, status=201)


class AdminPromotionDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def _promotion(self, pk):
        return get_object_or_404(Promotion.objects.prefetch_related("codes"), pk=pk)

    def get(self, request, pk):
        return Response(PromotionSerializer(self._promotion(pk)).data)

    def patch(self, request, pk):
        promotion = self._promotion(pk)
        before = PromotionSerializer(promotion).data
        serializer = PromotionSerializer(promotion, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        promotion = serializer.save()
        log_activity(
            request.user,
            "promotion.update",
            object_type="promotion",
            object_repr=promotion.name,
            object_id=promotion.pk,
            changes={"before": before, "after": PromotionSerializer(promotion).data},
            request_id=str(getattr(request, "request_id", "") or ""),
        )
        return Response(PromotionSerializer(promotion).data)

    def delete(self, request, pk):
        promotion = self._promotion(pk)
        if promotion.redemptions.exists() or promotion.order_snapshots.exists():
            return Response(
                {"detail": "This promotion has order history. Mark it ended instead of deleting it."},
                status=409,
            )
        promotion.delete()
        log_activity(
            request.user,
            "promotion.delete",
            object_type="promotion",
            object_repr=promotion.name,
            object_id=pk,
            request_id=str(getattr(request, "request_id", "") or ""),
        )
        return Response(status=204)


class AdminPromotionCodeListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request, promotion_pk):
        promotion = get_object_or_404(Promotion, pk=promotion_pk)
        return Response(PromotionCodeSerializer(promotion.codes.all(), many=True).data)

    def post(self, request, promotion_pk):
        promotion = get_object_or_404(Promotion, pk=promotion_pk)
        serializer = PromotionCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.save(promotion=promotion)
        return Response(PromotionCodeSerializer(code).data, status=201)


class AdminPromotionCodeDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def _code(self, pk):
        return get_object_or_404(PromotionCode, pk=pk)

    def patch(self, request, pk):
        code = self._code(pk)
        serializer = PromotionCodeSerializer(code, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return Response(PromotionCodeSerializer(serializer.save()).data)

    def delete(self, request, pk):
        code = self._code(pk)
        if code.redemptions.exists() or code.order_snapshots.exists():
            return Response({"detail": "This code has order history and cannot be deleted."}, status=409)
        code.delete()
        return Response(status=204)


class AdminPromotionRedemptionsView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request):
        rows = PromotionRedemption.objects.select_related("promotion", "order", "customer").all()
        promotion_id = request.query_params.get("promotion")
        if promotion_id:
            rows = rows.filter(promotion_id=promotion_id)
        redemption_status = request.query_params.get("status")
        if redemption_status:
            rows = rows.filter(status=redemption_status)
        search = request.query_params.get("search", "").strip()
        if search:
            rows = rows.filter(Q(order__tracking_id__icontains=search) | Q(customer_email__icontains=search))
        return Response(PromotionRedemptionSerializer(rows[:500], many=True).data)
