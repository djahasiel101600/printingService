"""Staff alerts when a new order is placed: the bell feed and the new-order mail.

The shop's promise is that a submitted order reaches the people who work the
queue — on screen without a refresh, and by e-mail when nobody is looking at the
site. These tests pin the four properties that make that safe to ship:

* **Who**: every active admin *and* approver, never a client account.
* **What**: tracking ID, customer name, product, quantity, and order amount.
* **How often**: exactly once per order. Paying, approving, and a revision
  re-upload going back through ``pending_review`` must not alert again.
* **Failure mode**: a broken notification path can never fail the order.
"""
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from rest_framework.test import APIClient

from apps.notifications.models import Notification
from apps.orders.models import Order
from apps.orders.services import notifications

from .test_notifications import (
    ADMIN_EMAIL,
    CLIENT_EMAIL,
    GUEST_EMAIL,
    NotificationTestCase,
    html_body,
)

APPROVER_EMAIL = "desk2@shop.local"
APPROVER_PASSWORD = "approverpass12"
STAFF_EMAILS = {ADMIN_EMAIL, APPROVER_EMAIL}


def staff_mail() -> list:
    """Only the new-order alerts addressed to staff accounts."""
    return [message for message in mail.outbox if set(message.to) & STAFF_EMAILS]


def staff_rows(order: Order):
    return Notification.objects.filter(
        order=order, kind=Notification.Kind.NEW_ORDER,
    )


class StaffPlacementAlertTests(NotificationTestCase):
    def setUp(self):
        super().setUp()
        User = get_user_model()
        self.approver = User.objects.create_user(
            username=APPROVER_EMAIL, email=APPROVER_EMAIL,
            password=APPROVER_PASSWORD, role=User.Role.APPROVER,
            first_name="Nina", last_name="Dela Cruz",
        )

    def test_a_new_order_alerts_admins_and_approvers(self):
        order = Order.objects.get(pk=self.place_guest_order()["id"])
        self.assertEqual(
            {row.recipient.email for row in staff_rows(order)}, STAFF_EMAILS,
        )
        # One row per person, and one mail per person: nobody is double-pinged.
        self.assertEqual(staff_rows(order).count(), 2)
        self.assertEqual(len(staff_mail()), 2)
        self.assertEqual({message.to[0] for message in staff_mail()}, STAFF_EMAILS)

    def test_clients_are_never_recipients(self):
        order = Order.objects.get(pk=self.place_signed_in_order()["id"])
        self.assertFalse(
            staff_rows(order).filter(recipient=self.customer).exists(),
        )
        self.assertNotIn(order.user.email, {m.to[0] for m in staff_mail()})

    def test_alert_carries_the_order_facts(self):
        """The point of the alert is triage, so it names the order in full."""
        order = self.make_catalogue_order()
        notifications.notify_staff_of_placement(
            order, Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT,
        )
        row = staff_rows(order).get(recipient=self.admin)
        self.assertIn("Ana Reyes", row.title)
        for fact in ("PSP-STAFF-0001", "A4 Document Printing", "20", "350.00"):
            self.assertIn(fact, row.body)
        self.assertEqual(row.payload["order_id"], order.pk)
        self.assertEqual(row.payload["tracking_id"], "PSP-STAFF-0001")

        message = staff_mail()[0]
        self.assertIn("PSP-STAFF-0001", message.subject)
        self.assertEqual(message.to, [ADMIN_EMAIL])
        for fact in ("PSP-STAFF-0001", "Ana Reyes", "A4 Document Printing",
                     "20", "350.00"):
            self.assertIn(fact, message.body)
        # The HTML alternative carries the same facts, and a link to the queue.
        self.assertIn("PSP-STAFF-0001", html_body(message))
        self.assertIn("/admin", message.body)

    def test_custom_upload_order_still_reads_sensibly(self):
        """A custom job has no product snapshot: say so instead of printing None."""
        order = self.make_order(product_name_snapshot=None, product_quantity=None)
        notifications.notify_staff_of_placement(
            order, Order.Status.DRAFT, Order.Status.PENDING_REVIEW,
        )
        body = staff_rows(order).get(recipient=self.admin).body
        self.assertIn("Custom print job", body)
        self.assertNotIn("None", body)
        self.assertNotIn("None", staff_mail()[0].body)

    # --------------------------------------------------------------- helpers
    def make_order(self, **overrides) -> Order:
        values = {
            "tracking_id": "PSP-STAFF-0001",
            "status": Order.Status.DRAFT,
            "subtotal": 35000,
            "guest_name": "Ana Reyes",
            "guest_contact_method": "email",
            "guest_contact_value": GUEST_EMAIL,
        }
        values.update(overrides)
        return Order.objects.create(**values)

    def make_catalogue_order(self) -> Order:
        return self.make_order(
            product_name_snapshot="A4 Document Printing",
            product_unit_label_snapshot="pages",
            product_quantity=20,
        )


class StaffPlacementOnceTests(NotificationTestCase):
    """The alert belongs to the placement event, not to the review queue."""

    def test_moving_to_the_review_queue_after_payment_does_not_alert_again(self):
        order = Order.objects.get(pk=self.place_guest_order()["id"])
        mail.outbox.clear()
        order.set_status(Order.Status.PENDING_REVIEW, note="Payment confirmed")
        self.assertEqual(staff_mail(), [])
        self.assertEqual(staff_rows(order).count(), 1)

    def test_revision_resubmit_does_not_alert_again(self):
        """The PRD's duplicate risk: a re-uploaded order re-enters the queue."""
        order = Order.objects.get(pk=self.place_guest_order()["id"])
        order.set_status(Order.Status.PENDING_REVIEW)
        order.set_status(Order.Status.REVISION_REQUESTED, note="Page 2 is cut off.")
        mail.outbox.clear()
        order.set_status(Order.Status.PENDING_REVIEW, note="Customer re-uploaded")
        self.assertEqual(staff_mail(), [])
        self.assertEqual(staff_rows(order).count(), 1)

    def test_a_later_reopen_does_not_alert_again(self):
        order = Order.objects.get(pk=self.place_guest_order()["id"])
        for status in (Order.Status.PENDING_REVIEW, Order.Status.APPROVED_QUEUED):
            order.set_status(status)
        mail.outbox.clear()
        order.set_status(Order.Status.PRINTING)
        order.set_status(Order.Status.APPROVED_QUEUED)
        self.assertEqual(staff_mail(), [])
        self.assertEqual(staff_rows(order).count(), 1)

    def test_draft_alone_is_not_an_announcement(self):
        """An order that was never submitted must not reach the queue feed."""
        order = Order.objects.create(
            tracking_id="PSP-STAFF-0002", status=Order.Status.DRAFT,
            subtotal=1800, guest_name="Nobody Yet",
        )
        self.assertEqual(
            notifications.notify_staff_of_placement(
                order, Order.Status.DRAFT, Order.Status.CANCELLED),
            0,
        )
        self.assertEqual(
            notifications.notify_staff_of_placement(
                order, Order.Status.AWAITING_PAYMENT, Order.Status.PENDING_REVIEW),
            0,
        )
        self.assertFalse(Notification.objects.filter(order=order).exists())
        self.assertEqual(staff_mail(), [])

    def test_repeated_service_call_is_idempotent(self):
        """Even a duplicated hook call resolves to the same row and no second mail."""
        order = Order.objects.get(pk=self.place_guest_order()["id"])
        before = staff_rows(order).count()
        mail_before = len(staff_mail())
        self.assertEqual(
            notifications.notify_staff_of_placement(
                order, Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT),
            0,  # nothing new was created
        )
        self.assertEqual(staff_rows(order).count(), before)
        self.assertEqual(len(staff_mail()), mail_before)

    def test_inactive_staff_are_not_alerted(self):
        User = get_user_model()
        dormant = User.objects.create_user(
            username="ghost@shop.local", email="ghost@shop.local",
            password="ghostpass1234", role=User.Role.APPROVER, is_active=False,
        )
        order = Order.objects.get(pk=self.place_guest_order()["id"])
        self.assertFalse(staff_rows(order).filter(recipient=dormant).exists())


class StaffAlertResilienceTests(NotificationTestCase):
    def test_a_broken_alert_path_never_breaks_the_order(self):
        with mock.patch.object(
            notifications, "_staff_recipients", side_effect=RuntimeError("db blip"),
        ):
            response = self.api.post("/api/orders/", {
                "files": [self.upload()],
                "guest_name": "Ana Reyes",
                "guest_contact_method": "email",
                "guest_contact_value": GUEST_EMAIL,
            }, format="multipart")
        self.assertEqual(response.status_code, 201, response.content)
        order = Order.objects.get(pk=response.json()["order"]["id"])
        self.assertEqual(order.status, Order.Status.AWAITING_PAYMENT)

    @override_settings(EMAIL_NOTIFICATIONS_ENABLED=False)
    def test_switching_email_off_still_fills_the_bell(self):
        """The on-site feed is its own channel: mail settings cannot silence it."""
        order = Order.objects.get(pk=self.place_guest_order()["id"])
        self.assertEqual(staff_mail(), [])
        self.assertEqual(staff_rows(order).count(), 1)  # admin only, no approver here


class StaffNotificationFeedTests(NotificationTestCase):
    """``GET /api/notifications/`` and the dismiss call behind the bell."""

    def setUp(self):
        super().setUp()
        User = get_user_model()
        self.approver = User.objects.create_user(
            username=APPROVER_EMAIL, email=APPROVER_EMAIL,
            password=APPROVER_PASSWORD, role=User.Role.APPROVER,
        )
        self.order = Order.objects.get(pk=self.place_guest_order()["id"])
        self.admin_api = self.login(ADMIN_EMAIL, "ownerpass123")

    def test_the_feed_returns_my_own_unread_alerts_with_a_count(self):
        body = self.admin_api.get("/api/notifications/").json()
        self.assertEqual(body["unread_count"], 1)
        self.assertEqual(len(body["results"]), 1)
        entry = body["results"][0]
        self.assertEqual(entry["kind"], Notification.Kind.NEW_ORDER)
        self.assertIsNone(entry["read_at"])
        self.assertIn(self.order.tracking_id, entry["body"])
        self.assertEqual(entry["payload"]["order_id"], self.order.pk)

    def test_one_person_cannot_read_or_dismiss_another_alert(self):
        approver_api = self.login(APPROVER_EMAIL, APPROVER_PASSWORD)
        row = staff_rows(self.order).get(recipient=self.admin)
        dismissed = approver_api.post("/api/notifications/read/",
                                      {"ids": [row.pk]}, format="json")
        self.assertEqual(dismissed.status_code, 200, dismissed.content)
        self.assertEqual(dismissed.json()["updated"], 0)
        row.refresh_from_db()
        self.assertIsNone(row.read_at)
        # The approver's feed only ever holds their own row for the same order.
        feed = approver_api.get("/api/notifications/").json()
        self.assertEqual(feed["unread_count"], 1)
        self.assertEqual([entry["id"] for entry in feed["results"]],
                         [staff_rows(self.order).get(recipient=self.approver).pk])

    def test_marking_read_clears_the_unread_filter_and_the_badge(self):
        row = staff_rows(self.order).get(recipient=self.admin)
        response = self.admin_api.post("/api/notifications/read/",
                                       {"ids": [row.pk]}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["updated"], 1)
        row.refresh_from_db()
        self.assertIsNotNone(row.read_at)
        # The bell polls unread_only, so the alert will not be toasted twice.
        self.assertEqual(
            self.admin_api.get("/api/notifications/", {"unread_only": "1"}).json()["results"],
            [],
        )
        self.assertEqual(self.admin_api.get("/api/notifications/").json()["unread_count"], 0)
        # Dismissing again is a no-op, not an error.
        self.assertEqual(self.admin_api.post("/api/notifications/read/",
                                             {"all": True}, format="json").json()["updated"], 0)

    def test_mark_read_requires_an_id_or_the_all_flag(self):
        response = self.admin_api.post("/api/notifications/read/", {}, format="json")
        self.assertEqual(response.status_code, 400, response.content)

    def test_clients_have_no_access_to_the_staff_feed(self):
        client = APIClient()
        token = client.post("/api/auth/token/", {
            "email": CLIENT_EMAIL, "password": "clientpass12",
        }, format="json")
        self.assertEqual(token.status_code, 200, token.content)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.json()['access']}")
        self.assertEqual(client.get("/api/notifications/").status_code, 403)
        self.assertEqual(
            client.post("/api/notifications/read/", {"all": True}, format="json").status_code, 403)

    def test_anonymous_callers_are_turned_away(self):
        self.assertEqual(APIClient().get("/api/notifications/").status_code, 401)

    def test_feed_size_is_clamped(self):
        for index in range(6):
            other = Order.objects.create(
                tracking_id=f"PSP-BULK-{index:04d}", status=Order.Status.DRAFT,
                subtotal=1000 + index, guest_name=f"Bulk {index}",
            )
            notifications.notify_staff_of_placement(
                other, Order.Status.DRAFT, Order.Status.AWAITING_PAYMENT)
        body = self.admin_api.get("/api/notifications/", {"limit": 2}).json()
        self.assertEqual(len(body["results"]), 2)
        # The badge still counts the whole inbox, not just the trimmed page.
        self.assertEqual(body["unread_count"], 7)
        self.assertEqual(len(self.admin_api.get(
            "/api/notifications/", {"limit": 999}).json()["results"]), 7)
