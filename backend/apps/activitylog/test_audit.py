"""Structured activity-log persistence and failure-isolation tests."""
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.activitylog.models import ActivityLog
from apps.activitylog.services import log_activity


class ActivityLogServiceTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username="audit-admin@print.local",
            email="audit-admin@print.local",
            password="auditpass123",
        )

    def test_structured_changes_actor_and_request_id_are_persisted(self):
        before = {
            "status": "pending_review",
            "amount": Decimal("12.34"),
            "changed_at": datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc),
        }
        log_activity(
            self.admin,
            "order.approve",
            object_type="order",
            object_repr="PSP-AUDIT-0001",
            object_id=42,
            detail="One job executed and one failed.",
            changes={
                "before": before,
                "after": {"status": "approved_queued", "job_ids": [7, 8]},
                "failed": 1,
            },
            outcome="partial_failure",
            request_id="req-audit-0001",
        )

        entry = ActivityLog.objects.get(action="order.approve")
        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.actor_email, self.admin.email)
        self.assertEqual(entry.object_id, 42)
        self.assertEqual(entry.object_repr, "PSP-AUDIT-0001")
        self.assertEqual(entry.outcome, "partial_failure")
        self.assertEqual(entry.request_id, "req-audit-0001")
        self.assertEqual(entry.changes["before"]["amount"], "12.34")
        self.assertEqual(
            entry.changes["before"]["changed_at"],
            "2026-01-02 03:04:05+00:00",
        )
        self.assertEqual(entry.changes["after"]["job_ids"], [7, 8])
        self.assertIsNotNone(entry.created_at)

    def test_anonymous_actions_keep_an_empty_actor_snapshot(self):
        log_activity(
            None,
            "order.track_failure",
            object_type="order",
            object_repr="PSP-AUDIT-0002",
            changes={"error_code": "not_found"},
            outcome="failure",
        )

        entry = ActivityLog.objects.get(action="order.track_failure")
        self.assertIsNone(entry.actor)
        self.assertEqual(entry.actor_email, "")
        self.assertEqual(entry.outcome, "failure")

    def test_audit_storage_failure_does_not_break_the_operation(self):
        with patch.object(
            ActivityLog.objects,
            "create",
            side_effect=RuntimeError("audit storage unavailable"),
        ), self.assertLogs("apps.activitylog.services", level="ERROR"):
            log_activity(
                self.admin,
                "order.approve",
                object_type="order",
                object_repr="PSP-AUDIT-0003",
            )

        self.assertFalse(ActivityLog.objects.exists())
