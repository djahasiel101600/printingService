"""DELETE /api/admin/orders/{pk}/ — soft deletion with financial guards.

Paid orders are refunded first, unresolved refunds block ordinary deletion,
and payment, ledger, file, and history evidence is retained after deletion.
"""
import io
import json
from unittest.mock import patch

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from pypdf import PdfWriter

from apps.orders.models import Order, OrderFile, OrderStatusHistory
from apps.payments.models import Payment, Refund, SalesEntry
from apps.printing.models import PrintJob
from apps.pricing.models import PriceRule

BASE_SPEC = {
    "media_size": "ps_a4", "media_type": "pt_plainpaper", "color_mode": "mono",
    "print_quality": "normal", "sides": "none", "copies": 1,
}


def make_pdf(pages: int = 3) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class AdminOrderDeleteTests(TestCase):
    """Permissions, guards and evidence retention for admin order deletion."""

    def setUp(self):
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIClient

        User = get_user_model()
        User.objects.create_user(
            username="admin@print.local", email="admin@print.local",
            password="review1234", role=User.Role.ADMIN, is_staff=True)
        User.objects.create_user(
            username="approver@print.local", email="approver@print.local",
            password="review1234", role=User.Role.APPROVER, is_staff=True)
        PriceRule.objects.create(media_size="ps_a4", media_type="pt_plainpaper",
                                 color_mode="mono", print_quality="normal",
                                 price_per_page=300)
        self.api = self._login(APIClient(), "admin@print.local")
        self.approver_api = self._login(APIClient(), "approver@print.local")
        # Credential-free client = a guest watching their order.
        self.guest_api = APIClient()

    @staticmethod
    def _login(client, email):
        login = client.post("/api/auth/token/",
                            {"email": email, "password": "review1234"},
                            format="json")
        assert login.status_code == 200, login.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}")
        return client

    # -- helpers --------------------------------------------------------

    def submit(self) -> dict:
        response = self.api.post("/api/orders/", {
            "files": [SimpleUploadedFile("report.pdf", make_pdf(3),
                                         content_type="application/pdf")],
            "guest_name": "Ana Reyes",
            "guest_contact_method": "email",
            "guest_contact_value": "ana@example.com",
            "spec": json.dumps(BASE_SPEC),
        }, format="multipart")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["order"]

    def pay(self, order: dict) -> None:
        verified = self.guest_api.post("/api/orders/track/", {
            "tracking_id": order["tracking_id"], "contact": "ana@example.com",
        }, format="json")
        self.assertEqual(verified.status_code, 200, verified.content)
        checkout = self.guest_api.post("/api/payments/checkout/", {
            "order_id": order["id"], "method": "qrph",
            "payment_type": "full"}, format="json")
        self.assertIn(checkout.status_code, (200, 201), checkout.content)
        simulated = self.api.post("/api/payments/webhook/simulate/",
                                  {"payment_id": checkout.json()["payment_id"]}, format="json")
        self.assertEqual(simulated.status_code, 200, simulated.content)

    def delete(self, order: dict, client=None, **extra):
        return (client or self.api).delete(
            f"/api/admin/orders/{order['id']}/",
            {"reason": "Removed at shop counter", **extra},
            format="json",
        )

    # -- tests ----------------------------------------------------------

    def test_admin_delete_soft_deletes_and_retains_evidence(self):
        order = self.submit()
        stored_name = OrderFile.objects.get().file.name
        self.assertTrue(default_storage.exists(stored_name))

        response = self.delete(order)
        self.assertEqual(response.status_code, 204, response.content)
        deleted = Order.all_objects.get(pk=order["id"])
        self.assertIsNotNone(deleted.deleted_at)
        self.assertEqual(deleted.deletion_reason, "Removed at shop counter")
        self.assertFalse(Order.objects.filter(pk=order["id"]).exists())
        self.assertTrue(OrderFile.objects.filter(order_id=order["id"]).exists())
        self.assertTrue(OrderStatusHistory.objects.filter(order_id=order["id"]).exists())
        self.assertTrue(default_storage.exists(stored_name))

    def test_delete_requires_a_reason(self):
        order = self.submit()
        response = self.api.delete(f"/api/admin/orders/{order['id']}/", {}, format="json")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertTrue(Order.objects.filter(pk=order["id"]).exists())

    def test_paid_order_waits_for_refund_then_soft_deletes(self):
        from apps.payments.refunds import process_refund_now

        order = self.submit()
        self.pay(order)
        payment = Payment.objects.get(order_id=order["id"])

        blocked = self.delete(order)
        self.assertEqual(blocked.status_code, 409, blocked.content)
        self.assertEqual(blocked.json()["code"], "refund_unresolved")
        self.assertTrue(Order.objects.filter(pk=order["id"]).exists())
        refund = Refund.objects.get(payment=payment)
        process_refund_now(refund.pk)

        allowed = self.delete(order)
        self.assertEqual(allowed.status_code, 204, allowed.content)
        deleted = Order.all_objects.get(pk=order["id"])
        self.assertIsNotNone(deleted.deleted_at)
        payment.refresh_from_db()
        refund.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.REFUNDED)
        self.assertEqual(refund.status, Refund.Status.SUCCEEDED)
        self.assertEqual(SalesEntry.objects.filter(payment=payment).count(), 2)

    def test_pending_refund_blocks_unless_admin_overrides(self):
        order = self.submit()
        self.pay(order)
        payment = Payment.objects.get(order_id=order["id"])
        refund = Refund.objects.create(
            payment=payment, amount=payment.amount, idempotency_key="refund:pending-delete",
            status=Refund.Status.PROCESSING,
        )
        blocked = self.delete(order)
        self.assertEqual(blocked.status_code, 409, blocked.content)
        self.assertTrue(Order.objects.filter(pk=order["id"]).exists())

        allowed = self.delete(order, override_reason="Customer accepted manual settlement")
        self.assertEqual(allowed.status_code, 204, allowed.content)
        deleted = Order.all_objects.get(pk=order["id"])
        self.assertIsNotNone(deleted.deleted_at)
        refund.refresh_from_db()
        self.assertEqual(refund.status, Refund.Status.PROCESSING)

    def test_approver_cannot_delete(self):
        """Approvers work the queue; deleting money records is owner-only."""
        order = self.submit()
        response = self.delete(order, client=self.approver_api)
        self.assertEqual(response.status_code, 403, response.content)
        self.assertTrue(Order.objects.filter(pk=order["id"]).exists())

    def test_anonymous_cannot_delete(self):
        order = self.submit()
        response = self.delete(order, client=self.guest_api)
        self.assertIn(response.status_code, (401, 403))
        self.assertTrue(Order.objects.filter(pk=order["id"]).exists())

    def test_delete_waits_for_in_flight_print_jobs(self):
        order = self.submit()
        job = PrintJob.objects.create(
            order_id=order["id"], status=PrintJob.JobStatus.PRINTING,
            epson_job_id="ep-123")

        blocked = self.delete(order)
        self.assertEqual(blocked.status_code, 409, blocked.content)
        self.assertTrue(Order.objects.filter(pk=order["id"]).exists())

        job.status = PrintJob.JobStatus.COMPLETED
        job.save(update_fields=["status"])
        allowed = self.delete(order)
        self.assertEqual(allowed.status_code, 204, allowed.content)
        self.assertFalse(Order.objects.filter(pk=order["id"]).exists())