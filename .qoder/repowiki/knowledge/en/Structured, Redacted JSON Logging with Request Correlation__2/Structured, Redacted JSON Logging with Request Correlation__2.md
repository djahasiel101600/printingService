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
---

## What system/approach is used

The backend uses Python's built-in `logging` module (no third-party logger framework). A custom logging subsystem lives in `backend/print_service/logging.py`, which provides:

- A `RedactingFilter` that strips sensitive data from log records.
- A `JsonFormatter` that emits one-line JSON objects per log line.
- A `StandardFormatter` for human-readable text output.
- A `ContextVar("request_id")` used to correlate every log line to a single HTTP request.

Configuration is declared in `backend/print_service/settings.py` under the standard Django `LOGGING` dict and wired into the root logger plus named loggers (`django`, `django.request`, `django.security`, `django.db.backends`, `print_service`, `apps`, `celery`).

## Key files and packages

- `backend/print_service/logging.py` — core filter + formatters + redaction engine.
- `backend/print_service/settings.py` — `LOGGING` dict, `LOG_LEVEL`, `LOG_FORMAT` env vars.
- `backend/print_service/middleware.py` — `RequestIdMiddleware` that injects `X-Request-ID` and logs request lifecycle events.
- `backend/apps/*/services.py`, `*.py` — application code that calls `log.info/warning/error/exception(...)` via `logging.getLogger(__name__)`.

## Architecture and conventions

### Redaction pipeline

`RedactingFilter.filter` runs on every record. It:
1. Attaches `record.request_id` from `request_id_context`.
2. If `record.msg` is a `dict`, walks it through `redact_data`; otherwise passes the message string through `redact_text`.
3. Also sanitizes `record.args` when it is a dict or tuple of values.

`redact_text` applies regex-based scrubbing for bearer tokens, provider keys (`sk_live_...`, `pk_test_...`), credential assignments (`authorization=...`, `password: ...`), emails, phone numbers, and tracking IDs matching `PSP-XXXX-XXXX`. `redact_data` recursively walks dicts/lists/tuples/sets, replacing any key whose lowercase name contains a substring from `SENSITIVE_KEY_PARTS` (e.g. `authorization`, `cookie`, `password`, `secret`, `token`, `api_key`, `email`, `phone`, `contact`, `recipient`, `guest_name`, `client_name`, `customer_name`, `tracking_id`, `address`) with `[REDACTED]`, truncating at depth 5 and list length 100.

### Structured fields

`JsonFormatter.format` builds a payload with fixed keys `timestamp`, `level`, `logger`, `event`, `message`, `request_id`, then copies all non-reserved, non-private attributes from `record.__dict__` into the payload (also redacted). Exceptions are serialized as an `exception` object with `type`, `message`, and `stack`. The `event` field defaults to `record.name` but can be overridden via `extra={"event": ...}`.

### Request correlation

`RequestIdMiddleware` reads `HTTP_X_REQUEST_ID` from the request; if absent or malformed it generates a UUID. It stores the ID on `request.request_id`, sets `HTTP_X_REQUEST_ID` in `META`, sets the `ContextVar`, and writes `X-Request-ID` back onto the response header. Every log emitted during the request automatically picks up this ID. Quiet paths `/api/health/` and `/api/metrics/` are excluded from completion logging. On unhandled exceptions, the middleware logs an `http.exception` event and returns a uniform JSON error body including the `request_id`.

### Log levels and sinks

- `LOG_LEVEL` (env, default `INFO`) controls the root level.
- `LOG_FORMAT` (env, default `json` in production, `text` otherwise) selects between `JsonFormatter` and `StandardFormatter`.
- Only one handler exists: `console` (`logging.StreamHandler`), so all output goes to stdout/stderr.
- `django.db.backends` is explicitly silenced (`handlers: []`) because SQL statements may contain customer names/contact snapshots; operational logs use explicit events instead of raw query logging (documented in the settings comment).
- `django.request` and `django.security` are pinned to `WARNING`.
- `disable_existing_loggers` is `False`, so child loggers inherit the configured handlers.

### Usage pattern across apps

Modules import `logging` and create a module-level logger via `log = logging.getLogger(__name__)` (or a named logger such as `print_service.events`, `print_service.requests`). Calls use positional message strings plus keyword `extra=` for structured fields, e.g. `log.warning("Could not analyse PDF page %s: %s", index + 1, exc, exc_info=True)` or `log.info("request_completed", extra={"event": "http.request_completed", ...})`. Levels observed in use: `debug` (rare), `info`, `warning`, `error`, `exception`.

## Conventions and constraints

- **All log output is redacted.** `RedactingFilter` is attached to the only handler (`console`), so no sensitive value reaches stdout unless the filter is bypassed.
- **Structured context is passed via `extra=`**, not by embedding in the message string. The `event` key inside `extra` is the canonical way to tag an event type.
- **Request correlation is automatic** via `ContextVar`; callers do not need to pass `request_id` manually.
- **Log format is environment-driven**: `LOG_FORMAT=json` produces JSON lines suitable for log aggregators; `LOG_FORMAT=text` produces the `standard` formatter with `asctime`, `levelname`, `name`, `request_id`, and `message`.
- **Database query logging is disabled** (`django.db.backends` has no handlers) to avoid leaking PII from SQL.
- **Only the console sink is configured**; there are no file, syslog, or remote sinks defined in `settings.py`.
- **Sensitive-key detection is substring-based** on normalized lowercase keys, so any new secret-like field name containing a listed substring (e.g. `access_token`, `refresh_token`, `api_key`) is auto-redacted without code changes.