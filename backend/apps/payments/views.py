import hmac
import hashlib
import logging
from datetime import datetime, timedelta

import requests
from django.conf import settings
from django.db.models import Count, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.activitylog.services import log_activity
from apps.orders.models import Order
from apps.orders.serializers import OrderOwnerSerializer
from apps.common.access import can_access_order, issue_guest_cookie, verified_guest_order
from apps.common.metrics import increment_counter
from apps.common.observability import emit_event
from apps.common.pagination import paginate
from apps.common.throttling import CheckoutThrottle

from apps.pricing.views import IsShopAdmin

from .models import Payment, PaymentSettings, SalesEntry
from .paymongo import PayMongoClient, PayMongoError
from . import services, webhook
from .checkout import OrderNotPayable

log = logging.getLogger(__name__)


class CheckoutSerializer(serializers.Serializer):
    order_id = serializers.IntegerField()
    method = serializers.ChoiceField(choices=["qrph", "pickup"], default="qrph")
    payment_type = serializers.ChoiceField(
        choices=[Order.PaymentType.FULL, Order.PaymentType.PARTIAL], required=False,
    )
    tracking_id = serializers.CharField(required=False, allow_blank=True)
    contact = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs.get("method", "qrph") == "qrph" and not attrs.get("payment_type"):
            raise serializers.ValidationError(
                {"payment_type": "Choose full or partial payment when paying by QR Ph."}
            )
        if attrs.get("method") == "pickup" and not PaymentSettings.get_solo().allow_pay_on_pickup:
            raise serializers.ValidationError(
                {"method": "Pay upon pickup is currently disabled by the shop."}
            )
        return attrs


class CheckoutView(APIView):
    """Create a QR Ph checkout (PaymentIntent -> attach -> QR image URL),
    or record the customer's choice to pay upon pickup."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [CheckoutThrottle]

    def post(self, request):
        serializer = CheckoutSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        order = get_object_or_404(Order, id=serializer.validated_data["order_id"])
        user = request.user if request.user.is_authenticated else None
        if user:
            # Staff use the admin payment workflow; customer checkout is owner-only.
            if order.user_id != user.pk:
                raise Http404
        elif not can_access_order(request, order):
            verified = verified_guest_order(
                request,
                str(serializer.validated_data.get("tracking_id") or ""),
                str(serializer.validated_data.get("contact") or ""),
            )
            if verified is None or verified.pk != order.pk:
                raise Http404
        if order.status not in (Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT):
            return Response({"detail": "This order is not payable.", "code": "order_not_payable"},
                            status=409)
        if order.processing_status != "ready":
            return Response({
                "detail": "Wait for file processing to finish before paying.",
                "code": "files_processing",
            }, status=409)
        method = serializer.validated_data.get("method", "qrph")

        if method == "pickup":
            try:
                services.choose_pay_on_pickup(order)
            except OrderNotPayable:
                return Response({"detail": "This order is not payable.",
                                 "code": "order_not_payable"}, status=409)
            except PayMongoError:
                return Response({"detail": "The payment selection could not be saved.",
                                 "code": "checkout_rejected"}, status=400)
            response = Response({
                "method": "pickup",
                "detail": "Pay upon pickup selected. Pay the balance when you collect your order.",
                "order": OrderOwnerSerializer(order, context={"request": request}).data,
            }, status=201)
            if order.user_id is None and user is None:
                issue_guest_cookie(response, order)
            return response

        # Talking to PayMongo can fail for reasons the customer can act on
        # (method not activated, bad key, amount outside limits) or that they
        # cannot (the shop's server can't reach PayMongo). Surface both as a
        # readable JSON error instead of an opaque 500.
        try:
            payment = services.create_checkout(order, serializer.validated_data["payment_type"])
        except OrderNotPayable:
            return Response({"detail": "This order is not payable.",
                             "code": "order_not_payable"}, status=409)
        except PayMongoError as exc:
            # Log provider details server-side, but never return raw gateway text.
            log.warning("PayMongo checkout rejected for order %s: %s", order.tracking_id, exc)
            unavailable = exc.status_code in (408, 429) or (exc.status_code or 0) >= 500
            return Response(
                {
                    "detail": (
                        "Could not reach PayMongo. Please try again later."
                        if unavailable else "PayMongo rejected this checkout. Please try again."
                    ),
                    "code": "payment_unavailable" if unavailable else "checkout_rejected",
                },
                status=503 if unavailable else 400,
            )
        except requests.RequestException as exc:
            log.warning("PayMongo unreachable for order %s: %s", order.tracking_id, type(exc).__name__)
            return Response(
                {"detail": "Could not reach PayMongo. Please try again later.",
                 "code": "payment_unavailable"}, status=503,
            )
        except Exception as exc:  # noqa: BLE001 - never a bare 500 on the payment path
            log.exception("Unexpected checkout failure for order %s", order.tracking_id)
            return Response(
                {"detail": "Checkout is temporarily unavailable. Please try again.",
                 "code": "checkout_unavailable"}, status=502,
            )

        response = Response({
            "method": "qrph",
            "payment_id": payment.id,
            "amount": payment.amount,
            "amount_peso": payment.amount / 100,
            "payment_type": order.payment_type,
            "qr_image_url": payment.qr_image_url,
            "expires_at": payment.checkout_expires_at,
            "status": payment.status,
            "mock_mode": settings.PAYMONGO_MOCK_MODE,
        }, status=201)
        if order.user_id is None and user is None:
            issue_guest_cookie(response, order)
        return response


class PaymentSettingsView(APIView):
    """Public read / admin write for the shop's payment options."""

    permission_classes = [permissions.AllowAny]

    def get_permissions(self):
        if self.request.method == "PUT":
            return [permissions.IsAuthenticated(), IsShopAdmin()]
        return [permissions.AllowAny()]

    def get(self, request):
        settings_obj = PaymentSettings.get_solo()
        return Response({
            "allow_pay_on_pickup": settings_obj.allow_pay_on_pickup,
            "updated_at": settings_obj.updated_at,
        })

    def put(self, request):
        settings_obj = PaymentSettings.get_solo()
        request_id = str(getattr(request, "request_id", "") or "")
        value = request.data.get("allow_pay_on_pickup")
        if not isinstance(value, bool):
            log_activity(
                request.user, "payment_settings.update", object_type="payment_settings",
                object_id=settings_obj.pk, object_repr="Payment settings",
                detail="allow_pay_on_pickup must be a boolean.", outcome="failure",
                changes={"before": {"allow_pay_on_pickup": settings_obj.allow_pay_on_pickup},
                         "error_code": "invalid_boolean"},
                request_id=request_id,
            )
            return Response({"detail": "allow_pay_on_pickup must be a boolean."}, status=400)
        before = {"allow_pay_on_pickup": settings_obj.allow_pay_on_pickup}
        settings_obj.allow_pay_on_pickup = value
        settings_obj.save(update_fields=["allow_pay_on_pickup", "updated_at"])
        log_activity(
            request.user, "payment_settings.update", object_type="payment_settings",
            object_id=settings_obj.pk, object_repr="Payment settings",
            changes={"before": before,
                     "after": {"allow_pay_on_pickup": settings_obj.allow_pay_on_pickup}},
            request_id=request_id,
        )
        return Response({
            "allow_pay_on_pickup": settings_obj.allow_pay_on_pickup,
            "updated_at": settings_obj.updated_at,
        })


class WebhookView(APIView):
    """PayMongo webhook receiver: payment.paid / payment.failed / qrph.expired."""

    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []

    def post(self, request):
        secret = settings.PAYMONGO_WEBHOOK_SECRET
        if not secret:
            log.error("PayMongo webhook rejected because its verification secret is not configured")
            increment_counter("printservice_webhook_failures_total")
            emit_event(
                "webhook.rejected",
                level=logging.ERROR,
                error_code="secret_missing",
            )
            return Response({"detail": "Webhook verification is unavailable.",
                             "code": "webhook_unavailable"}, status=503)
        signature = request.headers.get("Paymongo-Signature", "")
        if not _signature_valid(request.body, signature, secret):
            increment_counter("printservice_webhook_failures_total")
            emit_event(
                "webhook.rejected",
                level=logging.WARNING,
                error_code="invalid_signature",
            )
            return Response({"detail": "Invalid or expired signature.",
                             "code": "invalid_signature"}, status=400)
        try:
            event, created = webhook.receive_webhook(request.data, raw_body=request.body)
        except webhook.WebhookPayloadConflict:
            return Response({"detail": "Webhook event identity conflicts with a prior event.",
                             "code": "webhook_event_conflict"}, status=409)
        return Response(
            {"detail": "Webhook received.", "event_id": event.pk, "duplicate": not created},
            status=200,
        )


class PayMongoTestConnectionView(APIView):
    """Test the PayMongo API connection with current credentials.

    Mirrors the customer's real QR Ph checkout (intent -> payment method ->
    attach) so a passing result means checkout will actually work. Note that
    ``mock_mode=True`` exercises the simulator, which always succeeds and so
    proves nothing about the live secret key.
    """

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def post(self, request):
        requested_mock = request.data.get("mock_mode")
        if settings.PRODUCTION_MODE and requested_mock:
            return Response({"detail": "Mock mode is not available in production.",
                             "code": "mock_unavailable"}, status=403)
        mock_mode = requested_mock if requested_mock is not None else None
        client = PayMongoClient(mock_mode=mock_mode)
        result = {"mock_mode": client.mock_mode, "tests": {}}

        intent = None
        method = None

        # Test 1: Create payment intent
        try:
            intent = client.create_payment_intent(1000, "Test connection")
            result["tests"]["create_intent"] = {"status": "success", "intent_id": intent.get("id", "")}
        except Exception:
            log.warning("PayMongo create-intent connection test failed", exc_info=True)
            result["tests"]["create_intent"] = {
                "status": "failed", "code": "create_intent_failed",
            }

        # Test 2: Create payment method (QR Ph)
        try:
            method = client.create_payment_method(1000, "Test", "test@example.com", "09171234567")
            result["tests"]["create_payment_method"] = {"status": "success", "method_id": method.get("id", "")}
        except Exception:
            log.warning("PayMongo payment-method connection test failed", exc_info=True)
            result["tests"]["create_payment_method"] = {
                "status": "failed", "code": "create_payment_method_failed",
            }

        # Test 3: Attach — the step that produces the QR image. Checkout used to
        # fail here even when the two tests above passed, so it must be covered.
        if intent and method:
            try:
                attached = client.attach_payment_method(
                    intent_id=intent["id"],
                    payment_method_id=method["id"],
                    client_key=intent.get("client_key", ""),
                    return_url=f"{settings.FRONTEND_URL}/track",
                )
                has_qr = bool(attached.get("image_url"))
                result["tests"]["attach_payment_method"] = {
                    "status": "success" if has_qr else "failed",
                    "intent_status": attached.get("status"),
                    "has_qr_image": has_qr,
                    "code": None if has_qr else "qr_image_missing",
                }
            except Exception:
                log.warning("PayMongo attach connection test failed", exc_info=True)
                result["tests"]["attach_payment_method"] = {
                    "status": "failed", "code": "attach_payment_method_failed",
                }
        else:
            result["tests"]["attach_payment_method"] = {
                "status": "skipped",
                "code": "prerequisite_failed",
            }

        all_passed = all(t["status"] == "success" for t in result["tests"].values())
        result["overall"] = "success" if all_passed else "failed"
        return Response(result)


class SimulatePaymentView(APIView):
    """DEV ONLY (mock mode): simulate the payment.paid webhook for a Payment."""

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def post(self, request):
        if settings.PRODUCTION_MODE or not settings.PAYMONGO_SIMULATION_ENABLED:
            return Response({"detail": "Payment simulation is not available.",
                             "code": "simulation_unavailable"}, status=404)
        if not settings.PAYMONGO_MOCK_MODE:
            return Response({"detail": "Only available in PayMongo mock mode.",
                             "code": "mock_required"}, status=403)
        payment = Payment.objects.filter(id=request.data.get("payment_id")).first()
        if not payment:
            return Response({"detail": "Payment not found"}, status=404)
        services.mark_payment_paid(payment, paymongo_payment_id=f"pay_mock_{payment.id}")
        order = payment.order
        return Response({
            "detail": "Payment simulated as paid.",
            "order": {"id": order.id, "tracking_id": order.tracking_id,
                      "status": order.status, "amount_paid": order.amount_paid,
                      "balance_due": order.balance_due},
        })


def _signature_valid(body: bytes, signature_header: str, secret: str) -> bool:
    """PayMongo signs webhooks as a comma-separated list of ``key=value`` pairs.

    The current header is ``t=<unix>,te=<test-hmac>,li=<live-hmac>``; older
    integrations used ``t=<unix>,v1=<hmac>``. The signed string is
    ``"<timestamp>." + <raw body>``. Accept whichever digest PayMongo sends.
    """
    try:
        parts = dict(part.split("=", 1) for part in signature_header.split(",") if "=" in part)
        timestamp = int(parts["t"])
    except (KeyError, TypeError, ValueError):
        return False
    tolerance = int(getattr(settings, "PAYMONGO_WEBHOOK_TOLERANCE_SECONDS", 300))
    if abs(timezone.now().timestamp() - timestamp) > tolerance:
        return False
    payload = f"{timestamp}.".encode() + body
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    for key in ("v1", "te", "li"):
        received = parts.get(key, "")
        if received and hmac.compare_digest(expected, received):
            return True
    return False


class SalesEntrySerializer(serializers.ModelSerializer):
    amount_peso = serializers.SerializerMethodField()
    # order_id survives as null after the order itself was deleted — the
    # tracking_id snapshot keeps the row traceable either way.
    order_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = SalesEntry
        fields = ["id", "kind", "amount", "amount_peso", "method",
                  "tracking_id", "order_id", "reason", "occurred_at"]
        read_only_fields = fields

    def get_amount_peso(self, obj) -> float:
        return obj.amount / 100


def _sales_date_range(request):
    today = timezone.localdate()
    raw_from = (request.query_params.get("from") or "").strip()
    raw_to = (request.query_params.get("to") or "").strip()
    try:
        date_from = (datetime.strptime(raw_from, "%Y-%m-%d").date()
                     if raw_from else today - timedelta(days=29))
        date_to = (datetime.strptime(raw_to, "%Y-%m-%d").date()
                   if raw_to else today)
    except ValueError:
        raise ValueError("Dates must be formatted YYYY-MM-DD.") from None
    if date_from > date_to:
        raise ValueError("'from' must not be after 'to'.")
    if (date_to - date_from).days > 366:
        raise ValueError("Range is limited to 366 days.")
    range_start = timezone.make_aware(datetime.combine(date_from, datetime.min.time()))
    range_end = timezone.make_aware(
        datetime.combine(date_to + timedelta(days=1), datetime.min.time())
    )
    return date_from, date_to, range_start, range_end


class SalesDashboardView(APIView):
    """Shop-admin sales overview, read from the append-only SalesEntry ledger.

    Reading the ledger instead of Order/Payment is deliberate: deleting an
    order cascades its Payment rows away, but ledger rows survive (SET_NULL
    + tracking-id snapshot), so the books always match the money that
    actually moved. Refunds net off through their own entries, so a deleted
    paid order — which is refunded first — leaves the net correct *and*
    traceable.

    Query params: ``from``/``to`` as YYYY-MM-DD (defaults: last 30 days,
    inclusive, capped at 366 days).
    """

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request):
        try:
            date_from, date_to, range_start, range_end = _sales_date_range(request)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        entries = SalesEntry.objects.filter(
            occurred_at__gte=range_start, occurred_at__lt=range_end)
        paid = entries.filter(kind=SalesEntry.Kind.PAYMENT)
        refunded = entries.filter(kind=SalesEntry.Kind.REFUND)
        gross = paid.aggregate(total=Sum("amount"))["total"] or 0
        refunds = refunded.aggregate(total=Sum("amount"))["total"] or 0

        methods = [
            {**row,
             "gross": row["gross"] or 0,
             "refunds": row["refunds"] or 0,
             "net": (row["gross"] or 0) - (row["refunds"] or 0)}
            for row in entries.values("method").annotate(
                gross=Sum("amount", filter=Q(kind=SalesEntry.Kind.PAYMENT)),
                refunds=Sum("amount", filter=Q(kind=SalesEntry.Kind.REFUND)),
                count=Count("id", filter=Q(kind=SalesEntry.Kind.PAYMENT)),
            ).order_by("-gross")
        ]

        pay_daily = {
            row["occurred_at__date"]: row["total"]
            for row in paid.values("occurred_at__date").annotate(total=Sum("amount"))
        }
        ref_daily = {
            row["occurred_at__date"]: row["total"]
            for row in refunded.values("occurred_at__date").annotate(total=Sum("amount"))
        }
        daily = []
        for offset in range((date_to - date_from).days + 1):
            day = date_from + timedelta(days=offset)
            day_gross = int(pay_daily.get(day, 0) or 0)
            day_refunds = int(ref_daily.get(day, 0) or 0)
            daily.append({
                "date": day.isoformat(),
                "gross": day_gross,
                "refunds": day_refunds,
                "net": day_gross - day_refunds,
            })

        return Response({
            "from": date_from.isoformat(),
            "to": date_to.isoformat(),
            "gross": gross,
            "refunds": refunds,
            "net": gross - refunds,
            "payment_count": paid.count(),
            "refund_count": refunded.count(),
            "paid_orders": paid.values("tracking_id").distinct().count(),
            "methods": methods,
            "daily": daily,
            "recent": SalesEntrySerializer(
                entries.order_by("-occurred_at", "-id")[:15], many=True
            ).data,
        })


class SalesEntryListView(APIView):
    """Paginated append-only ledger for the selected local-date window."""

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request):
        try:
            _, _, range_start, range_end = _sales_date_range(request)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        entries = SalesEntry.objects.filter(
            occurred_at__gte=range_start, occurred_at__lt=range_end
        )
        kind = (request.query_params.get("kind") or "").strip()
        if kind:
            if kind not in SalesEntry.Kind.values:
                return Response({"detail": "Invalid ledger entry kind."}, status=400)
            entries = entries.filter(kind=kind)
        method = (request.query_params.get("method") or "").strip()
        if method:
            entries = entries.filter(method=method)
        search = (request.query_params.get("search") or "").strip()
        if search:
            entries = entries.filter(tracking_id__icontains=search)
        entries = entries.order_by("-occurred_at", "-id")
        return paginate(entries, request, SalesEntrySerializer)
