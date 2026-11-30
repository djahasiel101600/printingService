"""Business-event logging helpers with a stable, low-cardinality schema."""
from __future__ import annotations

import logging

from print_service.logging import redact_data


log = logging.getLogger("print_service.events")


def emit_event(event: str, *, level: int = logging.INFO, **fields) -> None:
    safe_fields = redact_data(fields)
    safe_fields.pop("event", None)
    log.log(level, event.replace("_", " "), extra={"event": event, **safe_fields})
