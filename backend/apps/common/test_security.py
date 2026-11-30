"""Phase 1 access-control, private-media, serializer, and webhook regressions."""
import hashlib
import hmac
import importlib
import json
import shutil
import tempfile
import time
from unittest.mock import patch

import requests
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.signing import dumps
from django.test import TestCase, override_settings
from django.urls import clear_url_caches
from django.utils import timezone

from rest_framework.test import APIClient

from apps.common.access import GUEST_ACCESS_SECONDS, GUEST_COOKIE_NAME, GUEST_COOKIE_SALT
from apps.orders.models import Order, OrderFile
from apps.orders.serializers import (
    AdminOrderSerializer, OrderOwnerSerializer, OrderPublicSerializer,
)
from apps.payments.models import Payment


class OrderAccessSecurityTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp(prefix="printservice-security-")
        media_override = override_settings(MEDIA_ROOT=self.media_root)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.addCleanup(shutil.rmtree, self.media_root)
        self.api = APIClient()

    def make_order(self, *, contact="guest@example.com", user=None, **kwargs):
        return Order.objects.create(
            user=user,
            subtotal=1800,
            guest_name="Guest Customer",
            guest_contact_method="email",
            guest_contact_value=contact,
            **kwargs,
        )

    def make_file(self, order, *, name="document.pdf", content=b"%PDF-1.4\n%%EOF", claimed="application/pdf"):
        return OrderFile.objects.create(
            order=order,
            file_name=name,
            file=SimpleUploadedFile(name.rsplit("/", 1)[-1], content, content_type=claimed),
            file_type=OrderFile.FileType.PDF if name.lower().endswith(".pdf") else OrderFile.FileType.IMAGE,
            content_type=claimed,
            size=len(content),
            page_count=1,
        )

    def verify_guest(self, order, client=None):
        client = client or self.api
        response = client.post("/api/orders/track/", {
            "tracking_id": order.tracking_id,
            "contact": order.guest_contact_value,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        return response

    def test_anonymous_numeric_id_cannot_read_or_check_out_an_order(self):
        order = self.make_order()
        file = self.make_file(order)

        self.assertEqual(self.api.get(f"/api/orders/{order.pk}/").status_code, 404)
        self.assertEqual(
            self.api.get(f"/api/orders/{order.pk}/files/{file.pk}/preview/").status_code,
            404,
        )
        checkout = self.api.post("/api/payments/checkout/", {
            "order_id": order.pk,
            "method": "qrph",
            "payment_type": "full",
        }, format="json")
        self.assertEqual(checkout.status_code, 404, checkout.content)

    def test_registered_user_cannot_access_another_customers_order(self):
        User = get_user_model()
        owner = User.objects.create_user(username="owner@example.com", email="owner@example.com", password="test-password")
        other = User.objects.create_user(username="other@example.com", email="other@example.com", password="test-password")
        own_order = self.make_order(user=owner, contact="owner@example.com")
        other_order = self.make_order(user=other, contact="other@example.com")
        other_file = self.make_file(other_order)
        self.api.force_authenticate(owner)

        self.assertEqual(self.api.get(f"/api/orders/{own_order.pk}/").status_code, 200)
        self.assertEqual(self.api.get(f"/api/orders/{other_order.pk}/").status_code, 404)
        self.assertEqual(
            self.api.get(f"/api/orders/{other_order.pk}/files/{other_file.pk}/preview/").status_code,
            404,
        )
        checkout = self.api.post("/api/payments/checkout/", {
            "order_id": other_order.pk,
            "tracking_id": other_order.tracking_id,
            "contact": other_order.guest_contact_value,
            "method": "qrph",
            "payment_type": "full",
        }, format="json")
        self.assertEqual(checkout.status_code, 404, checkout.content)

    @override_settings(GUEST_COOKIE_SECURE=True)
    def test_guest_cookie_has_safe_flags_and_is_scoped_to_one_order(self):
        first = self.make_order(contact="first@example.com")
        second = self.make_order(contact="second@example.com")
        second_file = self.make_file(second)

        verified = self.verify_guest(first)
        cookie = verified.cookies[GUEST_COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertTrue(cookie["secure"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(cookie["path"], "/")
        self.assertEqual(int(cookie["max-age"]), GUEST_ACCESS_SECONDS)

        self.assertEqual(self.api.get(f"/api/orders/{first.pk}/").status_code, 200)
        self.assertEqual(self.api.get(f"/api/orders/{second.pk}/").status_code, 404)
        self.assertEqual(
            self.api.get(f"/api/orders/{second.pk}/files/{second_file.pk}/preview/").status_code,
            404,
        )
        checkout = self.api.post("/api/payments/checkout/", {
            "order_id": second.pk,
            "method": "pickup",
        }, format="json")
        self.assertEqual(checkout.status_code, 404, checkout.content)

    def test_expired_and_tampered_guest_cookies_are_rejected(self):
        order = self.make_order()
        payload = {
            "order_id": order.pk,
            "tracking_id": order.tracking_id,
            "exp": int(timezone.now().timestamp()) - 1,
        }
        expired = dumps(payload, salt=GUEST_COOKIE_SALT, compress=True)
        self.api.cookies[GUEST_COOKIE_NAME] = expired
        self.assertEqual(self.api.get(f"/api/orders/{order.pk}/").status_code, 404)

        payload["exp"] = int(timezone.now().timestamp()) + GUEST_ACCESS_SECONDS
        valid = dumps(payload, salt=GUEST_COOKIE_SALT, compress=True)
        self.api.cookies[GUEST_COOKIE_NAME] = valid + "tampered"
        self.assertEqual(self.api.get(f"/api/orders/{order.pk}/").status_code, 404)

    def test_tracking_requires_post_and_does_not_accept_get_query_credentials(self):
        order = self.make_order()
        response = self.api.get("/api/orders/track/", {
            "tracking_id": order.tracking_id,
            "contact": order.guest_contact_value,
        })
        self.assertEqual(response.status_code, 405, response.content)

    def test_guest_cannot_read_staff_only_final_file_variant(self):
        order = self.make_order()
        file = self.make_file(order)
        file.final_file = "orders/staff-only/prepared.pdf"
        file.save(update_fields=["final_file"])
        self.verify_guest(order)

        response = self.api.get(
            f"/api/orders/{order.pk}/files/{file.pk}/preview/", {"variant": "final"},
        )
        self.assertEqual(response.status_code, 404, response.content)


class PrivateMediaSecurityTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp(prefix="printservice-media-")
        media_override = override_settings(MEDIA_ROOT=self.media_root)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.addCleanup(shutil.rmtree, self.media_root)
        self.api = APIClient()
        self.order = Order.objects.create(
            subtotal=1800,
            guest_name="Media Guest",
            guest_contact_method="email",
            guest_contact_value="media@example.com",
        )
        verified = self.api.post("/api/orders/track/", {
            "tracking_id": self.order.tracking_id,
            "contact": "media@example.com",
        }, format="json")
        self.assertEqual(verified.status_code, 200, verified.content)

    def add_file(self, name, content, claimed="application/octet-stream"):
        order_file = OrderFile(
            order=self.order,
            file_name=name,
            file_type=OrderFile.FileType.IMAGE,
            content_type=claimed,
            size=len(content),
            page_count=1,
        )
        order_file.file.save(name.rsplit("/", 1)[-1], SimpleUploadedFile(
            name.rsplit("/", 1)[-1], content, content_type=claimed,
        ), save=False)
        order_file.save()
        return order_file

    def preview(self, order_file, query=None):
        response = self.api.get(
            f"/api/orders/{self.order.pk}/files/{order_file.pk}/preview/", query or {},
        )
        self.addCleanup(response.close)
        return response

    def test_direct_media_url_does_not_serve_files(self):
        order_file = self.add_file("private.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")
        response = self.api.get(order_file.file.url)
        self.assertEqual(response.status_code, 404, response.content)

    def test_safe_pdf_is_inline_with_hardening_headers(self):
        order_file = self.add_file("safe.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")
        response = self.preview(order_file)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response["Content-Disposition"].startswith("inline;"))
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertEqual(response["Content-Security-Policy"], "sandbox; default-src 'none'")
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_active_content_is_always_attachment_and_never_inline(self):
        cases = (
            ("page.html", b"<!doctype html><html><script>alert(1)</script></html>", "text/html"),
            ("vector.svg", b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', "image/svg+xml"),
            ("data.xml", b'<?xml version="1.0"?><root/>', "application/xml"),
            ("disguised.png", b"<html><body>active</body></html>", "image/png"),
            ('résumé "<script>.html', b"<html><body>active</body></html>", "text/html"),
        )
        for index, (name, content, claimed) in enumerate(cases):
            with self.subTest(name=name):
                order_file = self.add_file(f"payload-{index}-{name}", content, claimed)
                response = self.preview(order_file)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "application/octet-stream")
                self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
                self.assertIn("filename*=UTF-8''", response["Content-Disposition"])
                self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_download_flag_forces_attachment_for_safe_types(self):
        order_file = self.add_file("safe.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")
        response = self.preview(order_file, {"download": "1"})
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))


class SerializerIsolationTests(TestCase):
    def test_customer_serializers_exclude_internal_order_file_and_gateway_data(self):
        User = get_user_model()
        owner = User.objects.create_user(
            username="serializer@example.com", email="serializer@example.com", password="test-password",
        )
        order = Order.objects.create(
            user=owner,
            subtotal=1800,
            admin_notes="internal-staff-note",
            guest_name="Serializer Guest",
            guest_contact_method="email",
            guest_contact_value="private-contact@example.com",
        )
        order_file = OrderFile.objects.create(
            order=order,
            file_name="report.pdf",
            file="orders/private/original.pdf",
            edited_file="orders/private/edited.png",
            final_file="orders/staff/prepared.pdf",
            file_type=OrderFile.FileType.PDF,
            page_count=1,
        )
        Payment.objects.create(
            order=order,
            amount=1800,
            payment_id="pay_secret_gateway_id",
            raw_response={"access_token": "raw-secret-token"},
        )

        public = OrderPublicSerializer(order).data
        owner_data = OrderOwnerSerializer(order).data
        admin = AdminOrderSerializer(order).data

        for field in ("admin_notes", "guest_contact_value", "deleted_at", "deletion_reason"):
            self.assertNotIn(field, public)
        for field in ("file", "edited_file", "final_file"):
            self.assertNotIn(field, public["files"][0])
        self.assertNotIn("raw_response", owner_data["payments"][0])
        self.assertNotIn("payment_id", owner_data["payments"][0])
        self.assertNotIn("access_token", json.dumps(public))
        self.assertNotIn("internal-staff-note", json.dumps(owner_data))
        self.assertIn("guest_contact_value", owner_data)
        self.assertEqual(admin["admin_notes"], "internal-staff-note")
        self.assertIn("file", admin["files"][0])
        self.assertEqual(admin["files"][0]["id"], order_file.pk)


class WebhookAndMockContainmentTests(TestCase):
    def signed_request(self, payload, *, timestamp=None, secret="whsec_security"):
        body = json.dumps(payload, separators=(",", ":")).encode()
        timestamp = int(time.time()) if timestamp is None else timestamp
        digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
        return APIClient().post(
            "/api/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_PAYMONGO_SIGNATURE=f"t={timestamp},te={digest}",
        )

    @override_settings(PAYMONGO_WEBHOOK_SECRET="whsec_security")
    def test_stale_signed_webhook_is_rejected(self):
        response = self.signed_request({"data": {}}, timestamp=int(time.time()) - 3600)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json()["code"], "invalid_signature")

    @override_settings(PAYMONGO_WEBHOOK_SECRET="")
    def test_webhook_without_secret_fails_closed(self):
        response = self.signed_request({"data": {}})
        self.assertEqual(response.status_code, 503, response.content)
        self.assertEqual(response.json()["code"], "webhook_unavailable")

    def test_payment_simulation_route_is_not_routed_in_production(self):
        import apps.payments.urls as payment_urls

        try:
            with override_settings(PRODUCTION_MODE=True, PAYMONGO_SIMULATION_ENABLED=True):
                importlib.reload(payment_urls)
                clear_url_caches()
                with override_settings(ROOT_URLCONF=payment_urls):
                    response = APIClient().post("/payments/webhook/simulate/", {}, format="json")
                self.assertEqual(response.status_code, 404, response.content)
                self.assertFalse(any(
                    getattr(pattern, "name", None) == "payments-webhook-simulate"
                    for pattern in payment_urls.urlpatterns
                ))
        finally:
            importlib.reload(payment_urls)
            clear_url_caches()

    @override_settings(PRODUCTION_MODE=True)
    def test_admin_cannot_enable_request_controlled_mock_mode_in_production(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        admin = User.objects.create_user(
            username="mock-admin@example.com", email="mock-admin@example.com",
            password="test-password", role=User.Role.ADMIN,
        )
        api = APIClient()
        api.force_authenticate(admin)
        with patch("apps.payments.views.PayMongoClient") as client:
            response = api.post("/api/admin/paymongo/test-connection/", {"mock_mode": True}, format="json")
        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(response.json()["code"], "mock_unavailable")
        client.assert_not_called()


class PrinterDiagnosticSecurityTests(TestCase):
    def test_printer_error_codes_never_contain_provider_details(self):
        from apps.printing.epson import EpsonError
        from apps.printing.services import _printer_error_code

        cases = (
            (EpsonError("access_token=secret-token; response: private"), "printer_submission_failed"),
            (requests.ConnectionError("Bearer secret-token"), "printer_unavailable"),
            (ValueError("private parser details"), "printer_submission_failed"),
        )
        for exc, expected in cases:
            with self.subTest(exception=type(exc).__name__):
                code = _printer_error_code(exc)
                self.assertEqual(code, expected)
                self.assertNotIn("secret", code)
                self.assertNotIn("private", code)


class RoleResponseSecurityTests(TestCase):
    def test_missing_authentication_is_401_and_wrong_role_is_403(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        customer = User.objects.create_user(
            username="role-client@example.com", email="role-client@example.com", password="test-password",
        )
        anonymous = APIClient().get("/api/admin/print-jobs/")
        self.assertEqual(anonymous.status_code, 401, anonymous.content)

        api = APIClient()
        api.force_authenticate(customer)
        forbidden = api.get("/api/admin/print-jobs/")
        self.assertEqual(forbidden.status_code, 403, forbidden.content)
