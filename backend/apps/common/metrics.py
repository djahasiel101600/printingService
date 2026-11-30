"""Low-cardinality operational metrics shared by all web workers."""
from __future__ import annotations

import logging

from django.core.cache import cache
from django.db.models import Count, Min
from django.utils import timezone
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily


log = logging.getLogger(__name__)
COUNTER_TTL_SECONDS = 30 * 24 * 60 * 60
COUNTERS = {
    "printservice_email_delivery_failures_total": "Email delivery attempts that failed.",
    "printservice_webhook_failures_total": "Payment webhook processing attempts that failed.",
    "printservice_refund_failures_total": "Refund processing attempts that failed.",
    "printservice_epson_failures_total": "Epson API or durable print-stage failures.",
}


def increment_counter(name: str, amount: int = 1) -> None:
    if name not in COUNTERS or amount <= 0:
        return
    key = f"metrics:counter:{name}"
    try:
        cache.add(key, 0, timeout=COUNTER_TTL_SECONDS)
        cache.incr(key, amount)
    except Exception:
        # Metrics must never turn a completed business operation into a failure.
        log.warning("metrics_counter_unavailable", extra={"event": "metrics.counter_error", "metric": name})


def _counter_value(name: str) -> float:
    try:
        return float(cache.get(f"metrics:counter:{name}", 0) or 0)
    except Exception:
        return 0.0


def _oldest_and_count(queryset, date_field: str) -> tuple[float, int]:
    aggregate = queryset.aggregate(oldest=Min(date_field), count=Count("pk"))
    count = aggregate["count"] or 0
    oldest = aggregate["oldest"]
    lag = max(0.0, (timezone.now() - oldest).total_seconds()) if oldest else 0.0
    return lag, count


def collect_queue_snapshot() -> dict[str, tuple[float, int]]:
    from apps.notifications.models import EmailOutbox
    from apps.orders.models import Order
    from apps.payments.models import Refund, WebhookEvent
    from apps.printing.models import PrintJob

    snapshots = {
        "default": (
            Order.objects.filter(processing_status__in=("pending", "processing")),
            "created_at",
        ),
        "notifications": (
            EmailOutbox.objects.filter(status__in=(EmailOutbox.Status.PENDING, EmailOutbox.Status.PROCESSING)),
            "created_at",
        ),
        "printing": (
            PrintJob.objects.exclude(status__in=(PrintJob.JobStatus.COMPLETED, PrintJob.JobStatus.CANCELED)),
            "created_at",
        ),
        "payments": (
            WebhookEvent.objects.filter(
                status__in=(WebhookEvent.Status.RECEIVED, WebhookEvent.Status.PROCESSING)
            ),
            "received_at",
        ),
        "refunds": (
            Refund.objects.filter(
                status__in=(Refund.Status.REQUESTED, Refund.Status.PROCESSING, Refund.Status.UNKNOWN)
            ),
            "requested_at",
        ),
    }
    return {queue: _oldest_and_count(queryset, field) for queue, (queryset, field) in snapshots.items()}


class SnapshotCollector:
    def collect(self):
        for name, documentation in COUNTERS.items():
            yield CounterMetricFamily(name, documentation, value=_counter_value(name))

        lag = GaugeMetricFamily(
            "printservice_queue_lag_seconds",
            "Age of the oldest durable record awaiting queue processing.",
            labels=["queue"],
        )
        backlog = GaugeMetricFamily(
            "printservice_queue_backlog",
            "Number of durable records awaiting queue processing.",
            labels=["queue"],
        )
        for queue, (seconds, count) in collect_queue_snapshot().items():
            lag.add_metric([queue], seconds)
            backlog.add_metric([queue], count)
        yield lag
        yield backlog


def render_metrics() -> bytes:
    from prometheus_client import CollectorRegistry, generate_latest

    registry = CollectorRegistry()
    registry.register(SnapshotCollector())
    return generate_latest(registry)
