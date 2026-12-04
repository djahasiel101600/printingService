---
kind: error_handling
name: Django/DRF Exception Handling with Customer-Safe Error Responses and Request Correlation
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
    - backend/apps/catalogue/validators.py
    - backend/apps/catalogue/models.py
    - backend/apps/accounts/serializers.py
---

## System / Approach

The backend uses a layered error-handling strategy built on Django REST Framework's exception pipeline:

1. **Custom DRF `EXCEPTION_HANDLER`** — `apps.common.exceptions.customer_exception_handler` is registered in `REST_FRAMEWORK.EXCEPTION_HANDLER` (`backend/print_service/settings.py:132`). It wraps DRF's default handler, redacts sensitive path data via `print_service.logging.redact_text`, logs structured events, and guarantees every response carries a stable `request_id`.
2. **Domain-specific exceptions** — business-layer errors are raised as explicit exception classes rather than bare strings or generic `Exception`s. Two are wired into the global handler:
   - `PreviewError` (`apps/orders/services/document_preview.py:37`) — file preview failures.
   - `FileEditError` (`apps/orders/services/file_edits.py:47`) — file edit failures.
   Both map to HTTP 400 with code `invalid_file` and a customer-facing message.
3. **Middleware-level fallback** — `print_service.middleware.RequestIdMiddleware.process_exception` catches any exception that escapes the view layer before DRF handles it, logging an `http.exception` event and returning a uniform `{detail, code: "internal_error", request_id}` JSON 500 for `/api/*` and `/webhook` paths.
4. **Standard DRF validation** — serializers raise `rest_framework.serializers.ValidationError`; models raise `django.core.exceptions.ValidationError`. These flow through DRF's default handler and become 4xx responses (e.g. 400/406) with field-level detail dicts.
5. **Service-layer sentinel errors** — `apps.accounts.services.VerificationError(ValueError)` is raised for account verification failures; these bubble up to DRF and surface as standard API errors.

## Key Files

- `backend/apps/common/exceptions.py` — `customer_exception_handler`, `_safe_response`, `_request_id`, domain-exception mapping.
- `backend/print_service/middleware.py` — `RequestIdMiddleware` (correlation ID + `process_exception` fallback).
- `backend/print_service/settings.py` — `REST_FRAMEWORK.EXCEPTION_HANDLER` registration (line 132).
- `backend/apps/orders/services/document_preview.py` — `PreviewError` definition.
- `backend/apps/orders/services/file_edits.py` — `FileEditError` definition.
- `backend/apps/accounts/services.py` — `VerificationError` definition.
- `backend/apps/catalogue/validators.py` — bulk `ValidationError` usage for catalogue input validation.
- `backend/apps/catalogue/models.py` — model-level `ValidationError` for quantity constraints.
- `backend/apps/accounts/serializers.py` — serializer-level `ValidationError` usage.

## Architecture & Conventions

- **Customer-safe messages**: The handler never leaks internal details. For `FileEditError`/`PreviewError` it returns a fixed message (`"The file could not be processed. Check the file and try again."`) with code `invalid_file`. For unhandled exceptions or any response with status >= 500 it returns code `internal_error` with message `"The request could not be completed. Please try again later."`.
- **Structured logging**: Every branch emits a log entry with an `event` key (`file.processing_rejected`, `api.exception`, `api.rejected`, `http.request_completed`, `http.exception`) plus `path`, `method`, `exception_type`, `status_code`, and `view` where available. Paths are passed through `redact_text` before logging.
- **Request correlation**: A `request_id` is generated (or accepted from `HTTP_X_REQUEST_ID`, validated against `REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")`) by `RequestIdMiddleware`, stored on `request.request_id`, injected into the response body under `request_id`, and set as the `X-Request-ID` header. CORS exposes this header.
- **Quiet paths**: Health and metrics endpoints (`/api/health/`, `/api/metrics/`) skip request-completion logging.
- **Validation convention**: Input validation raises `serializers.ValidationError` (field-level dicts) or `django.core.exceptions.ValidationError` (model/service level). Business logic raises typed exceptions (`PreviewError`, `FileEditError`, `VerificationError`) so the global handler can distinguish them from unexpected failures.
- **No `try/except` around every call**: Most views rely on the global handler; only a few places (e.g. `apps/accounts/views.py` catching `serializers.ValidationError` for custom flows, `apps/catalogue/services.py` wrapping `ValidationError`) perform local handling.

## Conventions & Constraints

- All API responses include `detail`, `code`, and `request_id` fields (enforced by `_safe_response` and the handler's post-processing of DRF responses).
- Any exception producing a response with `status_code >= 500` is logged at `error` level and normalized to code `internal_error` with HTTP 500.
- Any response with `status_code >= 400` (and < 500) is logged at `warning` level with event `api.rejected`.
- Uncaught exceptions produce a 500 JSON response with code `internal_error` and are logged at `error` level with event `api.exception`.
- `FileEditError` and `PreviewError` are treated specially: they always return HTTP 400 with code `invalid_file` and a stable customer message, regardless of the original exception content.
- Middleware's `process_exception` returns a uniform 500 JSON for `/api/*` and `/webhook` paths; other paths return `None` to let Django render its default error page.
- `request_id` values must match `^[A-Za-z0-9._-]{1,128}$`; otherwise a new UUID is generated.