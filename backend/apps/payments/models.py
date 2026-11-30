from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.orders.models import Order


class Payment(models.Model):
    """A PayMongo Payment Intent attached to an order (QR Ph)."""

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting scan"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        EXPIRED = "expired", "Expired"
        REFUNDED = "refunded", "Refunded"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payments")
    idempotency_key = models.CharField(max_length=128, null=True, blank=True, unique=True)
    payment_intent_id = models.CharField(max_length=64, blank=True, db_index=True)
    payment_id = models.CharField(max_length=64, blank=True, db_index=True)  # PayMongo payment resource id
    amount = models.PositiveIntegerField(help_text="Centavos charged for this intent")
    currency = models.CharField(max_length=3, default="PHP")
    method = models.CharField(max_length=16, default="qrph")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    gateway_status = models.CharField(max_length=32, blank=True)
    last_gateway_event_at = models.DateTimeField(null=True, blank=True)
    superseded_at = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=64, blank=True)
    qr_image_url = models.TextField(blank=True)
    checkout_expires_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    refund_status = models.CharField(max_length=32, blank=True)
    raw_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["order", "status"], name="payment_order_status_idx"),
            models.Index(fields=["status", "created_at"], name="payment_status_created_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["payment_intent_id"], condition=~Q(payment_intent_id=""),
                name="unique_nonempty_payment_intent_id",
            ),
            models.UniqueConstraint(
                fields=["payment_id"], condition=~Q(payment_id=""),
                name="unique_nonempty_gateway_payment_id",
            ),
            models.UniqueConstraint(
                fields=["order"],
                condition=Q(status="pending", method="qrph", superseded_at__isnull=True),
                name="one_active_qrph_intent_per_order",
            ),
        ]

    def __str__(self) -> str:
        return f"Payment {self.payment_intent_id or '?'} {self.amount / 100:.2f} ({self.status})"


class Refund(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        PROCESSING = "processing", "Processing"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        CANCELED = "canceled", "Canceled"
        UNKNOWN = "unknown", "Needs reconciliation"

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.PositiveIntegerField(help_text="Centavos refunded")
    reason = models.CharField(max_length=255, blank=True)
    method = models.CharField(max_length=16, default="gateway")
    idempotency_key = models.CharField(max_length=128, unique=True)
    gateway_refund_id = models.CharField(max_length=64, null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.REQUESTED)
    requested_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    next_retry_at = models.DateTimeField(null=True, blank=True, db_index=True)
    error_code = models.CharField(max_length=64, blank=True)
    requested_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="requested_refunds",
    )
    request_id = models.CharField(max_length=64, blank=True, db_index=True)

    class Meta:
        ordering = ["-requested_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["gateway_refund_id"], condition=Q(gateway_refund_id__isnull=False) & ~Q(gateway_refund_id=""),
                name="unique_nonempty_gateway_refund_id",
            ),
        ]

    def __str__(self) -> str:
        return f"Refund {self.gateway_refund_id or self.idempotency_key} ({self.status})"


class FinancialAdjustment(models.Model):
    """Audited post-payment price change; never silently mutates the quote."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="financial_adjustments")
    actor = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="financial_adjustments",
    )
    reason = models.TextField()
    delta = models.IntegerField(help_text="Signed centavos added to the order subtotal")
    old_subtotal = models.PositiveIntegerField()
    new_subtotal = models.PositiveIntegerField()
    payment = models.ForeignKey(
        Payment, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="financial_adjustments",
    )
    refund = models.ForeignKey(
        Refund, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="financial_adjustments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.order.tracking_id}: adjustment {self.delta} centavos"


class WebhookEvent(models.Model):
    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        PROCESSING = "processing", "Processing"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed"
        IGNORED = "ignored", "Ignored"

    provider = models.CharField(max_length=32, default="paymongo")
    event_id = models.CharField(max_length=128, blank=True)
    event_type = models.CharField(max_length=64, blank=True)
    payload_hash = models.CharField(max_length=64, db_index=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RECEIVED)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    error_code = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-received_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "event_id"], condition=~Q(event_id=""),
                name="unique_provider_event_id",
            ),
            models.UniqueConstraint(
                fields=["provider", "payload_hash"], condition=Q(event_id=""),
                name="unique_provider_payload_hash_without_event_id",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.event_id or self.payload_hash[:12]} ({self.status})"


class PaymentSettings(models.Model):
    """Shop-wide payment options (singleton row, always pk=1).

    GET is public so the checkout UI knows which options to offer; writes are
    restricted to shop admins (see PaymentSettingsView).
    """

    allow_pay_on_pickup = models.BooleanField(
        default=True,
        help_text="Customers may choose to settle the balance when they pick up their printout.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Payment settings (pay upon pickup: {self.allow_pay_on_pickup})"

    @classmethod
    def get_solo(cls) -> "PaymentSettings":
        settings_obj, _ = cls.objects.get_or_create(pk=1)
        return settings_obj


class SalesEntry(models.Model):
    """Append-only sales ledger — the shop's book of record.

    Rows are written the moment money moves (QR payment confirmed, cash
    recorded, refund issued) and are **never deleted**: the sales
    dashboard reads this table instead of Order/Payment, so hard-deleting
    an order cannot erase revenue from the books. ``order``/``payment``
    use SET_NULL and ``tracking_id``/``method`` are snapshotted, so a
    deleted order leaves a traceable entry behind instead of a hole.

    Refunds append their own entry, so net sales (payments − refunds)
    always equals what the shop actually kept: deleting a paid order
    refunds it first, which nets it out of sales without losing the
    audit trail.

    ``kind`` decides the sign — payment = +, refund = − (amount stays
    positive centavos on the row itself).
    """

    class Kind(models.TextChoices):
        PAYMENT = "payment", "Payment"
        REFUND = "refund", "Refund"

    payment = models.ForeignKey(
        Payment, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="sales_entries",
    )
    refund = models.ForeignKey(
        Refund, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="sales_entries",
    )
    order = models.ForeignKey(
        Order, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="sales_entries",
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    amount = models.PositiveIntegerField(
        help_text="Centavos; kind decides the sign (+payment / −refund).")
    method = models.CharField(max_length=16, default="qrph")       # snapshot
    tracking_id = models.CharField(max_length=20, db_index=True)   # snapshot
    reason = models.CharField(max_length=64, blank=True)           # refund reason / recorder
    occurred_at = models.DateTimeField(db_index=True)              # paid_at / refund time
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]
        indexes = [
            models.Index(fields=["occurred_at", "kind"], name="sales_occurred_kind_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["payment"], condition=Q(kind="payment", payment__isnull=False),
                name="unique_sales_payment_entry",
            ),
            models.UniqueConstraint(
                fields=["refund"], condition=Q(kind="refund", refund__isnull=False),
                name="unique_sales_refund_entry",
            ),
        ]

    def __str__(self) -> str:
        sign = "+" if self.kind == self.Kind.PAYMENT else "-"
        return f"{self.kind} {sign}{self.amount / 100:.2f} PHP ({self.tracking_id})"

    @property
    def amount_peso(self) -> float:
        return self.amount / 100

    @property
    def signed_amount(self) -> int:
        return self.amount if self.kind == self.Kind.PAYMENT else -self.amount

    @classmethod
    def record_payment(cls, payment: Payment) -> "SalesEntry | None":
        """Ledger one confirmed payment. Idempotent for webhook retries."""
        if cls.objects.filter(payment=payment, kind=cls.Kind.PAYMENT).exists():
            return None
        return cls.objects.create(
            payment=payment, order=payment.order, kind=cls.Kind.PAYMENT,
            amount=payment.amount, method=payment.method,
            tracking_id=payment.order.tracking_id,
            reason=((payment.raw_response or {}).get("recorded_by") or "")[:64],
            occurred_at=payment.paid_at or timezone.now(),
        )

    @classmethod
    def record_refund(cls, refund: Refund, reason: str = "") -> "SalesEntry | None":
        """Ledger one completed refund exactly once, including partial refunds."""
        if cls.objects.filter(refund=refund, kind=cls.Kind.REFUND).exists():
            return None
        return cls.objects.create(
            payment=refund.payment, order=refund.payment.order, refund=refund,
            kind=cls.Kind.REFUND, amount=refund.amount, method=refund.payment.method,
            tracking_id=refund.payment.order.tracking_id,
            reason=(reason or refund.reason or "")[:64], occurred_at=timezone.now(),
        )
