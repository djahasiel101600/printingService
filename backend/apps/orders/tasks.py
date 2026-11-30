from celery import shared_task

from .services.processing import process_order, requeue_stalled_processing
from .services.retention import cleanup_orphans, purge_expired_files


@shared_task(name="apps.orders.tasks.process_order")
def process_order_task(order_id: int, processing_key: str, file_ids=None):
    return process_order(order_id, processing_key, file_ids)


@shared_task(name="apps.orders.tasks.requeue_stalled_processing")
def requeue_stalled_processing_task():
    return requeue_stalled_processing()


@shared_task(name="apps.orders.tasks.cleanup_orphans")
def cleanup_orphans_task(*, min_age_hours=None, dry_run=True):
    return cleanup_orphans(min_age_hours=min_age_hours, dry_run=dry_run)


@shared_task(name="apps.orders.tasks.purge_expired_files")
def purge_expired_files_task(*, retention_days=None, dry_run=True):
    return purge_expired_files(retention_days=retention_days, dry_run=dry_run)
