from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.activitylog.services import log_activity
from apps.notifications.services import enqueue_email
from apps.orders.models import Order

from .models import EmailVerificationToken, User


class VerificationError(ValueError):
    pass


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def send_verification_email(user: User) -> str:
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    lifetime = int(getattr(settings, "EMAIL_VERIFICATION_SECONDS", 24 * 60 * 60))
    with transaction.atomic():
        user.verification_tokens.filter(used_at__isnull=True).update(used_at=timezone.now())
        EmailVerificationToken.objects.create(
            user=user,
            token_hash=token_hash,
            expires_at=timezone.now() + timedelta(seconds=lifetime),
        )
    verify_url = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={raw_token}"
    enqueue_email(
        deduplication_key=f"verify:{user.pk}:{token_hash}",
        template="emails/verify_email",
        recipient=user.email,
        subject="Verify your email — Printing Service",
        context={
            "first_name": user.first_name or "there",
            "verify_url": verify_url,
            "expires_hours": max(1, lifetime // 3600),
        },
    )
    return raw_token


def send_welcome_email(user: User) -> bool:
    return enqueue_email(
        deduplication_key=f"welcome:{user.pk}",
        template="emails/welcome",
        recipient=user.email,
        subject="Welcome to Printing Service",
        context={
            "first_name": user.first_name or "there",
            "catalogue_url": f"{settings.FRONTEND_URL.rstrip('/')}/catalogue",
            "order_url": f"{settings.FRONTEND_URL.rstrip('/')}/order",
        },
    ) is not None


def claim_guest_orders(user: User, *, tracking_id: str = "") -> list[str]:
    if not user.email_verified:
        raise VerificationError("Verify your email before claiming guest orders.")
    code = (tracking_id or "").strip().upper().replace(" ", "")
    claimed = []
    with transaction.atomic():
        rows = Order.all_objects.select_for_update().filter(
            user__isnull=True,
            deleted_at__isnull=True,
            guest_contact_method=Order.ContactMethod.EMAIL,
            guest_contact_value__iexact=user.email,
        )
        if code:
            rows = rows.filter(tracking_id=code)
        for order in rows[:100]:
            if not order.contact_matches(user.email):
                continue
            order.user = user
            order.save(update_fields=["user", "updated_at"])
            claimed.append(order.tracking_id)
            log_activity(
                user,
                "order.guest_claim",
                object_type="order",
                object_repr=order.tracking_id,
                object_id=order.pk,
                detail="Guest order claimed after email verification.",
            )
    return claimed


def verify_email_token(raw_token: str) -> tuple[User, list[str]]:
    if not raw_token:
        raise VerificationError("A verification token is required.")
    token_hash = _hash_token(raw_token)
    with transaction.atomic():
        token = EmailVerificationToken.objects.select_for_update().filter(token_hash=token_hash).first()
        if token is None or token.used_at is not None:
            raise VerificationError("This verification link is invalid or has already been used.")
        if token.expires_at <= timezone.now():
            raise VerificationError("This verification link has expired. Request a new link.")
        user = User.objects.select_for_update().get(pk=token.user_id)
        token.used_at = timezone.now()
        token.save(update_fields=["used_at"])
        if not user.email_verified:
            user.email_verified = True
            user.email_verified_at = timezone.now()
            user.save(update_fields=["email_verified", "email_verified_at"])
        claimed = claim_guest_orders(user)
        transaction.on_commit(lambda: send_welcome_email(user))
    return user, claimed
