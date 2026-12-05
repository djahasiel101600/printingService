"""In-app notification feed for the staff dashboard.

Two endpoints, both scoped to ``request.user`` so one person can never read or
dismiss another's alerts:

* ``GET  /api/notifications/`` — the newest entries, with ``?unread_only=1`` for
  the bell's poll. Returning only unread rows is what lets the client toast each
  alert exactly once: the server owns the seen/unseen state instead of every tab
  keeping its own list of ids.
* ``POST /api/notifications/read/`` — dismiss the ids just shown, or everything.
"""
from django.utils import timezone
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.pricing.views import IsShopStaff

from .models import Notification
from .serializers import MarkReadSerializer, NotificationSerializer

DEFAULT_FEED_SIZE = 20
MAX_FEED_SIZE = 50
TRUTHY = {"1", "true", "yes", "on"}


def _feed_queryset(request):
    return Notification.objects.filter(recipient=request.user)


class NotificationListView(APIView):
    """The signed-in staff member's own alerts, newest first."""

    permission_classes = [permissions.IsAuthenticated, IsShopStaff]

    def get(self, request):
        rows = _feed_queryset(request)
        if (request.query_params.get("unread_only") or "").strip().lower() in TRUTHY:
            rows = rows.filter(read_at__isnull=True)

        raw_limit = (request.query_params.get("limit") or "").strip()
        try:
            limit = int(raw_limit) if raw_limit else DEFAULT_FEED_SIZE
        except ValueError:
            return Response({"detail": "limit must be a whole number."}, status=400)
        limit = max(1, min(limit, MAX_FEED_SIZE))

        return Response({
            "results": NotificationSerializer(list(rows[:limit]), many=True).data,
            # Counted over the whole inbox, not the trimmed page, so the badge is
            # truthful even when more alerts are waiting than we render.
            "unread_count": _feed_queryset(request).filter(read_at__isnull=True).count(),
        })


class NotificationMarkReadView(APIView):
    """Mark my alerts as read: ``{"ids": [1, 2]}`` or ``{"all": true}``."""

    permission_classes = [permissions.IsAuthenticated, IsShopStaff]

    def post(self, request):
        body = request.data if isinstance(request.data, dict) else {}
        serializer = MarkReadSerializer(data=body)
        serializer.is_valid(raise_exception=True)
        rows = _feed_queryset(request).filter(read_at__isnull=True)
        if not serializer.validated_data["all"]:
            rows = rows.filter(pk__in=serializer.validated_data["ids"])
        # One UPDATE: re-reading an already-dismissed alert stays a no-op.
        updated = rows.update(read_at=timezone.now())
        return Response({"updated": updated})
