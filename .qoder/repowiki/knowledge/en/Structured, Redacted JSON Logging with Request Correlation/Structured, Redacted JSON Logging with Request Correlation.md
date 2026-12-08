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

The application uses Python's built-in `logging` module — no third-party logging framework (no structlog, loguru, or django-extensions). All configuration lives in `backend/print_service/settings.py` under the `LOGGING` dict, and all formatting/redaction logic is implemented in `backend/print_service/logging.py`. Output is written to a single `console` handler (a `logging.StreamHandler`) that prints to stdout/stderr, which is then picked up by the container/runner.

## Key files and packages

- `backend/print_service/logging.py` — defines the redaction engine, the `RedactingFilter`, and two formatters (`JsonFormatter`, `StandardFormatter`).
- `backend/print_service/settings.py` — declares the `LOGGING` dict, the `LOG_LEVEL` / `LOG_FORMAT` env knobs, and wires the filter/formatter/handler hierarchy.
- `backend/print_service/middleware.py` — `RequestIdMiddleware` injects a per-request correlation ID into a `ContextVar` and emits structured request-completion events.

## Architecture and conventions

**1. Centralized configuration.** `settings.py` sets `LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()` and `LOG_FORMAT = os.getenv("LOG_FORMAT", "json" if PRODUCTION_MODE else "text").lower()`. The `LOGGING` dict registers:
- A `redact` filter backed by `print_service.logging.RedactingFilter`.
- Two formatters: `json` → `print_service.logging.JsonFormatter`, and `standard` → `print_service.logging.StandardFormatter`.
- One `console` handler using the `redact` filter and whichever formatter matches `LOG_FORMAT`.
- A `root` logger at `LOG_LEVEL` pointing at `console`.
- Per-logger overrides for `django`, `django.request`, `django.security`, `django.db.backends`, `print_service`, `apps`, and `celery` — all routed to `console` and set to `LOG_LEVEL` (with `django.request`/`django.security` pinned to `WARNING` and `django.db.backends` explicitly silenced).

**2. Structured messages via `extra=`.** Call sites pass keyword arguments as `extra={...}` on `logger.info(...)` / `logger.exception(...)`. `JsonFormatter.format` iterates over `record.__dict__` keys not in its reserved set (`message`, `asctime`, `request_id`, plus standard `LogRecord` fields) and attaches them as top-level JSON fields. This makes every log line a self-contained JSON object rather than a formatted string.

**3. Request correlation.** `RequestIdMiddleware` reads `HTTP_X_REQUEST_ID` from the incoming request, validates it against `^[A-Za-z0-9._-]{1,128}$`, otherwise generates a UUID. It stores the id in `request.request_id`, `request.META["HTTP_X_REQUEST_ID"]`, and a `ContextVar` named `request_id_context`. Every log record gets `record.request_id` injected by `RedactingFilter.filter`, so the same ID appears in both JSON and text output. The middleware also echoes the ID back in the `X-Request-ID` response header and logs a completion event (skipping `/api/health/` and `/api/metrics/`).

**4. Redaction pipeline.** `print_service.logging` maintains a list of sensitive key substrings (`authorization`, `cookie`, `password`, `secret`, `token`, `email`, `phone`, `tracking_id`, `address`, etc.) and several regexes (`EMAIL_RE`, `BEARER_RE`, `PROVIDER_KEY_RE`, `SECRET_ASSIGNMENT_RE`, `CREDENTIAL_URL_RE`, `PHONE_RE`, `TRACKING_ID_RE`, `GENERIC_PHONE_RE`). `redact_text` applies them in order; `redact_data` walks dicts/lists/tuples/sets recursively (depth cap 5, list cap 100) and replaces any value whose key contains a sensitive substring with `[REDACTED]`. Both `RedactingFilter.filter` and `JsonFormatter.format` run this redaction before output.

**5. Exception serialization.** When `record.exc_info` or `record.exc_text` is present, `JsonFormatter` adds an `exception` field with `type`, `message`, and `stack` — all passed through `redact_text` so stack traces do not leak secrets.

**6. Dual output modes.** In production `LOG_FORMAT=json` produces one JSON object per line (suitable for structured-log collectors); in development `LOG_FORMAT=text` falls back to `StandardFormatter`, which wraps the default `%(asctime)s %(levelname)s %(name)s request_id=%(request_id)s %(message)s` format and still runs `redact_text` over the final string.

**7. No SQL query logging.** `django.db.backends` is configured with `handlers: []` and `level: WARNING`, and a comment explains that operational logs use explicit events instead of raw query logging because queries can contain customer names/contact snapshots.

## Conventions and constraints observed

- Loggers are obtained via `logging.getLogger(<module_name>)` throughout the codebase (e.g. `apps.activitylog`, `apps.orders.services.*`, `apps.payments.*`), and they inherit from the root logger unless overridden.
- Structured context is always passed as `extra={...}` keyword args; positional `%s` interpolation is avoided in favor of dict-style messages so the redaction filter can inspect values.
- Sensitive data is never logged verbatim — the `RedactingFilter` enforces redaction on every record, including `record.msg`, `record.args`, and every field attached via `extra`.
- Request IDs are mandatory for tracing: the middleware guarantees `request_id_context` is set for the lifetime of each request and reset in a `finally` block.
- Health and metrics endpoints are excluded from request-completion logging to avoid noise.
- Log level and output format are controlled purely by environment variables `LOG_LEVEL` and `LOG_FORMAT`; there is no runtime toggle inside the app.