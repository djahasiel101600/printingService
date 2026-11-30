"""Best-effort audit writer: appending a log row must never break the
action being audited (same philosophy as the email notifications)."""
import logging
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from apps.common.observability import emit_event

from .models import ActivityLog

log = logging.getLogger(__name__)


def _json_safe(value):
    """Recursively convert model values into JSON-compatible audit data."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date, UUID, Decimal)):
        return str(value)
    if hasattr(value, "storage") and hasattr(value, "name"):
        return value.name
    if getattr(value, "_meta", None) is not None:
        return value.pk
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    return str(value)


def model_snapshot(instance, fields) -> dict:
    """Return JSON-safe before/after values for the requested model fields."""
    return {
        field: _json_safe(getattr(instance, field, None))
        for field in fields
    }


def log_activity(actor, action, *, object_type, object_repr,
                 object_id=None, detail="", changes=None, outcome="success", request_id=""):
    """Append one audit row. Swallows and logs any failure."""
    try:
        is_authenticated = bool(getattr(actor, "is_authenticated", False))
        ActivityLog.objects.create(
            actor=actor if is_authenticated else None,
            actor_email=(getattr(actor, "email", "") or "")[:255] if is_authenticated else "",
            action=action,
            object_type=object_type,
            object_id=object_id,
            object_repr=str(object_repr or "")[:255],
            detail=detail or "",
            changes=_json_safe(changes or {}),
            outcome=outcome,
            request_id=(request_id or "")[:64],
        )
        emit_event(
            "admin.action" if is_authenticated else "audit.recorded",
            level=logging.WARNING if outcome != "success" else logging.INFO,
            action=action,
            object_type=object_type,
            object_id=object_id,
            actor_id=getattr(actor, "pk", None) if is_authenticated else None,
            outcome=outcome,
            audit_request_id=(request_id or "")[:64] or None,
        )
    except Exception:  # noqa: BLE001 - auditing must not break requests
        log.exception("Could not write activity log for %r", action)
        emit_event(
            "audit.write_failed",
            level=logging.WARNING,
            action=action,
            object_type=object_type,
            object_id=object_id,
        )
