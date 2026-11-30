from datetime import timedelta
from unittest.mock import patch

from celery.exceptions import Retry
from django.core import mail
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.notifications.models import EmailOutbox
from apps.notifications.services import safe_context
from apps.notifications.tasks import deliver_email, reconcile_email_outbox


class SafeContextTests(SimpleTestCase):
    def test_arbitrary_objects_are_omitted(self):
        class SecretObject:
            def __str__(self):
                return "must-not-be-persisted"

        self.assertEqual(safe_context({"object": SecretObject()}), {"object": "<omitted>"})
        self.assertEqual(safe_context({"nested": {"token": "secret"}}), {"nested": {"token": "[REDACTED]"}})


class EmailDeliveryTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox.clear()

    def make_outbox(self, **overrides):
        values = {
            "deduplication_key": "test-email",
            "template": "emails/payment_receipt",
            "recipient": "customer@example.com",
            "subject": "Receipt",
            "context": {"client_name": "Customer", "tracking_id": "PSP-TEST"},
            "next_retry_at": timezone.now(),
        }
        values.update(overrides)
        return EmailOutbox.objects.create(**values)

    def test_successful_delivery_is_idempotent(self):
        outbox = self.make_outbox()
        self.assertEqual(deliver_email(outbox.pk), EmailOutbox.Status.SENT)
        self.assertEqual(deliver_email(outbox.pk), EmailOutbox.Status.SENT)
        outbox.refresh_from_db()
        self.assertEqual(outbox.attempts, 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIsNotNone(outbox.sent_at)
        self.assertIsNone(outbox.lease_token)

    def test_unexpired_lease_blocks_duplicate_delivery(self):
        outbox = self.make_outbox(
            status=EmailOutbox.Status.PROCESSING,
            lease_expires_at=timezone.now() + timedelta(minutes=5),
        )
        self.assertEqual(deliver_email(outbox.pk), EmailOutbox.Status.PROCESSING)
        self.assertEqual(mail.outbox, [])
        outbox.refresh_from_db()
        self.assertEqual(outbox.attempts, 0)

    def test_expired_lease_is_recovered(self):
        outbox = self.make_outbox(
            status=EmailOutbox.Status.PROCESSING,
            lease_expires_at=timezone.now() - timedelta(seconds=1),
        )
        self.assertEqual(deliver_email(outbox.pk), EmailOutbox.Status.SENT)
        self.assertEqual(len(mail.outbox), 1)

    def test_failure_is_durable_observable_and_retryable(self):
        outbox = self.make_outbox()
        with patch("apps.notifications.tasks.EmailMultiAlternatives.send", side_effect=OSError("offline")):
            with patch("apps.notifications.tasks.deliver_email.retry", side_effect=Retry) as schedule_retry:
                with self.assertRaises(Retry):
                    deliver_email(outbox.pk)
        schedule_retry.assert_called_once()
        self.assertGreater(schedule_retry.call_args.kwargs["countdown"], 0)
        outbox.refresh_from_db()
        self.assertEqual(outbox.status, EmailOutbox.Status.PENDING)
        self.assertEqual(outbox.attempts, 1)
        self.assertEqual(outbox.last_error_code, "OSError")
        self.assertGreater(outbox.next_retry_at, timezone.now())
        self.assertEqual(int(cache.get("metrics:counter:printservice_email_delivery_failures_total")), 1)

    def test_terminal_failure_does_not_retry_forever(self):
        outbox = self.make_outbox(attempts=5)
        with patch("apps.notifications.tasks.EmailMultiAlternatives.send", side_effect=OSError("offline")):
            self.assertEqual(deliver_email(outbox.pk), EmailOutbox.Status.FAILED)
        outbox.refresh_from_db()
        self.assertEqual(outbox.attempts, 6)
        self.assertIsNone(outbox.next_retry_at)

    def test_reconciliation_queues_due_and_stale_rows_only(self):
        due = self.make_outbox(deduplication_key="due")
        stale = self.make_outbox(
            deduplication_key="stale",
            status=EmailOutbox.Status.PROCESSING,
            lease_expires_at=timezone.now() - timedelta(seconds=1),
        )
        future = self.make_outbox(
            deduplication_key="future",
            next_retry_at=timezone.now() + timedelta(hours=1),
        )
        with patch("apps.notifications.tasks.deliver_email.delay") as dispatch:
            self.assertEqual(reconcile_email_outbox(), 2)
        queued = {call.args[0] for call in dispatch.call_args_list}
        self.assertEqual(queued, {due.pk, stale.pk})
        self.assertNotIn(future.pk, queued)
