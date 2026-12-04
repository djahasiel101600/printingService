---
kind: logging_system
name: Structured Redacting JSON Logging with Request Correlation
category: logging_system
scope:
    - '**'
source_files:
    - backend/print_service/logging.py
    - backend/print_service/settings.py
    - backend/print_service/middleware.py
    - backend/apps/common/observability.py
    - backend/apps/common/exceptions.py
    - backend/apps/common/metrics.py
---

## What system/approach is used

The backend uses Python's built-in `logging` module configured through Django's `LOGGING` dict in `backend/print_service/settings.py`. There is no third-party logging framework (no structlog, loguru, or Sentry SDK). The project ships a custom logging layer under `print_service/logging.py` that provides:

- A `RedactingFilter` that strips sensitive data from every log record.
- A `JsonFormatter` that emits one JSON line per log entry.
- A `StandardFormatter` for human-readable text output.
- A `ContextVar`-backed `request_id_context` so every log line carries the request correlation ID.

Business events are emitted via a thin helper `apps/common/observability.py::emit_event`, which wraps `logging.getLogger("print_service.events")` and passes fields as structured `extra` kwargs. HTTP request lifecycle logs go through `print_service.middleware.RequestIdMiddleware` using the logger `print_service.requests`.

## Key files and packages

- `backend/print_service/logging.py` — redaction engine, `RedactingFilter`, `JsonFormatter`, `StandardFormatter`, `SENSITIVE_KEY_PARTS`, regex patterns (`EMAIL_RE`, `BEARER_RE`, `PROVIDER_KEY_RE`, `CREDENTIAL_URL_RE`, `PHONE_RE`, `TRACKING_ID_RE`).
- `backend/print_service/settings.py` — `LOG_LEVEL`, `LOG_FORMAT` env vars; full `LOGGING` dict wiring filters/formatters/handlers/loggers.
- `backend/print_service/middleware.py` — `RequestIdMiddleware`: generates/propagates `X-Request-ID`, sets `request_id_context`, emits `http.request_completed` / `http.exception` events.
- `backend/apps/common/observability.py` — `emit_event(event, level=INFO, **fields)` helper used across apps.
- `backend/apps/common/exceptions.py` — central DRF exception handler that logs warnings/errors via `logging.getLogger(__name__)`.
- `backend/apps/common/metrics.py` — metrics counter fallback logging.
- `backend/apps/activitylog/services.py`, `apps/notifications/services.py`, `apps/notifications/tasks.py`, `apps/orders/services/lifecycle.py` — consumers of `emit_event`.

## Architecture and conventions

**Configuration.** `LOG_LEVEL` defaults to `"INFO"`; `LOG_FORMAT` defaults to `"json"` in production and `"text"` otherwise. Both are read from environment variables at import time. The `LOGGING` dict sets `disable_existing_loggers: False` and registers a single `console` handler backed by `logging.StreamHandler`, filtered by `redact` and formatted by either `json` or `standard` depending on `LOG_FORMAT`.

**Root vs named loggers.** The root logger and the `django`, `django.request`, `django.security`, `django.db.backends`, `print_service`, `apps`, and `celery` loggers all point at the console handler. `django.db.backends` is explicitly silenced (`handlers: []`) because raw SQL can contain customer names/contact snapshots — operational logs use explicit events instead.

**Redaction pipeline.** Every log record passes through `RedactingFilter.filter`, which:
1. Attaches `record.request_id` from `request_id_context`.
2. If `record.msg` is a dict, runs `redact_data(record.msg)`; otherwise `redact_text(record.msg)`.
3. Normalizes `record.args` similarly.

`redact_data` walks dicts/lists/tuples up to depth 5 and truncates lists/dicts at 100 items, replacing any key whose lowercased name contains a substring from `SENSITIVE_KEY_PARTS` (authorization, cookie, password, secret, access_token, refresh_token, token, csrf, api_key, email, phone, contact, recipient, guest_name, client_name, customer_name, tracking_id, address) with `[REDACTED]`. `redact_text` applies regexes for bearer tokens, Stripe-like provider keys, credential URL userinfo, emails, Philippine/generic phone numbers, and `PSP-*` tracking IDs.

**Structured event schema.** `emit_event` calls `log.log(level, event.replace("_", " "), extra={"event": event, **safe_fields})`. The `JsonFormatter` then serializes the payload with fields `timestamp` (UTC ISO), `level`, `logger`, `event`, `message`, `request_id`, plus any non-reserved attributes from `LogRecord.__dict__`. Exceptions are serialized into an `exception` object with `type`, `message`, and `stack`.

**Request correlation.** `RequestIdMiddleware` reads `HTTP_X_REQUEST_ID`, validates it against `^[A-Za-z0-9._-]{1,128}$`, falls back to `uuid4()`, stores it in both `request.META` and `request.request_id`, and sets `request_id_context`. It writes `X-Request-ID` back on the response header. Health and metrics paths (`/api/health/`, `/api/metrics/`) are excluded from request completion logging. Unhandled exceptions in `/api/` or `/webhook` return a sanitized JSON error including the `request_id`.

**Level strategy.** Application code uses `log.info` / `log.warning` / `log.error` / `log.exception` directly on modules' `logging.getLogger(__name__)` loggers, while business events prefer `emit_event(...)` with a stable low-cardinality `event` string. Log levels are tunable globally via `LOG_LEVEL`.

## Conventions and constraints

- All structured logs must be emitted through `emit_event` (for business events) or `logging.getLogger(__name__).info/warning/error` (for operational messages); passing arbitrary dicts as `msg` is supported but will be redacted.
- Sensitive field names are automatically masked regardless of where they appear in the log payload — this is enforced by `RedactingFilter` attached to every handler.
- `django.db.backends` logging is disabled (`handlers: []`, level `WARNING`) to prevent raw SQL from leaking PII; developers should use explicit events instead of enabling query logging.
- `LOG_FORMAT=json` produces one JSON line per record suitable for structured log collectors; `LOG_FORMAT=text` produces the `%(asctime)s %(levelname)s %(name)s request_id=%(request_id)s %(message)s` layout.
- `LOG_LEVEL` controls the minimum severity for all registered loggers; default is `INFO`.
- `request_id` is propagated via `ContextVar` and injected into every log record by the filter — callers do not need to pass it manually.
- Paths containing `/api/health/` and `/api/metrics/` are intentionally quieted in request-completion logging.