"""Order ownership checks and signed guest-access cookies."""
from __future__ import annotations

from django.conf import settings
from django.core.signing import BadSignature, SignatureExpired, dumps, loads
from django.http import HttpResponse
from django.utils import timezone

GUEST_COOKIE_NAME = "printservice_guest_order"
GUEST_COOKIE_SALT = "printservice.guest-order.v1"
GUEST_ACCESS_SECONDS = int(getattr(settings, "GUEST_ACCESS_SECONDS", 30 * 60))


def user_can_access_order(user, order, *, staff_only: bool = False) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "can_review_orders", False):
        return True
    return not staff_only and order.user_id == getattr(user, "pk", None)


def issue_guest_cookie(response: HttpResponse, order) -> HttpResponse:
    """Give a verified guest a short-lived capability scoped to one order."""
    now = timezone.now()
    payload = {"order_id": order.pk, "tracking_id": order.tracking_id, "exp": int(now.timestamp()) + GUEST_ACCESS_SECONDS}
    token = dumps(payload, salt=GUEST_COOKIE_SALT, compress=True)
    response.set_cookie(
        GUEST_COOKIE_NAME,
        token,
        max_age=GUEST_ACCESS_SECONDS,
        httponly=True,
        secure=getattr(settings, "GUEST_COOKIE_SECURE", not settings.DEBUG),
        samesite="Lax",
        path="/",
    )
    return response


def guest_cookie_order_id(request) -> int | None:
    token = request.COOKIES.get(GUEST_COOKIE_NAME)
    if not token:
        return None
    try:
        payload = loads(token, salt=GUEST_COOKIE_SALT, max_age=GUEST_ACCESS_SECONDS)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("order_id"), int):
        return None
    if not isinstance(payload.get("exp"), int):
        return None
    if payload["exp"] <= timezone.now().timestamp():
        return None
    return payload["order_id"]


def can_access_order(request, order, *, staff_only: bool = False) -> bool:
    if user_can_access_order(request.user, order, staff_only=staff_only):
        return True
    return (
        not staff_only
        and order.user_id is None
        and order.deleted_at is None
        and guest_cookie_order_id(request) == order.pk
    )


def verified_guest_order(request, tracking_id: str, contact: str):
    """Resolve tracking credentials without leaking whether an order exists."""
    from apps.orders.models import Order

    code = (tracking_id or "").strip().upper().replace(" ", "")
    order = Order.objects.filter(
        tracking_id=code, user__isnull=True, deleted_at__isnull=True,
    ).first()
    if order is None or not order.contact_matches(contact or ""):
        return None
    return order


def legacy_tracking_exchange(request, tracking_id: str, contact: str):
    """Temporary migration bridge for old GET tracking links."""
    order = verified_guest_order(request, tracking_id, contact)
    if order is None:
        return None
    return order
