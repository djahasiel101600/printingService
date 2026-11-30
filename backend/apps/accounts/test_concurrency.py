import threading
from contextlib import nullcontext
from queue import Empty, Queue
from unittest import skipUnless
from unittest.mock import patch

from django.db import close_old_connections, connection, transaction
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIRequestFactory

from apps.accounts.models import BootstrapState, User
from apps.accounts.views import SetupView


@skipUnless(connection.vendor == "postgresql", "requires PostgreSQL row locking")
class BootstrapConcurrencyTests(TransactionTestCase):
    def setUp(self):
        BootstrapState.objects.create(pk=1)
        self.factory = APIRequestFactory()

    def run_workers(self, operation):
        barrier = threading.Barrier(2)
        results = Queue()
        errors = Queue()

        def worker(index):
            close_old_connections()
            try:
                with transaction.atomic():
                    barrier.wait(timeout=5)
                    results.put(operation(index))
            except BaseException as exc:  # propagated to the test thread
                errors.put(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=worker, args=(index,)) for index in range(2)]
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

    @override_settings(SETUP_TOKEN="test-only-one-time-setup-token")
    def test_concurrent_setup_creates_only_one_initial_admin(self):
        def setup(index):
            request = self.factory.post("/api/auth/setup/", {
                "email": f"owner{index}@example.com",
                "password": "strongpass123",
                "first_name": f"Owner{index}",
                "last_name": "Test",
                "setup_token": "test-only-one-time-setup-token",
            }, format="json")
            response = SetupView.as_view()(request)
            response.render()
            return response.status_code

        # The PostgreSQL singleton row lock must be sufficient on its own; the
        # process lock only protects the unsupported SQLite development path.
        with patch("apps.accounts.views._BOOTSTRAP_LOCK", nullcontext()):
            outcomes = self.run_workers(setup)

        self.assertEqual(sorted(outcomes), [201, 403])
        self.assertEqual(User.objects.filter(role=User.Role.ADMIN).count(), 1)
        state = BootstrapState.objects.get(pk=1)
        self.assertTrue(state.initialized)
        self.assertIsNotNone(state.initialized_at)
        self.assertEqual(state.initialized_by.role, User.Role.ADMIN)
        self.assertFalse(state.initialized_by.is_superuser)
