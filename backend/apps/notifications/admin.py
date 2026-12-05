from django.contrib import admin
from django.db import transaction
from django.utils import timezone

from apps.common.observability import emit_event

from .models import EmailOutbox, Notification
from .services import dispatch_email


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Read-only inbox: rows are written by the order lifecycle, never by hand."""

    list_display = ("id", "kind", "recipient", "title", "order", "created_at", "read_at")
    list_filter = ("kind", "read_at")
    search_fields = ("title", "body", "recipient__email")
    readonly_fields = (
        "recipient", "order", "kind", "title", "body", "payload",
        "created_at", "read_at",
    )
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EmailOutbox)
class EmailOutboxAdmin(admin.ModelAdmin):
    list_display = (
        "id", "template", "recipient", "status", "attempts",
        "next_retry_at", "last_error_code", "sent_at", "created_at",
    )
    list_filter = ("status", "template", "last_error_code")
    search_fields = ("deduplication_key", "recipient", "subject")
    readonly_fields = (
        "deduplication_key", "template", "recipient", "subject", "context",
        "status", "attempts", "next_retry_at", "last_error_code",
        "lease_token", "lease_expires_at", "created_at", "sent_at",
    )
    actions = ("requeue_emails",)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Requeue selected pending or failed emails")
    def requeue_emails(self, request, queryset):
        rows = queryset.filter(status__in=(EmailOutbox.Status.PENDING, EmailOutbox.Status.FAILED))
        outbox_ids = list(rows.values_list("pk", flat=True))
        rows.update(
            status=EmailOutbox.Status.PENDING,
            attempts=0,
            next_retry_at=timezone.now(),
            last_error_code="",
            lease_token=None,
            lease_expires_at=None,
        )
        for outbox_id in outbox_ids:
            transaction.on_commit(lambda value=outbox_id: dispatch_email(value))
        emit_event("email.admin_requeued", actor_id=request.user.pk, count=len(outbox_ids))
        self.message_user(request, f"Requeued {len(outbox_ids)} email(s).")
