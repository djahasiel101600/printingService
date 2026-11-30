"""Durable Epson Connect tasks.

Provider calls live here rather than in request views. Every retry is represented
by both a Celery ETA and durable database fields so a lost broker message or
worker restart is recoverable through periodic reconciliation.
"""
import logging

from celery import shared_task
from django.conf import settings

from apps.common.metrics import increment_counter
from apps.common.observability import emit_event

from .services import (
    cancel_print_job,
    poll_print_job,
    process_print_job,
    reconcile_print_jobs,
    sync_print_jobs_now,
)

log = logging.getLogger(__name__)


def _schedule_result(result: dict, *, task, args: tuple) -> None:
    if settings.CELERY_TASK_ALWAYS_EAGER or not isinstance(result, dict):
        return
    eta = result.get("retry_at") or result.get("poll_at") or result.get("process_at")
    if eta is None:
        return
    try:
        task.apply_async(args=args, eta=eta)
    except Exception:  # noqa: BLE001 - reconciliation reclaims unscheduled work
        log.warning("Could not schedule the next Epson stage")
        increment_counter("printservice_epson_failures_total")
        emit_event(
            "printer.schedule_failed",
            level=logging.WARNING,
            task=task.name,
            job_id=args[0] if args else None,
            error_code="printing_unavailable",
        )


@shared_task(name="apps.printing.tasks.process_print_job")
def process_print_job_task(job_id: int, aggregate: bool = True):
    result = process_print_job(job_id, aggregate=aggregate)
    _schedule_result(result, task=process_print_job_task, args=(job_id, aggregate))
    return result


@shared_task(name="apps.printing.tasks.poll_print_job")
def poll_print_job_task(job_id: int, aggregate: bool = True):
    result = poll_print_job(job_id, aggregate=aggregate)
    if result.get("process_at"):
        _schedule_result(result, task=process_print_job_task, args=(job_id, aggregate))
    else:
        _schedule_result(result, task=poll_print_job_task, args=(job_id, aggregate))
    return result


@shared_task(name="apps.printing.tasks.cancel_print_job")
def cancel_print_job_task(job_id: int, aggregate: bool = True):
    result = cancel_print_job(job_id, aggregate=aggregate)
    if result.get("poll_at"):
        _schedule_result(result, task=poll_print_job_task, args=(job_id, aggregate))
    else:
        _schedule_result(result, task=cancel_print_job_task, args=(job_id, aggregate))
    return result


@shared_task(name="apps.printing.tasks.sync_print_jobs")
def sync_print_jobs_task(order_id: int | None = None):
    from apps.orders.models import Order

    order = Order.objects.filter(pk=order_id).first() if order_id is not None else None
    sync_print_jobs_now(order)
    return {"synced": True}


@shared_task(name="apps.printing.tasks.reconcile_print_jobs")
def reconcile_print_jobs_task():
    return reconcile_print_jobs()
