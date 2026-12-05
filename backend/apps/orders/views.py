import json
import logging
import math
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.catalogue.services import (
    active_product_or_404, combined_instructions, effective_product_spec, product_quote,
    quote_active_product,
)
from apps.catalogue.validators import validate_quantity
from apps.common.access import can_access_order, issue_guest_cookie, verified_guest_order
from apps.common.media import private_file_response
from apps.common.pagination import paginate
from apps.common.throttling import PreviewThrottle, TrackingThrottle, UploadThrottle
from apps.pricing.models import PricingSettings
from apps.pricing.quotation import compute_quote, line_quote_data
from apps.pricing.views import IsShopAdmin, IsShopStaff
from apps.promotions.models import Promotion, PromotionCode, PromotionEvent
from apps.promotions.services import (
    PromotionError, evaluate_promotion, promotion_line, record_event,
    resolve_b1t1_delivered_quantity, reserve_order_promotion,
)
from apps.common.criteria import (
    CriteriaConflictError, criterion_needs_dimensions, criteria_uploads_from_order_files,
    criteria_uploads_from_validated, evaluate_rules, humanize_rules, merge_rules,
)
from apps.activitylog.services import log_activity, model_snapshot
from apps.printing.models import PrintJob
from apps.printing.services import (
    printable_files, request_order_print_cancellation, resubmit_print_jobs,
    submit_order_to_printer, sync_print_jobs, unprintable_files,
)

from .models import (
    IMAGE_EXTENSIONS, LEGACY_EXTENSIONS, PREVIEWABLE_EXTENSIONS, PRINTABLE_EXTENSIONS,
    Order, OrderFile, OrderFileVersion, OrderStatusHistory, PrintSpecification, file_extension,
    format_page_selection,
)
from .serializers import (
    AdminOrderListSerializer, AdminOrderSerializer, CustomerOrderListSerializer,
    FinancialAdjustmentWriteSerializer, GuestContactSerializer,
    OrderFileSerializer, OrderOwnerSerializer, PrintSpecificationSerializer,
)
from .services.color_analysis import (
    analyze_document_pages, analyze_image, analyze_pdf, ensure_order_file_analysis,
)
from .services.repricing import (
    PricingLocked, lock_file_replacement_order, lock_paid_file_replacement_order,
    lock_pricing_order, quote_after_file_replacement,
    recalculate_locked_quote, reprice_order,
)
from .services.lifecycle import (
    TransitionRejected, reopen_order, record_operational_audit, transition_order,
)
from .services.document_preview import PreviewError, build_preview
from .services.file_edits import FileEditError, apply_edit, count_pages, select_pages, set_page_selection
from .services.print_prep import (
    PrintPreparationError, page_count_for, prepare_order_for_print, print_area_label, rebuild_print_file,
    render_document,
)
from .services.processing import queue_order_processing
from .services.storage import (
    activate_staged_upload, delete_storage_names_after_commit, delete_storage_names_now,
    discard_staged_uploads, stage_bytes, storage_name_for,
)
from .services.validation import UploadValidationError, validate_upload_batch

User = get_user_model()
log = logging.getLogger(__name__)

EDITABLE_STATUSES = (
    Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT, Order.Status.REVISION_REQUESTED,
)


PROMOTION_LINE_KINDS = ("promotion", "buy1take1")


def _quote_lines(quote) -> list[dict]:
    return [line_quote_data(line) for line in quote.lines]


def _b1t1_quantities(payload: dict, *, paid: int, delivered: int) -> dict:
    """Tell the client how many pieces a Buy 1 Take 1 quote actually produces.

    A catalogue order stores the pieces the shop must print, so a true Buy 1 Take 1
    order contains more of them than the customer typed. Repeating the two counts in
    the response keeps the explanation ("you pay for 1, we print 2") in one place
    instead of leaving the frontend to redo the promotion maths.
    """
    bonus = max(0, int(delivered) - int(paid))
    if bonus:
        payload["paid_quantity"] = int(paid)
        payload["bonus_quantity"] = bonus
        payload["delivered_quantity"] = int(delivered)
    return payload


def _quote_response(quote, *, order=None, evaluation=None) -> dict:
    # min_partial_peso is in pesos (divided by 100), matching
    # OrderSerializer.get_min_partial_peso — the old response returned
    # centavos under this *_peso key. Knob comes from the DB-backed
    # PricingSettings singleton instead of the MIN_PARTIAL_PERCENT env var.
    min_partial_percent = PricingSettings.get_solo().min_partial_percent
    lines = _quote_lines(quote)
    subtotal = quote.subtotal
    gross_subtotal = quote.subtotal
    discount_total = 0
    applied_promotions = []
    if order is not None:
        subtotal = order.subtotal
        gross_subtotal = order.gross_subtotal
        discount_total = order.discount_total
        lines += [line for line in order.quote_breakdown if line.get("kind") in PROMOTION_LINE_KINDS]
        applied_promotions = [
            {
                "id": item.promotion_id,
                "name": item.name_snapshot,
                "benefit_type": item.benefit_type_snapshot,
                # Buy 1 Take 1 details; inert for the other benefit types.
                "free_units": int((item.snapshot or {}).get("b1t1_free_units") or 0),
                "b1t1_quantity_threshold": int(
                    (item.snapshot or {}).get("b1t1_quantity_threshold") or 1
                ),
                "discount_amount": item.discount_amount,
                "discount_peso": item.discount_amount / 100,
            }
            for item in order.promotions.all()
        ]
    elif evaluation is not None:
        discount_total = evaluation.discount_amount
        subtotal -= discount_total
        lines.append(promotion_line(evaluation))
        applied_promotions = [evaluation.as_dict()]
    return {
        "lines": lines,
        "gross_subtotal": gross_subtotal,
        "gross_subtotal_peso": gross_subtotal / 100,
        "discount_total": discount_total,
        "discount_total_peso": discount_total / 100,
        "applied_promotions": applied_promotions,
        "subtotal": subtotal,
        "subtotal_peso": subtotal / 100,
        "min_partial_peso": math.ceil(subtotal * min_partial_percent / 100) / 100,
    }


def _parse_spec(data, key: str = "spec") -> dict:
    raw = data.get(key)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid {key} JSON") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"{key} must be an object")
    return parsed


def _order_response(request, order, *, status_code: int = 200) -> Response:
    serializer_class = (
        AdminOrderSerializer
        if request.user.is_authenticated and request.user.can_review_orders
        else OrderOwnerSerializer
    )
    return Response(serializer_class(order, context={"request": request}).data, status=status_code)


def _accessible_order(request, pk) -> Order:
    order = get_object_or_404(Order, pk=pk)
    if not can_access_order(request, order):
        raise Http404
    return order


def _accessible_file(request, order_pk, file_pk) -> tuple[Order, OrderFile]:
    order = _accessible_order(request, order_pk)
    order_file = get_object_or_404(OrderFile, pk=file_pk, order=order)
    return order, order_file


def _safe_file_error() -> dict:
    return {"detail": "The file could not be processed. Check the file and try again.",
            "code": "invalid_file"}


def _order_audit_state(order: Order) -> dict:
    return model_snapshot(order, (
        "status", "subtotal", "gross_subtotal", "discount_total", "amount_paid", "balance_due", "pricing_locked_at",
        "deleted_at",
    ))


def _file_audit_state(order_file: OrderFile) -> dict:
    return model_snapshot(order_file, (
        "file_type", "page_count", "page_selection", "color_page_overrides",
        "replaced_by_admin", "rendered_by_admin",
    ))


def _spec_audit_state(spec: PrintSpecification) -> dict:
    return model_snapshot(spec, (
        "media_size", "media_type", "color_mode", "sides", "print_quality",
        "copies", "borderless", "orientation", "source", "reverse_order",
        "collate", "free_text_instructions",
    ))


def _pricing_failure(request, order: Order, exc: PricingLocked) -> Response:
    order.refresh_from_db()
    action = getattr(getattr(request, "resolver_match", None), "url_name", "") or "pricing_change"
    state = _order_audit_state(order)
    log_activity(
        request.user if request.user.is_authenticated else None,
        f"order.{action}",
        object_type="order",
        object_repr=order.tracking_id,
        object_id=order.pk,
        detail=exc.detail,
        changes={"before": state, "after": state, "error_code": exc.code},
        outcome="failure",
        request_id=str(getattr(request, "request_id", "") or ""),
    )
    return Response({"detail": exc.detail, "code": exc.code}, status=409)


def _criteria_field_values(data, guest_data, order_user, per_file) -> dict:
    """Order-level field snapshot the ``required_fields`` rule checks against.

    Values derivable from the owning account count as satisfied, so registered
    customers are not asked to re-type what the shop already knows.
    """
    instructions = str(data.get("instructions") or data.get("free_text_instructions") or "").strip()
    if not instructions:
        for item in per_file if isinstance(per_file, list) else []:
            if isinstance(item, dict) and str(item.get("free_text_instructions") or "").strip():
                instructions = str(item["free_text_instructions"]).strip()
                break
    return {
        "guest_name": guest_data.get("guest_name") or (
            " ".join(part for part in (order_user.first_name, order_user.last_name) if part).strip()
            if order_user else ""
        ),
        "guest_contact_method": guest_data.get("guest_contact_method") or (
            "email" if order_user and order_user.email else ""
        ),
        "guest_contact_value": guest_data.get("guest_contact_value") or (
            (order_user.email or order_user.phone) if order_user else ""
        ),
        "instructions": instructions,
    }


def _quote_criteria_payload(product, promotion_obj):
    """Merged criteria hints for a quote response: (payload, error_payload)."""
    try:
        merged = merge_rules(
            product.validation_criteria if product is not None else [],
            promotion_obj.validation_criteria if promotion_obj is not None else [],
        )
    except CriteriaConflictError as exc:
        return None, {"detail": exc.detail, "code": "criteria_conflict"}
    return {"rules": merged, "hints": humanize_rules(merged)}, None


def _criteria_rejection(failures) -> Response:
    """Structured 400 naming every unmet criterion, matching {detail, code}."""
    hints = [failure.hint for failure in failures]
    return Response({
        "detail": (
            "This order does not meet the requirements for the selected service "
            "or promotion: " + " ".join(hints)
        ),
        "code": "criteria_not_met",
        "failures": [failure.as_dict() for failure in failures],
    }, status=400)


class OrderCreateView(APIView):
    """Create an order: upload files + print spec (+ guest contact snapshot)."""

    permission_classes = [permissions.AllowAny]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_classes = [UploadThrottle]

    def post(self, request):
        files = request.FILES.getlist("files")
        if not files:
            return Response({"detail": "At least one file is required."}, status=400)

        order_mode = str(request.data.get("order_mode") or "custom").lower()
        if order_mode not in {"custom", "catalogue"}:
            return Response({"detail": "order_mode must be 'custom' or 'catalogue'."}, status=400)
        is_catalogue = order_mode == "catalogue"
        product = None
        product_quantity = None
        delivered_quantity = None
        if is_catalogue:
            if len(files) != 1:
                return Response({"detail": "Catalogue orders require exactly one source file."}, status=400)
            try:
                product = active_product_or_404(request.data.get("product_id"))
                product_quantity = validate_quantity(product, request.data.get("product_quantity"))
            except DjangoValidationError as exc:
                return Response({"detail": exc.messages[0]}, status=400)
        elif request.data.get("product_id") is not None or request.data.get("product_quantity") is not None:
            return Response({"detail": "Catalogue fields require order_mode='catalogue'."}, status=400)

        user = request.user if request.user.is_authenticated else None
        is_admin = bool(user and user.is_shop_admin)
        customer_user_id = request.data.get("customer_user_id")

        # An admin may place an order on a customer's behalf — either linked to
        # a registered account (customer_user_id) or with guest contact details
        # (walk-in customer). In both cases the order is NOT owned by the admin.
        proxy_guest = is_admin and not customer_user_id and bool(request.data.get("guest_name"))

        order_user = user
        guest_data = {}
        if is_admin and customer_user_id:
            try:
                target = User.objects.filter(pk=customer_user_id).first()
            except (TypeError, ValueError):
                target = None
            if not target:
                return Response({"detail": "Customer account not found."}, status=400)
            order_user = target
        elif user is None or proxy_guest:
            guest = GuestContactSerializer(data=request.data)
            guest.is_valid(raise_exception=True)
            guest_data = guest.validated_data
            order_user = None

        promotion_identifier = request.data.get("promotion") or request.data.get("promotion_id")
        promotion_code_input = str(request.data.get("promotion_code") or "").strip().upper().replace(" ", "")
        promotion_obj = None
        if promotion_identifier not in (None, ""):
            lookup = Promotion.objects.filter(pk=promotion_identifier) if str(promotion_identifier).isdigit() else Promotion.objects.filter(slug=promotion_identifier)
            promotion_obj = lookup.first()
            if promotion_obj is None:
                return Response({"detail": "Promotion not found.", "code": "promotion_not_found"}, status=404)
        elif promotion_code_input:
            code_row = PromotionCode.objects.filter(code=promotion_code_input).first()
            if code_row is None:
                return Response({"detail": "That promotion code is not valid.", "code": "invalid_code"}, status=400)
            promotion_obj = code_row.promotion
        attribution = {
            key: str(request.data.get(key) or "")[:120]
            for key in ("utm_source", "utm_medium", "utm_campaign", "utm_content")
        }

        try:
            spec_data = _parse_spec(request.data)
            per_file = json.loads(request.data.get("per_file_specs", "[]"))
        except (TypeError, ValueError):
            log.warning("Invalid order specification payload", exc_info=True)
            return Response({"detail": "The order specification is invalid.",
                             "code": "invalid_request"}, status=400)
        if not isinstance(per_file, list):
            return Response({"detail": "per_file_specs must be an array."}, status=400)

        spec_serializer = PrintSpecificationSerializer(data=spec_data)
        spec_serializer.is_valid(raise_exception=True)
        spec_defaults = spec_serializer.validated_data

        catalogue_data = {}
        if product is not None:
            # Buy 1 Take 1 is the one benefit that changes how many pieces the order
            # contains: the shop has to print the gifted ones, so ``product_quantity``
            # stores paid + free and the discount line subtracts exactly the free ones.
            # The paid count is stored alongside it because the giveaway is capped by
            # the customer's remaining allowance, not by the size of the basket.
            delivered_quantity = resolve_b1t1_delivered_quantity(
                identifier=promotion_identifier,
                code=promotion_code_input,
                product=product,
                paid_quantity=product_quantity,
                user=order_user,
                customer_email=guest_data.get("guest_contact_value", ""),
            )
            catalogue_data = {
                "catalogue_product": product,
                "product_name_snapshot": product.name,
                "product_unit_price_snapshot": product.price,
                "product_unit_label_snapshot": product.unit_label,
                "product_instructions_snapshot": product.instructions,
                "product_min_quantity_snapshot": product.min_quantity,
                "product_max_quantity_snapshot": product.max_quantity,
                "product_quantity": delivered_quantity,
                "product_paid_quantity": product_quantity,
            }
        file_specs = []
        for index in range(len(files)):
            per_file_spec = (per_file[index]
                             if index < len(per_file) and isinstance(per_file[index], dict) else {})
            file_spec = dict(spec_defaults)
            if index < len(per_file) and isinstance(per_file[index], dict):
                file_spec_serializer = PrintSpecificationSerializer(data=per_file[index])
                if is_catalogue:
                    file_spec_serializer.is_valid(raise_exception=True)
                    file_spec = {**file_spec, **file_spec_serializer.validated_data}
                elif file_spec_serializer.is_valid():
                    file_spec = {**file_spec, **file_spec_serializer.validated_data}
            if product is not None:
                submitted_instructions = file_spec.pop("free_text_instructions", "")
                file_spec = effective_product_spec(product, file_spec)
                file_spec["free_text_instructions"] = combined_instructions(
                    product, submitted_instructions,
                )
            file_specs.append(file_spec)

        try:
            validated_uploads = validate_upload_batch(files)
        except UploadValidationError as exc:
            return Response(exc.as_dict(), status=400)

        # Pre-order safeguard: merged product + promotion criteria, strictest
        # bound wins, enforced against the staged uploads and request fields.
        try:
            merged_criteria = merge_rules(
                product.validation_criteria if product is not None else [],
                promotion_obj.validation_criteria if promotion_obj is not None else [],
            )
        except CriteriaConflictError as exc:
            discard_staged_uploads(item.staged for item in validated_uploads)
            return Response({"detail": exc.detail, "code": "criteria_conflict"}, status=400)
        if merged_criteria:
            failures = evaluate_rules(
                merged_criteria,
                uploads=criteria_uploads_from_validated(
                    validated_uploads, with_dimensions=criterion_needs_dimensions(merged_criteria),
                ),
                field_values=_criteria_field_values(request.data, guest_data, order_user, per_file),
            )
            if failures:
                discard_staged_uploads(item.staged for item in validated_uploads)
                return _criteria_rejection(failures)

        created_names = []
        try:
            with transaction.atomic():
                order = Order.objects.create(
                    user=order_user,
                    status=Order.Status.DRAFT,
                    processing_status="pending",
                    promotion_request=promotion_obj,
                    promotion_code_input=promotion_code_input,
                    **guest_data,
                    **catalogue_data,
                )
                order_files = []
                for item, file_spec in zip(validated_uploads, file_specs):
                    content = item.staged.read() if not settings.ASYNC_FILE_PROCESSING_ENABLED else None
                    active_name = activate_staged_upload(
                        item.staged,
                        storage_name_for(order.tracking_id, "original", item.safe_name),
                    )
                    created_names.append(active_name)
                    order_file = OrderFile(
                        order=order, file=active_name, file_name=item.safe_name,
                        file_type=item.file_type, content_type=item.content_type,
                        size=item.size, checksum=item.checksum, processing_status="pending",
                    )
                    if content is not None:
                        media_size = file_spec.get("media_size", "ps_a4")
                        order_file.page_count = page_count_for(
                            item.file_type, content, item.safe_name, media_size,
                        )
                        order_file.processing_status = "ready"
                        order_file.processing_error_code = ""
                    order_file.save()
                    PrintSpecification.objects.create(
                        order=order, order_file=order_file,
                        free_text_instructions=file_spec.get("free_text_instructions", ""),
                        **{k: v for k, v in file_spec.items() if k != "free_text_instructions"},
                    )
                    order_files.append(order_file)

                if settings.ASYNC_FILE_PROCESSING_ENABLED:
                    if order.catalogue_product_id:
                        quote = reprice_order(order)
                        reserve_order_promotion(order, gross_subtotal=order.gross_subtotal)
                        quote = reprice_order(order)
                    else:
                        reserve_order_promotion(order)
                        quote = None
                    queue_order_processing(order, order_files)
                else:
                    for order_file in order_files:
                        if (
                            order_file.file_type == OrderFile.FileType.DOCUMENT
                            and not order.catalogue_product_id
                        ):
                            render_document(order_file)
                        ensure_order_file_analysis(order_file)
                        rebuild_print_file(order_file)
                    order.processing_status = "ready"
                    order.processing_error_code = ""
                    order.processing_completed_at = timezone.now()
                    order.save(update_fields=[
                        "processing_status", "processing_error_code", "processing_completed_at",
                        "updated_at",
                    ])
                    reprice_order(order)
                    reserve_order_promotion(order, gross_subtotal=order.gross_subtotal)
                    quote = reprice_order(order)
                    free_order = order.subtotal == 0
                    order = transition_order(
                        order,
                        Order.Status.PENDING_REVIEW if free_order else Order.Status.AWAITING_PAYMENT,
                        note=(
                            "Free promotional order submitted for review"
                            if free_order else "Order submitted, awaiting payment"
                        ),
                        actor=request.user,
                        request_id=str(getattr(request, "request_id", "") or ""),
                        audit_action="order.create",
                    )
        except PromotionError as exc:
            delete_storage_names_now(created_names)
            discard_staged_uploads(item.staged for item in validated_uploads)
            return Response({"detail": exc.detail, "code": exc.code}, status=409)
        except (FileEditError, PrintPreparationError):
            delete_storage_names_now(created_names)
            discard_staged_uploads(item.staged for item in validated_uploads)
            log.warning("Could not process order uploads", exc_info=True)
            return Response(_safe_file_error(), status=400)
        except Exception:
            delete_storage_names_now(created_names)
            discard_staged_uploads(item.staged for item in validated_uploads)
            raise

        if promotion_obj is not None:
            record_event(
                promotion=promotion_obj,
                event_type=PromotionEvent.EventType.ORDER,
                order=order,
                user=order.user,
                utm=attribution,
            )
        order.refresh_from_db()
        response = _order_response(request, order, status_code=status.HTTP_201_CREATED)
        quote_payload = None
        if quote is not None:
            quote_payload = _quote_response(quote, order=order)
            if product_quantity is not None:
                _b1t1_quantities(
                    quote_payload,
                    paid=product_quantity,
                    delivered=delivered_quantity or product_quantity,
                )
        response.data = {
            "order": response.data,
            "quote": quote_payload,
            "processing": order.processing_status != "ready",
        }
        if order_user is None and not is_admin:
            issue_guest_cookie(response, order)
        return response


class QuoteView(APIView):
    """Live quotation preview without creating an order."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        body = request.data if isinstance(request.data, dict) else {}
        order_mode = str(body.get("order_mode") or "custom").lower()
        if order_mode not in {"custom", "catalogue"}:
            return Response({"detail": "order_mode must be 'custom' or 'catalogue'."}, status=400)
        if order_mode == "catalogue":
            try:
                product = active_product_or_404(body.get("product_id"))
                quote = quote_active_product(body.get("product_id"), body.get("product_quantity"))
            except DjangoValidationError as exc:
                errors = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
                return Response(errors, status=400)
            quote_user = request.user if request.user.is_authenticated else None
            paid_quantity = quote.lines[0].quantity
            delivered_quantity = resolve_b1t1_delivered_quantity(
                identifier=body.get("promotion") or body.get("promotion_id"),
                code=body.get("promotion_code", ""),
                product=product,
                paid_quantity=paid_quantity,
                user=quote_user,
            )
            if delivered_quantity != paid_quantity:
                # Re-quote for the pieces the shop will produce so the customer sees the
                # full basket, with the buy-1-take-1 line taking the free half off it.
                quote = product_quote(
                    name=product.name,
                    unit_price=product.price,
                    unit_label=product.unit_label,
                    quantity=delivered_quantity,
                    product_id=product.pk,
                )
            try:
                evaluation = evaluate_promotion(
                    identifier=body.get("promotion") or body.get("promotion_id"),
                    code=body.get("promotion_code", ""),
                    user=quote_user,
                    gross_subtotal=quote.subtotal,
                    product=product,
                    product_quantity=delivered_quantity,
                    paid_quantity=paid_quantity,
                )
            except PromotionError as exc:
                return Response({"detail": exc.detail, "code": exc.code}, status=409)
            criteria, criteria_error = _quote_criteria_payload(
                product, evaluation.promotion if evaluation else None,
            )
            if criteria_error is not None:
                return Response(criteria_error, status=400)
            payload = _quote_response(quote, evaluation=evaluation)
            payload["criteria"] = criteria
            return Response(_b1t1_quantities(
                payload, paid=paid_quantity, delivered=delivered_quantity,
            ))
        if body.get("product_id") is not None or body.get("product_quantity") is not None:
            return Response({"detail": "Catalogue fields require order_mode='catalogue'."}, status=400)
        specs = body.get("files") or [{
            "page_count": body.get("page_count", 1),
            **{k: body.get(k) for k in ("media_size", "media_type", "color_mode",
                                        "print_quality", "sides", "copies")},
        }]
        try:
            quote = compute_quote(specs)
        except (TypeError, ValueError):
            log.warning("Invalid quote payload", exc_info=True)
            return Response({"detail": "The quote payload is invalid.",
                             "code": "invalid_request"}, status=400)
        try:
            evaluation = evaluate_promotion(
                identifier=body.get("promotion") or body.get("promotion_id"),
                code=body.get("promotion_code", ""),
                user=request.user if request.user.is_authenticated else None,
                gross_subtotal=quote.subtotal,
            )
        except PromotionError as exc:
            return Response({"detail": exc.detail, "code": exc.code}, status=409)
        criteria, criteria_error = _quote_criteria_payload(
            None, evaluation.promotion if evaluation else None,
        )
        if criteria_error is not None:
            return Response(criteria_error, status=400)
        payload = _quote_response(quote, evaluation=evaluation)
        payload["criteria"] = criteria
        return Response(payload)


class EstimateThrottle(AnonRateThrottle):
    """Rate limit for the public page-count endpoint.

    Counting pages parses the whole upload, which makes the estimate endpoint
    the cheapest one to abuse. The app has no global DRF throttling (adding it
    would change behaviour on every route), so this fixed per-view rate keeps
    the protection scoped. A class-level ``rate`` also skips the
    ``THROTTLE_RATES`` settings lookup AnonRateThrottle would otherwise do.
    """

    rate = "60/min"
    scope = "estimate"


class OrderEstimateView(APIView):
    """Count pages of an upload WITHOUT creating an order (PRD FR-16).

    The quick-print wizard calls this while the customer is still configuring
    the job, so quotes use real page counts instead of guesses. Applies the
    same extension/size limits as OrderCreateView — an estimate that passes
    will also pass order creation — and writes nothing to the database or disk.
    """

    permission_classes = [permissions.AllowAny]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [EstimateThrottle]

    def post(self, request):
        files = request.FILES.getlist("files")
        if not files:
            return Response({"detail": "At least one file is required."}, status=400)

        try:
            validated_uploads = validate_upload_batch(files)
        except UploadValidationError as exc:
            return Response(exc.as_dict(), status=400)

        estimates = []
        try:
            for item in validated_uploads:
                content = item.staged.read()
                page_count = page_count_for(item.file_type, content, item.safe_name)
                if item.file_type == OrderFile.FileType.PDF:
                    analysis = analyze_pdf(content, page_count=page_count)
                elif item.file_type == OrderFile.FileType.IMAGE:
                    analysis = analyze_image(content)
                else:
                    analysis = analyze_document_pages(page_count)
                estimates.append({
                    "name": item.safe_name,
                    "file_type": item.file_type,
                    "page_count": page_count,
                    "size": item.size,
                    "color_analysis": analysis,
                    "print_ready": item.file_type in {OrderFile.FileType.PDF, OrderFile.FileType.IMAGE},
                })
        except FileEditError:
            log.warning("Could not estimate uploaded file", exc_info=True)
            return Response(_safe_file_error(), status=400)
        finally:
            discard_staged_uploads(item.staged for item in validated_uploads)
        return Response({
            "files": estimates,
            "total_pages": sum(item["page_count"] for item in estimates),
        })


class OrderListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        orders = (
            Order.objects.filter(user=request.user)
            .select_related("user")
            .annotate(file_count=Count("files"))
            .order_by("-created_at", "-id")
        )
        return paginate(orders, request, CustomerOrderListSerializer)


class OrderDetailView(APIView):
    """Owners and staff read an order; verified guests use a scoped cookie."""

    permission_classes = [permissions.AllowAny]

    def get(self, request, pk):
        return _order_response(request, _accessible_order(request, pk))


class OrderFileEditView(APIView):
    """Apply crop / split / resize / center edits to an uploaded file.

    Authenticated owners and shop staff can edit while the order is editable.
    Verified guests use the scoped guest-order cookie established by tracking.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [UploadThrottle]

    def post(self, request, order_pk, file_pk):
        order, order_file = _accessible_file(request, order_pk, file_pk)
        user = request.user if request.user.is_authenticated else None
        request_id = str(getattr(request, "request_id", "") or "")

        if order.status not in EDITABLE_STATUSES and not (user and user.is_shop_admin):
            log_activity(
                user, "order.file_edit", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="Files can no longer be edited for this order.",
                changes={"before": _order_audit_state(order),
                         "after": _order_audit_state(order),
                         "error_code": "order_not_editable"},
                outcome="failure", request_id=request_id,
            )
            return Response({"detail": "Files can no longer be edited for this order."}, status=409)

        action = request.data.get("action")
        params = request.data.get("params") or {}
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except json.JSONDecodeError:
                return Response({"detail": "Invalid params JSON."}, status=400)
        try:
            with transaction.atomic():
                order = lock_pricing_order(order)
                order_file = get_object_or_404(OrderFile, pk=file_pk, order=order)
                before = {"file": _file_audit_state(order_file), "order": _order_audit_state(order)}
                apply_edit(order_file, action, params)
                if order.catalogue_product_id:
                    order_file.replaced_by_admin = False
                    order_file.rendered_by_admin = False
                    order_file.save(update_fields=["replaced_by_admin", "rendered_by_admin"])
                if settings.ASYNC_FILE_PROCESSING_ENABLED:
                    queue_order_processing(order, [order_file])
                else:
                    ensure_order_file_analysis(order_file)
                    reprice_order(order)
                log_activity(
                    user, "order.file_edit", object_type="order",
                    object_repr=order.tracking_id, object_id=order.pk,
                    detail=f"Applied {action} to {order_file.file_name}.",
                    changes={
                        "before": before,
                        "after": {"file": _file_audit_state(order_file),
                                  "order": _order_audit_state(order)},
                        "file_id": order_file.pk,
                        "edit_action": action,
                    },
                    request_id=request_id,
                )
        except PricingLocked as exc:
            return _pricing_failure(request, order, exc)
        except FileEditError:
            log_activity(
                user, "order.file_edit", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="The requested file edit could not be applied.",
                changes={"before": before, "after": before, "error_code": "invalid_file_edit"},
                outcome="failure", request_id=request_id,
            )
            return Response(_safe_file_error(), status=400)
        return _order_response(request, order)


def _file_read(field) -> bytes:
    field.open("rb")
    try:
        return field.read()
    finally:
        field.close()


def _may_read_file(request, order: Order) -> bool:
    return can_access_order(request, order)


class OrderFilePreviewView(APIView):
    """Stream an uploaded file back for preview or download.

    ``?variant=`` picks which revision to serve — ``original`` (what the client
    uploaded), ``edited`` (after the client's crop/split/resize) or ``final``
    (after the admin's page selection). Documents are served as-is here and
    rendered through ``OrderFileTextPreviewView`` instead.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [PreviewThrottle]

    VARIANTS = ("edited", "original", "final")

    def get(self, request, order_pk, file_pk):
        order, order_file = _accessible_file(request, order_pk, file_pk)

        variant = request.query_params.get("variant", "edited")
        if variant not in self.VARIANTS:
            return Response({"detail": "Unknown file variant.", "code": "invalid_variant"}, status=400)
        if variant == "final" and not (
            request.user.is_authenticated and request.user.can_review_orders
        ):
            raise Http404
        if variant == "original":
            field, content_type, name = order_file.file, order_file.content_type, order_file.file_name
        elif variant == "final":
            field = order_file.final_file or order_file.print_file
            content_type = order_file.print_content_type
            name = order_file.print_file_name
        else:
            field = order_file.edited_file or order_file.file
            content_type = order_file.content_type
            name = order_file.file_name

        if not field:
            return Response({"detail": "That version of the file does not exist.",
                             "code": "file_version_unavailable"}, status=404)

        return private_file_response(
            field, filename=name or order_file.file_name,
            claimed_type=content_type or "",
            download=request.query_params.get("download") == "1",
        )


class OrderFileTextPreviewView(APIView):
    """Extracted contents of a Word/Excel/PowerPoint/text upload.

    Browsers cannot render these formats natively, so the server pulls the text
    out of the container and returns a structured payload the UI displays.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [PreviewThrottle]

    def get(self, request, order_pk, file_pk):
        order, order_file = _accessible_file(request, order_pk, file_pk)

        try:
            preview = build_preview(order_file.file_name, _file_read(order_file.file))
        except PreviewError:
            return Response({"detail": "This document could not be previewed.",
                             "code": "preview_unavailable"}, status=415)
        return Response({
            **preview.as_dict(),
            "file_name": order_file.file_name,
            "page_count": order_file.page_count,
        })


def _status_label(status_value: str) -> str:
    try:
        return Order.Status(status_value).label
    except ValueError:
        return status_value


class TrackOrderView(APIView):
    """Verify guest credentials and establish a short-lived guest-order cookie."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [TrackingThrottle]

    def post(self, request):
        tracking_id = str(request.data.get("tracking_id") or "").strip()
        contact = str(request.data.get("contact") or "").strip()
        if not tracking_id:
            return Response({"detail": "Enter a tracking ID.", "code": "tracking_id_required"}, status=400)

        user = request.user if request.user.is_authenticated else None
        order = None
        if user:
            candidate = Order.objects.filter(tracking_id=tracking_id.upper().replace(" ", "")).first()
            if candidate and (candidate.user_id == user.pk or user.can_review_orders):
                order = candidate
        else:
            if not contact:
                return Response({"detail": "Enter the contact used for this order.",
                                 "code": "contact_required"}, status=400)
            order = verified_guest_order(request, tracking_id, contact)

        if order is None:
            return Response({"detail": "The tracking ID and contact do not match an order.",
                             "code": "order_not_found"}, status=404)

        payload = {
            "id": order.id,
            "tracking_id": order.tracking_id,
            "status": order.status,
            "status_display": order.get_status_display(),
            "client_name": order.client_display_name,
            "subtotal_peso": order.subtotal / 100,
            "amount_paid_peso": order.amount_paid / 100,
            "balance_due_peso": order.balance_due / 100,
            "reprint_count": order.reprint_count,
            "files": [{"id": f.id, "file_name": f.file_name, "page_count": f.page_count,
                       "file_type": f.file_type, "current_version": f.current_version}
                      for f in order.files.all()],
            "history": [
                {"to_status": h.to_status,
                 "to_status_display": _status_label(h.to_status),
                 "note": h.note, "created_at": h.created_at}
                for h in order.history.all()
            ],
            "created_at": order.created_at,
            "updated_at": order.updated_at,
        }
        response = Response(payload)
        if order.user_id is None and not (user and user.can_review_orders):
            issue_guest_cookie(response, order)
        return response


class LegacyTrackingExchangeView(APIView):
    """Temporary GET-link migration bridge; disabled by default in production."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [TrackingThrottle]

    def get(self, request, tracking_id: str):
        order = verified_guest_order(
            request, tracking_id, str(request.query_params.get("contact") or ""),
        )
        if order is None:
            return Response({"detail": "The tracking ID and contact do not match an order.",
                             "code": "order_not_found"}, status=404)
        response = Response({"detail": "Guest access established.", "order_id": order.pk})
        issue_guest_cookie(response, order)
        return response


# ===================================================================== admin
class AdminOrderListView(APIView):
    """Review queue sorted by submission time (PRD §4.2 #1)."""

    permission_classes = [permissions.IsAuthenticated, IsShopStaff]

    def get(self, request):
        orders = Order.objects.select_related("user").prefetch_related("files", "promotions")
        status_filter = request.query_params.get("status")
        if status_filter:
            orders = orders.filter(status=status_filter)
        search = request.query_params.get("search", "").strip()
        if search:
            orders = orders.filter(
                Q(tracking_id__icontains=search) | Q(guest_name__icontains=search)
                | Q(user__email__icontains=search) | Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search) | Q(guest_contact_value__icontains=search)
            )
        orders = orders.order_by("-created_at", "-id")
        return paginate(orders, request, AdminOrderListSerializer)


class AdminOrderDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsShopStaff]

    def get(self, request, pk):
        order = get_object_or_404(Order, pk=pk)
        sync_print_jobs(order)  # refresh Epson state before showing
        return Response(AdminOrderSerializer(order).data)

    def delete(self, request, pk):
        """Soft-delete an order while retaining financial and audit evidence."""
        order = get_object_or_404(Order, pk=pk)
        if not request.user.is_shop_admin:
            state = _order_audit_state(order)
            log_activity(
                request.user, "order.delete", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="Only a shop admin can delete an order.",
                changes={"before": state, "after": state, "error_code": "admin_required"},
                outcome="failure", request_id=str(getattr(request, "request_id", "") or ""),
            )
            return Response({"detail": "Only a shop admin can delete an order."},
                            status=403)
        request_id = str(getattr(request, "request_id", "") or "")
        reason = str(request.data.get("reason") or "").strip()
        if not reason:
            state = _order_audit_state(order)
            log_activity(
                request.user, "order.delete", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="A deletion reason is required.",
                changes={"before": state, "after": state,
                         "error_code": "deletion_reason_required"},
                outcome="failure", request_id=request_id,
            )
            return Response({"detail": "A deletion reason is required.",
                             "code": "deletion_reason_required"}, status=400)

        from .services import DeletionBlocked, soft_delete_order

        try:
            soft_delete_order(
                order,
                actor=request.user,
                reason=reason,
                override_reason=str(request.data.get("override_reason") or ""),
                request_id=request_id,
            )
        except DeletionBlocked as exc:
            order.refresh_from_db()
            state = _order_audit_state(order)
            log_activity(
                request.user, "order.delete", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail=exc.detail,
                changes={"before": state, "after": state, "error_code": exc.code},
                outcome="failure", request_id=request_id,
            )
            return Response({"detail": exc.detail, "code": exc.code}, status=409)
        except ValueError as exc:
            state = _order_audit_state(order)
            log_activity(
                request.user, "order.delete", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail=str(exc),
                changes={"before": state, "after": state, "error_code": "deletion_rejected"},
                outcome="failure", request_id=request_id,
            )
            return Response({"detail": str(exc), "code": "deletion_rejected"}, status=400)
        return Response(status=204)


class AdminOrderFinancialAdjustmentView(APIView):
    """Admin-only, audited post-payment subtotal correction."""

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def post(self, request, pk):
        order = get_object_or_404(Order, pk=pk)
        request_id = str(getattr(request, "request_id", "") or "")
        serializer = FinancialAdjustmentWriteSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except serializers.ValidationError as exc:
            state = _order_audit_state(order)
            log_activity(
                request.user, "order.financial_adjustment", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="Financial adjustment validation failed.",
                changes={"before": state, "after": state, "errors": exc.detail,
                         "error_code": "invalid_adjustment"},
                outcome="failure", request_id=request_id,
            )
            raise
        from .services.adjustments import AdjustmentRejected, adjust_order_price

        try:
            adjust_order_price(
                order,
                delta=serializer.validated_data["delta"],
                reason=serializer.validated_data["reason"],
                actor=request.user,
                request_id=request_id,
                collect_cash=serializer.validated_data["collect_cash"],
            )
        except AdjustmentRejected as exc:
            log_activity(
                request.user, "order.financial_adjustment", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail=exc.detail, outcome="failure", request_id=request_id,
                changes={
                    "before": _order_audit_state(order),
                    "after": _order_audit_state(order),
                    "delta": serializer.validated_data["delta"],
                    "error_code": exc.code,
                },
            )
            response_status = 400 if exc.code in {
                "reason_required", "invalid_delta", "invalid_subtotal", "invalid_collection",
            } else 409
            return Response({"detail": exc.detail, "code": exc.code}, status=response_status)
        order.refresh_from_db()
        return Response(AdminOrderSerializer(order).data, status=201)


class AdminOrderActionView(APIView):
    """Approve / Reject / Request Revision / Hold / Reprint / Ready / Complete / Cancel.

    Open to admins *and* approvers (``IsShopStaff``) — approving submitted print
    orders is exactly the job the approver role exists for. Money-side actions
    and the catalogue-only in-house completion shortcut remain owner-only.
    """

    permission_classes = [permissions.IsAuthenticated, IsShopStaff]

    ADMIN_ACTIONS = {
        "cancel", "reject", "record_payment", "complete_in_house", "reopen",
    }

    ALLOWED = {
        "approve": {Order.Status.PENDING_REVIEW},
        "complete_in_house": {Order.Status.PENDING_REVIEW},
        "reject": {Order.Status.PENDING_REVIEW, Order.Status.AWAITING_PAYMENT, Order.Status.ON_HOLD,
                   Order.Status.PRINT_CANCELLED},
        "request_revision": {Order.Status.PENDING_REVIEW},
        "hold": {Order.Status.PRINTING, Order.Status.APPROVED_QUEUED},
        "resolve_hold": {Order.Status.ON_HOLD},
        "ready": {Order.Status.PRINTING, Order.Status.ON_HOLD, Order.Status.APPROVED_QUEUED},
        "complete": {Order.Status.PRINTED_READY},
        # Terminal orders must be explicitly reopened before another print run.
        "reprint": {Order.Status.ON_HOLD, Order.Status.APPROVED_QUEUED, Order.Status.PRINTING,
                    Order.Status.PRINTED_READY, Order.Status.PRINT_CANCELLED},
        "cancel": {Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT, Order.Status.PENDING_REVIEW,
                   Order.Status.APPROVED_QUEUED, Order.Status.PRINTING, Order.Status.ON_HOLD,
                   Order.Status.PRINTED_READY, Order.Status.PRINT_CANCELLED,
                   Order.Status.REVISION_REQUESTED},
        "record_payment": {Order.Status.AWAITING_PAYMENT, Order.Status.PENDING_REVIEW,
                           Order.Status.APPROVED_QUEUED, Order.Status.PRINTING, Order.Status.ON_HOLD,
                           Order.Status.PRINTED_READY, Order.Status.COMPLETED},
        "reopen": {Order.Status.COMPLETED, Order.Status.REJECTED, Order.Status.CANCELLED},
    }

    def _failure_audit(self, request, order: Order, action: str, detail: str, *,
                       code: str = "action_rejected") -> None:
        log_activity(
            request.user,
            f"order.{action}",
            object_type="order",
            object_repr=order.tracking_id,
            object_id=order.pk,
            detail=detail,
            changes={
                "before": _order_audit_state(order),
                "after": _order_audit_state(order),
                "error_code": code,
            },
            outcome="failure",
            request_id=str(getattr(request, "request_id", "") or ""),
        )

    def _failure_response(self, request, order: Order, action: str, detail: str, *,
                          status_code: int = 409, code: str = "action_rejected") -> Response:
        self._failure_audit(request, order, action, detail, code=code)
        return Response({"detail": detail, "code": code}, status=status_code)

    def post(self, request, pk, action: str):
        order = get_object_or_404(Order, pk=pk)
        allowed = self.ALLOWED.get(action)
        if not allowed:
            return Response({"detail": f"Unknown action '{action}'."}, status=400)

        note = str(request.data.get("note") or request.data.get("reason") or "").strip()
        request_id = str(getattr(request, "request_id", "") or "")
        initial_status = order.status
        initial_state = _order_audit_state(order)
        refund_count = 0
        recorded_amount = 0
        action_outcome = "success"
        action_detail = ""
        action_changes = {}

        if action in self.ADMIN_ACTIONS and not request.user.is_shop_admin:
            return self._failure_response(
                request, order, action,
                f"Only a shop admin can {action.replace('_', ' ')} an order.",
                status_code=403, code="admin_required",
            )
        if order.status not in allowed:
            return self._failure_response(
                request, order, action,
                f"Cannot {action.replace('_', ' ')} an order in status '{order.status}'.",
                code="invalid_transition",
            )
        if action in {"approve", "complete_in_house", "reprint"} and order.processing_status != "ready":
            return self._failure_response(
                request, order, action,
                "Wait for all file processing to finish before releasing this order.",
                code="files_processing",
            )

        if action in {"complete_in_house", "approve"} and order.catalogue_product_id:
            source_files = list(order.files.all())
            if not source_files or any(
                not source.replaced_by_admin or not source.final_file for source in source_files
            ):
                verb = "complete" if action == "complete_in_house" else "approve"
                return self._failure_response(
                    request, order, action,
                    f"Upload the shop-prepared layout through Replace file before trying to {verb} "
                    "this catalogue order. Automatic preparation of the raw customer file is not allowed.",
                    code="catalogue_layout_required",
                )
        if action == "complete_in_house" and not order.catalogue_product_id:
            return self._failure_response(
                request, order, action,
                "In-house completion is only available for catalogue orders.",
                code="catalogue_required",
            )
        if action == "reopen" and not note:
            return self._failure_response(
                request, order, action, "A reopen reason is required.",
                status_code=400, code="reason_required",
            )

        try:
            if action == "approve":
                blocked = unprintable_files(order)
                if blocked:
                    return self._failure_response(
                        request, order, action,
                        "Convert these to PDF (or replace them) before approving: "
                        + ", ".join(file.file_name for file in blocked)
                        + ". The printer only accepts PDF and image files.",
                        code="files_not_printable",
                    )
                order = transition_order(
                    order, Order.Status.APPROVED_QUEUED, note=note,
                    actor=request.user, request_id=request_id,
                    audit_action="order.approval_transition",
                    expected_status=initial_status,
                )
                try:
                    jobs = submit_order_to_printer(
                        order, actor=request.user, request_id=request_id,
                    )
                except Exception:  # noqa: BLE001 - keep a durable failed-run trail
                    log.exception("Printer submission failed after approving order %s", order.tracking_id)
                    try:
                        order = transition_order(
                            order, Order.Status.ON_HOLD,
                            note="Printer submission failed; review the order before retrying.",
                            actor=request.user, request_id=request_id,
                            expected_status=Order.Status.APPROVED_QUEUED,
                        )
                    except TransitionRejected:
                        order.refresh_from_db()
                    record_operational_audit(
                        "order.approve", order=order, actor=request.user,
                        request_id=request_id, outcome="failure",
                        detail="The printer could not accept this order. It is on hold for review.",
                        changes={
                            "before": initial_state,
                            "after": _order_audit_state(order),
                            "error_code": "printer_submission_failed",
                        },
                    )
                    return self._failure_response(
                        request, order, "approval_attempt",
                        "The printer could not accept this order. It is on hold for review.",
                        status_code=502, code="printer_submission_failed",
                    )
                failed = [job for job in jobs if job.status == PrintJob.JobStatus.FAILED]
                failed_count = len(failed)
                executed_count = sum(job.status == PrintJob.JobStatus.EXECUTED for job in jobs)
                queued_count = sum(
                    job.status == PrintJob.JobStatus.CREATED and job.stage == PrintJob.Stage.CREATED
                    for job in jobs
                )
                if not jobs or failed_count == len(jobs):
                    detail = (
                        f"All print jobs failed to submit: {failed[0].error_message}"
                        if failed else "No print jobs could be created."
                    )
                    order = transition_order(
                        order, Order.Status.ON_HOLD, note=detail,
                        actor=request.user, request_id=request_id,
                        audit_action="order.approval_hold",
                        expected_status=Order.Status.APPROVED_QUEUED,
                    )
                    action_outcome = "failure"
                    action_detail = detail
                    action_changes = {
                        "before": initial_state,
                        "after": _order_audit_state(order),
                        "attempted": len(jobs),
                        "executed": 0,
                        "failed": failed_count,
                        "job_ids": [job.pk for job in jobs],
                        "error_code": "printer_submission_failed",
                    }
                elif failed_count:
                    action_outcome = "partial_failure"
                    action_detail = (
                        f"Submitted {executed_count} print job(s); {failed_count} failed; "
                        f"{queued_count} queued."
                    )
                    action_changes = {
                        "before": initial_state,
                        "after": _order_audit_state(order),
                        "attempted": len(jobs),
                        "executed": executed_count,
                        "queued": queued_count,
                        "failed": failed_count,
                        "job_ids": [job.pk for job in jobs],
                        "error_code": "printer_submission_partial_failure",
                    }
                else:
                    action_detail = (
                        f"Queued {queued_count} print job(s)."
                        if queued_count
                        else f"Submitted {executed_count} print job(s)."
                    )
                    action_changes = {
                        "before": initial_state,
                        "after": _order_audit_state(order),
                        "attempted": len(jobs),
                        "executed": executed_count,
                        "queued": queued_count,
                        "failed": 0,
                        "job_ids": [job.pk for job in jobs],
                    }
            elif action == "complete_in_house":
                order = transition_order(
                    order, Order.Status.COMPLETED,
                    note=note or "Printed in-house; no Epson job submitted.",
                    actor=request.user, request_id=request_id,
                    expected_status=initial_status,
                )
            elif action == "reprint":
                reprint_audit = {}
                response = self._reprint(
                    request, order, note, request_id, audit=reprint_audit,
                )
                if response is not None:
                    return response
                action_outcome = reprint_audit.get("outcome", "success")
                action_detail = reprint_audit.get("detail", "")
                action_changes = reprint_audit.get("changes", {})
            elif action in {"reject", "cancel"}:
                target = Order.Status.REJECTED if action == "reject" else Order.Status.CANCELLED
                reason = "rejected_by_shop" if action == "reject" else "cancelled"
                from apps.payments.services import refund_order

                with transaction.atomic():
                    order = transition_order(
                        order, target, note=note, actor=request.user, request_id=request_id,
                        expected_status=initial_status,
                    )
                    refund_count = refund_order(order, reason=reason, actor=request.user, request_id=request_id)
                request_order_print_cancellation(order)
            elif action == "request_revision":
                if not note:
                    return self._failure_response(
                        request, order, action,
                        "Add a message for the customer — it is shown with the revision request.",
                        status_code=400, code="reason_required",
                    )
                with transaction.atomic():
                    locked = Order.objects.select_for_update().get(pk=order.pk)
                    locked.revision_note = note
                    locked.save(update_fields=["revision_note", "updated_at"])
                    order = transition_order(
                        locked, Order.Status.REVISION_REQUESTED, note=note,
                        actor=request.user, request_id=request_id,
                        expected_status=initial_status,
                    )
            elif action == "hold":
                order = transition_order(
                    order, Order.Status.ON_HOLD, note=note,
                    actor=request.user, request_id=request_id,
                    expected_status=initial_status,
                )
            elif action == "resolve_hold":
                order = transition_order(
                    order, Order.Status.APPROVED_QUEUED,
                    note=note or "Printer issue resolved",
                    actor=request.user, request_id=request_id,
                    expected_status=initial_status,
                )
                sync_print_jobs(order)
            elif action == "ready":
                order = transition_order(
                    order, Order.Status.PRINTED_READY, note=note or "Ready for pickup",
                    actor=request.user, request_id=request_id,
                    expected_status=initial_status,
                )
            elif action == "complete":
                order = transition_order(
                    order, Order.Status.COMPLETED, note=note or "Picked up and settled",
                    actor=request.user, request_id=request_id,
                    expected_status=initial_status,
                )
            elif action == "reopen":
                order = reopen_order(
                    order, actor=request.user, reason=note, request_id=request_id,
                )
            elif action == "record_payment":
                from apps.payments.services import record_manual_payment

                recorded_amount = record_manual_payment(order, actor=request.user)
                if recorded_amount == 0:
                    return self._failure_response(
                        request, order, action, "This order has no balance due.",
                        code="no_balance_due",
                    )
                order.refresh_from_db()
        except TransitionRejected as exc:
            return self._failure_response(
                request, order, action, exc.detail, code=exc.code,
            )

        order.refresh_from_db()
        detail = action_detail or (
            f"Action: {action}. Subtotal {order.subtotal / 100:.2f} PHP; "
            f"{order.amount_paid / 100:.2f} PHP paid; "
            f"refunded {order.refunded_amount / 100:.2f} PHP."
            if action in {"cancel", "record_payment", "reject"}
            else "Catalogue job completed in-house; no Epson job submitted."
            if action == "complete_in_house"
            else note or f"Order action completed: {action}."
        )
        changes = {
            "before": initial_state,
            "after": _order_audit_state(order),
        }
        changes.update(action_changes)
        if action in {"cancel", "reject"}:
            changes["refunds_requested"] = refund_count
        if action == "record_payment":
            changes["recorded_amount"] = recorded_amount
        if action == "reprint":
            changes["reprint_count"] = order.reprint_count
        log_activity(
            request.user, f"order.{action}", object_type="order",
            object_repr=order.tracking_id, object_id=order.pk,
            detail=detail, changes=changes, request_id=request_id,
            outcome=action_outcome,
        )
        return Response(AdminOrderSerializer(order).data)

    def _reprint(self, request, order: Order, note: str, request_id: str = "", *,
                 file_ids=None, source_jobs=None, audit: dict | None = None):
        """Create a fresh Epson run while retaining every prior job and outcome."""
        if order.status not in self.ALLOWED["reprint"]:
            return self._failure_response(
                request, order, "reprint",
                f"Cannot reprint an order in status '{order.status}'.",
                code="invalid_transition",
            )
        if order.processing_status != "ready":
            return self._failure_response(
                request, order, "reprint",
                "Wait for all file processing to finish before reprinting this order.",
                code="files_processing",
            )

        if source_jobs is None and ("job_ids" in request.data or "job_id" in request.data):
            raw_ids = (
                request.data.get("job_ids")
                if "job_ids" in request.data
                else [request.data.get("job_id")]
            )
            if isinstance(raw_ids, str):
                raw_ids = [raw_ids]
            if not isinstance(raw_ids, (list, tuple)):
                raw_ids = []
            try:
                requested_ids = {int(job_id) for job_id in raw_ids}
            except (TypeError, ValueError):
                return self._failure_response(
                    request, order, "reprint", "Print job IDs must be integers.",
                    status_code=400, code="invalid_job_ids",
                )
            if not requested_ids:
                return self._failure_response(
                    request, order, "reprint", "Select at least one failed print job.",
                    status_code=400, code="job_ids_required",
                )
            source_jobs = list(PrintJob.objects.filter(pk__in=requested_ids, order=order))
            if {job.pk for job in source_jobs} != requested_ids:
                return self._failure_response(
                    request, order, "reprint", "Selected print jobs do not belong to this order.",
                    status_code=404, code="jobs_not_found",
                )

        source_jobs = list(source_jobs) if source_jobs is not None else None
        if source_jobs is not None:
            source_jobs = list({job.pk: job for job in source_jobs}.values())
            if not source_jobs:
                return self._failure_response(
                    request, order, "reprint", "Select at least one failed print job.",
                    status_code=400, code="job_ids_required",
                )
            if any(job.order_id != order.pk for job in source_jobs):
                return self._failure_response(
                    request, order, "reprint", "Selected print jobs do not belong to this order.",
                    status_code=404, code="jobs_not_found",
                )
            if any(job.status not in {
                PrintJob.JobStatus.FAILED, PrintJob.JobStatus.CANCELED,
            } for job in source_jobs):
                return self._failure_response(
                    request, order, "reprint",
                    "Only failed or canceled print jobs can be resubmitted.",
                    code="invalid_job_state",
                )
            if any(
                job.order_file_id is None or not job.order_file.print_ready
                for job in source_jobs
            ):
                return self._failure_response(
                    request, order, "reprint", "The selected jobs have no retryable print files.",
                    code="files_not_printable",
                )
        else:
            blocked = unprintable_files(order)
            if blocked:
                return self._failure_response(
                    request, order, "reprint",
                    "Convert these to PDF (or replace them) before reprinting: "
                    + ", ".join(file.file_name for file in blocked),
                    code="files_not_printable",
                )

        order_file_ids = file_ids if file_ids is not None else (
            request.data.get("file_ids") or []
        )
        if isinstance(order_file_ids, str):
            order_file_ids = [order_file_ids]
        if not order_file_ids:
            single = request.data.get("file_id")
            order_file_ids = [single] if single else []

        targets = None
        if source_jobs is None:
            if not printable_files(order):
                return self._failure_response(
                    request, order, "reprint", "This order has no printable files.",
                    code="no_printable_files",
                )
            if order_file_ids:
                targets = list(order.files.filter(pk__in=order_file_ids))
                if not targets:
                    return self._failure_response(
                        request, order, "reprint", "No matching files on this order.",
                        status_code=404, code="files_not_found",
                    )

        retained_job_ids = [job.pk for job in source_jobs] if source_jobs is not None else None
        if retained_job_ids is not None:
            log_activity(
                request.user, "order.resubmit_attempt", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="Selected failed print jobs claimed for exact resubmission.",
                changes={
                    "before": _order_audit_state(order),
                    "attempted": len(retained_job_ids),
                    "retained_job_ids": retained_job_ids,
                    "mutation": "pending",
                },
                outcome="attempted",
                request_id=request_id,
            )

        initial_status = order.status
        try:
            with transaction.atomic():
                locked = Order.objects.select_for_update().get(pk=order.pk)
                if locked.status != initial_status:
                    raise TransitionRejected(
                        "invalid_transition",
                        "The order changed before the reprint could be claimed.",
                        current_status=locked.status,
                        target_status=Order.Status.APPROVED_QUEUED,
                    )
                locked.reprint_count += 1
                locked.save(update_fields=["reprint_count", "updated_at"])
                order = transition_order(
                    locked, Order.Status.APPROVED_QUEUED,
                    note=note or f"Reprint #{locked.reprint_count} claimed for submission",
                    actor=request.user, request_id=request_id,
                    audit_action="order.reprint_transition",
                    changes={"reprint_count": locked.reprint_count},
                    expected_status=initial_status,
                    record_same_status=True,
                )
            if source_jobs is not None:
                jobs = resubmit_print_jobs(
                    order, source_jobs, actor=request.user, request_id=request_id,
                )
            else:
                jobs = submit_order_to_printer(
                    order, reprint=True, order_files=targets,
                    actor=request.user, request_id=request_id,
                )
        except TransitionRejected as exc:
            return self._failure_response(
                request, order, "reprint", exc.detail, code=exc.code,
            )
        except Exception:  # noqa: BLE001 - preserve the claimed run and surface a safe error
            log.exception("Printer reprint failed for order %s", order.tracking_id)
            try:
                order = transition_order(
                    order, Order.Status.ON_HOLD,
                    note="Reprint submission failed; review the order before retrying.",
                    actor=request.user, request_id=request_id,
                    expected_status=Order.Status.APPROVED_QUEUED,
                )
            except TransitionRejected:
                order.refresh_from_db()
            return self._failure_response(
                request, order, "reprint",
                "The printer could not accept this reprint. The order is on hold for review.",
                status_code=502, code="printer_submission_failed",
            )

        failed = [job for job in jobs if job.status == PrintJob.JobStatus.FAILED]
        executed_count = sum(job.status == PrintJob.JobStatus.EXECUTED for job in jobs)
        queued_count = sum(
            job.status == PrintJob.JobStatus.CREATED and job.stage == PrintJob.Stage.CREATED
            for job in jobs
        )
        summary = note or f"Reprint #{order.reprint_count} sent to the printer"
        if failed:
            summary += f" — {len(failed)} job(s) failed to submit"
            if queued_count:
                summary += f"; {queued_count} queued"
        elif queued_count:
            summary += f" — {queued_count} job(s) queued"
        if not jobs or len(failed) == len(jobs):
            try:
                order = transition_order(
                    order, Order.Status.ON_HOLD, note=summary,
                    actor=request.user, request_id=request_id,
                    audit_action="order.reprint_hold",
                    expected_status=Order.Status.APPROVED_QUEUED,
                )
            except TransitionRejected as exc:
                return self._failure_response(
                    request, order, "reprint", exc.detail, code=exc.code,
                )
            outcome = "failure"
        elif failed:
            order.refresh_from_db()
            outcome = "partial_failure"
        else:
            order.refresh_from_db()
            outcome = "success"
        if audit is not None:
            changes = {
                "before": {"status": initial_status},
                "after": _order_audit_state(order),
                "attempted": len(jobs),
                "executed": executed_count,
                "queued": queued_count,
                "failed": len(failed),
                "job_ids": [job.pk for job in jobs],
            }
            if retained_job_ids is not None:
                changes["retained_job_ids"] = retained_job_ids
            audit.update({
                "outcome": outcome,
                "detail": summary,
                "changes": changes,
            })
        return None


def _may_write_revision(request, order: Order) -> bool:
    return can_access_order(request, order)


class OrderFileReuploadView(APIView):
    """Customer replacement upload (revision workflow) with version history.

    Allowed only while the order is in ``revision_requested`` — the one
    status where the PRD says the job is back with the client. The
    previous upload is snapshotted into OrderFileVersion first, so the
    shop keeps an audit trail of every version the customer sent.
    Ownership is enforced through the owner-or-tracking-ID gate below.
    """

    permission_classes = [permissions.AllowAny]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [UploadThrottle]

    def post(self, request, order_pk, file_pk):
        order, order_file = _accessible_file(request, order_pk, file_pk)
        if order.status != Order.Status.REVISION_REQUESTED:
            log_activity(
                request.user if request.user.is_authenticated else None,
                "order.file_reupload", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="Files can only be replaced while a revision is requested.",
                changes={"before": _order_audit_state(order),
                         "after": _order_audit_state(order),
                         "error_code": "invalid_order_status"},
                outcome="failure",
                request_id=str(getattr(request, "request_id", "") or ""),
            )
            return Response(
                {"detail": "Files can only be replaced while a revision is requested."},
                status=409,
            )
        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "Attach a file under the 'file' field."}, status=400)
        existing_size = sum(
            item.size for item in order.files.exclude(pk=file_pk)
        )
        try:
            item = validate_upload_batch([upload], existing_size=existing_size)[0]
        except UploadValidationError as exc:
            return Response(exc.as_dict(), status=400)

        # Criteria safeguard: the replacement file must still satisfy the
        # product/promotion rules attached to this order. File rules only —
        # order-level fields were enforced when the order was created, and
        # existing files keep the verdict they got back then (no retroactive
        # enforcement), so their dimensions are not re-decoded here.
        reupload_product = getattr(order, "catalogue_product", None)
        reupload_snapshot = order.promotions.select_related("promotion").first()
        try:
            merged_criteria = [
                rule for rule in merge_rules(
                    reupload_product.validation_criteria if reupload_product else [],
                    reupload_snapshot.promotion.validation_criteria if reupload_snapshot else [],
                )
                if rule["type"] != "required_fields"
            ]
        except CriteriaConflictError as exc:
            discard_staged_uploads([item.staged])
            return Response({"detail": exc.detail, "code": "criteria_conflict"}, status=400)
        if merged_criteria:
            uploads = criteria_uploads_from_order_files(
                order.files.exclude(pk=file_pk).exclude(file="")
            ) + criteria_uploads_from_validated(
                [item], with_dimensions=criterion_needs_dimensions(merged_criteria),
            )
            failures = evaluate_rules(merged_criteria, uploads=uploads)
            if failures:
                discard_staged_uploads([item.staged])
                return _criteria_rejection(failures)

        file_type = item.file_type
        spec = getattr(order_file, "specification", None)
        media_size = getattr(spec, "media_size", "ps_a4") or "ps_a4"
        pricing_locked = order.pricing_locked_at is not None or order.amount_paid > 0
        content = None
        page_count = None
        replacement_analysis = {}
        if not settings.ASYNC_FILE_PROCESSING_ENABLED or pricing_locked:
            content = item.staged.read()
            try:
                page_count = page_count_for(file_type, content, item.safe_name, media_size)
            except FileEditError:
                discard_staged_uploads([item.staged])
                return Response(_safe_file_error(), status=400)
            if pricing_locked:
                if file_type == OrderFile.FileType.PDF:
                    replacement_analysis = analyze_pdf(content, page_count=page_count)
                elif file_type == OrderFile.FileType.IMAGE:
                    replacement_analysis = analyze_image(content)
                else:
                    replacement_analysis = analyze_document_pages(page_count)

        actor = request.user if request.user.is_authenticated else None
        request_id = str(getattr(request, "request_id", "") or "")
        created_names = []
        old_names = []
        try:
            with transaction.atomic():
                order = lock_paid_file_replacement_order(order)
                order_file = get_object_or_404(OrderFile, pk=file_pk, order=order)
                before = {"file": _file_audit_state(order_file), "order": _order_audit_state(order)}
                pricing_locked = order.pricing_locked_at is not None or order.amount_paid > 0
                if pricing_locked and page_count is None:
                    content = item.staged.read()
                    page_count = page_count_for(file_type, content, item.safe_name, media_size)
                    if file_type == OrderFile.FileType.PDF:
                        replacement_analysis = analyze_pdf(content, page_count=page_count)
                    elif file_type == OrderFile.FileType.IMAGE:
                        replacement_analysis = analyze_image(content)
                    else:
                        replacement_analysis = analyze_document_pages(page_count)
                if pricing_locked:
                    if (
                        not order.catalogue_product_id
                        and order_file.selected_page_count != page_count
                    ):
                        raise PricingLocked(
                            "pricing_locked",
                            "This replacement changes the paid order's page count. Use an audited "
                            "financial adjustment instead of repricing it.",
                        )
                    prospective = quote_after_file_replacement(
                        order, order_file, page_count=page_count,
                        analysis=replacement_analysis,
                    )
                    if prospective.subtotal != order.subtotal:
                        raise PricingLocked(
                            "pricing_locked",
                            "This replacement changes the paid order's price. Use an audited "
                            "financial adjustment instead of repricing it.",
                        )

                old_names = [order_file.file.name, order_file.edited_file.name, order_file.final_file.name]
                with order_file.file.open("rb") as handle:
                    old_content = handle.read()
                archived = stage_bytes(
                    old_content,
                    filename=order_file.file.name.rsplit("/", 1)[-1] or item.safe_name,
                )
                version_name = activate_staged_upload(
                    archived,
                    storage_name_for(
                        order.tracking_id, "versions",
                        f"{order_file.pk}_v{order_file.current_version}_{archived.safe_name}",
                    ),
                )
                created_names.append(version_name)
                OrderFileVersion.objects.create(
                    order_file=order_file, version_number=order_file.current_version,
                    file=version_name,
                    file_name=order_file.file_name,
                    file_type=order_file.file_type, content_type=order_file.content_type,
                    size=order_file.size, page_count=order_file.page_count,
                    edit_actions=order_file.edit_actions, uploaded_by=actor,
                )
                new_name = activate_staged_upload(
                    item.staged,
                    storage_name_for(order.tracking_id, "original", item.safe_name),
                )
                created_names.append(new_name)
                order_file.file.name = new_name
                order_file.file_name = item.safe_name
                order_file.file_type = file_type
                order_file.content_type = item.content_type
                order_file.size = item.size
                order_file.checksum = item.checksum
                order_file.page_count = page_count or 1
                order_file.edit_actions = []
                order_file.page_selection = []
                order_file.color_analysis = {}
                order_file.color_page_overrides = {}
                order_file.edited_file = None
                order_file.final_file = None
                order_file.replaced_by_admin = False
                order_file.rendered_by_admin = False
                order_file.current_version += 1
                order_file.processing_status = (
                    "pending" if settings.ASYNC_FILE_PROCESSING_ENABLED else "ready"
                )
                order_file.processing_error_code = ""
                order_file.save()

                if settings.ASYNC_FILE_PROCESSING_ENABLED:
                    queue_order_processing(order, [order_file])
                else:
                    if (
                        order_file.file_type == OrderFile.FileType.DOCUMENT
                        and not order.catalogue_product_id
                    ):
                        render_document(order_file)
                    ensure_order_file_analysis(order_file)
                    rebuild_print_file(order_file)
                    if pricing_locked:
                        recalculate_locked_quote(order)
                    else:
                        reprice_order(order)
                OrderStatusHistory.objects.create(
                    order=order, from_status=order.status, to_status=order.status,
                    note=f"Client uploaded v{order_file.current_version} of '{item.safe_name}'",
                    actor=actor,
                )
                log_activity(
                    actor, "order.file_reupload", object_type="order",
                    object_repr=order.tracking_id, object_id=order.pk,
                    detail=f"Uploaded v{order_file.current_version} of '{item.safe_name}'.",
                    changes={
                        "before": before,
                        "after": {"file": _file_audit_state(order_file),
                                  "order": _order_audit_state(order)},
                        "file_id": order_file.pk,
                        "version": order_file.current_version,
                    },
                    request_id=request_id,
                )
                delete_storage_names_after_commit(old_names)
        except PricingLocked as exc:
            delete_storage_names_now(created_names)
            discard_staged_uploads([item.staged])
            return _pricing_failure(request, order, exc)
        except FileEditError:
            delete_storage_names_now(created_names)
            discard_staged_uploads([item.staged])
            log.warning("Could not process replacement for order file %s", file_pk, exc_info=True)
            return Response(_safe_file_error(), status=400)
        except Exception:
            delete_storage_names_now(created_names)
            discard_staged_uploads([item.staged])
            raise
        return _order_response(request, order)


class OrderResubmitView(APIView):
    """Customer hand-back: revision_requested -> pending_review.

    Requires at least one version-2+ file so an unchanged order cannot be
    bounced straight back into the review queue.
    """

    permission_classes = [permissions.AllowAny]
    parser_classes = [FormParser, JSONParser]

    def post(self, request, pk):
        order = _accessible_order(request, pk)
        request_id = str(getattr(request, "request_id", "") or "")
        if order.status != Order.Status.REVISION_REQUESTED:
            log_activity(
                request.user if request.user.is_authenticated else None,
                "order.resubmit", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="Only orders awaiting revision can be resubmitted.",
                changes={"before": _order_audit_state(order),
                         "after": _order_audit_state(order),
                         "error_code": "invalid_order_status"},
                outcome="failure", request_id=request_id,
            )
            return Response(
                {"detail": "Only orders awaiting revision can be resubmitted."},
                status=409,
            )
        if order.processing_status != "ready":
            log_activity(
                request.user if request.user.is_authenticated else None,
                "order.resubmit", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="Wait for revised file processing to finish before resubmitting.",
                changes={"before": _order_audit_state(order),
                         "after": _order_audit_state(order),
                         "error_code": "files_processing"},
                outcome="failure", request_id=request_id,
            )
            return Response(
                {"detail": "Wait for revised file processing to finish before resubmitting.",
                 "code": "files_processing"},
                status=409,
            )
        if not order.files.filter(current_version__gt=1).exists():
            log_activity(
                request.user if request.user.is_authenticated else None,
                "order.resubmit", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="Upload a revised file before resubmitting for review.",
                changes={"before": _order_audit_state(order),
                         "after": _order_audit_state(order),
                         "error_code": "revision_file_required"},
                outcome="failure", request_id=request_id,
            )
            return Response(
                {"detail": "Upload a revised file before resubmitting for review."},
                status=409,
            )
        try:
            order = transition_order(
                order,
                Order.Status.PENDING_REVIEW,
                note="Client resubmitted revised files",
                actor=request.user if request.user.is_authenticated else None,
                request_id=request_id,
                expected_status=Order.Status.REVISION_REQUESTED,
            )
        except TransitionRejected as exc:
            order.refresh_from_db()
            log_activity(
                request.user if request.user.is_authenticated else None,
                "order.resubmit", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail=exc.detail,
                changes={"before": _order_audit_state(order),
                         "after": _order_audit_state(order),
                         "error_code": exc.code},
                outcome="failure", request_id=request_id,
            )
            return Response({"detail": exc.detail, "code": exc.code}, status=409)
        return _order_response(request, order)


class AdminOrderSpecView(APIView):
    """Admin correction of ambiguous print parameters (PRD §4.2 #3).

    Changing the paper size (or the orientation / borderless flag) changes the
    printable area, so the file is re-fitted immediately and the order is
    re-quoted.
    """

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def patch(self, request, order_pk, spec_pk):
        order = get_object_or_404(Order, pk=order_pk)
        spec = get_object_or_404(PrintSpecification, pk=spec_pk, order=order)
        request_id = str(getattr(request, "request_id", "") or "")
        serializer = PrintSpecificationSerializer(spec, data=request.data, partial=True)
        try:
            serializer.is_valid(raise_exception=True)
        except serializers.ValidationError as exc:
            log_activity(
                request.user, "order.spec", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="Print specification validation failed.",
                changes={"before": _order_audit_state(order),
                         "spec_before": _spec_audit_state(spec),
                         "errors": exc.detail},
                outcome="failure", request_id=request_id,
            )
            raise
        try:
            with transaction.atomic():
                order = lock_paid_file_replacement_order(order)
                spec = get_object_or_404(PrintSpecification, pk=spec_pk, order=order)
                before = {"order": _order_audit_state(order), "spec": _spec_audit_state(spec)}
                serializer.instance = spec
                if order.catalogue_product_id:
                    serializer.validated_data["copies"] = 1
                serializer.save()
                pricing_locked = order.pricing_locked_at is not None or order.amount_paid > 0
                if spec.order_file:
                    if settings.ASYNC_FILE_PROCESSING_ENABLED and not pricing_locked:
                        queue_order_processing(order, [spec.order_file])
                    else:
                        rebuild_print_file(spec.order_file)
                        ensure_order_file_analysis(spec.order_file)
                        if pricing_locked:
                            recalculate_locked_quote(order)
                        else:
                            reprice_order(order)
                elif pricing_locked:
                    recalculate_locked_quote(order)
                else:
                    reprice_order(order)
                log_activity(
                    request.user, "order.spec", object_type="order",
                    object_repr=order.tracking_id, object_id=order.pk,
                    detail=f"File spec updated: {spec.order_file.file_name if spec.order_file else 'order'}.",
                    changes={
                        "before": before,
                        "after": {"order": _order_audit_state(order),
                                  "spec": _spec_audit_state(spec)},
                        "spec_id": spec.pk,
                    },
                    request_id=request_id,
                )
        except PricingLocked as exc:
            return _pricing_failure(request, order, exc)
        except FileEditError:
            log.warning("Could not rebuild print file for specification %s", spec.pk, exc_info=True)
            log_activity(
                request.user, "order.spec", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="The print specification could not be applied.",
                changes={"before": before, "after": before, "error_code": "invalid_file"},
                outcome="failure", request_id=request_id,
            )
            return Response(_safe_file_error(), status=400)
        return Response(AdminOrderSerializer(order).data)


class AdminOrderFileColorView(APIView):
    """Override detected page modes or rerun visible-colour analysis."""

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def patch(self, request, order_pk, file_pk):
        order = get_object_or_404(Order, pk=order_pk)
        order_file = get_object_or_404(OrderFile, pk=file_pk, order=order)
        request_id = str(getattr(request, "request_id", "") or "")

        def reject(detail, *, code="invalid_color_override", field=""):
            state = {"order": _order_audit_state(order), "file": _file_audit_state(order_file)}
            log_activity(
                request.user, "order.color", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk, detail=detail,
                changes={"before": state, "after": state,
                         "field": field, "error_code": code},
                outcome="failure", request_id=request_id,
            )
            return Response({"detail": detail}, status=400)

        reanalyze = request.data.get("reanalyze", False)
        if not isinstance(reanalyze, bool):
            return reject("reanalyze must be true or false.", code="invalid_boolean", field="reanalyze")

        overrides = request.data.get("overrides")
        normalized = {}
        if overrides is not None:
            if not isinstance(overrides, dict):
                return reject("overrides must map page numbers to color or mono.", field="overrides")
            for raw_page, mode in overrides.items():
                try:
                    page = int(raw_page)
                except (TypeError, ValueError):
                    return reject(f"Invalid page number: {raw_page}.", field="overrides")
                if str(page) != str(raw_page) or not 1 <= page <= order_file.page_count:
                    return reject(f"Page {raw_page} is outside this file.", field="overrides")
                if mode not in ("color", "mono"):
                    return reject(f"Page {page} must be color or mono.", field="overrides")
                normalized[str(page)] = mode

        try:
            with transaction.atomic():
                order = lock_pricing_order(order)
                order_file = get_object_or_404(OrderFile, pk=file_pk, order=order)
                if order_file.processing_status != "ready":
                    raise FileEditError("Wait for file processing to finish before changing page colours.")
                before = {"order": _order_audit_state(order), "file": _file_audit_state(order_file)}
                if overrides is not None:
                    order_file.color_page_overrides = normalized
                    order_file.save(update_fields=["color_page_overrides"])
                if settings.ASYNC_FILE_PROCESSING_ENABLED:
                    queue_order_processing(order, [order_file])
                else:
                    ensure_order_file_analysis(order_file, force=reanalyze)
                    reprice_order(order)
                log_activity(
                    request.user, "order.color", object_type="order",
                    object_repr=order.tracking_id, object_id=order.pk,
                    detail=f"Page colour updated: {order_file.file_name}.",
                    changes={
                        "before": before,
                        "after": {"order": _order_audit_state(order),
                                  "file": _file_audit_state(order_file)},
                        "file_id": order_file.pk,
                        "reanalyzed": reanalyze,
                    },
                    request_id=request_id,
                )
        except PricingLocked as exc:
            return _pricing_failure(request, order, exc)
        except FileEditError:
            log.warning("Could not update page colours for order file %s", file_pk, exc_info=True)
            return Response(_safe_file_error(), status=400)
        order.refresh_from_db()
        return Response({
            "order": AdminOrderSerializer(order).data,
            "file": OrderFileSerializer(order_file).data,
        })


class AdminOrderProductView(APIView):
    """Adjust an unpaid catalogue order's quantity from its price snapshot."""

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def patch(self, request, pk):
        order = get_object_or_404(Order, pk=pk)
        request_id = str(getattr(request, "request_id", "") or "")

        def reject(detail, code, *, status_code=409, payload=None):
            state = _order_audit_state(order)
            log_activity(
                request.user, "order.product_quantity", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk, detail=detail,
                changes={"before": state, "after": state, "error_code": code},
                outcome="failure", request_id=request_id,
            )
            return Response(payload or {"detail": detail}, status=status_code)

        if not order.catalogue_product_id:
            return reject(
                "Quantity adjustment is only available for catalogue orders.",
                "catalogue_required",
            )
        if order.status not in {
            Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT, Order.Status.PENDING_REVIEW,
            Order.Status.REVISION_REQUESTED,
        }:
            return reject("This order's status no longer allows quantity changes.", "invalid_order_status")
        if order.amount_paid != 0:
            return reject("Paid orders cannot change catalogue quantity.", "pricing_locked")
        if order.product_min_quantity_snapshot is None:
            return reject("This order's catalogue quantity snapshot is incomplete.", "quantity_snapshot_missing")

        bounds = SimpleNamespace(
            min_quantity=order.product_min_quantity_snapshot,
            max_quantity=order.product_max_quantity_snapshot,
        )
        try:
            quantity = validate_quantity(bounds, request.data.get("product_quantity"))
        except DjangoValidationError as exc:
            return reject(
                exc.messages[0], "invalid_quantity", status_code=400,
                payload={"product_quantity": exc.messages},
            )

        old_quantity = order.product_quantity
        old_subtotal = order.subtotal
        try:
            with transaction.atomic():
                order = lock_pricing_order(order)
                stale_final_names = []
                for order_file in order.files.all():
                    order_file.page_selection = []
                    stale_final_names.append(order_file.final_file.name)
                    order_file.final_file = None
                    order_file.replaced_by_admin = False
                    order_file.save(update_fields=["page_selection", "final_file", "replaced_by_admin"])
                delete_storage_names_after_commit(stale_final_names)
                order.product_quantity = quantity
                if order.product_paid_quantity is not None:
                    # The admin is setting how many pieces the shop produces, so the
                    # promotion's gift stays intact and the paid count moves under it.
                    # Leaving it at the old value would misreport the free pieces.
                    order.product_paid_quantity = max(0, quantity - order.product_bonus_quantity)
                order.save(update_fields=[
                    "product_quantity", "product_paid_quantity", "updated_at",
                ])
                reprice_order(order)
                detail = (
                    f"Quantity {old_quantity} -> {quantity} {order.product_unit_label_snapshot}; "
                    f"subtotal {old_subtotal / 100:.2f} -> {order.subtotal / 100:.2f} PHP."
                )
                OrderStatusHistory.objects.create(
                    order=order, from_status=order.status, to_status=order.status,
                    note=detail, actor=request.user,
                )
                log_activity(
                    request.user, "order.product_quantity", object_type="order",
                    object_repr=order.tracking_id, object_id=order.pk, detail=detail,
                    changes={
                        "before": {"order": {"product_quantity": old_quantity,
                                             "subtotal": old_subtotal}},
                        "after": {"order": {"product_quantity": quantity,
                                            "subtotal": order.subtotal}},
                        "unit_label": order.product_unit_label_snapshot,
                    },
                    request_id=request_id,
                )
        except PricingLocked as exc:
            return _pricing_failure(request, order, exc)
        return Response(AdminOrderSerializer(order).data)


class AdminOrderNotesView(APIView):
    """Save the order's internal notes (never shown to the client)."""

    permission_classes = [permissions.IsAuthenticated, IsShopStaff]

    def patch(self, request, pk):
        order = get_object_or_404(Order, pk=pk)
        request_id = str(getattr(request, "request_id", "") or "")
        notes = request.data.get("admin_notes", "")
        if not isinstance(notes, str):
            state = _order_audit_state(order)
            log_activity(
                request.user, "order.notes", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="admin_notes must be text.",
                changes={"before": state, "after": state, "error_code": "invalid_notes"},
                outcome="failure", request_id=request_id,
            )
            return Response({"admin_notes": "Must be text."}, status=400)
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=order.pk)
            before = {"order": _order_audit_state(order), "admin_notes": order.admin_notes}
            order.admin_notes = notes
            order.save(update_fields=["admin_notes", "updated_at"])
            log_activity(
                request.user, "order.notes", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                changes={
                    "before": before,
                    "after": {"order": _order_audit_state(order), "admin_notes": order.admin_notes},
                },
                request_id=request_id,
            )
        return Response(AdminOrderSerializer(order).data)


class AdminOrderFilePagesView(APIView):
    """Admin page selection — "which pages of this file should be printed?".

    Epson Connect has no page-range parameter, so the chosen pages are written
    into a prepared ``final_file`` that is uploaded to the printer instead of
    the original. Along the way every page is also fitted onto the paper's
    printable area (services/print_prep.py), and an Office/text upload is
    rendered into a printable PDF first so it has real pages to choose from.
    The order is re-quoted from the surviving pages so the customer is only
    charged for what actually comes out of the printer.
    """

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def patch(self, request, order_pk, file_pk):
        order = get_object_or_404(Order, pk=order_pk)
        order_file = get_object_or_404(OrderFile, pk=file_pk, order=order)
        request_id = str(getattr(request, "request_id", "") or "")

        def reject(detail, code):
            state = {"order": _order_audit_state(order), "file": _file_audit_state(order_file)}
            log_activity(
                request.user, "order.pages", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk, detail=detail,
                changes={"before": state, "after": state, "error_code": code},
                outcome="failure", request_id=request_id,
            )
            return Response({"detail": detail}, status=400)

        if order_file.file_type == OrderFile.FileType.IMAGE:
            return reject("Page selection does not apply to single-sheet image files.", "image_page_selection")

        raw = request.data.get("pages", request.data.get("page_selection"))
        if raw is None:
            return reject("Send a 'pages' array of page numbers.", "pages_required")
        try:
            pages = [int(page) for page in raw]
        except (TypeError, ValueError):
            return reject("Pages must be numbers.", "invalid_pages")

        try:
            with transaction.atomic():
                order = lock_paid_file_replacement_order(order)
                order_file = get_object_or_404(OrderFile, pk=file_pk, order=order)
                before = {"order": _order_audit_state(order), "file": _file_audit_state(order_file)}
                locked_price = order.pricing_locked_at is not None or order.amount_paid > 0
                if settings.ASYNC_FILE_PROCESSING_ENABLED and not locked_price:
                    selected = set_page_selection(order_file, pages)
                    queue_order_processing(order, [order_file])
                else:
                    selected = select_pages(order_file, pages)
                    ensure_order_file_analysis(order_file)
                    if locked_price:
                        recalculate_locked_quote(order)
                    else:
                        reprice_order(order)
                log_activity(
                    request.user, "order.pages", object_type="order",
                    object_repr=order.tracking_id, object_id=order.pk,
                    detail=f"Page selection: {order_file.page_selection_label}",
                    changes={
                        "before": before,
                        "after": {"order": _order_audit_state(order),
                                  "file": _file_audit_state(order_file)},
                        "file_id": order_file.pk,
                        "pages": selected,
                    },
                    request_id=request_id,
                )
        except PricingLocked as exc:
            return _pricing_failure(request, order, exc)
        except FileEditError:
            log.warning("Could not select pages for order file %s", order_file.pk, exc_info=True)
            log_activity(
                request.user, "order.pages", object_type="order",
                object_repr=order.tracking_id, object_id=order.pk,
                detail="The requested pages could not be selected.",
                changes={"before": before, "after": before, "error_code": "invalid_file"},
                outcome="failure", request_id=request_id,
            )
            return Response(_safe_file_error(), status=400)
        return Response({
            "order": AdminOrderSerializer(order).data,
            "selected_pages": selected,
            "label": order_file.page_selection_label,
            # What the printer can actually reach on this sheet — the UI shows
            # it next to the print settings.
            "print_area": print_area_label(
                getattr(getattr(order_file, "specification", None), "media_size", "ps_a4") or "ps_a4",
                bool(getattr(getattr(order_file, "specification", None), "borderless", False)),
            ),
        })


class AdminOrderFileReplaceView(APIView):
    """Swap an un-printable upload (e.g. a .docx) for a converted PDF.

    The original is kept for the audit trail; the converted upload becomes the
    print source, so the admin can convert the document in Word (or Google
    Docs) and release the order without asking the customer again. The
    converted file is then fitted onto the paper's printable area like any
    other printable upload.
    """

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, order_pk, file_pk):
        order = get_object_or_404(Order, pk=order_pk)
        order_file = get_object_or_404(OrderFile, pk=file_pk, order=order)
        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "Attach a file under the 'file' field."}, status=400)
        extension = upload.name.rsplit(".", 1)[-1].lower()
        if extension not in PRINTABLE_EXTENSIONS:
            return Response({"detail": (
                f"'{upload.name}' cannot be sent to the printer. Upload a PDF or an image."
            )}, status=400)
        existing_size = sum(item.size for item in order.files.all())
        try:
            item = validate_upload_batch([upload], existing_size=existing_size)[0]
        except UploadValidationError as exc:
            return Response(exc.as_dict(), status=400)

        file_type = item.file_type
        spec = getattr(order_file, "specification", None)
        media_size = getattr(spec, "media_size", "ps_a4") or "ps_a4"
        pricing_locked = order.pricing_locked_at is not None or order.amount_paid > 0
        content = None
        page_count = None
        analysis = {}
        if not settings.ASYNC_FILE_PROCESSING_ENABLED or pricing_locked:
            content = item.staged.read()
            try:
                page_count = page_count_for(file_type, content, item.safe_name, media_size)
                analysis = (
                    analyze_pdf(content, page_count=page_count)
                    if file_type == OrderFile.FileType.PDF
                    else analyze_image(content)
                )
            except (FileEditError, PreviewError):
                discard_staged_uploads([item.staged])
                log.warning("Could not validate replacement for order file %s", order_file.pk, exc_info=True)
                return Response(_safe_file_error(), status=400)

        request_id = str(getattr(request, "request_id", "") or "")
        created_names = []
        old_names = []
        try:
            with transaction.atomic():
                order = lock_file_replacement_order(order)
                order_file = get_object_or_404(OrderFile, pk=file_pk, order=order)
                old_subtotal = order.subtotal
                old_breakdown = list(order.quote_breakdown or [])
                old_file_type = order_file.file_type
                old_page_count = order_file.page_count
                pricing_locked = order.pricing_locked_at is not None or order.amount_paid > 0
                if pricing_locked:
                    if page_count is None:
                        content = item.staged.read()
                        page_count = page_count_for(file_type, content, item.safe_name, media_size)
                        analysis = (
                            analyze_pdf(content, page_count=page_count)
                            if file_type == OrderFile.FileType.PDF
                            else analyze_image(content)
                        )
                    if order_file.page_selection:
                        raise PricingLocked(
                            "pricing_locked",
                            "A paid order with an active page selection cannot be silently repriced by replacement.",
                        )
                    prospective = quote_after_file_replacement(
                        order, order_file, page_count=page_count, analysis=analysis,
                    )
                    if prospective.subtotal != old_subtotal:
                        raise PricingLocked(
                            "pricing_locked",
                            "This replacement changes the paid order's price. Use an audited financial adjustment "
                            "instead of repricing it.",
                        )

                old_names = [order_file.edited_file.name, order_file.final_file.name]
                new_name = activate_staged_upload(
                    item.staged,
                    storage_name_for(order.tracking_id, "edited", item.safe_name),
                )
                created_names.append(new_name)
                order_file.edited_file.name = new_name
                order_file.file_type = file_type
                order_file.content_type = item.content_type
                order_file.size = item.size
                order_file.checksum = item.checksum
                order_file.replaced_by_admin = True
                order_file.rendered_by_admin = False
                order_file.color_analysis = analysis
                order_file.page_count = page_count or 1
                # The conversion replaces the active source, so stale derived
                # artifacts are detached before the database reference switches.
                order_file.page_selection = []
                order_file.edit_actions = []
                order_file.final_file = None
                order_file.processing_status = "ready"
                order_file.processing_error_code = ""
                order_file.save(update_fields=[
                    "edited_file", "file_type", "content_type", "size", "checksum",
                    "replaced_by_admin", "rendered_by_admin", "color_analysis",
                    "page_count", "page_selection", "edit_actions", "final_file",
                    "processing_status", "processing_error_code",
                ])

                if settings.ASYNC_FILE_PROCESSING_ENABLED and not pricing_locked:
                    queue_order_processing(order, [order_file])
                else:
                    rebuild_print_file(order_file)
                    if pricing_locked:
                        order.quote_breakdown = [line_quote_data(line) for line in prospective.lines]
                        order.save(update_fields=["quote_breakdown", "updated_at"])
                    else:
                        ensure_order_file_analysis(order_file)
                        reprice_order(order)
                OrderStatusHistory.objects.create(
                    order=order, from_status=order.status, to_status=order.status,
                    note=f"Shop replaced '{order_file.file_name}' with a print-ready file",
                    actor=request.user,
                )
                log_activity(
                    request.user, "order.replace", object_type="order",
                    object_repr=order.tracking_id, object_id=order.pk,
                    detail=f"File replaced: {order_file.file_name} ({order_file.page_count} pages).",
                    changes={
                        "file_id": order_file.pk,
                        "before": {"file_type": old_file_type, "pages": old_page_count,
                                   "subtotal": old_subtotal, "quote_breakdown": old_breakdown},
                        "after": {"file_type": order_file.file_type, "pages": order_file.page_count,
                                  "subtotal": order.subtotal},
                        "pricing_locked": pricing_locked,
                        "processing_status": order.processing_status,
                        "quote_breakdown": order.quote_breakdown,
                    },
                    request_id=request_id,
                )
                delete_storage_names_after_commit(old_names)
        except PricingLocked as exc:
            delete_storage_names_now(created_names)
            discard_staged_uploads([item.staged])
            return _pricing_failure(request, order, exc)
        except (FileEditError, PrintPreparationError):
            delete_storage_names_now(created_names)
            discard_staged_uploads([item.staged])
            log.warning("Could not prepare replacement for order file %s", file_pk, exc_info=True)
            return Response(_safe_file_error(), status=400)
        except Exception:
            delete_storage_names_now(created_names)
            discard_staged_uploads([item.staged])
            raise
        return Response(AdminOrderSerializer(order).data)


class AdminResubmitView(APIView):
    """Retry selected failed/canceled jobs without reprinting successful segments."""

    permission_classes = [permissions.IsAuthenticated, IsShopStaff]

    def post(self, request, pk):
        order = get_object_or_404(Order, pk=pk)
        action_view = AdminOrderActionView()
        request_id = str(getattr(request, "request_id", "") or "")
        if order.status not in action_view.ALLOWED["reprint"]:
            return action_view._failure_response(
                request, order, "resubmit",
                f"Cannot resubmit print jobs for an order in status '{order.status}'.",
                code="invalid_transition",
            )
        if order.processing_status != "ready":
            return action_view._failure_response(
                request, order, "resubmit",
                "Wait for all file processing to finish before resubmitting print jobs.",
                code="files_processing",
            )

        raw_ids = request.data.get("job_ids")
        if raw_ids is None and request.data.get("job_id") is not None:
            raw_ids = [request.data.get("job_id")]
        if raw_ids is not None:
            raw_ids = raw_ids if isinstance(raw_ids, list) else [raw_ids]
            job_ids = []
            try:
                for value in raw_ids:
                    if isinstance(value, bool):
                        raise ValueError
                    job_id = int(value)
                    if job_id <= 0:
                        raise ValueError
                    if job_id not in job_ids:
                        job_ids.append(job_id)
            except (TypeError, ValueError):
                return action_view._failure_response(
                    request, order, "resubmit", "job_ids must contain positive print-job IDs.",
                    status_code=400, code="invalid_job_ids",
                )
            if not job_ids:
                return Response(
                    {"detail": "Select at least one failed print job.", "code": "job_ids_required"},
                    status=400,
                )
            failed = list(order.print_jobs.filter(pk__in=job_ids).select_related("order_file"))
            if {job.pk for job in failed} != set(job_ids):
                return action_view._failure_response(
                    request, order, "resubmit", "Selected print jobs do not belong to this order.",
                    status_code=404, code="jobs_not_found",
                )
        else:
            latest = order.print_jobs.order_by("-created_at", "-pk").first()
            failed = [] if latest is None else list(order.print_jobs.filter(
                run_id=latest.run_id,
                status__in=[PrintJob.JobStatus.FAILED, PrintJob.JobStatus.CANCELED],
            ).select_related("order_file"))

        if not failed:
            return Response({"detail": "No failed print jobs to resubmit."}, status=409)
        if any(job.status not in {
            PrintJob.JobStatus.FAILED, PrintJob.JobStatus.CANCELED,
        } for job in failed):
            return action_view._failure_response(
                request, order, "resubmit",
                "Only failed or canceled print jobs can be resubmitted.",
                code="invalid_job_state",
            )
        if any(job.order_file_id is None for job in failed):
            return Response(
                {"detail": "The failed jobs have no retryable files.", "code": "files_not_found"},
                status=409,
            )

        reprint_audit = {}
        response = action_view._reprint(
            request, order, "Retrying selected failed print jobs", request_id,
            source_jobs=failed, audit=reprint_audit,
        )
        if response is not None:
            return response

        order.refresh_from_db()
        retained_job_ids = [job.pk for job in failed]
        file_ids = list(dict.fromkeys(job.order_file_id for job in failed))
        log_activity(
            request.user, "order.resubmit", object_type="order",
            object_repr=order.tracking_id, object_id=order.pk,
            detail=reprint_audit.get("detail", "Selected failed print jobs resubmitted."),
            changes={
                "attempted": len(retained_job_ids),
                "retained_job_ids": retained_job_ids,
                "new_job_ids": reprint_audit.get("changes", {}).get("job_ids", []),
                "file_ids": file_ids,
                "after_status": order.status,
            },
            outcome=reprint_audit.get("outcome", "success"),
            request_id=request_id,
        )
        return Response(AdminOrderSerializer(order).data)
