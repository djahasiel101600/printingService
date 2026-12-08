---
kind: error_handling
name: Django/DRF Exception Handling with Customer-Safe Responses and Request Correlation
category: error_handling
scope:
    - '**'
source_files:
    - backend/apps/common/exceptions.py
    - backend/print_service/middleware.py
    - backend/print_service/settings.py
    - backend/apps/orders/services/document_preview.py
    - backend/apps/orders/services/file_edits.py
    - backend/apps/accounts/services.py
    - backend/apps/accounts/token_views.py
    - backend/apps/catalogue/validators.py
    - backend/apps/activitylog/services.py
    - backend/print_service/production_checks.py
---

## System Overview

The backend uses a layered error-handling strategy built on Django REST Framework (DRF) exception handling, custom business exceptions, and request-correlation middleware. The central entry point is `apps.common.exceptions.customer_exception_handler`, registered as DRF's `EXCEPTION_HANDLER` in `print_service/settings.py`.

## Key Files

- `backend/apps/common/exceptions.py` — the DRF exception handler that maps exceptions to stable JSON responses.
- `backend/print_service/middleware.py` — `RequestIdMiddleware` that injects `X-Request-ID` and logs unhandled exceptions.
- `backend/print_service/settings.py` — registers the exception handler (`REST_FRAMEWORK["EXCEPTION_HANDLER"]`) and middleware order.
- `backend/apps/orders/services/document_preview.py` — defines `PreviewError`.
- `backend/apps/orders/services/file_edits.py` — defines `FileEditError`.
- `backend/apps/accounts/services.py` — defines `VerificationError(ValueError)`.
- `backend/apps/accounts/token_views.py` — raises DRF `PermissionDenied` and a local `InvalidToken`.
- `backend/apps/catalogue/validators.py` — raises Django `ValidationError` for field validation failures.
- `backend/apps/activitylog/services.py` — swallows exceptions from auditing so they never break requests.

## Architecture and Conventions

### 1. Centralized DRF exception handler
`customer_exception_handler(exc, context)` in `apps.common.exceptions` is the single place where all API exceptions are converted into responses. It:

- Extracts `request_id` from `request.request_id` (set by `RequestIdMiddleware`).
- Redacts the request path via `redact_text` before logging.
- Special-cases `FileEditError` and `PreviewError` → returns HTTP 400 with `{detail, code: "invalid_file", request_id}` and a `warning` log event `file.processing_rejected`.
- Delegates everything else to DRF's default `exception_handler`. If it returns `None` (unhandled), it logs an `api.exception` error and returns HTTP 500 with `{detail, code: "internal_error", request_id}`.
- For any response with status >= 500, it logs an `api.exception` error and rewrites the body to the generic `internal_error` message.
- For 4xx responses, it logs a `api.rejected` warning.
- Always attaches `request_id` to both `response.data` (if dict) and the `X-Request-ID` header.

### 2. Custom business exceptions
Domain errors are raised as explicit exception classes rather than bare strings:

- `PreviewError(Exception)` in `apps.orders.services.document_preview`.
- `FileEditError(Exception)` in `apps.orders.services.file_edits`.
- `VerificationError(ValueError)` in `apps.accounts.services`.
- `InvalidToken` used in `apps.accounts.token_views`.

These are caught either by the central handler (for `PreviewError`/`FileEditError`) or by callers that translate them into DRF exceptions.

### 3. Validation errors
Field-level validation failures raise Django's `ValidationError` (from `django.core.exceptions` or `rest_framework.serializers.ValidationError`). These flow through DRF's default serializer validation and produce structured 4xx responses that the central handler logs as `api.rejected`.

### 4. Permission / authorization errors
`apps.accounts.token_views` raises DRF's `PermissionDenied` for missing trusted origins and disabled legacy bearer exchange. These become 403 responses handled by the same pipeline.

### 5. Middleware-level fallback
`RequestIdMiddleware.process_exception(request, exception)` catches exceptions that escape DRF entirely (e.g., middleware-level failures). It logs `http.exception` and, for paths under `/api/` or `/webhook`, returns a uniform HTTP 500 JSON body matching the `internal_error` shape. For other paths it returns `None` to let Django render its own page.

### 6. Non-blocking side effects
`apps.activitylog.services` wraps audit writes in `except Exception: pass` (with `# noqa: BLE001`) so that auditing failures never propagate and break the originating request.

### 7. Production configuration checks
`print_service/production_checks.py` collects configuration errors into a list of human-readable messages at startup rather than raising; this is a pre-run-time check, not runtime error propagation.

## Conventions Observed

- **Customer-facing messages are generic.** The handler always returns stable phrases like `"The file could not be processed. Check the file and try again."` (code `invalid_file`) or `"The request could not be completed. Please try again later."` (code `internal_error`). Internal diagnostics go to logs only.
- **Every response carries a correlation ID.** `request_id` is added to `response.data` and the `X-Request-ID` header; the same value is echoed back to clients.
- **Logging level follows severity.** 4xx → `warning`; 5xx and unhandled → `error`; file-processing rejections → `warning` with `event: file.processing_rejected`.
- **Paths are redacted before logging.** All logged `path` values pass through `redact_text` to avoid leaking secrets.
- **Business logic raises typed exceptions** (`PreviewError`, `FileEditError`, `VerificationError`, `InvalidToken`) instead of raw strings, enabling targeted handling.
- **Validation uses `ValidationError`** (Django or DRF serializers) so DRF can serialize field errors automatically.
- **Auditing is fire-and-forget.** Exceptions inside activity logging are swallowed so they cannot fail user requests.
- **Unhandled exceptions get a safe 500.** Any exception not mapped by DRF falls through to the `internal_error` response with no stack trace exposed to the client.