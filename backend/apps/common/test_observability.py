import io
import json
import logging
from unittest.mock import patch

from django.http import JsonResponse
from django.test import RequestFactory, SimpleTestCase, override_settings
from rest_framework.exceptions import NotFound

from apps.common.exceptions import customer_exception_handler
from apps.common.health import readiness_checks
from apps.common.health_views import metrics, readiness
from print_service.logging import JsonFormatter, REDACTED, request_id_context
from print_service.middleware import RequestIdMiddleware


class RequestIdMiddlewareTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.middleware = RequestIdMiddleware(lambda request: JsonResponse({"ok": True}))

    def test_generates_and_returns_request_id(self):
        request = self.factory.get("/api/orders/?contact=customer@example.com")

        response = self.middleware(request)

        self.assertRegex(response["X-Request-ID"], r"^[0-9a-f-]{36}$")
        self.assertEqual(request.request_id, response["X-Request-ID"])

    def test_accepts_safe_incoming_request_id(self):
        request = self.factory.get("/api/orders/", HTTP_X_REQUEST_ID="req-123.abc")

        response = self.middleware(request)

        self.assertEqual(response["X-Request-ID"], "req-123.abc")

    def test_rejects_unsafe_incoming_request_id(self):
        request = self.factory.get("/api/orders/", HTTP_X_REQUEST_ID="bad id\n")

        response = self.middleware(request)

        self.assertNotEqual(response["X-Request-ID"], "bad id\n")
        self.assertRegex(response["X-Request-ID"], r"^[0-9a-f-]{36}$")

    def test_completion_event_omits_query_string_and_contact_data(self):
        request = self.factory.get(
            "/api/orders/track/?contact=customer%40example.com&tracking_id=PSP-ABCD-1234"
        )
        with patch("print_service.middleware.log.info") as completed:
            self.middleware(request)

        fields = completed.call_args.kwargs["extra"]
        self.assertEqual(fields["path"], "/api/orders/track/")
        self.assertNotIn("customer@example.com", json.dumps(fields))


class LoggingTests(SimpleTestCase):
    def test_json_logs_redact_secrets_contact_data_and_exceptions(self):
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(JsonFormatter())
        logger = logging.getLogger("printservice.test.observability")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.addHandler(handler)
        context_token = request_id_context.set("req-redaction")
        try:
            try:
                raise RuntimeError(
                    "customer@example.com token=top-secret "
                    "PSP-ABCD-1234 09171234567"
                )
            except RuntimeError:
                logger.exception(
                    "operation failed",
                    extra={
                        "event": "test.operation_failed",
                        "authorization": "Bearer bearer-secret",
                        "nested": {
                            "token": "nested-secret",
                            "contact": "customer@example.com",
                            "tracking_id": "PSP-ABCD-1234",
                        },
                    },
                )
        finally:
            request_id_context.reset(context_token)
            logger.removeHandler(handler)
            handler.close()

        payload = json.loads(stream.getvalue())
        serialized = json.dumps(payload)
        self.assertEqual(payload["request_id"], "req-redaction")
        self.assertEqual(payload["nested"]["token"], REDACTED)
        self.assertEqual(payload["nested"]["contact"], REDACTED)
        self.assertEqual(payload["nested"]["tracking_id"], REDACTED)
        for secret in (
            "top-secret",
            "bearer-secret",
            "nested-secret",
            "customer@example.com",
            "PSP-ABCD-1234",
            "09171234567",
        ):
            self.assertNotIn(secret, serialized)
        self.assertEqual(payload["exception"]["type"], "RuntimeError")


class SafeErrorTests(SimpleTestCase):
    def setUp(self):
        self.request = RequestFactory().post("/api/test/")
        self.request.request_id = "req-safe-error"

    def test_unhandled_exception_returns_stable_request_correlated_error(self):
        response = customer_exception_handler(
            RuntimeError("database password=do-not-return customer@example.com"),
            {"request": self.request, "view": None},
        )

        self.assertEqual(response.status_code, 500)
        payload = json.loads(response.content)
        self.assertEqual(payload["code"], "internal_error")
        self.assertEqual(payload["request_id"], "req-safe-error")
        self.assertEqual(response["X-Request-ID"], "req-safe-error")
        self.assertNotIn("do-not-return", response.content.decode())
        self.assertNotIn("customer@example.com", response.content.decode())

    def test_handled_drf_error_also_contains_request_id(self):
        response = customer_exception_handler(
            NotFound("missing"),
            {"request": self.request, "view": None},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["request_id"], "req-safe-error")


class ReadinessTests(SimpleTestCase):
    def test_dependency_failures_are_reported_without_details(self):
        with (
            patch("apps.common.health.check_database", side_effect=RuntimeError("db-secret")),
            patch("apps.common.health.check_cache", side_effect=RuntimeError("redis-secret")),
            patch("apps.common.health.check_media_writable", side_effect=RuntimeError("media-secret")),
        ):
            checks = readiness_checks()

        self.assertEqual(
            checks,
            {
                "database": "failed:RuntimeError",
                "redis": "failed:RuntimeError",
                "media": "failed:RuntimeError",
            },
        )
        self.assertNotIn("secret", json.dumps(checks))

    def test_readiness_view_returns_503_when_any_dependency_fails(self):
        request = RequestFactory().get("/api/health/ready/")
        with patch(
            "apps.common.health_views.readiness_checks",
            return_value={"database": "ok", "redis": "failed:ConnectionError", "media": "ok"},
        ):
            response = readiness(request)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(json.loads(response.content)["status"], "unavailable")


@override_settings(METRICS_ENABLED=True, METRICS_TOKEN="metrics-test-token")
class MetricsTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_metrics_require_authentication(self):
        response = metrics(self.factory.get("/api/metrics/"))

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["WWW-Authenticate"], "Bearer")

    def test_non_ascii_authorization_is_rejected_without_server_error(self):
        request = self.factory.get(
            "/api/metrics/",
            HTTP_AUTHORIZATION="Bearer m\u00e9trics",
        )

        response = metrics(request)

        self.assertEqual(response.status_code, 401)

    def test_authenticated_metrics_are_prometheus_text_and_not_cached(self):
        request = self.factory.get(
            "/api/metrics/",
            HTTP_AUTHORIZATION="Bearer metrics-test-token",
        )
        with patch(
            "apps.common.health_views.render_metrics",
            return_value=b"printservice_queue_backlog{queue=\"default\"} 0\n",
        ):
            response = metrics(request)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/plain"))
        self.assertIn(b"printservice_queue_backlog", response.content)
        self.assertEqual(response["Cache-Control"], "no-store")

    @override_settings(METRICS_ENABLED=False)
    def test_disabled_metrics_are_not_discoverable(self):
        response = metrics(self.factory.get("/api/metrics/"))

        self.assertEqual(response.status_code, 404)
