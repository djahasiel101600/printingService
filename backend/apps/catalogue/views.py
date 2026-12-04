from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from rest_framework import filters, generics, mixins, permissions, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.activitylog.services import log_activity, model_snapshot
from apps.common.criteria import validate_validation_criteria
from apps.pricing.views import IsShopAdmin

from .models import Product
from .serializers import ProductSerializer


class ValidationCriteriaInputSerializer(serializers.Serializer):
    """``{"validation_criteria": [...]}`` body for the criteria sub-resource."""

    validation_criteria = serializers.ListField(child=serializers.DictField(), allow_empty=True)

    def validate_validation_criteria(self, value):
        try:
            validate_validation_criteria(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return value


class PublicProductQuerysetMixin:
    def get_queryset(self):
        queryset = Product.objects.filter(is_active=True)
        search = self.request.query_params.get("search", "").strip()
        category = self.request.query_params.get("category", "").strip()
        featured = self.request.query_params.get("featured")
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(description__icontains=search) | Q(category__icontains=search)
            )
        if category:
            queryset = queryset.filter(category__iexact=category)
        if featured is not None:
            queryset = queryset.filter(is_featured=featured.lower() in {"1", "true", "yes"})
        return queryset


class PublicProductListView(PublicProductQuerysetMixin, generics.ListAPIView):
    serializer_class = ProductSerializer
    permission_classes = [permissions.AllowAny]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["display_order", "name", "price"]
    ordering = ["display_order", "name", "id"]


class PublicProductDetailView(PublicProductQuerysetMixin, generics.RetrieveAPIView):
    serializer_class = ProductSerializer
    permission_classes = [permissions.AllowAny]
    lookup_field = "slug"


class AdminProductViewSet(mixins.CreateModelMixin, mixins.ListModelMixin,
                          mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                          mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "description", "category"]
    ordering_fields = ["display_order", "name", "price", "updated_at"]
    ordering = ["display_order", "name", "id"]
    SNAPSHOT_FIELDS = (
        "name", "slug", "description", "category", "price", "unit_label",
        "min_quantity", "max_quantity", "is_active", "is_featured",
        "display_order", "default_spec", "validation_criteria", "instructions",
        "cover_image",
    )

    def _audit_failure(self, exc, *, instance=None):
        action = "update" if self.action == "partial_update" else self.action
        log_activity(
            self.request.user, f"catalogue.product.{action}", object_type="catalogue_product",
            object_id=instance.pk if instance else None,
            object_repr=instance.name if instance else "New catalogue product",
            detail="Catalogue product validation failed.",
            changes={
                "before": model_snapshot(instance, self.SNAPSHOT_FIELDS) if instance else None,
                "errors": exc.detail,
            },
            outcome="failure", request_id=str(getattr(self.request, "request_id", "") or ""),
        )

    def handle_exception(self, exc):
        if isinstance(exc, serializers.ValidationError) and getattr(self.request.user, "is_shop_admin", False):
            instance = None
            pk = self.kwargs.get("pk")
            if pk:
                instance = self.queryset.filter(pk=pk).first()
            self._audit_failure(exc, instance=instance)
        return super().handle_exception(exc)

    def get_queryset(self):
        queryset = super().get_queryset()
        category = self.request.query_params.get("category", "").strip()
        active = self.request.query_params.get("is_active")
        status = self.request.query_params.get("status", "").strip().lower()
        if category:
            queryset = queryset.filter(category__iexact=category)
        if status in {"active", "archived"}:
            queryset = queryset.filter(is_active=status == "active")
        if active is not None:
            queryset = queryset.filter(is_active=active.lower() in {"1", "true", "yes"})
        return queryset

    def perform_create(self, serializer):
        product = serializer.save()
        log_activity(
            self.request.user, "catalogue.product.create", object_type="catalogue_product",
            object_repr=product.name, object_id=product.pk,
            detail=f"Price {product.price / 100:.2f} PHP/{product.unit_label}."
                   + (" Cover image uploaded." if product.cover_image else ""),
            changes={"before": None, "after": model_snapshot(product, self.SNAPSHOT_FIELDS)},
            request_id=str(getattr(self.request, "request_id", "") or ""),
        )

    def perform_update(self, serializer):
        before = model_snapshot(serializer.instance, self.SNAPSHOT_FIELDS)
        old_price = serializer.instance.price
        old_active = serializer.instance.is_active
        old_cover = serializer.instance.cover_image.name if serializer.instance.cover_image else None
        product = serializer.save()
        new_cover = product.cover_image.name if product.cover_image else None
        cover_change = ""
        if old_cover != new_cover:
            cover_change = " Cover image removed." if not new_cover else " Cover image replaced."
        log_activity(
            self.request.user, "catalogue.product.update", object_type="catalogue_product",
            object_repr=product.name, object_id=product.pk,
            detail=f"Price {old_price / 100:.2f} -> {product.price / 100:.2f} PHP; "
                   f"active {old_active} -> {product.is_active}." + cover_change,
            changes={"before": before, "after": model_snapshot(product, self.SNAPSHOT_FIELDS)},
            request_id=str(getattr(self.request, "request_id", "") or ""),
        )

    def perform_destroy(self, instance):
        before = model_snapshot(instance, self.SNAPSHOT_FIELDS)
        if instance.is_active:
            instance.is_active = False
            instance.save(update_fields=["is_active", "updated_at"])
            log_activity(
                self.request.user, "catalogue.product.archive", object_type="catalogue_product",
                object_repr=instance.name, object_id=instance.pk,
                changes={"before": before, "after": model_snapshot(instance, self.SNAPSHOT_FIELDS)},
                request_id=str(getattr(self.request, "request_id", "") or ""),
            )

    def destroy(self, request, *args, **kwargs):
        self.perform_destroy(self.get_object())
        return Response(status=204)

    @action(detail=True, methods=["get", "put"], url_path="criteria")
    def criteria(self, request, pk=None):
        """Focused CRUD for the product's pre-order validation criteria.

        ``PUT`` replaces the whole rule list; ``PUT`` with an empty list clears
        it (equivalent to delete). Full payloads stay valid through
        ``ProductSerializer`` too — this endpoint just avoids rewriting the
        rest of the product record.
        """
        product = self.get_object()
        if request.method.lower() == "get":
            return Response({"validation_criteria": product.validation_criteria})
        payload = ValidationCriteriaInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        before = model_snapshot(product, ("validation_criteria",))
        product.validation_criteria = payload.validated_data["validation_criteria"]
        product.save(update_fields=["validation_criteria", "updated_at"])
        log_activity(
            request.user, "catalogue.product.criteria_update", object_type="catalogue_product",
            object_repr=product.name, object_id=product.pk,
            detail=f"Set {len(product.validation_criteria)} validation criteria.",
            changes={"before": before, "after": model_snapshot(product, ("validation_criteria",))},
            request_id=str(getattr(request, "request_id", "") or ""),
        )
        return Response({"validation_criteria": product.validation_criteria})
