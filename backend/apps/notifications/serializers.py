"""Read-only feed shapes for the in-app notification bell."""
from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    """One bell entry.

    ``payload`` carries the deep-link facts (order id, tracking id, amount) so the
    feed renders and navigates without joining back to the order. Nothing here is
    writable from the API: rows are created by the lifecycle hook and only
    ``read_at`` ever changes.
    """

    class Meta:
        model = Notification
        fields = ["id", "kind", "title", "body", "payload", "order", "created_at", "read_at"]
        read_only_fields = fields


class MarkReadSerializer(serializers.Serializer):
    """Body of the mark-as-read call: explicit ids, or everything at once."""

    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), required=False, allow_empty=False,
    )
    all = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if not attrs.get("all") and not attrs.get("ids"):
            raise serializers.ValidationError(
                {"detail": "Provide a list of ids or set all to true."})
        return attrs
