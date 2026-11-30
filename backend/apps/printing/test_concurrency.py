"""PostgreSQL-only races for Epson worker leases and duplicate submission."""

import threading
from queue import Empty, Queue
from unittest import skipUnless
from unittest.mock import Mock, patch

from django.db import close_old_connections, connection, transaction
from django.test import TransactionTestCase

from apps.common.testing import create_order, create_print_job
from apps.printing.epson import EpsonJobResult, EpsonJobStatus
from apps.printing.services import _claim_job, process_print_job


@skipUnless(connection.vendor == "postgresql", "requires PostgreSQL row locking")
class PrintJobLeaseConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.order = create_order()
        self.job = create_print_job(
            self.order,
            print_mode="document",
            print_settings_snapshot={"colorMode": "mono", "copies": 1},
        )

    def run_workers(self, operation):
        barrier = threading.Barrier(2)
        results = Queue()
        errors = Queue()

        def worker():
            close_old_connections()
            try:
                with transaction.atomic():
                    barrier.wait(timeout=5)
                    results.put(operation())
            except BaseException as exc:  # propagated to the test thread
                errors.put(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        if not errors.empty():
            raise errors.get()
        outcomes = []
        while True:
            try:
                outcomes.append(results.get_nowait())
            except Empty:
                break
        self.assertEqual(len(outcomes), 2)
        return outcomes

    def test_only_one_worker_can_claim_the_same_job(self):
        def claim():
            claimed = _claim_job(self.job.pk)
            return claimed.lease_token if claimed is not None else None

        leases = self.run_workers(claim)

        self.assertEqual(sum(lease is not None for lease in leases), 1)
        self.assertEqual(sum(lease is None for lease in leases), 1)

    def test_concurrent_workers_do_not_create_or_execute_duplicate_remote_jobs(self):
        client = Mock()
        client.create_job.return_value = EpsonJobResult(
            "remote-shared-lease", "https://epson.test/upload",
        )
        client.get_job_status.return_value = EpsonJobStatus("completed")

        def process():
            return process_print_job(self.job.pk, aggregate=False)

        with patch("apps.printing.services._load_job_payload", return_value=(b"%PDF-1.4\n", "job.pdf")):
            with patch("apps.printing.services.EpsonClient", return_value=client):
                self.run_workers(process)

        self.job.refresh_from_db()
        self.assertEqual(self.job.epson_job_id, "remote-shared-lease")
        self.assertEqual(client.create_job.call_count, 1)
        self.assertEqual(client.upload_file.call_count, 1)
        self.assertEqual(client.execute_job.call_count, 1)
