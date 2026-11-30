import math

from rest_framework import serializers

from apps.printing.constants import (
    EPSON_COLOR_MODES, EPSON_DOUBLE_SIDED, EPSON_PAPER_QUALITIES,
    EPSON_PAPER_SIZES, EPSON_PAPER_SOURCES, EPSON_PAPER_TYPES,
)
from apps.printing.models import PrintJob
from apps.payments.models import FinancialAdjustment, Payment
from apps.promotions.serializers import OrderPromotionSerializer
from apps.pricing.models import PricingSettings

from .models import (
    ORIENTATIONS, Order, OrderFile, OrderFileVersion, OrderStatusHistory, PrintSpecification,
)


class PrintSpecificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrintSpecification
        fields = ["id", "order_file", "media_size", "media_type", "color_mode", "sides",
                  "print_quality", "copies", "borderless", "orientation", "source",
                  "reverse_order", "collate", "free_text_instructions"]

    def validate_copies(self, value):
        if not 1 <= value <= 99:
            raise serializers.ValidationError("Epson supports 1-99 copies.")
        return value

    def validate(self, attrs):
        valid_sizes = {code for code, _ in EPSON_PAPER_SIZES}
        valid_types = {code for code, _ in EPSON_PAPER_TYPES}
        valid_colors = {code for code, _ in EPSON_COLOR_MODES} | {"auto"}
        valid_sides = {code for code, _ in EPSON_DOUBLE_SIDED}
        valid_quality = {code for code, _ in EPSON_PAPER_QUALITIES}
        valid_sources = {code for code, _ in EPSON_PAPER_SOURCES}
        valid_orientations = {code for code, _ in ORIENTATIONS}
        for field, allowed in (
            ("media_size", valid_sizes), ("media_type", valid_types),
            ("color_mode", valid_colors), ("sides", valid_sides),
            ("print_quality", valid_quality), ("source", valid_sources),
            ("orientation", valid_orientations),
        ):
            if attrs.get(field) and attrs[field] not in allowed:
                raise serializers.ValidationError({field: f"Must be one of: {', '.join(sorted(allowed))}"})
        return attrs


class OrderFileVersionSerializer(serializers.ModelSerializer):
    version_label = serializers.SerializerMethodField()

    class Meta:
        model = OrderFileVersion
        fields = ["id", "version_number", "version_label", "file_name", "file_type",
                  "content_type", "size", "page_count", "file",
                  "created_at"]
        read_only_fields = fields

    def get_version_label(self, obj) -> str:
        return f"v{obj.version_number} · {obj.file_name}"


class OrderFileVersionPublicSerializer(serializers.ModelSerializer):
    """Version metadata without storage names or direct file URLs."""

    version_label = serializers.SerializerMethodField()

    class Meta:
        model = OrderFileVersion
        fields = ["id", "version_number", "version_label", "file_name", "file_type",
                  "content_type", "size", "page_count", "created_at"]
        read_only_fields = fields

    def get_version_label(self, obj) -> str:
        return f"v{obj.version_number} · {obj.file_name}"


class OrderFileSerializer(serializers.ModelSerializer):
    specification = PrintSpecificationSerializer(read_only=True)
    versions = OrderFileVersionSerializer(many=True, read_only=True)
    has_edits = serializers.SerializerMethodField()
    has_final_file = serializers.SerializerMethodField()
    # Page selection: what the shop decided to actually put in the printer.
    # These are model *properties*, so they are declared explicitly — DRF will
    # not infer a field type for them on its own.
    selected_pages = serializers.ListField(child=serializers.IntegerField(), read_only=True)
    selected_page_count = serializers.IntegerField(read_only=True)
    page_selection_label = serializers.CharField(read_only=True)
    page_selection_active = serializers.BooleanField(read_only=True)
    print_ready = serializers.BooleanField(read_only=True)
    # Human description of the area the printer can actually reach on this
    # sheet — every file is fitted inside it before printing.
    print_area = serializers.SerializerMethodField()
    color_analysis = serializers.JSONField(read_only=True)
    color_page_overrides = serializers.JSONField(read_only=True)
    effective_page_modes = serializers.SerializerMethodField()
    detected_color_pages = serializers.SerializerMethodField()
    detected_mono_pages = serializers.SerializerMethodField()
    unanalyzed_pages = serializers.SerializerMethodField()

    def get_print_area(self, obj) -> str:
        from .services.print_prep import print_area_label

        spec = getattr(obj, "specification", None)
        return print_area_label(
            getattr(spec, "media_size", None) or "ps_a4",
            bool(getattr(spec, "borderless", False)),
        )

    def get_effective_page_modes(self, obj) -> list[dict]:
        from .services.color_analysis import effective_page_modes

        return [
            {"page": page, "mode": mode}
            for page, mode in effective_page_modes(obj)
        ]

    def _analysis_pages(self, obj) -> list[dict]:
        return [
            entry for entry in (obj.color_analysis or {}).get("pages") or []
            if isinstance(entry, dict)
        ]

    def get_detected_color_pages(self, obj) -> int:
        return sum(
            1 for entry in self._analysis_pages(obj)
            if entry.get("analyzed") and entry.get("mode") == "color"
        )

    def get_detected_mono_pages(self, obj) -> int:
        return sum(
            1 for entry in self._analysis_pages(obj)
            if entry.get("analyzed") and entry.get("mode") == "mono"
        )

    def get_unanalyzed_pages(self, obj) -> int:
        return sum(1 for entry in self._analysis_pages(obj) if not entry.get("analyzed"))

    class Meta:
        model = OrderFile
        fields = ["id", "file_name", "file_type", "content_type", "size", "page_count",
                  "edit_actions", "has_edits", "file", "edited_file", "final_file",
                  "has_final_file", "replaced_by_admin", "rendered_by_admin",
                  "current_version", "versions", "checksum", "processing_status",
                  "processing_error_code", "specification",
                  "page_selection", "selected_pages", "selected_page_count",
                  "page_selection_label", "page_selection_active", "print_ready",
                  "print_area", "color_analysis", "color_page_overrides",
                  "effective_page_modes", "detected_color_pages", "detected_mono_pages",
                  "unanalyzed_pages", "uploaded_at"]
        read_only_fields = fields

    def get_has_edits(self, obj) -> bool:
        return bool(obj.edited_file)

    def get_has_final_file(self, obj) -> bool:
        return bool(obj.final_file)


class OrderFilePublicSerializer(serializers.ModelSerializer):
    """Customer-safe file metadata; storage paths and staff variants stay private."""

    specification = PrintSpecificationSerializer(read_only=True)
    versions = OrderFileVersionPublicSerializer(many=True, read_only=True)
    has_edits = serializers.SerializerMethodField()
    has_final_file = serializers.SerializerMethodField()
    selected_pages = serializers.ListField(child=serializers.IntegerField(), read_only=True)
    selected_page_count = serializers.IntegerField(read_only=True)
    page_selection_label = serializers.CharField(read_only=True)
    page_selection_active = serializers.BooleanField(read_only=True)
    print_ready = serializers.BooleanField(read_only=True)
    print_area = serializers.SerializerMethodField()
    color_analysis = serializers.JSONField(read_only=True)
    color_page_overrides = serializers.JSONField(read_only=True)

    class Meta:
        model = OrderFile
        fields = ["id", "file_name", "file_type", "content_type", "size", "page_count",
                  "edit_actions", "has_edits", "has_final_file", "current_version",
                  "versions", "processing_status", "processing_error_code", "specification",
                  "page_selection", "selected_pages", "selected_page_count",
                  "page_selection_label", "page_selection_active", "print_ready",
                  "print_area", "color_analysis", "color_page_overrides", "uploaded_at"]
        read_only_fields = fields

    def get_has_edits(self, obj) -> bool:
        return bool(obj.edited_file)

    def get_has_final_file(self, obj) -> bool:
        return bool(obj.final_file)

    def get_print_area(self, obj) -> str:
        from .services.print_prep import print_area_label

        spec = getattr(obj, "specification", None)
        return print_area_label(
            getattr(spec, "media_size", None) or "ps_a4",
            bool(getattr(spec, "borderless", False)),
        )


class StatusHistorySerializer(serializers.ModelSerializer):
    to_status_display = serializers.SerializerMethodField()

    class Meta:
        model = OrderStatusHistory
        fields = ["id", "from_status", "to_status", "to_status_display", "note", "created_at"]

    def get_to_status_display(self, obj) -> str:
        try:
            return Order.Status(obj.to_status).label
        except ValueError:
            return obj.to_status


class OrderPaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "amount", "method", "status", "paid_at", "created_at"]


class OrderFileSummarySerializer(serializers.ModelSerializer):
    """Compact file state used by the admin review queue."""

    has_final_file = serializers.SerializerMethodField()
    selected_page_count = serializers.IntegerField(read_only=True)
    page_selection_active = serializers.BooleanField(read_only=True)
    print_ready = serializers.BooleanField(read_only=True)

    class Meta:
        model = OrderFile
        fields = [
            "id", "file_name", "file_type", "page_count", "processing_status",
            "processing_error_code", "has_final_file", "replaced_by_admin",
            "rendered_by_admin", "current_version", "selected_page_count",
            "page_selection_active", "print_ready",
        ]
        read_only_fields = fields

    def get_has_final_file(self, obj) -> bool:
        return bool(obj.final_file)


class OrderPublicSerializer(serializers.ModelSerializer):
    files = OrderFilePublicSerializer(many=True, read_only=True)
    history = StatusHistorySerializer(many=True, read_only=True)
    promotions = OrderPromotionSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    order_mode = serializers.CharField(read_only=True)
    client_name = serializers.CharField(source="client_display_name", read_only=True)
    subtotal_peso = serializers.SerializerMethodField()
    gross_subtotal_peso = serializers.SerializerMethodField()
    discount_total_peso = serializers.SerializerMethodField()
    min_partial_peso = serializers.SerializerMethodField()
    amount_paid_peso = serializers.SerializerMethodField()
    balance_due_peso = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ["id", "tracking_id", "status", "status_display", "order_mode", "payment_type",
                  "payment_method", "client_name", "guest_name", "guest_contact_method",
                  "subtotal", "subtotal_peso", "gross_subtotal", "gross_subtotal_peso",
                  "discount_total", "discount_total_peso", "promotions", "quote_breakdown", "min_partial_peso",
                  "amount_paid", "amount_paid_peso", "balance_due", "balance_due_peso",
                  "revision_note", "reprint_count", "catalogue_product", "product_name_snapshot",
                  "product_unit_price_snapshot", "product_unit_label_snapshot",
                  "product_instructions_snapshot", "product_min_quantity_snapshot",
                  "product_max_quantity_snapshot", "product_quantity", "processing_status",
                  "processing_error_code", "files", "history", "created_at", "approved_at",
                  "completed_at"]
        read_only_fields = fields

    def get_subtotal_peso(self, obj) -> float:
        return obj.subtotal / 100

    def get_gross_subtotal_peso(self, obj) -> float:
        return obj.gross_subtotal / 100

    def get_discount_total_peso(self, obj) -> float:
        return obj.discount_total / 100

    def get_min_partial_peso(self, obj) -> float:
        return math.ceil(obj.subtotal * PricingSettings.get_solo().min_partial_percent / 100) / 100

    def get_amount_paid_peso(self, obj) -> float:
        return obj.amount_paid / 100

    def get_balance_due_peso(self, obj) -> float:
        return obj.balance_due / 100


class CustomerOrderListSerializer(OrderPublicSerializer):
    """Bounded customer order-list payload without nested detail queries."""

    file_count = serializers.IntegerField(read_only=True)

    class Meta(OrderPublicSerializer.Meta):
        fields = [
            "id", "tracking_id", "status", "status_display", "order_mode",
            "payment_type", "payment_method", "client_name", "subtotal",
            "subtotal_peso", "gross_subtotal", "gross_subtotal_peso", "discount_total",
            "discount_total_peso", "amount_paid", "amount_paid_peso", "balance_due",
            "balance_due_peso", "product_name_snapshot", "processing_status",
            "processing_error_code", "file_count", "created_at", "approved_at",
            "completed_at",
        ]


class OrderOwnerSerializer(OrderPublicSerializer):
    payments = OrderPaymentSerializer(many=True, read_only=True)

    class Meta(OrderPublicSerializer.Meta):
        fields = OrderPublicSerializer.Meta.fields + ["guest_contact_value", "payments"]


class FinancialAdjustmentSerializer(serializers.ModelSerializer):
    actor_email = serializers.SerializerMethodField()
    refund_status = serializers.SerializerMethodField()

    class Meta:
        model = FinancialAdjustment
        fields = [
            "id", "actor", "actor_email", "reason", "delta", "old_subtotal",
            "new_subtotal", "payment", "refund", "refund_status", "created_at",
        ]
        read_only_fields = fields

    def get_actor_email(self, obj) -> str:
        return obj.actor.email if obj.actor else ""

    def get_refund_status(self, obj) -> str:
        return obj.refund.status if obj.refund else ""


class FinancialAdjustmentWriteSerializer(serializers.Serializer):
    delta = serializers.IntegerField()
    reason = serializers.CharField(max_length=2000)
    collect_cash = serializers.BooleanField(required=False, default=False)

    def validate_delta(self, value):
        if value == 0:
            raise serializers.ValidationError("Adjustment delta cannot be zero.")
        return value


class AdminOrderListSerializer(OrderOwnerSerializer):
    """Review-queue payload with compact files and no detail-only relations."""

    files = OrderFileSummarySerializer(many=True, read_only=True)

    class Meta(OrderOwnerSerializer.Meta):
        fields = [
            "id", "tracking_id", "status", "status_display", "order_mode",
            "payment_type", "payment_method", "client_name", "guest_name",
            "guest_contact_method", "subtotal", "subtotal_peso", "gross_subtotal",
            "gross_subtotal_peso", "discount_total", "discount_total_peso", "promotions",
            "quote_breakdown",
            "amount_paid", "amount_paid_peso", "balance_due", "balance_due_peso",
            "revision_note", "reprint_count", "catalogue_product",
            "product_name_snapshot", "product_unit_price_snapshot",
            "product_unit_label_snapshot", "product_instructions_snapshot",
            "product_min_quantity_snapshot", "product_max_quantity_snapshot",
            "product_quantity", "processing_status", "processing_error_code",
            "files", "created_at", "approved_at", "completed_at",
        ]


class AdminOrderSerializer(OrderOwnerSerializer):
    files = OrderFileSerializer(many=True, read_only=True)
    print_jobs = serializers.SerializerMethodField()
    financial_adjustments = FinancialAdjustmentSerializer(many=True, read_only=True)

    class Meta(OrderOwnerSerializer.Meta):
        fields = OrderOwnerSerializer.Meta.fields + [
            "admin_notes", "pricing_locked_at", "deleted_at", "deleted_by",
            "deletion_reason", "processing_attempts", "processing_completed_at", "print_jobs",
            "financial_adjustments",
        ]

    def get_print_jobs(self, obj):
        return PrintJobSerializerLite(obj.print_jobs.all(), many=True).data


# Compatibility name for internal callers; customer endpoints choose the explicit
# public/owner serializer and admin endpoints use AdminOrderSerializer.
OrderSerializer = OrderOwnerSerializer


class PrintJobSerializerLite(serializers.ModelSerializer):
    file_name = serializers.CharField(source="order_file.file_name", read_only=True, default=None)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    is_printer_cancelled = serializers.BooleanField(read_only=True)
    pages_label = serializers.CharField(read_only=True)
    pages_snapshot = serializers.ListField(child=serializers.IntegerField(), read_only=True)

    class Meta:
        model = PrintJob
        fields = ["id", "epson_job_id", "file_name", "order_file", "printer_name",
                  "print_mode", "status", "status_display", "epson_status",
                  "pages_printed", "pages_snapshot", "pages_label",
                  "print_settings_snapshot", "run_id",
                  "segment_index", "copy_index", "segment_count", "is_reprint",
                  "is_printer_cancelled", "error_message", "last_error_code",
                  "submitted_at", "completed_at", "created_at"]


class GuestContactSerializer(serializers.Serializer):
    """Required when an unauthenticated client submits an order (PRD §4.1)."""

    guest_name = serializers.CharField(max_length=128)
    guest_contact_method = serializers.ChoiceField(choices=Order.ContactMethod.choices)
    guest_contact_value = serializers.CharField(max_length=254)
