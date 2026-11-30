import logging
import secrets

from django.conf import settings
from django.core.cache import cache
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import paginate
from apps.pricing.views import IsShopAdmin, IsShopStaff

from .epson import EpsonClient, EpsonError
from .models import EpsonCredential
from .serializers import PrintJobListSerializer
from .services import sync_print_jobs

log = logging.getLogger(__name__)


class CapabilitiesView(APIView):
    """Printer capabilities per print mode — drives the guided order form.

    The PRD (§7.1) requires that clients only ever see sizes/types/qualities
    the connected printer actually supports.
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        print_mode = request.query_params.get("print_mode", "document")
        if print_mode not in ("document", "photo"):
            print_mode = "document"
        cache_key = f"epson:capabilities:{'mock' if settings.EPSON_MOCK_MODE else 'live'}:{print_mode}"
        try:
            payload = cache.get(cache_key)
        except Exception:  # noqa: BLE001 - cache availability must not break the public endpoint
            log.warning("Epson capabilities cache read failed", exc_info=True)
            payload = None

        if payload is None:
            client = EpsonClient()
            try:
                payload = client.get_capabilities(print_mode)
            except Exception:  # noqa: BLE001 - surfaced as a clean API error
                log.warning("Epson capabilities lookup failed", exc_info=True)
                return Response({
                    "detail": "Printer capabilities are temporarily unavailable.",
                    "code": "printer_unavailable",
                }, status=503)
            try:
                cache.set(
                    cache_key,
                    payload,
                    timeout=max(1, int(settings.EPSON_CAPABILITIES_CACHE_SECONDS)),
                )
            except Exception:  # noqa: BLE001 - serve fresh data even if caching fails
                log.warning("Epson capabilities cache write failed", exc_info=True)
        return Response({"printMode": print_mode, **payload})


class DeviceInfoView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request):
        client = EpsonClient()
        try:
            return Response(client.get_device_info())
        except Exception:  # noqa: BLE001
            log.warning("Epson device-info lookup failed", exc_info=True)
            return Response({
                "detail": "Printer information is temporarily unavailable.",
                "code": "printer_unavailable",
            }, status=503)


class EpsonStatusView(APIView):
    """Report whether a real Epson device token is configured (drives the UI)."""

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request):
        client = EpsonClient(mock_mode=False)
        stored = client.stored_refresh_token()
        return Response({
            "mock_mode": settings.EPSON_MOCK_MODE,
            "client_configured": bool(settings.EPSON_CLIENT_ID and settings.EPSON_CLIENT_SECRET),
            "redirect_uri": client.redirect_uri,
            "device_connected": bool(stored or settings.EPSON_DEVICE_REFRESH_TOKEN),
            "refresh_token_source": "database" if stored else ("environment" if settings.EPSON_DEVICE_REFRESH_TOKEN else "none"),
        })


class EpsonAuthUrlView(APIView):
    """Start the device authorization-code flow (the only way to get a device
    token — Epson Connect API v2 has no password grant)."""

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request):
        if not settings.EPSON_CLIENT_ID or not settings.EPSON_CLIENT_SECRET:
            return Response(
                {"detail": "EPSON_CLIENT_ID / EPSON_CLIENT_SECRET are not configured."}, status=400)

        # Always talk to the real auth server here, even while mock mode is on.
        client = EpsonClient(mock_mode=False)

        # Pre-flight: /auth/authorize answers `invalid_client` when the app
        # credentials are wrong or rotated, dumping the admin on a bare Epson
        # error page. Catch it here so the UI can explain it instead.
        try:
            client.get_application_token(force_refresh=True)
        except EpsonError:
            log.warning("Epson application-token preflight failed", exc_info=True)
            return Response({
                "detail": (
                    "Epson rejected the configured application credentials. Verify the "
                    "API Key, Client ID, and Client Secret in the Epson developer portal "
                    "and update the backend configuration before retrying."
                ),
                "code": "epson_credentials_rejected",
            }, status=400)

        state = secrets.token_urlsafe(24)
        cred = EpsonCredential.load()
        cred.pending_state = state
        cred.save(update_fields=["pending_state", "updated_at"])
        return Response({
            "authorization_url": client.get_authorization_url(state=state),
            "redirect_uri": client.redirect_uri,
            "state": state,
        })


class EpsonExchangeCodeView(APIView):
    """Exchange the authorization code and persist the device refresh token."""

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def post(self, request):
        code = (request.data.get("code") or "").strip()
        state = (request.data.get("state") or "").strip()
        if not code:
            return Response({"detail": "Authorization code is required."}, status=400)

        cred = EpsonCredential.load()
        if cred.pending_state and state and state != cred.pending_state:
            return Response({"detail": "Authorization state mismatch. Restart the flow."}, status=400)

        client = EpsonClient(mock_mode=False)
        try:
            tokens = client.exchange_code(code)
        except EpsonError:
            log.warning("Epson authorization-code exchange failed", exc_info=True)
            return Response({
                "detail": "Epson could not complete device authorization. Please restart the authorization flow.",
                "code": "epson_authorization_failed",
            }, status=400)

        refresh = tokens.get("refresh_token")
        if not refresh:
            return Response({"detail": "Epson did not return a refresh token."}, status=400)

        client.save_refresh_token(refresh)
        cred.pending_state = ""
        cred.save(update_fields=["pending_state", "updated_at"])
        return Response({
            "detail": "Epson device connected. The refresh token is stored and renews automatically.",
        })


class EpsonTestConnectionView(APIView):
    """Test the Epson API connection with current credentials."""

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def post(self, request):
        requested_mock = request.data.get("mock_mode")
        if settings.PRODUCTION_MODE and requested_mock:
            return Response({"detail": "Mock mode is not available in production.",
                             "code": "mock_unavailable"}, status=403)
        mock_mode = requested_mock if requested_mock is not None else None
        client = EpsonClient(mock_mode=mock_mode)
        result = {"mock_mode": client.mock_mode, "tests": {}}

        # Test 1: Application token
        try:
            app_token = client.get_application_token(force_refresh=True)
            result["tests"]["application_token"] = {"status": "success"}
        except Exception:
            log.warning("Epson application-token connection test failed", exc_info=True)
            result["tests"]["application_token"] = {
                "status": "failed", "code": "application_token_failed",
            }

        # Test 2: Device token
        try:
            device_token = client.get_device_token()
            result["tests"]["device_token"] = {"status": "success"}
        except Exception:
            log.warning("Epson device-token connection test failed", exc_info=True)
            result["tests"]["device_token"] = {
                "status": "failed", "code": "device_token_failed",
            }

        # Test 3: Device info
        try:
            info = client.get_device_info()
            result["tests"]["device_info"] = {"status": "success", "data": info}
        except Exception:
            log.warning("Epson device-info connection test failed", exc_info=True)
            result["tests"]["device_info"] = {
                "status": "failed", "code": "device_info_failed",
            }

        # Test 4: Capabilities
        try:
            caps = client.get_capabilities("document")
            result["tests"]["capabilities"] = {"status": "success", "color_modes": caps.get("colorModes"), "paper_sizes": [p["paperSize"] for p in caps.get("paperSizes", [])]}
        except Exception:
            log.warning("Epson capabilities connection test failed", exc_info=True)
            result["tests"]["capabilities"] = {
                "status": "failed", "code": "capabilities_failed",
            }

        all_passed = all(t["status"] == "success" for t in result["tests"].values())
        result["overall"] = "success" if all_passed else "failed"
        return Response(result)


class PrintJobViewSet(APIView):
    """Admin: list print jobs and sync their status from Epson.

    Open to approvers too — they release the jobs, so they need to see what the
    printer did with them.
    """

    permission_classes = [permissions.IsAuthenticated, IsShopStaff]

    def get(self, request):
        from .models import PrintJob

        jobs = PrintJob.objects.select_related("order", "order_file").order_by(
            "-created_at", "-id"
        )
        order_id = request.query_params.get("order")
        if order_id:
            try:
                order_id = int(order_id)
            except (TypeError, ValueError):
                return Response({"detail": "Order must be a numeric ID."}, status=400)
            jobs = jobs.filter(order_id=order_id)
        return paginate(jobs, request, PrintJobListSerializer)

    def post(self, request):
        """Trigger a status sync (optionally scoped to ?order=<id>)."""
        from apps.orders.models import Order

        order = None
        order_id = request.query_params.get("order")
        if order_id:
            order = Order.objects.filter(id=order_id).first()
            if not order:
                return Response({"detail": "Order not found"}, status=404)
        sync_print_jobs(order)
        return Response({"detail": "Print job statuses synced."})
