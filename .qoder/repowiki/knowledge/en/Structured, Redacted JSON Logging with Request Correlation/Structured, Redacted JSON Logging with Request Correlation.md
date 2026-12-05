---
kind: logging_system
name: Structured, Redacted JSON Logging with Request Correlation
category: logging_system
scope:
    - '**'
source_files:
    - backend/print_service/logging.py
    - backend/print_service/settings.py
    - backend/print_service/middleware.py
    - backend/apps/common/observability.py
    - backend/apps/common/test_observability.py
---

## System Overview

The backend uses Python's standard `logging` module configured through Django's `LOGGING` dict in `backend/print_service/settings.py`. A custom logging package at `backend/print_service/logging.py` provides structured output, PII redaction, and per-request correlation. There is no third-party logging framework (no structlog, loguru, or Sentry SDK) — the system is built entirely on `logging.Filter`, `logging.Formatter`, and a `ContextVar` for request-scoped context.

## Key Files

- `backend/print_service/logging.py` — core: `RedactingFilter`, `JsonFormatter`, `StandardFormatter`, `redact_text`, `redact_data`, `SENSITIVE_KEY_PARTS`, `request_id_context` (`ContextVar`).
- `backend/print_service/settings.py` — `LOG_LEVEL` / `LOG_FORMAT` env vars; `LOGGING` dict wiring the filter/formatter/handlers to `console`; per-logger overrides for `django`, `django.request`, `django.security`, `django.db.backends`, `print_service`, `apps`, `celery`.
- `backend/print_service/middleware.py` — `RequestIdMiddleware` reads `X-Request-ID` from the request, sets it into `request_id_context`, and resets it after the response.
- `backend/apps/common/observability.py` — example of emitting structured events via `logging.getLogger("print_service.events")`.
- `backend/apps/common/test_observability.py` — test harness that installs `JsonFormatter` directly and exercises `request_id_context.set(...)`.

## Architecture & Conventions

**Two formatters, one filter.** `LOG_FORMAT` env var selects between `json` and `standard` formatter on the single `console` handler. Both formatters are preceded by the `redact` filter, so every log record passes through redaction regardless of format.

**PII redaction pipeline.** `RedactingFilter.filter` runs before formatting:
- If `record.msg` is a `dict`, it is passed through `redact_data`, which walks dicts/lists/tuples up to depth 5 and truncates lists at 100 items.
- Otherwise `redact_text` applies regex-based scrubbing against email addresses, bearer tokens, provider keys (`sk_live_*`, `pk_test_*`), credential assignments (`password=...`, `Authorization: Bearer ...`), URLs with embedded credentials, phone numbers, and tracking IDs matching `PSP-XXXX-XXXX`.
- Sensitive *keys* (e.g. `authorization`, `cookie`, `password`, `secret`, `token`, `api_key`, `email`, `phone`, `contact`, `recipient`, `guest_name`, `client_name`, `customer_name`, `tracking_id`, `address`) are replaced wholesale with `[REDACTED]`.
- `record.request_id` is injected from `request_id_context` so both formatters can emit it.

**Structured fields.** `JsonFormatter` emits a flat JSON object with reserved fields `timestamp` (UTC ISO), `level`, `logger`, `event` (falls back to logger name), `message`, `request_id`, plus any extra attributes attached to the `LogRecord`. Exceptions are serialized as an `exception` sub-object containing `type`, `message`, and `stack`. All values go through `redact_data`/`redact_text` before serialization.

**Request correlation.** `RequestIdMiddleware` (registered first in `MIDDLEWARE`) extracts `X-Request-ID` from the incoming request, stores it in `request_id_context`, and resets it in a `finally` block. The value is then available to every log call inside that request's execution scope. It is also exposed to the frontend via `CORS_EXPOSE_HEADERS = ["X-CSRFToken", "X-Request-ID"]`.

**Logger naming convention.** Callers use `logging.getLogger(__name__)` (or a dotted name such as `print_service.events`), and the `LOGGING` config disables propagation for `django`, `django.request`, `django.security`, `django.db.backends`, `print_service`, `apps`, and `celery`, routing each namespace explicitly to the `console` handler. `django.db.backends` is silenced (`handlers: []`) because raw SQL may contain customer names/contact snapshots — operational logs should use explicit events instead.

**Level strategy.** `LOG_LEVEL` defaults to `INFO` and is applied uniformly to the root logger and the `django`, `print_service`, `apps`, and `celery` namespaces. `django.request` and `django.security` are pinned to `WARNING`. No per-app level overrides exist in settings.

**Usage pattern across apps.** Every app module imports `logging` and creates a module-level logger via `log = logging.getLogger(__name__)` (or `logger = logging.getLogger(__name__)`), then calls `log.info(...)`, `log.warning(...)`, `log.error(...)`, `log.exception(...)`. Structured messages are passed as dicts (e.g. `{"event": "order.created", "order_id": ...}`) so they flow through `redact_data`; plain strings flow through `redact_text`.

## Conventions & Constraints

- **All log records pass through the `redact` filter** — enforced by the `filters: ["redact"]` entry on the `console` handler in `settings.py`.
- **Sensitive key names are always redacted** — enforced by `SENSITIVE_KEY_PARTS` matching in `redact_data`.
- **Tracking IDs (`PSP-XXXX-XXXX`) are redacted** — enforced by `TRACKING_ID_RE` in `redact_text`.
- **Emails, bearer tokens, provider keys, and credential URLs are redacted** — enforced by the corresponding regexes in `redact_text`.
- **`request_id` is attached to every record** — enforced by `RedactingFilter.filter` setting `record.request_id` from `request_id_context`.
- **`django.db.backends` logs are disabled** — enforced by `"handlers": []` in the `LOGGING` dict, with a comment explaining that operational logs should use explicit events instead of raw query logging.
- **`LOG_FORMAT=json` in production** — `LOG_FORMAT` defaults to `json` when `PRODUCTION_MODE` is true, selecting `JsonFormatter`.
- **Callers must not bypass the filter** — there is no alternative handler registered; all application loggers route to `console`, which carries the `redact` filter.