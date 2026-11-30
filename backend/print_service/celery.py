"""Celery application and queue topology for PrintEasy."""
from __future__ import annotations

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "print_service.settings")

app = Celery("print_service")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.task_default_queue = "default"
app.conf.task_routes = {
    "apps.orders.tasks.cleanup_*": {"queue": "maintenance"},
    "apps.orders.tasks.purge_*": {"queue": "maintenance"},
    "apps.orders.tasks.requeue_*": {"queue": "maintenance"},
    "apps.printing.tasks.reconcile_*": {"queue": "maintenance"},
    "apps.payments.tasks.reconcile_*": {"queue": "maintenance"},
    "apps.notifications.tasks.reconcile_*": {"queue": "maintenance"},
    "apps.printing.tasks.*": {"queue": "printing"},
    "apps.notifications.tasks.*": {"queue": "notifications"},
    "apps.orders.tasks.*": {"queue": "default"},
    "apps.payments.tasks.*": {"queue": "default"},
}
app.conf.task_annotations = {"*": {"acks_late": True, "reject_on_worker_lost": True}}
