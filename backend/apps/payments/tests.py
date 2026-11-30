"""Regression tests for the PayMongo QR Ph checkout integration.

These pin down the things that broke the live flow:

* the exact QR Ph ``Payment Method`` payload sent to PayMongo (no ``amount`` /
  ``currency`` — those attributes are rejected),
* the ``attach`` payload (empty ``client_key`` is omitted), and
* that a gateway failure becomes a readable JSON error instead of an opaque
  HTTP 500 (the incident: ``/api/payments/checkout/`` returned the Django
  "Server Error (500)" page).

``_live_paymongo_response`` feeds the code realistic non-mock API bodies so the
whole checkout path is exercised without real credentials.
"""
import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from unittest import skipUnless
from unittest.mock import patch

import requests
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient

from apps.orders.models import Order

from .checkout import OrderNotPayable, get_or_create_checkout_intent
from .lifecycle import apply_payment_event
from .models import Payment, Refund, SalesEntry, WebhookEvent
from .paymongo import PayMongoClient, PayMongoError
from .refunds import apply_refund_event, process_refund_now, request_refund
from .services import parse_expiry
from .views import _signature_valid
from .webhook import WebhookPayloadConflict, process_webhook_event, receive_webhook


def _live_paymongo_response(method, path, payload=None):
    """Stand-in for PayMongoClient._request using real API response shapes."""
    if path == "/payment_intents":
        return {"data": {"id": "pi_live_1", "type": "payment_intent", "attributes": {
            "amount": payload["data"]["attributes"]["amount"],
            "client_key": "pi_live_1_client_abc",
            "status": "awaiting_payment_method",
        }}}
    if path == "/payment_methods":
        return {"data": {"id": "pm_live_1", "type": "payment_method", "attributes": {"type": "qrph"}}}
    if path.endswith("/attach"):
        return {"data": {"id": "pi_live_1", "type": "payment_intent", "attributes": {
            "status": "awaiting_next_action",
            "next_action": {"type": "display", "code": {
                "image_url": "data:image/png;base64,LIVERESPONSE==",
                # Live PayMongo returns the QR expiry as an ISO-8601 *string*,
                # not a Unix integer — the shape that used to raise TypeError.
                "expires_at": "2026-10-03T08:17:56.000Z",
            }},
        }}}
    raise AssertionError(f"unexpected PayMongo path: {path}")


def _signed_webhook(api, payload, *, path="/webhook", secret="whsec_test", timestamp=None):
    body = json.dumps(payload, separators=(",", ":")).encode()
    timestamp = int(time.time()) if timestamp is None else timestamp
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return api.post(
        path, data=body, content_type="application/json",
        HTTP_PAYMONGO_SIGNATURE=f"t={timestamp},te={digest}",
    )


class QrPhPaymentMethodPayloadTests(TestCase):
    """A QR Ph Payment Method carries only the attributes PayMongo allows."""

    def _create_payment_method(self, **kwargs):
        captured = {}

        def fake_request(method, path, payload=None):
            captured.update(method=method, path=path, payload=payload)
            return {"data": {"id": "pm_test_123"}}

        client = PayMongoClient(mock_mode=False)
        with patch.object(client, "_request", side_effect=fake_request):
            result = client.create_payment_method(**kwargs)
        return result, captured

    def test_amount_and_currency_are_not_sent(self):
        result, captured = self._create_payment_method(
            amount=1800, name="Juan Dela Cruz", email="juan@example.com",
            phone="09171234567", expiry_seconds=1800,
        )
        self.assertEqual(result["id"], "pm_test_123")
        self.assertEqual(captured["path"], "/payment_methods")
        attributes = captured["payload"]["data"]["attributes"]
        self.assertEqual(attributes["type"], "qrph")
        self.assertNotIn("amount", attributes)
        self.assertNotIn("currency", attributes)
        self.assertEqual(attributes["expiry_seconds"], 1800)
        self.assertEqual(
            attributes["billing"],
            {"name": "Juan Dela Cruz", "email": "juan@example.com", "phone": "09171234567"},
        )

    def test_blank_billing_fields_are_dropped(self):
        _, captured = self._create_payment_method(amount=100, name="", email="", phone="  ")
        attributes = captured["payload"]["data"]["attributes"]
        self.assertEqual(attributes, {"type": "qrph"})


class QrPhAttachPayloadTests(TestCase):
    """Attach must never send an empty client_key (rejected by PayMongo)."""

    def _attach(self, **kwargs):
        captured = {}

        def fake_request(method, path, payload=None):
            captured.update(method=method, path=path, payload=payload)
            return {"data": {"attributes": {"status": "awaiting_next_action",
                                            "next_action": {"code": {"image_url": "x", "expires_at": 1}}}}}

        client = PayMongoClient(mock_mode=False)
        with patch.object(client, "_request", side_effect=fake_request):
            client.attach_payment_method(**kwargs)
        return captured

    def test_empty_client_key_and_return_url_are_omitted(self):
        captured = self._attach(intent_id="pi_1", payment_method_id="pm_1",
                                client_key="", return_url="")
        attributes = captured["payload"]["data"]["attributes"]
        self.assertEqual(attributes, {"payment_method": "pm_1"})
        self.assertEqual(captured["path"], "/payment_intents/pi_1/attach")

    def test_provided_client_key_and_return_url_are_sent(self):
        captured = self._attach(intent_id="pi_1", payment_method_id="pm_1",
                                client_key="pi_1_client_abc", return_url="https://x/track")
        attributes = captured["payload"]["data"]["attributes"]
        self.assertEqual(attributes["client_key"], "pi_1_client_abc")
        self.assertEqual(attributes["return_url"], "https://x/track")


class CheckoutErrorHandlingTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.order = Order.objects.create(
            subtotal=1800, guest_contact_method="email", guest_contact_value="juan@example.com",
            processing_status="ready",
        )

    def _checkout_payload(self):
        return {
            "order_id": self.order.id, "method": "qrph", "payment_type": "full",
            "tracking_id": self.order.tracking_id, "contact": "juan@example.com",
        }

    def _checkout(self):
        return self.api.post(
            "/api/payments/checkout/",
            self._checkout_payload(),
            format="json",
        )

    def test_paymongo_rejection_is_not_a_500(self):
        with patch(
            "apps.payments.services.create_checkout",
            side_effect=PayMongoError("PayMongo POST /payment_methods failed (400): bad attribute"),
        ):
            response = self._checkout()
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json()["code"], "checkout_rejected")
        self.assertNotIn("bad attribute", response.content.decode())

    def test_unreachable_paymongo_returns_503(self):
        with patch(
            "apps.payments.services.create_checkout",
            side_effect=requests.ConnectionError("connection refused"),
        ):
            response = self._checkout()
        self.assertEqual(response.status_code, 503, response.content)
        self.assertIn("Could not reach PayMongo", response.json()["detail"])

    def test_unexpected_error_is_reported_not_a_500(self):
        """Any other failure still explains itself instead of a bare 500."""
        with patch(
            "apps.payments.services.create_checkout",
            side_effect=KeyError("attributes"),
        ):
            response = self._checkout()
        self.assertEqual(response.status_code, 502, response.content)
        self.assertEqual(response.json()["code"], "checkout_unavailable")
        self.assertNotIn("KeyError", response.content.decode())


class LiveCheckoutFlowTests(TestCase):
    """Drive /payments/checkout/ against realistic (non-mock) API responses."""

    def setUp(self):
        self.api = APIClient()
        self.order = Order.objects.create(
            subtotal=1800, guest_contact_method="email", guest_contact_value="juan@example.com",
            processing_status="ready",
        )

    def checkout_payload(self):
        return {
            "order_id": self.order.id, "method": "qrph", "payment_type": "full",
            "tracking_id": self.order.tracking_id, "contact": "juan@example.com",
        }

    @override_settings(PAYMONGO_MOCK_MODE=False)
    def test_live_checkout_returns_the_qr_image(self):
        with patch.object(PayMongoClient, "_request", side_effect=_live_paymongo_response):
            response = self.api.post(
                "/api/payments/checkout/",
                self.checkout_payload(),
                format="json",
            )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["qr_image_url"], "data:image/png;base64,LIVERESPONSE==")
        self.assertFalse(body["mock_mode"])
        self.assertEqual(body["amount"], 1800)
        # The ISO-8601 string expiry is stored, not rejected: this is the exact
        # shape that used to blow up as a TypeError and return a 502.
        self.assertIsNotNone(body["expires_at"])

    @override_settings(PAYMONGO_MOCK_MODE=False)
    def test_live_attach_payload_matches_the_documented_shape(self):
        captured = []

        def capture(method, path, payload=None):
            captured.append((path, payload))
            return _live_paymongo_response(method, path, payload)

        with patch.object(PayMongoClient, "_request", side_effect=capture):
            self.api.post(
                "/api/payments/checkout/",
                self.checkout_payload(),
                format="json",
            )
        attach_path, attach_body = captured[-1]
        self.assertTrue(attach_path.endswith("/attach"))
        attributes = attach_body["data"]["attributes"]
        self.assertEqual(attributes["payment_method"], "pm_live_1")
        self.assertEqual(attributes["client_key"], "pi_live_1_client_abc")
        # The intent must allow QR Ph and the method must be a bare `qrph` type
        # (no amount/currency — those are rejected for QR Ph Payment Methods).
        self.assertEqual(captured[0][1]["data"]["attributes"]["payment_method_allowed"], ["qrph"])
        method_attributes = captured[1][1]["data"]["attributes"]
        self.assertEqual(method_attributes["type"], "qrph")
        self.assertNotIn("amount", method_attributes)
        self.assertNotIn("currency", method_attributes)


class PayMongoTestConnectionEndpointTests(TestCase):
    """The admin "Test Connection" button must cover attach — the step that failed."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        self.api = APIClient()
        User = get_user_model()
        admin = User.objects.create_user(
            username="paymongo-admin@print.local", email="paymongo-admin@print.local",
            password="s3cretpass!", role=User.Role.ADMIN,
        )
        self.api.force_authenticate(admin)

    @override_settings(PAYMONGO_MOCK_MODE=False)
    def test_endpoint_runs_intent_method_and_attach(self):
        with patch.object(PayMongoClient, "_request", side_effect=_live_paymongo_response):
            response = self.api.post(
                "/api/admin/paymongo/test-connection/", {"mock_mode": False}, format="json",
            )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["overall"], "success")
        self.assertIn("attach_payment_method", body["tests"])
        self.assertEqual(body["tests"]["attach_payment_method"]["status"], "success")
        self.assertTrue(body["tests"]["attach_payment_method"]["has_qr_image"])
        self.assertFalse(body["mock_mode"])

    def test_endpoint_reports_attach_failure(self):
        def fail_attach(method, path, payload=None):
            if path.endswith("/attach"):
                raise PayMongoError("PayMongo POST /payment_intents/x/attach failed (400): nope")
            return _live_paymongo_response(method, path, payload)

        with patch.object(PayMongoClient, "_request", side_effect=fail_attach):
            response = self.api.post(
                "/api/admin/paymongo/test-connection/", {"mock_mode": False}, format="json",
            )
        body = response.json()
        self.assertEqual(body["overall"], "failed")
        self.assertEqual(body["tests"]["attach_payment_method"]["status"], "failed")
        self.assertEqual(body["tests"]["attach_payment_method"]["code"],
                         "attach_payment_method_failed")
        self.assertNotIn("nope", response.content.decode())


@override_settings(PAYMONGO_WEBHOOK_SECRET="whsec_test")
class WebhookRoutingTests(TestCase):
    def test_root_webhook_alias_is_routable(self):
        """The /webhook path registered in the PayMongo dashboard reaches us."""
        response = _signed_webhook(APIClient(), {"data": {}})
        self.assertEqual(response.status_code, 200, response.content)

    def test_unsigned_webhook_is_rejected(self):
        response = APIClient().post("/webhook", {"data": {}}, format="json")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json()["code"], "invalid_signature")

    @override_settings(PAYMONGO_WEBHOOK_SECRET="")
    def test_missing_secret_fails_closed(self):
        response = _signed_webhook(APIClient(), {"data": {}})
        self.assertEqual(response.status_code, 503, response.content)
        self.assertEqual(response.json()["code"], "webhook_unavailable")

    def test_qrph_expired_marks_payment_expired(self):
        """qrph.expired points at the Payment Intent, whose id is the intent id."""
        order = Order.objects.create(subtotal=1800)
        payment = Payment.objects.create(
            order=order, payment_intent_id="pi_test_1", amount=1800,
        )
        payload = {
            "data": {
                "attributes": {
                    "type": "qrph.expired",
                    "data": {"type": "payment_intent", "attributes": {"id": "pi_test_1"}},
                }
            }
        }
        response = _signed_webhook(APIClient(), payload)
        self.assertEqual(response.status_code, 200, response.content)
        event = WebhookEvent.objects.get()
        process_webhook_event(event.pk)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.EXPIRED)


class WebhookSignatureTests(TestCase):
    def test_current_te_format_is_accepted(self):
        body = b'{"data":{"id":"evt_1"}}'
        secret = "whsec_test"
        timestamp = str(int(time.time()))
        digest = hmac.new(
            secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256
        ).hexdigest()
        self.assertTrue(_signature_valid(body, f"t={timestamp},te={digest},li=deadbeef", secret))

    def test_legacy_v1_format_still_accepted(self):
        body = b'{"data":{"id":"evt_1"}}'
        secret = "whsec_test"
        timestamp = str(int(time.time()))
        digest = hmac.new(
            secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256
        ).hexdigest()
        self.assertTrue(_signature_valid(body, f"t={timestamp},v1={digest}", secret))

    def test_tampered_body_is_rejected(self):
        self.assertFalse(_signature_valid(b"{}", "t=1,te=deadbeef", "whsec_test"))

    def test_stale_timestamp_is_rejected(self):
        body = b'{"data":{"id":"evt_1"}}'
        timestamp = str(int(time.time()) - 3600)
        digest = hmac.new(
            "whsec_test".encode(), f"{timestamp}.".encode() + body, hashlib.sha256
        ).hexdigest()
        self.assertFalse(_signature_valid(body, f"t={timestamp},te={digest}", "whsec_test"))


class QrExpiryParsingTests(TestCase):
    """The live PayMongo QR expiry is an ISO-8601 string, not a Unix integer.

    This pins the incident: feeding the string straight into
    ``datetime.fromtimestamp`` raised ``TypeError: 'str' object cannot be
    interpreted as an integer`` and turned every live checkout into a 502
    *after* PayMongo had already generated the QR code.
    """

    def test_iso8601_string_is_parsed(self):
        """The exact shape live PayMongo returns."""
        expires = parse_expiry("2026-10-03T08:17:56.000Z")
        self.assertIsNotNone(expires)
        self.assertEqual(expires, datetime(2026, 10, 3, 8, 17, 56, tzinfo=timezone.utc))

    def test_numeric_string_is_treated_as_unix_seconds(self):
        self.assertEqual(
            parse_expiry("1800000000"),
            datetime.fromtimestamp(1800000000, tz=timezone.utc),
        )

    def test_integer_timestamp_still_works(self):
        """Mock mode and older API versions send a plain integer."""
        self.assertEqual(parse_expiry(1800000000), parse_expiry("1800000000"))

    def test_empty_and_missing_values_are_none(self):
        self.assertIsNone(parse_expiry(None))
        self.assertIsNone(parse_expiry(""))

    def test_unparseable_value_does_not_raise(self):
        """An unknown format degrades to None instead of failing checkout."""
        self.assertIsNone(parse_expiry("soon"))
        self.assertIsNone(parse_expiry(True))


class QrImageNormalisationTests(TestCase):
    """Whatever PayMongo returns must render in the frontend's ``<img>``."""

    def test_bare_base64_blob_is_wrapped_as_a_data_url(self):
        self.assertEqual(
            PayMongoClient._normalise_qr_image("iVBORw0KGgo=="),
            "data:image/png;base64,iVBORw0KGgo==",
        )

    def test_whitespace_inside_blob_is_stripped(self):
        self.assertEqual(
            PayMongoClient._normalise_qr_image("iVBOR\nw0KG\ngo=="),
            "data:image/png;base64,iVBORw0KGgo==",
        )

    def test_existing_data_and_http_urls_pass_through(self):
        for value in (
            "data:image/png;base64,LIVERESPONSE==",
            "https://cdn.paymongo.com/qr.png",
        ):
            self.assertEqual(PayMongoClient._normalise_qr_image(value), value)

    def test_empty_value_is_empty_string(self):
        self.assertEqual(PayMongoClient._normalise_qr_image(""), "")
        self.assertEqual(PayMongoClient._normalise_qr_image(None), "")


class CheckoutIdempotencyTests(TestCase):
    def setUp(self):
        self.order = Order.objects.create(
            subtotal=1800, guest_name="Ana",
            guest_contact_method="email", guest_contact_value="ana@example.com",
            processing_status="ready",
        )

    @staticmethod
    def _responses():
        return {
            "intent": {"id": "pi_1", "client_key": "ck_1", "amount": 1800, "status": "awaiting_payment_method"},
            "method": {"id": "pm_1"},
            "attach": {"image_url": "data:image/png;base64,QR==", "expires_at": 4102444800, "status": "awaiting_next_action"},
        }

    def test_checkout_waits_for_file_processing(self):
        Order.objects.filter(pk=self.order.pk).update(processing_status="pending")
        with self.assertRaises(OrderNotPayable):
            get_or_create_checkout_intent(self.order, Order.PaymentType.FULL)
        self.assertFalse(Payment.objects.exists())

    def test_repeat_checkout_reuses_one_payment_and_provider_intent(self):
        responses = self._responses()
        with patch("apps.payments.checkout.PayMongoClient.create_payment_intent", return_value=responses["intent"]) as create_intent, \
             patch("apps.payments.checkout.PayMongoClient.create_payment_method", return_value=responses["method"]), \
             patch("apps.payments.checkout.PayMongoClient.attach_payment_method", return_value=responses["attach"]):
            first = get_or_create_checkout_intent(self.order, Order.PaymentType.FULL)
            second = get_or_create_checkout_intent(self.order, Order.PaymentType.FULL)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Payment.objects.count(), 1)
        create_intent.assert_called_once()

    def test_lost_provider_response_retries_the_same_durable_operation(self):
        responses = self._responses()
        keys = []

        def create_intent(client, *args, **kwargs):
            keys.append(client.idempotency_key)
            if len(keys) == 1:
                raise requests.Timeout("response lost after provider commit")
            return responses["intent"]

        with patch("apps.payments.checkout.PayMongoClient.create_payment_intent", autospec=True, side_effect=create_intent), \
             patch("apps.payments.checkout.PayMongoClient.create_payment_method", return_value=responses["method"]), \
             patch("apps.payments.checkout.PayMongoClient.attach_payment_method", return_value=responses["attach"]):
            with self.assertRaises(requests.Timeout):
                get_or_create_checkout_intent(self.order, Order.PaymentType.FULL)
            pending = Payment.objects.get()
            self.assertEqual(pending.status, Payment.Status.PENDING)
            self.assertEqual(pending.failure_code, "payment_unavailable")
            completed = get_or_create_checkout_intent(self.order, Order.PaymentType.FULL)
        self.assertEqual(completed.pk, pending.pk)
        self.assertEqual(keys[0], keys[1])
        self.assertEqual(Payment.objects.count(), 1)
        self.assertTrue(completed.qr_image_url)

    def test_full_checkout_charges_only_the_remaining_balance(self):
        self.order.amount_paid = 500
        self.order.save(update_fields=["amount_paid"])
        responses = self._responses()
        responses["intent"]["amount"] = 1300
        with patch("apps.payments.checkout.PayMongoClient.create_payment_intent", return_value=responses["intent"]), \
             patch("apps.payments.checkout.PayMongoClient.create_payment_method", return_value=responses["method"]), \
             patch("apps.payments.checkout.PayMongoClient.attach_payment_method", return_value=responses["attach"]):
            payment = get_or_create_checkout_intent(self.order, Order.PaymentType.FULL)
        self.assertEqual(payment.amount, 1300)


def _payment_event_payload(event_id, event_type, resource):
    return {
        "data": {
            "id": event_id,
            "attributes": {
                "type": event_type,
                "data": {"type": "payment", "attributes": resource},
            },
        }
    }


class PaymentWebhookLifecycleTests(TestCase):
    def setUp(self):
        self.order = Order.objects.create(subtotal=1800, status=Order.Status.AWAITING_PAYMENT)
        self.payment = Payment.objects.create(
            order=self.order, payment_intent_id="pi_1", amount=1800,
            currency="PHP", idempotency_key="checkout:1:test",
        )

    def _process(self, event_id, event_type, resource):
        event, created = receive_webhook(_payment_event_payload(event_id, event_type, resource))
        self.assertTrue(created)
        return process_webhook_event(event.pk)

    def test_duplicate_paid_webhook_records_money_once(self):
        resource = {"id": "pay_1", "payment_intent_id": "pi_1", "amount": 1800, "currency": "PHP"}
        self.assertEqual(self._process("evt_1", "payment.paid", resource), WebhookEvent.Status.PROCESSED)
        duplicate, created = receive_webhook(_payment_event_payload("evt_1", "payment.paid", resource))
        self.assertFalse(created)
        self.assertEqual(process_webhook_event(duplicate.pk), WebhookEvent.Status.PROCESSED)
        self.payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PAID)
        self.assertEqual(self.order.amount_paid, 1800)
        self.assertEqual(SalesEntry.objects.filter(kind=SalesEntry.Kind.PAYMENT).count(), 1)

    def test_failure_after_payment_cannot_regress_state(self):
        apply_payment_event(self.payment, "payment.paid", {
            "id": "pay_1", "payment_intent_id": "pi_1", "amount": 1800, "currency": "PHP",
        })
        self.assertEqual(self._process("evt_failed", "payment.failed", {"payment_intent_id": "pi_1"}), WebhookEvent.Status.IGNORED)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PAID)

    def test_amount_mismatch_is_durably_rejected(self):
        result = self._process("evt_bad_amount", "payment.paid", {
            "id": "pay_1", "payment_intent_id": "pi_1", "amount": 1700, "currency": "PHP",
        })
        self.assertEqual(result, WebhookEvent.Status.FAILED)
        event = WebhookEvent.objects.get(event_id="evt_bad_amount")
        self.assertEqual(event.error_code, "payment_amount_mismatch")
        self.payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.PENDING)
        self.assertEqual(self.order.amount_paid, 0)
        self.assertFalse(SalesEntry.objects.exists())

    def test_currency_mismatch_is_durably_rejected(self):
        result = self._process("evt_bad_currency", "payment.paid", {
            "id": "pay_1", "payment_intent_id": "pi_1", "amount": 1800, "currency": "USD",
        })
        self.assertEqual(result, WebhookEvent.Status.FAILED)
        self.assertEqual(WebhookEvent.objects.get().error_code, "payment_currency_mismatch")

    def test_reused_event_id_with_different_payload_is_rejected(self):
        payload = _payment_event_payload("evt_same", "payment.paid", {
            "id": "pay_1", "payment_intent_id": "pi_1", "amount": 1800, "currency": "PHP",
        })
        receive_webhook(payload)
        payload["data"]["attributes"]["data"]["attributes"]["amount"] = 1
        with self.assertRaises(WebhookPayloadConflict):
            receive_webhook(payload)

    def test_late_paid_event_records_money_and_queues_refund(self):
        self.order.status = Order.Status.CANCELLED
        self.order.save(update_fields=["status"])
        self.payment.superseded_at = django_timezone.now()
        self.payment.save(update_fields=["superseded_at"])
        result = apply_payment_event(self.payment, "payment.paid", {
            "id": "pay_late", "payment_intent_id": "pi_1", "amount": 1800, "currency": "PHP",
        })
        self.assertEqual(result, "applied")
        self.payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.payment.failure_code, "unexpected_late_payment")
        self.assertEqual(self.order.amount_paid, 1800)
        refund = Refund.objects.get()
        self.assertEqual(refund.status, Refund.Status.REQUESTED)
        self.assertEqual(refund.idempotency_key, f"late-refund:{self.payment.pk}")
        self.assertEqual(SalesEntry.objects.filter(kind=SalesEntry.Kind.PAYMENT).count(), 1)


class RefundLifecycleTests(TestCase):
    def setUp(self):
        self.order = Order.objects.create(
            subtotal=1800, amount_paid=1800, status=Order.Status.PENDING_REVIEW,
            pricing_locked_at=django_timezone.now(),
        )
        self.payment = Payment.objects.create(
            order=self.order, payment_id="pay_1", amount=1800, currency="PHP",
            method="qrph", status=Payment.Status.PAID, paid_at=django_timezone.now(),
            idempotency_key="checkout:refund-test",
        )
        SalesEntry.record_payment(self.payment)

    def test_processing_refund_does_not_move_money(self):
        with patch("apps.payments.refunds._enqueue_refund"):
            refund = request_refund(self.payment, reason="cancelled")
        with patch("apps.payments.refunds.PayMongoClient.create_refund", return_value={
            "id": "rf_1", "status": "processing", "amount": 1800, "currency": "PHP",
        }):
            process_refund_now(refund.pk)
        refund.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(refund.status, Refund.Status.PROCESSING)
        self.assertEqual(self.order.amount_paid, 1800)
        self.assertEqual(SalesEntry.objects.filter(kind=SalesEntry.Kind.REFUND).count(), 0)

    def test_confirmed_refund_updates_payment_order_and_ledger_once(self):
        with patch("apps.payments.refunds._enqueue_refund"):
            refund = request_refund(self.payment, reason="cancelled", idempotency_key="refund:test")
        with patch("apps.payments.refunds.PayMongoClient.create_refund", return_value={
            "id": "rf_1", "status": "succeeded", "amount": 1800, "currency": "PHP",
        }):
            process_refund_now(refund.pk)
        self.assertEqual(apply_refund_event(refund, "refund.succeeded", {
            "id": "rf_1", "amount": 1800, "currency": "PHP", "payment_id": "pay_1",
        }), "duplicate")
        refund.refresh_from_db()
        self.payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(refund.status, Refund.Status.SUCCEEDED)
        self.assertEqual(self.payment.status, Payment.Status.REFUNDED)
        self.assertEqual(self.order.amount_paid, 0)
        self.assertEqual(SalesEntry.objects.filter(kind=SalesEntry.Kind.REFUND).count(), 1)

    def test_cash_refund_completes_locally_without_provider_call(self):
        self.payment.method = "cash"
        self.payment.payment_id = "cash_1"
        self.payment.save(update_fields=["method", "payment_id"])
        with patch("apps.payments.refunds.PayMongoClient.create_refund") as provider:
            refund = request_refund(self.payment, reason="counter_refund")
        provider.assert_not_called()
        self.assertEqual(refund.status, Refund.Status.SUCCEEDED)
        self.order.refresh_from_db()
        self.assertEqual(self.order.amount_paid, 0)

    def test_timeout_schedules_a_bounded_retry(self):
        with patch("apps.payments.refunds._enqueue_refund"):
            refund = request_refund(self.payment)
        with patch("apps.payments.refunds.PayMongoClient.create_refund", side_effect=requests.Timeout):
            process_refund_now(refund.pk)
        refund.refresh_from_db()
        self.assertEqual(refund.status, Refund.Status.REQUESTED)
        self.assertEqual(refund.attempt_count, 1)
        self.assertIsNotNone(refund.next_retry_at)
        self.assertEqual(refund.error_code, "refund_provider_unavailable")

    def test_provider_amount_mismatch_requires_reconciliation(self):
        with patch("apps.payments.refunds._enqueue_refund"):
            refund = request_refund(self.payment)
        with patch("apps.payments.refunds.PayMongoClient.create_refund", return_value={
            "id": "rf_bad", "status": "succeeded", "amount": 1, "currency": "PHP",
        }):
            process_refund_now(refund.pk)
        refund.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(refund.status, Refund.Status.UNKNOWN)
        self.assertEqual(refund.error_code, "refund_amount_mismatch")
        self.assertEqual(self.order.amount_paid, 1800)

    def test_refund_idempotency_key_cannot_be_reused_for_another_payment(self):
        other_order = Order.objects.create(subtotal=1800, amount_paid=1800)
        other_payment = Payment.objects.create(
            order=other_order, payment_id="pay_2", amount=1800,
            status=Payment.Status.PAID, idempotency_key="checkout:other",
        )
        with patch("apps.payments.refunds._enqueue_refund"):
            request_refund(self.payment, idempotency_key="refund:shared")
            with self.assertRaises(ValueError):
                request_refund(other_payment, idempotency_key="refund:shared")


@skipUnless(connection.vendor == "postgresql", "requires PostgreSQL row locks")
class PaymentConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    @staticmethod
    def _run(*calls):
        with ThreadPoolExecutor(max_workers=len(calls)) as executor:
            return list(executor.map(lambda call: call(), calls))

    def test_concurrent_cash_recording_with_same_key_writes_once(self):
        from apps.payments.lifecycle import record_cash_payment

        order = Order.objects.create(subtotal=1800, status=Order.Status.AWAITING_PAYMENT)
        results = self._run(
            lambda: record_cash_payment(order, idempotency_key="cash:concurrent"),
            lambda: record_cash_payment(order, idempotency_key="cash:concurrent"),
        )
        self.assertEqual(results, [1800, 1800])
        self.assertEqual(Payment.objects.filter(order=order).count(), 1)
        self.assertEqual(SalesEntry.objects.filter(order=order).count(), 1)

    def test_concurrent_webhook_processing_writes_one_ledger_entry(self):
        order = Order.objects.create(subtotal=1800, status=Order.Status.AWAITING_PAYMENT)
        payment = Payment.objects.create(
            order=order, payment_intent_id="pi_concurrent", amount=1800,
            idempotency_key="checkout:concurrent",
        )
        event, _ = receive_webhook(_payment_event_payload("evt_concurrent", "payment.paid", {
            "id": "pay_concurrent", "payment_intent_id": "pi_concurrent", "amount": 1800, "currency": "PHP",
        }))
        self._run(lambda: process_webhook_event(event.pk), lambda: process_webhook_event(event.pk))
        self.assertEqual(SalesEntry.objects.filter(payment=payment).count(), 1)

    def test_concurrent_refund_requests_create_one_refund(self):
        order = Order.objects.create(subtotal=1800, amount_paid=1800)
        payment = Payment.objects.create(
            order=order, payment_id="pay_concurrent", amount=1800,
            status=Payment.Status.PAID, idempotency_key="checkout:refund-concurrent",
        )
        with patch("apps.payments.refunds._enqueue_refund"):
            self._run(
                lambda: request_refund(payment, idempotency_key="refund:concurrent"),
                lambda: request_refund(payment, idempotency_key="refund:concurrent"),
            )
        self.assertEqual(Refund.objects.filter(payment=payment).count(), 1)
