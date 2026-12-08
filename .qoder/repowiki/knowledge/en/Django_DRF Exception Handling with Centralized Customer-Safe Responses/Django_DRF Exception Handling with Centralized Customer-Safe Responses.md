---
kind: error_handling
name: Django/DRF Exception Handling with Centralized Customer-Safe Responses
category: error_handling
scope:
    - '**'
source_files:
    - backend/apps/common/exceptions.py
    - backend/print_service/middleware.py
    - backend/print_service/logging.py
    - backend/print_service/settings.py
    - backend/apps/accounts/services.py
    - backend/apps/orders/services/document_preview.py
    - backend/apps/orders/services/file_edits.py
---

## System Overview

The backend is a Django + Django REST Framework application. Error handling is built around three layers: (1) business-layer exceptions raised by services, (2) a DRF `EXCEPTION_HANDLER` that normalizes all API responses into a stable JSON envelope, and (3) a Django middleware that catches unhandled exceptions for non-API paths and logs them.

## Key Files and Packages

- `backend/apps/common/exceptions.py` — the central `customer_exception_handler`, registered in settings as `REST_FRAMEWORK["EXCEPTION_HANDLER"]`.
- `backend/print_service/middleware.py` — `RequestIdMiddleware` with a `process_exception` hook that returns a generic 500 JSON response for `/api/*` and `/webhook` paths.
- `backend/print_service/logging.py` — structured logging (`JsonFormatter`, `RedactingFilter`) plus `redact_text` / `redact_data` used to sanitize every log payload.
- `backend/print_service/settings.py` — line 132 wires `EXCEPTION_HANDLER`; lines 138–141 define throttle rates that also act as client-facing error boundaries.
- `backend/apps/accounts/services.py` — defines `VerificationError(ValueError)` used to signal verification-state errors.
- `backend/apps/orders/services/document_preview.py` — defines `PreviewError(Exception)`.
- `backend/apps/orders/services/file_edits.py` — defines `FileEditError(Exception)`.

## Architecture and Conventions

### 1. Business exceptions are plain Python exceptions
Domain errors are raised as custom exception classes rather than returning error codes:
- `VerificationError` subclasses `ValueError` and is raised from `apps.accounts.services` when email verification state is wrong (e.g., token missing, expired, already used).
- `PreviewError` and `FileEditError` subclass `Exception` and are raised from order file-processing services.

These exceptions carry only a message string; no structured error-code field is attached at the raise site.

### 2. Centralized DRF exception handler
`apps.common.exceptions.customer_exception_handler(exc, context)` is the single entry point for all DRF request processing:

- It first checks for `FileEditError` and `PreviewError` and converts them to a **400** response with `code="invalid_file"` and a user-facing message, while logging a `warning` event named `file.processing_rejected`.
- It then delegates to DRF's default `exception_handler`. If that returns `None` (i.e., an unhandled exception), it logs an `error` event named `api.exception` and returns a **500** response with `code="internal_error"`.
- For any response with `status_code >= 500`, it logs an `error` event named `api.exception` and replaces the body with the same `internal_error` 500 envelope.
- For `status_code >= 400` (but < 500), it logs a `warning` event named `api.rejected`.
- Every response gets `request_id` injected into `response.data` (if dict) and an `X-Request-ID` header.

### 3. Stable JSON response envelope
`_safe_response(message, code, status, request_id)` builds a uniform shape:
```json
{
  "detail": "...",
  "code": "...",
  "request_id": "..."
}
```
This envelope is used for both `invalid_file` (400) and `internal_error` (500) cases. DRF's own validation/permission/lookup exceptions are passed through but still receive the `request_id` field and header via the post-processing block.

### 4. Middleware-level fallback
`RequestIdMiddleware.process_exception(request, exception)` handles exceptions that escape DRF entirely (e.g., middleware or URL resolver failures). It:
- Logs `unhandled_exception` with `event="http.exception"` including `exception_type`.
- Returns a **500** `JsonResponse` with `detail`, `code="internal_error"`, and `request_id` for paths starting with `/api/` or exactly `/webhook`.
- Returns `None` otherwise, letting Django render its default error page.

### 5. Logging and redaction
All exceptions are logged through the project's structured logger (`print_service.logging`). The `RedactingFilter` and `JsonFormatter` ensure sensitive fields (authorization headers, passwords, emails, phone numbers, tracking IDs, bearer tokens, provider keys, URLs with credentials) are replaced with `[REDACTED]` before being written. Exception traces are included via `exc_info=True` on the `api.exception` and `file.processing_rejected` log calls, so stack traces survive redaction of the surrounding message.

### 6. Validation and permission errors
- Serializer/model validation uses `django.core.exceptions.ValidationError` and `rest_framework.serializers.ValidationError` (aliased as `DjangoValidationError` where needed to disambiguate).
- Authorization failures use `rest_framework.exceptions.PermissionDenied` (e.g., `apps/accounts/token_views.py` raises it for missing trusted origin or disabled legacy bearer exchange).
- These flow through the same `customer_exception_handler`, which logs them as `api.rejected` warnings and preserves their original 4xx status.

### 7. Throttling as an error boundary
Throttle classes from DRF produce 429 responses automatically; these pass through `customer_exception_handler` and are logged as `api.rejected` warnings.

## Conventions and Constraints Observed

- All customer-facing API errors are normalized to `{detail, code, request_id}` with an `X-Request-ID` header. This is enforced by `customer_exception_handler` and `RequestIdMiddleware`.
- Server-side diagnostics are always logged even when the client receives a sanitized response. Unhandled exceptions log `api.exception` at `error` level; known-but-client-error exceptions log `file.processing_rejected` at `warning` level; 4xx responses log `api.rejected` at `warning` level.
- Sensitive data is never emitted to logs: `redact_text` / `redact_data` run on every log record via `RedactingFilter`, and `JsonFormatter` additionally redacts `message`, `args`, and `exception.stack`.
- Request correlation is mandatory: every log record carries `request_id` (from `ContextVar`), and every response carries the `X-Request-ID` header.
- Business logic raises typed exceptions (`VerificationError`, `PreviewError`, `FileEditError`) rather than returning tuples or error codes; the handler maps them to stable HTTP codes and codes.
- Non-API paths (`/api/health/`, `/api/metrics/`) are excluded from request-completion logging by `RequestIdMiddleware`.
- The `INTERNAL_ERROR` envelope (`code="internal_error"`) is returned for any 5xx or truly unhandled exception, hiding implementation details from clients.