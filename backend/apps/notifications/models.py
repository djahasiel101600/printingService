from django.db import models
from django.db.models import Q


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
