from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Application user.

    Roles mirror PRD §3. Guests never materialise as users — guest orders keep
    a contact snapshot on the Order itself.
    """

    class Role(models.TextChoices):
        CLIENT = "client", "Client"
        # Works the review queue (approve / reject / request revision / release
        # to the printer) but cannot touch shop configuration: pricing, printer
        # credentials, payment settings or other staff accounts.
        APPROVER = "approver", "Approver (print orders)"
        ADMIN = "admin", "Admin / Staff"

    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=32, blank=True)
    facebook_handle = models.CharField(max_length=128, blank=True)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.CLIENT)
    email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    marketing_opt_in = models.BooleanField(default=False)
    marketing_opt_in_at = models.DateTimeField(null=True, blank=True)
    signup_source = models.CharField(max_length=80, blank=True)
    signup_campaign = models.CharField(max_length=120, blank=True)
    signup_utm = models.JSONField(default=dict, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        verbose_name = "user"
        verbose_name_plural = "users"
        indexes = [
            models.Index(
                fields=["role", "-date_joined", "-id"],
                name="user_role_joined_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_full_name() or self.email} ({self.role})"

    def save(self, *args, **kwargs):
        # Shop-side roles always need Django-admin access; explicitly intended
        # Django superusers retain it even when their shop role is different.
        self.is_staff = self.role in {self.Role.ADMIN, self.Role.APPROVER} or self.is_superuser
        super().save(*args, **kwargs)

    @property
    def is_shop_admin(self) -> bool:
        """Owner-level access: shop configuration, staff accounts, money.

        Django superuser status alone never grants shop-owner access. This keeps
        a demoted former admin from retaining application privileges.
        """
        return self.role == self.Role.ADMIN

    @property
    def is_approver(self) -> bool:
        return self.role == self.Role.APPROVER

    @property
    def can_review_orders(self) -> bool:
        """Everyone who may work the review queue (PRD §4.2).

        Approvers were added beside admins so a shop can hand the print
        approval queue to a second person without giving them the pricing
        table, the PayMongo/Epson credentials or the staff list.
        """
        return self.is_shop_admin or self.is_approver

    @property
    def is_staff_member(self) -> bool:
        """Any shop-side account (admins + approvers), clients excluded."""
        return self.role in {self.Role.ADMIN, self.Role.APPROVER} or self.is_superuser


class BootstrapState(models.Model):
    """Singleton row used to serialize first-admin setup."""

    initialized = models.BooleanField(default=False)
    initialized_at = models.DateTimeField(null=True, blank=True)
    initialized_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="bootstrap_initializations",
    )

    class Meta:
        verbose_name = "Bootstrap state"

    def __str__(self) -> str:
        return "initialized" if self.initialized else "pending"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class EmailVerificationToken(models.Model):
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="verification_tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "used_at"], name="email_verify_user_idx")]

    def __str__(self) -> str:
        return f"Verification for {self.user.email}"
