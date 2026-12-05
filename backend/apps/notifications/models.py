from django.conf import settings
from django.db import models
from django.db.models import Q


class Notification(models.Model):
    """One in-app alert addressed to a single account (the bell feed).

    ``EmailOutbox`` reaches people who are *away* from the site; this row is what
    they find when they come back, and what the dashboard polls so a new order
    appears without a page refresh. The unique constraint is the guarantee that a
    given event is announced to a given person once: a duplicated call (a retried
    request, a re-run transition) resolves to the same row instead of a second
    alert.
    """

    class Kind(models.TextChoices):
        # Only staff kinds exist today; a client feed can add its own later.
        NEW_ORDER = "new_order", "New order placed"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications",
    )
    # SET_NULL keeps the alert in the inbox even if the order is hard-deleted.
    order = models.ForeignKey(
        "orders.Order", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="notifications",
    )
    kind = models.CharField(max_length=32, choices=Kind.choices, default=Kind.NEW_ORDER)
    title = models.CharField(max_length=140)
    body = models.TextField(blank=True)
    # Deep-link data (order id, tracking id, amount) so the feed needs no join.
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "kind", "order"],
                name="one_notification_per_person_event",
            ),
        ]
        indexes = [
            models.Index(
                fields=["recipient", "read_at", "-created_at"],
                name="notif_inbox_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} -> {self.recipient_id} ({self.title})"


class EmailOutbox(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    deduplication_key = models.CharField(max_length=255, unique=True)
    template = models.CharField(max_length=100)
    recipient = models.EmailField()
    subject = models.CharField(max_length=255)
    context = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_retry_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_error_code = models.CharField(max_length=64, blank=True)
    lease_token = models.UUIDField(null=True, blank=True, editable=False)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["status", "next_retry_at"]),
            models.Index(fields=["status", "lease_expires_at"]),
            models.Index(
                fields=["status", "created_at"],
                condition=Q(status__in=("pending", "processing")),
                name="email_active_created_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.template} -> {self.recipient} ({self.status})"
