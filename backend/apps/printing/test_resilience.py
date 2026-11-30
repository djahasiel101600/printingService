"""Durable Epson workflow, cancellation, resubmission, and shared-state regressions."""

import json
import threading
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.common.testing import (
    ScriptedEpsonClient,
    create_order,
    create_print_job,
    create_user,
)
from apps.orders.models import Order
from apps.printing.epson import (
    APP_TOKEN_CACHE_KEY,
    DEVICE_TOKEN_LOCK_KEY,
    TOKEN_CACHE_KEY,
    EpsonClient,
    EpsonError,
    EpsonJobResult,
    EpsonJobStatus,
    get_mock_state,
)
from apps.printing.models import EpsonCredential, PrintJob
from apps.printing.services import (
    _LeaseLost,
    _claim_job,
    _enqueue_process_job,
    _save_job,
    process_print_job,
    reconcile_print_jobs,
    request_order_print_cancellation,
    resubmit_print_jobs,
)
from apps.printing.views import EpsonStatusView


class PrintWorkflowResilienceTests(TestCase):
    def setUp(self):
        self.order = create_order(status=Order.Status.APPROVED_QUEUED)
        self.payload_patch = patch(
            "apps.printing.services._load_job_payload",
            return_value=(b"%PDF-1.4\nprintable\n", "job.pdf"),
        )
        self.payload_patch.start()
        self.addCleanup(self.payload_patch.stop)

    def job(self, **overrides):
        values = {
            "print_mode": "document",
            "print_settings_snapshot": {"colorMode": "mono", "copies": 1},
            "artifact_signature": "signature",
            "artifact_checksum": "checksum",
        }
        values.update(overrides)
        return create_print_job(self.order, **values)

    def run_with(self, client, job, *, aggregate=False):
        with patch("apps.printing.services.EpsonClient", return_value=client):
            return process_print_job(job.pk, aggregate=aggregate)

    def test_remote_id_survives_upload_failure_and_worker_restart(self):
        job = self.job()
        remote_id = "remote-upload-retry"
        first = ScriptedEpsonClient(deque([
            EpsonJobResult(remote_id, "https://epson.test/upload"),
            requests.Timeout("upload response lost"),
        ]))

        result = self.run_with(first, job)

        job.refresh_from_db()
        self.assertIn("retry_at", result)
        self.assertEqual(job.epson_job_id, remote_id)
        self.assertEqual(job.stage, PrintJob.Stage.UPLOADING)
        self.assertEqual(job.status, PrintJob.JobStatus.SUBMITTED)
        self.assertEqual(job.attempt_count, 1)
        self.assertIsNotNone(job.next_retry_at)
        self.assertEqual([call[0] for call in first.calls], ["create_job", "upload_file"])

        PrintJob.objects.filter(pk=job.pk).update(next_retry_at=None)
        second = ScriptedEpsonClient(deque([None, None]))
        self.run_with(second, job)

        job.refresh_from_db()
        self.assertEqual(job.epson_job_id, remote_id)
        self.assertEqual(job.stage, PrintJob.Stage.EXECUTED)
        self.assertEqual(job.status, PrintJob.JobStatus.EXECUTED)
        self.assertEqual(job.attempt_count, 0)
        self.assertEqual([call[0] for call in second.calls], ["upload_file", "execute_job"])

    def test_execute_timeout_is_reconciled_without_a_second_execute(self):
        job = self.job()
        first = ScriptedEpsonClient(deque([
            EpsonJobResult("remote-execute-timeout", "https://epson.test/upload"),
            None,
            requests.Timeout("execute response lost"),
        ]))
        self.run_with(first, job)

        job.refresh_from_db()
        self.assertEqual(job.epson_job_id, "remote-execute-timeout")
        self.assertEqual(job.stage, PrintJob.Stage.RECONCILING)
        self.assertEqual(job.attempt_count, 1)
        self.assertIsNotNone(job.next_retry_at)

        PrintJob.objects.filter(pk=job.pk).update(next_retry_at=None)
        second = ScriptedEpsonClient(deque([EpsonJobStatus("pending")]))
        self.run_with(second, job)

        job.refresh_from_db()
        self.assertEqual(job.status, PrintJob.JobStatus.PRINTING)
        self.assertEqual(job.stage, PrintJob.Stage.POLLING)
        self.assertEqual([call[0] for call in second.calls], ["get_job_status"])
        self.assertEqual(sum(call[0] == "execute_job" for call in first.calls), 1)

    def test_reconciled_created_job_returns_to_upload_before_execute(self):
        job = self.job()
        first = ScriptedEpsonClient(deque([
            EpsonJobResult("remote-not-released", "https://epson.test/upload"),
            None,
            requests.Timeout("execute response lost"),
        ]))
        self.run_with(first, job)
        PrintJob.objects.filter(pk=job.pk).update(next_retry_at=None)

        second = ScriptedEpsonClient(deque([EpsonJobStatus("created")]))
        result = self.run_with(second, job)
        job.refresh_from_db()
        self.assertIn("process_at", result)
        self.assertEqual(job.stage, PrintJob.Stage.UPLOADED)
        self.assertEqual(job.status, PrintJob.JobStatus.SUBMITTED)

        third = ScriptedEpsonClient(deque([None]))
        self.run_with(third, job)
        self.assertEqual([call[0] for call in third.calls], ["execute_job"])

    def test_ambiguous_create_failure_never_issues_a_duplicate_create(self):
        job = self.job()
        client = ScriptedEpsonClient(deque([
            requests.ConnectionError("sensitive remote detail"),
        ]))
        self.run_with(client, job)

        job.refresh_from_db()
        self.assertEqual(job.status, PrintJob.JobStatus.FAILED)
        self.assertEqual(job.stage, PrintJob.Stage.FAILED)
        self.assertEqual(job.last_error_code, "create_outcome_unknown")
        self.assertEqual(job.attempt_count, 1)
        self.assertFalse(job.epson_job_id)
        self.assertNotIn("sensitive remote detail", job.error_message)

        result = self.run_with(client, job)
        self.assertEqual(result, {"skipped": True})
        self.assertEqual([call[0] for call in client.calls], ["create_job"])

    def test_explicit_create_throttling_is_retryable(self):
        job = self.job()
        first = ScriptedEpsonClient(deque([
            EpsonError("slow down", status_code=429, code="rate_limited"),
        ]))
        self.run_with(first, job)

        job.refresh_from_db()
        self.assertEqual(job.status, PrintJob.JobStatus.CREATED)
        self.assertEqual(job.stage, PrintJob.Stage.CREATED)
        self.assertEqual(job.attempt_count, 1)
        self.assertIsNotNone(job.next_retry_at)

        PrintJob.objects.filter(pk=job.pk).update(next_retry_at=None)
        second = ScriptedEpsonClient(deque([
            EpsonJobResult("remote-after-throttle", "https://epson.test/upload"),
            None,
            None,
        ]))
        self.run_with(second, job)
        job.refresh_from_db()
        self.assertEqual(job.epson_job_id, "remote-after-throttle")
        self.assertEqual(job.status, PrintJob.JobStatus.EXECUTED)

    def test_permanent_create_rejection_puts_the_order_on_hold(self):
        job = self.job()
        client = ScriptedEpsonClient(deque([
            EpsonError("bad request", status_code=400, code="invalid_print_data"),
        ]))
        self.run_with(client, job, aggregate=True)

        job.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(job.status, PrintJob.JobStatus.FAILED)
        self.assertEqual(job.last_error_code, "invalid_print_data")
        self.assertEqual(self.order.status, Order.Status.ON_HOLD)

    def test_cancellation_during_upload_prevents_execute(self):
        job = self.job()
        client = Mock()
        client.create_job.return_value = EpsonJobResult(
            "remote-cancel-upload", "https://epson.test/upload",
        )

        def cancel_during_upload(*args, **kwargs):
            request_order_print_cancellation(self.order)

        client.upload_file.side_effect = cancel_during_upload
        self.run_with(client, job)

        job.refresh_from_db()
        self.assertEqual(job.epson_job_id, "remote-cancel-upload")
        self.assertTrue(job.cancel_requested)
        self.assertEqual(job.status, PrintJob.JobStatus.CANCELED)
        self.assertEqual(job.stage, PrintJob.Stage.CANCELED)
        client.cancel_job.assert_called_once_with("remote-cancel-upload")
        client.execute_job.assert_not_called()

    def test_cancellation_during_ambiguous_create_preserves_recovery_state(self):
        job = self.job()
        client = Mock()

        def cancel_during_create(*args, **kwargs):
            request_order_print_cancellation(self.order)
            raise requests.ConnectionError("create response lost")

        client.create_job.side_effect = cancel_during_create
        self.run_with(client, job)

        job.refresh_from_db()
        self.assertTrue(job.cancel_requested)
        self.assertEqual(job.status, PrintJob.JobStatus.ON_HOLD)
        self.assertEqual(job.last_error_code, "create_outcome_unknown")
        self.assertFalse(job.epson_job_id)
        client.cancel_job.assert_not_called()

    def test_cancellation_invalidates_an_inflight_workers_lease(self):
        job = self.job(stage=PrintJob.Stage.UPLOADING, status=PrintJob.JobStatus.SUBMITTED)
        claimed = _claim_job(job.pk)
        self.assertIsNotNone(claimed)

        request_order_print_cancellation(self.order)
        claimed.status = PrintJob.JobStatus.COMPLETED
        with self.assertRaises(_LeaseLost):
            _save_job(claimed, "status")

        job.refresh_from_db()
        self.assertNotEqual(job.status, PrintJob.JobStatus.COMPLETED)
        self.assertTrue(job.cancel_requested)

    def test_broker_enqueue_failure_leaves_the_job_durably_retryable(self):
        job = self.job()
        with self.settings(CELERY_TASK_ALWAYS_EAGER=False):
            with patch(
                "apps.printing.tasks.process_print_job_task.apply_async",
                side_effect=RuntimeError("broker unavailable"),
            ):
                enqueued = _enqueue_process_job(job.pk)

        job.refresh_from_db()
        self.assertFalse(enqueued)
        self.assertEqual(job.status, PrintJob.JobStatus.CREATED)
        self.assertEqual(job.last_error_code, "printing_unavailable")
        self.assertIsNotNone(job.next_retry_at)

    def test_reconciliation_routes_stale_jobs_and_skips_legacy_active_rows(self):
        old = timezone.now() - timedelta(hours=1)
        undispatched = self.job()
        remote_preupload = self.job(
            status=PrintJob.JobStatus.SUBMITTED,
            stage=PrintJob.Stage.CREATED,
            epson_job_id="remote-preupload",
        )
        canceling = self.job(
            status=PrintJob.JobStatus.PRINTING,
            stage=PrintJob.Stage.POLLING,
            epson_job_id="remote-cancel",
            cancel_requested=True,
        )
        legacy = self.job(status=PrintJob.JobStatus.PRINTING, stage=PrintJob.Stage.CREATED)
        PrintJob.objects.filter(pk__in=[
            undispatched.pk, remote_preupload.pk, canceling.pk, legacy.pk,
        ]).update(updated_at=old)

        with patch("apps.printing.services._enqueue_print_task", return_value=True) as enqueue:
            counts = reconcile_print_jobs()

        self.assertEqual(counts, {"processed": 1, "polled": 1, "canceled": 1})
        self.assertCountEqual(
            [call.args[0] for call in enqueue.call_args_list],
            ["process_print_job_task", "poll_print_job_task", "cancel_print_job_task"],
        )
        self.assertNotIn(legacy.pk, [call.args[1][0] for call in enqueue.call_args_list])

    def test_exact_resubmission_clones_only_selected_failed_segments(self):
        run_id = uuid.uuid4()
        completed = self.job(
            run_id=run_id, status=PrintJob.JobStatus.COMPLETED,
            stage=PrintJob.Stage.COMPLETED, segment_index=1,
        )
        failed = self.job(
            run_id=run_id, status=PrintJob.JobStatus.FAILED,
            stage=PrintJob.Stage.FAILED, segment_index=2,
            pages_snapshot=[2], output_pages_snapshot=[2],
        )
        canceled = self.job(
            run_id=run_id, status=PrintJob.JobStatus.CANCELED,
            stage=PrintJob.Stage.CANCELED, segment_index=3,
        )

        with patch("apps.printing.services._dispatch_print_jobs"):
            clones = resubmit_print_jobs(self.order, [failed, failed])

        self.assertEqual(len(clones), 1)
        clone = clones[0]
        self.assertNotEqual(clone.pk, failed.pk)
        self.assertNotEqual(clone.run_id, run_id)
        self.assertTrue(clone.is_reprint)
        self.assertEqual(clone.segment_index, 2)
        self.assertEqual(clone.pages_snapshot, [2])
        self.assertEqual(clone.output_pages_snapshot, [2])
        self.assertEqual(clone.artifact_checksum, failed.artifact_checksum)
        self.assertNotEqual(clone.idempotency_key, failed.idempotency_key)
        self.assertEqual(self.order.print_jobs.count(), 4)
        self.assertEqual({completed.pk, failed.pk, canceled.pk}, {
            job.pk for job in self.order.print_jobs.exclude(pk=clone.pk)
        })

    def test_stale_selected_artifact_rejects_the_whole_resubmission(self):
        first = self.job(status=PrintJob.JobStatus.FAILED, stage=PrintJob.Stage.FAILED)
        second = self.job(status=PrintJob.JobStatus.FAILED, stage=PrintJob.Stage.FAILED)

        def payload(source):
            if source.pk == second.pk:
                raise EpsonError("changed", code="stale_artifact")
            return b"%PDF-1.4\n", "job.pdf"

        with patch("apps.printing.services._load_job_payload", side_effect=payload):
            with patch("apps.printing.services._dispatch_print_jobs") as dispatch:
                with self.assertRaises(ValueError):
                    resubmit_print_jobs(self.order, [first, second])

        self.assertEqual(self.order.print_jobs.count(), 2)
        dispatch.assert_not_called()


class EpsonSharedStateTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_mock_jobs_are_shared_across_client_instances(self):
        first = EpsonClient(mock_mode=True)
        second = EpsonClient(mock_mode=True)
        third = EpsonClient(mock_mode=True)

        created = first.create_job("shared", "document", {})
        self.assertIn(created.job_id, get_mock_state().jobs)
        self.assertEqual(second.get_job_status(created.job_id).status, "pending")

        third.cancel_job(created.job_id)
        self.assertEqual(first.get_job_status(created.job_id).status, "canceled")

    def test_refresh_token_is_encrypted_at_rest_and_decrypted_on_read(self):
        secret = "rotating-refresh-token-secret"
        credential = EpsonCredential.load()
        credential.refresh_token = secret
        credential.save(update_fields=["refresh_token", "updated_at"])

        with connection.cursor() as cursor:
            cursor.execute("SELECT refresh_token FROM printing_epsoncredential WHERE id = %s", [1])
            stored = cursor.fetchone()[0]

        self.assertNotEqual(stored, secret)
        self.assertNotIn(secret.encode(), stored.encode())
        self.assertEqual(EpsonCredential.load().refresh_token, secret)
        self.assertEqual(EpsonClient(mock_mode=False).stored_refresh_token(), secret)

    def test_status_api_never_returns_refresh_token_material(self):
        secret = "must-never-leak"
        credential = EpsonCredential.load()
        credential.refresh_token = secret
        credential.save(update_fields=["refresh_token", "updated_at"])
        admin = create_user(role="admin", is_staff=True)
        request = APIRequestFactory().get("/api/admin/epson/status/")
        force_authenticate(request, user=admin)

        response = EpsonStatusView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(secret, json.dumps(response.data))
        self.assertNotIn('"refresh_token":', json.dumps(response.data))

    def test_forced_refresh_is_single_flight_across_workers(self):
        cache.set(TOKEN_CACHE_KEY, "rejected-token", timeout=300)
        first = EpsonClient(mock_mode=False)
        second = EpsonClient(mock_mode=False)
        first._token_payload = Mock(return_value={
            "grant_type": "refresh_token", "refresh_token": "stored-token",
        })
        second._token_payload = Mock(return_value={
            "grant_type": "refresh_token", "refresh_token": "stored-token",
        })
        first.save_refresh_token = Mock()
        second.save_refresh_token = Mock()
        entered_post = threading.Event()
        release_post = threading.Event()
        second_read = threading.Event()
        original_get = cache.get
        read_count = 0
        read_guard = threading.Lock()

        def coordinated_get(key, *args, **kwargs):
            nonlocal read_count
            value = original_get(key, *args, **kwargs)
            if key == TOKEN_CACHE_KEY:
                with read_guard:
                    read_count += 1
                    if read_count >= 3:
                        second_read.set()
            return value

        response = Mock(status_code=200)
        response.json.return_value = {
            "access_token": "fresh-token",
            "refresh_token": "rotated-token",
            "expires_in": 3600,
        }

        first.session.post = Mock(return_value=response)
        second.session.post = Mock(return_value=response)

        from apps.printing import epson as epson_module

        real_cache_lock = epson_module._cache_lock
        first_in_lock = threading.Event()
        release_first = threading.Event()
        second_waiting = threading.Event()
        lock_entries = 0
        entry_guard = threading.Lock()

        @contextmanager
        def coordinated_lock(key):
            nonlocal lock_entries
            if key != DEVICE_TOKEN_LOCK_KEY:
                with real_cache_lock(key):
                    yield
                return
            with entry_guard:
                lock_entries += 1
                entry = lock_entries
            if entry == 2:
                # This worker already read the rejected token and is now
                # waiting for the first worker's refreshed cache value.
                second_waiting.set()
            with real_cache_lock(key):
                if entry == 1:
                    first_in_lock.set()
                    if not release_first.wait(5):
                        raise TimeoutError("test did not release token refresh")
                yield

        with patch("apps.printing.epson._cache_lock", new=coordinated_lock):
            with ThreadPoolExecutor(max_workers=2) as executor:
                first_future = executor.submit(first.get_device_token, force_refresh=True)
                try:
                    self.assertTrue(first_in_lock.wait(5))
                    second_future = executor.submit(second.get_device_token, force_refresh=True)
                    self.assertTrue(second_waiting.wait(5))
                finally:
                    release_first.set()
                tokens = [first_future.result(timeout=5), second_future.result(timeout=5)]

        self.assertEqual(tokens, ["fresh-token", "fresh-token"])
        self.assertEqual(first.session.post.call_count, 1)
        second.session.post.assert_not_called()
        first.save_refresh_token.assert_called_once_with("rotated-token")
        second.save_refresh_token.assert_not_called()
        self.assertNotIn("rotated-token", str(cache.get(TOKEN_CACHE_KEY)))
        self.assertNotIn("rotated-token", str(cache.get(APP_TOKEN_CACHE_KEY)))


class PrinterConfigurationTests(SimpleTestCase):
    def test_celery_limits_exceed_the_epson_upload_timeout(self):
        from django.conf import settings

        self.assertGreater(settings.CELERY_TASK_TIME_LIMIT, settings.EPSON_UPLOAD_TIMEOUT_SECONDS)
        self.assertGreater(settings.CELERY_TASK_SOFT_TIME_LIMIT, settings.EPSON_UPLOAD_TIMEOUT_SECONDS)
        self.assertLess(settings.CELERY_TASK_SOFT_TIME_LIMIT, settings.CELERY_TASK_TIME_LIMIT)
        self.assertTrue(settings.CELERY_TASK_ACKS_LATE)
        self.assertTrue(settings.CELERY_TASK_REJECT_ON_WORKER_LOST)
