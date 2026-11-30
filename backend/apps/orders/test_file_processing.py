"""Phase 4 regressions: async processing, crash safety, and file retention."""
import io
import os
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.activitylog.models import ActivityLog
from apps.orders.models import Order, OrderFile, OrderFileVersion
from apps.orders.services.processing import (
    _compute_file_result,
    _mark_started,
    _save_results,
    process_order,
    requeue_stalled_processing,
)
from apps.orders.services.retention import cleanup_orphans, purge_expired_files
from apps.orders.services.storage import iter_private_files, stage_bytes
from apps.payments.models import Payment, SalesEntry

from .test_admin_review import AdminReviewTestCase, make_image, make_pdf
from .test_revision_reupload import RevisionReuploadTestCase


_TEST_MEDIA_DIRECTORIES = []


def _isolated_test_storage():
    """Give each test private bytes without deleting another test's open handles."""
    directory = TemporaryDirectory(
        prefix=".test-case-media-",
        dir=settings.BASE_DIR,
        ignore_cleanup_errors=True,
    )
    _TEST_MEDIA_DIRECTORIES.append(directory)
    root = Path(directory.name)
    media_root = root / "private"
    return override_settings(
        MEDIA_ROOT=media_root,
        PRIVATE_MEDIA_ROOT=media_root,
        STAGING_ROOT=root / "staging",
    )


def _staged_files() -> list[Path]:
    root = Path(settings.STAGING_ROOT)
    return [path for path in root.rglob("*") if path.is_file()] if root.exists() else []


@override_settings(ASYNC_FILE_PROCESSING_ENABLED=True)
class AsyncOrderProcessingTests(AdminReviewTestCase):
    def setUp(self):
        self.enterContext(_isolated_test_storage())
        super().setUp()

    def submit_pending(self, uploads):
        with patch("apps.orders.tasks.process_order_task.delay") as enqueue:
            with self.captureOnCommitCallbacks(execute=True):
                order = self.submit(uploads)
        enqueue.assert_called_once()
        return order, enqueue.call_args.args

    def process(self, order, task_args):
        return process_order(order["id"], task_args[1], task_args[2])

    def test_worker_readies_the_order_and_duplicate_delivery_is_a_no_op(self):
        order, task_args = self.submit_pending([
            SimpleUploadedFile("report.pdf", make_pdf(2), content_type="application/pdf"),
        ])
        self.assertEqual(order["processing_status"], "pending")
        self.assertEqual(order["status"], Order.Status.DRAFT)

        self.assertEqual(self.process(order, task_args), {"status": "ready"})
        saved = Order.objects.get(pk=order["id"])
        self.assertEqual(saved.processing_status, "ready")
        self.assertEqual(saved.status, Order.Status.AWAITING_PAYMENT)
        self.assertEqual(saved.processing_attempts, 1)
        self.assertGreater(saved.subtotal, 0)
        live = saved.files.get()
        self.assertEqual(live.page_count, 2)
        self.assertTrue(live.final_file)
        final_name = live.final_file.name

        self.assertEqual(self.process(order, task_args), {"status": "stale"})
        saved.refresh_from_db()
        live.refresh_from_db()
        self.assertEqual(saved.processing_attempts, 1)
        self.assertEqual(live.final_file.name, final_name)

    def test_checkout_waits_for_processing_to_finish(self):
        from rest_framework.test import APIClient

        order, task_args = self.submit_pending([
            SimpleUploadedFile("report.pdf", make_pdf(1), content_type="application/pdf"),
        ])
        guest = APIClient()
        verified = guest.post("/api/orders/track/", {
            "tracking_id": order["tracking_id"], "contact": "ana@example.com",
        }, format="json")
        self.assertEqual(verified.status_code, 200, verified.content)
        payload = {"order_id": order["id"], "method": "qrph", "payment_type": "full"}

        blocked = guest.post("/api/payments/checkout/", payload, format="json")
        self.assertEqual(blocked.status_code, 409, blocked.content)
        self.assertEqual(blocked.json()["code"], "files_processing")
        self.assertFalse(Payment.objects.filter(order_id=order["id"]).exists())

        self.assertEqual(self.process(order, task_args), {"status": "ready"})
        checkout = guest.post("/api/payments/checkout/", payload, format="json")
        self.assertIn(checkout.status_code, (200, 201), checkout.content)

    def test_edited_image_is_processed_as_jpeg_in_the_worker(self):
        order, old_task = self.submit_pending([
            SimpleUploadedFile("photo.png", make_image(), content_type="image/png"),
        ])
        file_id = order["files"][0]["id"]
        with patch("apps.orders.tasks.process_order_task.delay") as enqueue:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.api.post(
                    f"/api/orders/{order['id']}/files/{file_id}/edit/",
                    {
                        "action": "crop",
                        "params": '{"x": 0.1, "y": 0.1, "w": 0.5, "h": 0.5}',
                    },
                    format="multipart",
                )
        self.assertEqual(response.status_code, 200, response.content)
        new_task = enqueue.call_args.args

        self.assertEqual(self.process(order, old_task), {"status": "stale"})
        self.assertEqual(self.process(order, new_task), {"status": "ready"})
        live = OrderFile.objects.get(pk=file_id)
        self.assertEqual(live.page_count, 1)
        self.assertTrue(live.edited_file.name.endswith(".jpg"))
        self.assertTrue(live.final_file.name.endswith(".jpg"))
        self.assertEqual(live.processing_status, "ready")

    def test_spec_change_invalidates_the_previous_processing_key(self):
        order, old_task = self.submit_pending([
            SimpleUploadedFile("report.pdf", make_pdf(2), content_type="application/pdf"),
        ])
        spec_id = order["files"][0]["specification"]["id"]
        with patch("apps.orders.tasks.process_order_task.delay") as enqueue:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.api.patch(
                    f"/api/admin/orders/{order['id']}/specs/{spec_id}/",
                    {"media_size": "ps_a5"},
                    format="json",
                )
        self.assertEqual(response.status_code, 200, response.content)
        new_task = enqueue.call_args.args

        self.assertEqual(self.process(order, old_task), {"status": "stale"})
        saved = Order.objects.get(pk=order["id"])
        self.assertEqual(saved.processing_key, new_task[1])
        self.assertEqual(saved.processing_status, "pending")
        self.assertFalse(saved.files.get().final_file)
        self.assertEqual(saved.subtotal, 0)

    def test_older_attempt_cannot_commit_over_a_newer_delivery(self):
        order, task_args = self.submit_pending([
            SimpleUploadedFile("report.pdf", make_pdf(1), content_type="application/pdf"),
        ])
        order_id = order["id"]
        key = task_args[1]
        file_ids = list(task_args[2])
        first = _mark_started(order_id, key, file_ids)
        second = _mark_started(order_id, key, file_ids)
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        self.assertNotEqual(first[1], second[1])

        live = OrderFile.objects.get(pk=file_ids[0])
        results = [_compute_file_result(live)]
        self.assertEqual(_save_results(order_id, key, first[1], results), "stale")
        self.assertFalse(OrderFile.objects.get(pk=live.pk).final_file)
        self.assertEqual(_save_results(order_id, key, second[1], results), "ready")
        self.assertTrue(OrderFile.objects.get(pk=live.pk).final_file)

    def test_broker_failure_is_persisted_as_a_safe_processing_failure(self):
        with patch(
            "apps.orders.tasks.process_order_task.delay",
            side_effect=ConnectionError("broker unavailable"),
        ):
            with self.captureOnCommitCallbacks(execute=True):
                order = self.submit([
                    SimpleUploadedFile("report.pdf", make_pdf(1), content_type="application/pdf"),
                ])
        saved = Order.objects.get(pk=order["id"])
        self.assertEqual(saved.processing_status, "failed")
        self.assertEqual(saved.processing_error_code, "processing_unavailable")
        self.assertEqual(saved.files.get().processing_status, "failed")

    def test_stalled_pending_work_is_claimed_once_and_requeued(self):
        order, task_args = self.submit_pending([
            SimpleUploadedFile("report.pdf", make_pdf(1), content_type="application/pdf"),
        ])
        Order.objects.filter(pk=order["id"]).update(
            updated_at=timezone.now() - timedelta(minutes=10),
        )
        with patch("apps.orders.services.processing._enqueue", return_value=True) as enqueue:
            first = requeue_stalled_processing(stall_seconds=60)
            second = requeue_stalled_processing(stall_seconds=60)
        self.assertEqual(first["requeued"], 1)
        self.assertEqual(second["requeued"], 0)
        enqueue.assert_called_once_with(order["id"], task_args[1], list(task_args[2]))

    def test_stalled_requeue_broker_failure_marks_the_order_failed(self):
        order, task_args = self.submit_pending([
            SimpleUploadedFile("report.pdf", make_pdf(1), content_type="application/pdf"),
        ])
        Order.objects.filter(pk=order["id"]).update(
            updated_at=timezone.now() - timedelta(minutes=10),
        )
        with patch(
            "apps.orders.tasks.process_order_task.delay",
            side_effect=ConnectionError("broker unavailable"),
        ):
            result = requeue_stalled_processing(stall_seconds=60)
        self.assertEqual(result["requeued"], 0)
        saved = Order.objects.get(pk=order["id"])
        self.assertEqual(saved.processing_key, task_args[1])
        self.assertEqual(saved.processing_status, "failed")
        self.assertEqual(saved.processing_error_code, "processing_unavailable")

    def test_running_work_is_not_duplicated_by_stalled_recovery(self):
        order, task_args = self.submit_pending([
            SimpleUploadedFile("report.pdf", make_pdf(1), content_type="application/pdf"),
        ])
        Order.objects.filter(pk=order["id"]).update(
            processing_status="processing",
            processing_attempts=1,
            updated_at=timezone.now() - timedelta(minutes=10),
        )
        with patch("apps.orders.services.processing._enqueue") as enqueue:
            result = requeue_stalled_processing(stall_seconds=60)
        self.assertEqual(result["requeued"], 0)
        enqueue.assert_not_called()


class CrashSafeReplacementTests(RevisionReuploadTestCase):
    def setUp(self):
        self.enterContext(_isolated_test_storage())
        super().setUp()

    def test_failed_replacement_preserves_original_and_leaves_no_new_files(self):
        order, file_id = self.revision_order(pages=2)
        live = OrderFile.objects.get(pk=file_id)
        old_names = [live.file.name, live.edited_file.name, live.final_file.name]
        old_names = [name for name in old_names if name]
        old_content = live.file.read()
        old_files = {name for name, _, _ in iter_private_files()}

        from apps.orders.views import activate_staged_upload as real_activate

        calls = 0

        def fail_second_activation(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("simulated storage failure")
            return real_activate(*args, **kwargs)

        with patch("apps.orders.views.activate_staged_upload", side_effect=fail_second_activation):
            response = self.reupload(order, file_id, pages=2, name="report-v2.pdf")

        self.assertEqual(response.status_code, 500, response.content)
        self.assertEqual(response.json()["code"], "internal_error")
        self.assertNotIn("simulated storage failure", response.content.decode())
        self.assertTrue(response.get("X-Request-ID"))

        live.refresh_from_db()
        self.assertEqual(live.current_version, 1)
        self.assertEqual(live.file_name, "report.pdf")
        self.assertEqual(live.file.read(), old_content)
        self.assertFalse(live.versions.exists())
        self.assertEqual({name for name, _, _ in iter_private_files()}, old_files)
        self.assertEqual(_staged_files(), [])
        for name in old_names:
            self.assertTrue(default_storage.exists(name))


class FileRetentionTests(AdminReviewTestCase):
    def setUp(self):
        self.enterContext(_isolated_test_storage())
        super().setUp()

    def terminal_paid_order(self):
        order = self.order_with_pdf(pages=2)
        self.pay(order)
        rejected = self.act(order, "reject", {"note": "Retention test order"})
        self.assertEqual(rejected.status_code, 200, rejected.content)
        order_id = order["id"]
        live = OrderFile.objects.get(order_id=order_id)
        version = OrderFileVersion.objects.create(
            order_file=live,
            version_number=1,
            file_name="report-v1.pdf",
            file_type=live.file_type,
            content_type=live.content_type,
            size=live.size,
            page_count=live.page_count,
        )
        version.file.save("report-v1.pdf", ContentFile(make_pdf(2)), save=True)
        Order.all_objects.filter(pk=order_id).update(
            updated_at=timezone.now() - timedelta(days=45),
        )
        return Order.objects.get(pk=order_id), live, version

    def test_invalid_upload_batch_cleans_all_staged_and_active_files(self):
        response = self.api.post("/api/orders/", {
            "files": [
                SimpleUploadedFile("valid.pdf", make_pdf(1), content_type="application/pdf"),
                SimpleUploadedFile("broken.jpg", b"", content_type="image/jpeg"),
            ],
            "guest_name": "Ana Reyes",
            "guest_contact_method": "email",
            "guest_contact_value": "ana@example.com",
            "spec": '{"media_size":"ps_a4","media_type":"pt_plainpaper",'
                    '"color_mode":"mono","print_quality":"normal","sides":"none","copies":1}',
        }, format="multipart")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(_staged_files(), [])
        self.assertEqual(list(iter_private_files()), [])

    def test_retention_dry_run_apply_and_repeat_preserve_financial_evidence(self):
        order, live, version = self.terminal_paid_order()
        names = [
            value for value in (live.file.name, live.edited_file.name, live.final_file.name)
            if value
        ]
        if version.file.name:
            names.append(version.file.name)
        payment = Payment.objects.get(order=order)
        sales_count = SalesEntry.objects.filter(order=order).count()
        history_count = order.history.count()
        self.assertGreater(sales_count, 0)

        dry_run = purge_expired_files(retention_days=30, dry_run=True)
        self.assertEqual(dry_run["eligible_orders"], 1)
        self.assertEqual(dry_run["purged_orders"], 0)
        self.assertTrue(default_storage.exists(live.file.name))
        self.assertFalse(ActivityLog.objects.filter(action="order.files.purge_expired").exists())

        applied = purge_expired_files(retention_days=30, dry_run=False)
        self.assertEqual(applied["eligible_orders"], 1)
        self.assertEqual(applied["purged_orders"], 1)
        self.assertGreaterEqual(applied["files_cleared"], 2)
        order.refresh_from_db()
        live.refresh_from_db()
        version.refresh_from_db()
        self.assertIsNotNone(order.files_purged_at)
        self.assertEqual(live.file.name, "")
        self.assertEqual(live.edited_file.name, "")
        self.assertEqual(live.final_file.name, "")
        self.assertEqual(version.file.name, "")
        for name in names:
            self.assertFalse(default_storage.exists(name))

        self.assertTrue(Payment.objects.filter(pk=payment.pk).exists())
        self.assertEqual(SalesEntry.objects.filter(order=order).count(), sales_count)
        self.assertEqual(order.history.count(), history_count)
        audit = ActivityLog.objects.get(action="order.files.purge_expired", object_id=order.pk)
        self.assertTrue(audit.changes["financial_records_retained"])

        repeated = purge_expired_files(retention_days=30, dry_run=False)
        self.assertEqual(repeated["eligible_orders"], 0)
        self.assertEqual(repeated["purged_orders"], 0)

    def test_retention_ignores_nonterminal_orders(self):
        order = self.order_with_pdf(pages=1)
        Order.objects.filter(pk=order["id"]).update(
            updated_at=timezone.now() - timedelta(days=90),
        )
        result = purge_expired_files(retention_days=30, dry_run=False)
        self.assertEqual(result["eligible_orders"], 0)
        live = OrderFile.objects.get(order_id=order["id"])
        self.assertTrue(live.file.name)
        self.assertTrue(default_storage.exists(live.file.name))

    def test_retention_database_failure_does_not_delete_bytes(self):
        order, live, version = self.terminal_paid_order()
        names = [live.file.name, live.final_file.name, version.file.name]
        with patch("apps.orders.models.OrderFile.save", side_effect=RuntimeError("database failed")):
            result = purge_expired_files(retention_days=30, dry_run=False)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(result["purged_orders"], 0)
        live.refresh_from_db()
        version.refresh_from_db()
        order.refresh_from_db()
        self.assertIsNone(order.files_purged_at)
        self.assertEqual(live.file.name, names[0])
        self.assertEqual(version.file.name, names[2])
        for name in names:
            if name:
                self.assertTrue(default_storage.exists(name))

    def test_orphan_cleanup_dry_run_apply_and_command_defaults(self):
        order = self.order_with_pdf(pages=1)
        live = OrderFile.objects.get(order_id=order["id"])
        referenced = [live.file.name, live.final_file.name]
        staged = stage_bytes(b"orphaned staging bytes", filename="orphan.tmp")
        orphan_name = default_storage.save(
            "orders/ORPHAN/original/orphan.pdf",
            ContentFile(make_pdf(1)),
        )
        old = (timezone.now() - timedelta(days=2)).timestamp()
        os.utime(staged.path, (old, old))
        orphan_path = Path(settings.MEDIA_ROOT) / orphan_name
        os.utime(orphan_path, (old, old))

        dry_run = cleanup_orphans(min_age_hours=24, dry_run=True)
        self.assertEqual(dry_run["staging_candidates"], 1)
        self.assertEqual(dry_run["media_candidates"], 1)
        self.assertEqual(dry_run["deleted"], 0)
        self.assertTrue(staged.path.exists())
        self.assertTrue(default_storage.exists(orphan_name))

        output = io.StringIO()
        call_command("cleanup_orphans", "--min-age-hours", "24", stdout=output)
        self.assertIn("Dry run only", output.getvalue())
        self.assertTrue(staged.path.exists())

        applied = cleanup_orphans(min_age_hours=24, dry_run=False)
        self.assertEqual(applied["deleted"], 2)
        self.assertEqual(applied["failed"], 0)
        self.assertFalse(staged.path.exists())
        self.assertFalse(default_storage.exists(orphan_name))
        for name in referenced:
            if name:
                self.assertTrue(default_storage.exists(name))
        audit = ActivityLog.objects.get(action="order.files.cleanup_orphans")
        self.assertEqual(audit.changes["deleted"], 2)

    def test_orphan_cleanup_keeps_recent_files(self):
        staged = stage_bytes(b"recent staging bytes", filename="recent.tmp")
        recent_name = default_storage.save(
            "orders/ORPHAN/original/recent.pdf",
            ContentFile(make_pdf(1)),
        )
        result = cleanup_orphans(min_age_hours=24, dry_run=False)
        self.assertEqual(result["staging_candidates"], 0)
        self.assertEqual(result["media_candidates"], 0)
        self.assertTrue(staged.path.exists())
        self.assertTrue(default_storage.exists(recent_name))

    def test_purge_command_is_dry_run_by_default(self):
        self.terminal_paid_order()
        output = io.StringIO()
        call_command("purge_expired_files", "--retention-days", "30", stdout=output)
        self.assertIn("Dry run only", output.getvalue())
        self.assertFalse(Order.all_objects.filter(files_purged_at__isnull=False).exists())
