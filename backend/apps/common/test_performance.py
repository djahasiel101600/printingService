from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.orders.models import Order, OrderFile
from apps.payments.models import Payment, SalesEntry
from apps.printing.models import PrintJob

User = get_user_model()


class PaginatedListContractTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="perf-admin@print.local",
            email="perf-admin@print.local",
            password="perf-admin-pass",
            role=User.Role.ADMIN,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def make_order(self, number, *, user=None, with_file=True):
        order = Order.objects.create(
            tracking_id=f"PSP-PERF-{number:04d}",
            user=user,
            guest_name=f"Guest {number}",
            guest_contact_method="email",
            guest_contact_value=f"guest{number}@example.com",
            status=Order.Status.PENDING_REVIEW,
            subtotal=1500,
            amount_paid=1500,
            processing_status="ready",
        )
        if with_file:
            OrderFile.objects.create(
                order=order,
                file_name=f"report-{number}.pdf",
                file_type=OrderFile.FileType.PDF,
                page_count=3,
            )
        return order

    def test_customer_orders_are_paginated_compact_and_bounded(self):
        customer = User.objects.create_user(
            username="perf-customer@print.local",
            email="perf-customer@print.local",
            password="perf-customer-pass",
        )
        for number in range(55):
            self.make_order(number, user=customer)

        self.client.force_authenticate(customer)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/orders/mine/", {"page": 2, "page_size": 10})

        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["count"], 55)
        self.assertEqual(len(payload["results"]), 10)
        self.assertIsNotNone(payload["next"])
        self.assertIsNotNone(payload["previous"])
        item = payload["results"][0]
        self.assertEqual(item["file_count"], 1)
        for field in ("files", "history", "payments", "min_partial_peso"):
            self.assertNotIn(field, item)
        self.assertLessEqual(len(queries), 5, [query["sql"] for query in queries])

    def test_admin_orders_are_paginated_with_compact_files(self):
        for number in range(55):
            self.make_order(number)

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/admin/orders/", {"page_size": 10})

        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["count"], 55)
        self.assertEqual(len(payload["results"]), 10)
        item = payload["results"][0]
        self.assertEqual(len(item["files"]), 1)
        self.assertIn("has_final_file", item["files"][0])
        for field in ("history", "payments", "print_jobs", "admin_notes", "min_partial_peso"):
            self.assertNotIn(field, item)
        for field in ("versions", "specification", "final_file"):
            self.assertNotIn(field, item["files"][0])
        self.assertLessEqual(len(queries), 6, [query["sql"] for query in queries])

    def test_print_jobs_are_paginated_without_the_old_silent_cap(self):
        order = self.make_order(0)
        order_file = order.files.first()
        for _ in range(55):
            PrintJob.objects.create(order=order, order_file=order_file)

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/admin/print-jobs/", {"page_size": 10})

        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["count"], 55)
        self.assertEqual(len(payload["results"]), 10)
        self.assertIn("stage", payload["results"][0])
        self.assertIn("attempt_count", payload["results"][0])
        self.assertLessEqual(len(queries), 5, [query["sql"] for query in queries])

    def test_sales_ledger_is_paginated_and_filterable(self):
        today = timezone.localdate().isoformat()
        for number in range(55):
            SalesEntry.objects.create(
                kind=SalesEntry.Kind.PAYMENT,
                amount=1000 + number,
                method="qrph",
                tracking_id=f"PSP-SALE-{number:04d}",
                occurred_at=timezone.now(),
            )
        SalesEntry.objects.create(
            kind=SalesEntry.Kind.REFUND,
            amount=500,
            method="cash",
            tracking_id="PSP-REFUND-0001",
            occurred_at=timezone.now(),
        )

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(
                "/api/admin/sales/entries/",
                {"from": today, "to": today, "page_size": 10},
            )

        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["count"], 56)
        self.assertEqual(len(payload["results"]), 10)
        self.assertLessEqual(len(queries), 5, [query["sql"] for query in queries])

        filtered = self.client.get(
            "/api/admin/sales/entries/",
            {
                "from": today,
                "to": today,
                "kind": "refund",
                "method": "cash",
                "search": "REFUND",
            },
        )
        self.assertEqual(filtered.status_code, 200, filtered.content)
        self.assertEqual(filtered.json()["count"], 1)
        self.assertEqual(filtered.json()["results"][0]["tracking_id"], "PSP-REFUND-0001")

    def test_customer_typeahead_keeps_legacy_array_without_directory_annotations(self):
        for number in range(25):
            email = f"typeahead{number:02d}@print.local"
            User.objects.create_user(username=email, email=email, password="typeahead-pass")

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/admin/customers/")

        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertIsInstance(payload, list)
        self.assertEqual(len(payload), 20)
        self.assertEqual(
            set(payload[0]),
            {"id", "email", "first_name", "last_name", "phone"},
        )
        self.assertLessEqual(len(queries), 4, [query["sql"] for query in queries])

    def test_required_hot_path_indexes_are_declared(self):
        expected = {
            Order: {
                "order_status_created_idx": ["status", "created_at"],
                "order_user_created_idx": ["user", "created_at"],
            },
            Payment: {
                "payment_order_status_idx": ["order", "status"],
                "payment_status_created_idx": ["status", "created_at"],
            },
            SalesEntry: {
                "sales_occurred_kind_idx": ["occurred_at", "kind"],
            },
            User: {
                "user_role_joined_idx": ["role", "-date_joined", "-id"],
            },
        }
        for model, indexes in expected.items():
            actual = {index.name: index.fields for index in model._meta.indexes}
            for name, fields in indexes.items():
                self.assertEqual(actual[name], fields)
        print_indexes = {tuple(index.fields) for index in PrintJob._meta.indexes}
        self.assertIn(("order", "status"), print_indexes)
        self.assertIn(("status", "updated_at"), print_indexes)
        self.assertTrue(PrintJob._meta.get_field("epson_job_id").db_index)


class EpsonCapabilitiesCacheTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.payload = {
            "colorModes": ["color", "mono"],
            "resolutions": [300],
            "paperSizes": [],
        }

    def tearDown(self):
        cache.clear()

    @patch("apps.printing.views.EpsonClient.get_capabilities")
    def test_capabilities_are_cached_per_print_mode(self, provider):
        provider.return_value = self.payload

        first = self.client.get("/api/printing/capabilities/", {"print_mode": "document"})
        second = self.client.get("/api/printing/capabilities/", {"print_mode": "document"})
        photo = self.client.get("/api/printing/capabilities/", {"print_mode": "photo"})

        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(photo.status_code, 200, photo.content)
        self.assertEqual(first.json()["printMode"], "document")
        self.assertEqual(photo.json()["printMode"], "photo")
        self.assertEqual(provider.call_count, 2)

    @patch("apps.printing.views.EpsonClient.get_capabilities")
    def test_provider_failures_are_not_cached(self, provider):
        provider.side_effect = [RuntimeError("printer offline"), self.payload]

        failed = self.client.get("/api/printing/capabilities/")
        recovered = self.client.get("/api/printing/capabilities/")

        self.assertEqual(failed.status_code, 503, failed.content)
        self.assertEqual(recovered.status_code, 200, recovered.content)
        self.assertEqual(provider.call_count, 2)

    @patch("apps.printing.views.cache.set", side_effect=RuntimeError("cache unavailable"))
    @patch("apps.printing.views.cache.get", side_effect=RuntimeError("cache unavailable"))
    @patch("apps.printing.views.EpsonClient.get_capabilities")
    def test_cache_failures_fall_back_to_the_provider(self, provider, _cache_get, _cache_set):
        provider.return_value = self.payload

        response = self.client.get("/api/printing/capabilities/")

        self.assertEqual(response.status_code, 200, response.content)
        provider.assert_called_once_with("document")
