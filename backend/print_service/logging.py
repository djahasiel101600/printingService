"""Structured, redacted application logging and request correlation."""
from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any


request_id_context: ContextVar[str] = ContextVar("request_id", default="-")
REDACTED = "[REDACTED]"

SENSITIVE_KEY_PARTS = (
    "authorization",
    "cookie",
    "password",
    "passwd",
    "secret",
    "access_token",
    "refresh_token",
    "token",
    "csrf",
    "api_key",
    "apikey",
    "email",
    "phone",
    "contact",
    "recipient",
    "guest_name",
    "client_name",
    "customer_name",
    "tracking_id",
    "address",
)
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
PROVIDER_KEY_RE = re.compile(r"\b(?:sk|pk)_(?:live|test)_[A-Za-z0-9_-]+", re.IGNORECASE)
SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(authorization|cookie|set-cookie|password|passwd|secret|token|"
    r"access[_-]?token|refresh[_-]?token|csrf[_-]?token|api[_-]?key)"
    r"(\s*[:=]\s*)([^\s,;]+)"
)
CREDENTIAL_URL_RE = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^\s/@:]+:[^\s/@]+@")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?63|0)9\d{9}(?!\d)")
GENERIC_PHONE_RE = re.compile(r"(?<!\d)\d{3}[- ]\d{3}[- ]\d{4}(?!\d)")
TRACKING_ID_RE = re.compile(r"\bPSP-[A-Z0-9]{4}-[A-Z0-9]{4}\b", re.IGNORECASE)


def redact_text(value: Any) -> str:
    text = str(value)
    text = CREDENTIAL_URL_RE.sub(r"\1[REDACTED]@", text)
    text = BEARER_RE.sub("[REDACTED]", text)
    text = PROVIDER_KEY_RE.sub(REDACTED, text)
    text = SECRET_ASSIGNMENT_RE.sub(lambda match: f"{match.group(1)}{match.group(2)}{REDACTED}", text)
    text = EMAIL_RE.sub(REDACTED, text)
    text = PHONE_RE.sub(REDACTED, text)
    text = TRACKING_ID_RE.sub(REDACTED, text)
    return GENERIC_PHONE_RE.sub(REDACTED, text)


def redact_data(value: Any, *, _depth: int = 0) -> Any:
    """Bound and sanitize arbitrary structured logging context."""

    if _depth >= 5:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        result = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= 100:
                result["truncated"] = True
                break
            normalized = str(key).lower()
            if any(part in normalized for part in SENSITIVE_KEY_PARTS):
                result[key] = REDACTED
            else:
                result[key] = redact_data(item, _depth=_depth + 1)
        return result
    if isinstance(value, (list, tuple, set)):
        return [redact_data(item, _depth=_depth + 1) for item in list(value)[:100]]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return redact_text(value)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_context.get()
        if isinstance(record.msg, dict):
            record.msg = redact_data(record.msg)
        else:
            record.msg = redact_text(record.msg)
        if isinstance(record.args, dict):
            record.args = redact_data(record.args)
        elif record.args:
            record.args = tuple(redact_data(arg) for arg in record.args)
        return True


class JsonFormatter(logging.Formatter):
    reserved = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "request_id"}

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "event", record.name),
            "message": redact_text(record.getMessage()),
            "request_id": getattr(record, "request_id", request_id_context.get()),
        }
        for key, value in record.__dict__.items():
            if key not in self.reserved and not key.startswith("_"):
                payload[key] = redact_data(value)
        if record.exc_info:
            payload["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else None,
                "message": redact_text(record.exc_info[1]),
                "stack": redact_text(self.formatException(record.exc_info)),
            }
        elif record.exc_text:
            payload["exception"] = {"stack": redact_text(record.exc_text)}
        return json.dumps(payload, ensure_ascii=False, default=str)


class StandardFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record))
