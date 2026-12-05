---
kind: logging_system
name: Structured, Redacted JSON Logging with Request Correlation
category: logging_system
scope:
    - '**'
source_files:
    - backend/print_service/logging.py
    - backend/print_service/middleware.py
    - backend/print_service/settings.py
    - backend/apps/common/observability.py
    - backend/apps/common/metrics.py
    - backend/apps/common/exceptions.py
---

## What system/approach is used

The backend uses Python's stdlib `logging` module exclusively — no third-party logging framework (no structlog, loguru, Sentry SDK, etc.). All configuration lives in `backend/print_service/settings.py` under the `LOGGING` dict. The application defines its own formatter/filter pipeline in `backend/print_service/logging.py`:

- `RedactingFilter` — attached to every handler; injects a per-request `request_id` from a `contextvars.ContextVar` and sanitizes both `record.msg` and `record.args`.
- `JsonFormatter` — emits one JSON object per log line with fields `timestamp`, `level`, `logger`, `event`, `message`, `request_id`, plus any extra keys on the `LogRecord`.
- `StandardFormatter` — a human-readable fallback that still runs the redaction pass.

A single `console` `StreamHandler` is wired to the root logger and to the `django`, `django.request`, `django.security`, `django.db.backends`, `print_service`, `apps`, and `celery` loggers.

## Key files and packages

- `backend/print_service/logging.py` — redaction engine, `RedactingFilter`, `JsonFormatter`, `StandardFormatter`, `request_id_context` ContextVar.
- `backend/print_service/middleware.py` — `RequestIdMiddleware`; validates/sets `X-Request-ID`, stores it in `contextvars`, logs `http.request_completed` / `http.exception` events, and returns a sanitized error response for `/api/*` and `/webhook`.
- `backend/print_service/settings.py` — `LOG_LEVEL` / `LOG_FORMAT` env vars, the `LOGGING` dict wiring handlers/formatters/filters/loggers.
- `backend/apps/common/observability.py` — central event logger (`print_service.events`).
- `backend/apps/orders/services/*.py`, `backend/apps/payments/*.py`, `backend/apps/printing/*.py`, `backend/apps/notifications/*.py` — consumers of the shared loggers.

## Architecture and conventions

**Logger naming.** Every module creates a module-scoped logger via `logging.getLogger(__name__)` (e.g. `apps.orders.services.processing`) or a dotted app-level name such as `print_service.requests` and `print_service.events`. There is no global singleton logger class; the standard `getLogger(__name__)` pattern is used consistently across all apps.

**Structured fields via `extra`.** Business events are logged by passing keyword arguments through `extra=`, e.g. `log.info("request_completed", extra={"event": "http.request_completed", "method": ..., "path": ..., "status_code": ..., "duration_ms": ..., "user_pk": ...})`. `JsonFormatter` serializes every non-reserved key on the `LogRecord` into the output JSON, so these become top-level fields alongside `timestamp`, `level`, `logger`, `event`, `message`, `request_id`.

**Event names.** Callers pass a short string as the message (e.g. `"request_completed"`, `"metrics.counter_error"`, `"unhandled_exception"`, `"Email notifications are disabled; skipped order %s"`). The `event` field defaults to `record.name` but is overridden when an explicit `event` attribute is set on the record.

**Redaction rules.** `SENSITIVE_KEY_PARTS` matches keys containing substrings like `authorization`, `cookie`, `password`, `secret`, `access_token`, `email`, `phone`, `customer_name`, `tracking_id`, `address`, etc. Values under those keys are replaced with `[REDACTED]`. String values are scanned with regexes for bearer tokens, provider API keys (`sk_live_*`, `pk_test_*`), credential URLs (`user:pass@host`), emails, Philippine phone numbers, generic `NNN-NNN-NNNN` phones, and tracking IDs matching `PSP-XXXX-XXXX`. Depth is capped at 5 levels and collections at 100 items, with `[TRUNCATED]` / `{"truncated": True}` markers.

**Request correlation.** `RequestIdMiddleware` reads `HTTP_X_REQUEST_ID`, validates it against `^[A-Za-z0-9._-]{1,128}$`, otherwise generates a UUID. It sets `request.request_id`, rewrites `META["HTTP_X_REQUEST_ID"]`, pushes the ID onto `request_id_context`, and resets it in `finally`. The filter attaches `record.request_id` to every record. Responses carry `X-Request-ID`, and unhandled exceptions on `/api/*` or `/webhook` return `{"detail": ..., "code": "internal_error", "request_id": ...}`.

**Level strategy.** `LOG_LEVEL` (env var, default `INFO`) controls the root level. `django.request` and `django.security` are pinned to `WARNING`. `django.db.backends` has no handlers and `WARNING` level — SQL statements are intentionally not logged because they can contain customer names/contact snapshots (documented in settings). `LOG_FORMAT` selects between `json` (production) and `standard` (development).

**Quiet paths.** Health and metrics endpoints (`/api/health/`, `/api/metrics/`) are excluded from request-completion logging.

## Conventions and constraints

- **Use `logging.getLogger(__name__)`** (or a dotted `print_service.*` / `apps.*` name) rather than `logging.getLogger()` without a name — observed in every consumer file under `backend/apps/*`.
- **Pass structured context via `extra=`**, not positional args, when emitting business events — observed in `middleware.py` and `apps/common/metrics.py`.
- **Never log raw secrets or PII** — the `RedactingFilter` enforces this automatically for every log call; callers do not need to manually scrub payloads. This is enforced by the filter being registered on every handler in the `LOGGING` config.
- **Do not rely on Django SQL logging** — `django.db.backends` is configured with no handlers and `WARNING` level, with a comment stating operational logs should use explicit events instead of raw query logging.
- **Exception logging uses `log.exception(...)`** — observed in `apps/common/exceptions.py`, `apps/orders/services/*.py`, and `middleware.py`'s `process_exception`, which produces an `exception.type` / `exception.message` / `exception.stack` block in the JSON payload.
- **Levels**: `log.warning` is used for recoverable failures (invalid uploads, promotion failures, orphan cleanup issues); `log.error` for unrecoverable conditions; `log.info` for normal control-flow events (email skipped, request completed).
- **Environment-driven behavior**: `LOG_LEVEL` and `LOG_FORMAT` are read from environment variables at import time in `settings.py`, so changing them requires a process restart.