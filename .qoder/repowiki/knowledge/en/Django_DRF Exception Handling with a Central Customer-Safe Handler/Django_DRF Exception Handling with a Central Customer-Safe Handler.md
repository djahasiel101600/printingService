---
kind: error_handling
name: Django/DRF Exception Handling with a Central Customer-Safe Handler
category: error_handling
scope:
    - '**'
source_files:
    - backend/print_service/settings.py
    - backend/apps/common/exceptions.py
    - backend/apps/orders/services/document_preview.py
    - backend/apps/orders/services/file_edits.py
    - backend/apps/accounts/services.py
    - backend/apps/accounts/token_views.py
    - backend/apps/accounts/serializers.py
    - backend/apps/catalogue/validators.py
    - backend/apps/catalogue/models.py
    - backend/apps/catalogue/services.py
    - backend/apps/common/test_observability.py
---

## System / Approach

The backend is a Django + Django REST Framework (DRF) application. Error handling is centralized through a single DRF `EXCEPTION_HANDLER` that wraps every API response, sanitizes it for clients, and logs structured diagnostics server-side. Business-layer errors are raised as plain Python exceptions; serializers/models raise DRF/Django validation errors; authentication errors use DRF's built-in `PermissionDenied`, `AuthenticationFailed`, and `InvalidToken`. There is no third-party error library — the codebase defines its own small set of domain-specific exception types.

## Key Files and Packages

- `backend/print_service/settings.py` — registers `REST_FRAMEWORK["EXCEPTION_HANDLER"] = "apps.common.exceptions.customer_exception_handler"` (line 132).
- `backend/apps/common/exceptions.py` — the central `customer_exception_handler(exc, context)` plus `_safe_response(message, code, status, request_id)` helper.
- `backend/apps/orders/services/document_preview.py` — defines `PreviewError(Exception)` used when document previewing fails.
- `backend/apps/orders/services/file_edits.py` — defines `FileEditError(Exception)` used when PDF/image editing fails.
- `backend/apps/accounts/services.py` — defines `VerificationError(ValueError)` for email verification failures.
- `backend/apps/accounts/token_views.py` — raises DRF `PermissionDenied` and `InvalidToken` from `rest_framework.exceptions`.
- `backend/apps/catalogue/validators.py`, `backend/apps/catalogue/models.py`, `backend/apps/catalogue/services.py` — raise `django.core.exceptions.ValidationError` (or `serializers.ValidationError`) for input validation.
- `backend/apps/accounts/serializers.py` — catches `DjangoValidationError` and re-raises as `serializers.ValidationError` to normalize field-level messages.
- `backend/apps/common/test_observability.py` — unit tests that exercise `customer_exception_handler` directly.

## Architecture and Conventions

### 1. Centralized handler (`customer_exception_handler`)

All unhandled exceptions flow through `customer_exception_handler`:

- It extracts `request_id` from `request.request_id` (set by middleware), redacts the request path via `redact_text`, and inspects the view class name.
- **Known file-processing errors** (`FileEditError`, `PreviewError`) are caught early and mapped to a stable user-facing message `"The file could not be processed. Check the file and try again."` with code `invalid_file` and HTTP 400. They are logged at `WARNING` level with event `file.processing_rejected`.
- If DRF's default `exception_handler` returns `None` (i.e., an unhandled exception), the handler logs at `ERROR` with event `api.exception` and returns a generic 500 response: message `"The request could not be completed. Please try again later."`, code `internal_error`.
- Any response with `status_code >= 500` is rewritten to the same safe 500 payload and logged at `ERROR` with event `api.exception`.
- Responses with `status_code >= 400` are logged at `WARNING` with event `api.rejected`.
- Every response gets `request_id` injected into `response.data` (if dict) and the `X-Request-ID` header.

### 2. Response envelope shape

`_safe_response` always returns a `JsonResponse` with the body `{"detail": ..., "code": ..., "request_id": ...}` and the `X-Request-ID` header. The `code` field is a stable machine-readable string (`invalid_file`, `internal_error`). This is the canonical client-facing contract.

### 3. Domain-specific exception types

- `PreviewError` (in `apps.orders.services.document_preview`) — raised when a docx/xlsx/pptx/txt/md/csv cannot be turned into a readable preview.
- `FileEditError` (in `apps.orders.services.file_edits`) — raised for unreadable PDFs, unknown actions, invalid page ranges, crop boxes too small, or unsupported operations (e.g. splitting images).
- `VerificationError` (in `apps.accounts.services`) — subclass of `ValueError`, raised for missing/expired/already-used verification tokens.

These are intentionally bare `Exception` subclasses (no extra fields). Their *meaning* is conveyed entirely by their type, which the central handler matches against.

### 4. Validation errors

Validation failures use standard Django/DRF mechanisms:
- `django.core.exceptions.ValidationError` in models and services (e.g. `catalogue/models.py`, `catalogue/services.py`).
- `rest_framework.serializers.ValidationError` in serializers (e.g. `accounts/serializers.py`), often wrapping a `DjangoValidationError` so field names are preserved.
- Custom validators in `catalogue/validators.py` raise `ValidationError` for cover-photo size/format/dimensions and `default_spec` schema checks.

These produce DRF's normal 400 JSON responses, which then pass through `customer_exception_handler` and get `request_id` appended.

### 5. Authentication / authorization errors

`apps/accounts/token_views.py` raises `rest_framework.exceptions.PermissionDenied` ("A trusted browser origin is required.", "Legacy bearer exchange is disabled.") and `InvalidToken` ("Refresh token is invalid or revoked.", etc.). These are handled by DRF's default handler and then normalized by `customer_exception_handler`.

### 6. Logging conventions

- `WARNING` for rejected requests (`api.rejected`) and file processing rejections (`file.processing_rejected`).
- `ERROR` for unhandled exceptions (`api.exception`) and any server error (`status_code >= 500`).
- Log extras include `event`, `path` (redacted), `method`, `exception_type`, `view`, `status_code`, and `request_id`.

## Conventions and Constraints

- **Every API response goes through `customer_exception_handler`** because it is registered as `REST_FRAMEWORK["EXCEPTION_HANDLER"]` in `print_service/settings.py`. This is enforced by DRF configuration, not by convention alone.
- **Client-facing messages must never leak internals.** The handler replaces all 5xx payloads with a fixed generic message and strips raw exception details from the response. Only the `code` field and `request_id` are exposed to clients.
- **`request_id` is attached to every response.** The handler injects it into both `response.data` and the `X-Request-ID` header; CORS exposes `X-Request-ID` via `CORS_EXPOSE_HEADERS` in settings.
- **Domain errors are expressed as typed exceptions**, not strings. New file-processing errors should subclass `Exception` and be added to the `isinstance(exc, (FileEditError, PreviewError))` check in `customer_exception_handler` to receive the dedicated `invalid_file` code and warning log.
- **Validation errors use `ValidationError` / `serializers.ValidationError`** rather than custom exception types, keeping them compatible with DRF's serializer/model validation pipeline.
- **No `try/except` around business logic in views** — views let exceptions bubble up to the handler. Catch blocks exist only where a specific exception needs to be translated (e.g. `accounts/serializers.py` catching `DjangoValidationError` to preserve field names).
- **Management commands use `CommandError`** (`django.core.management.base.CommandError`) for CLI failures, separate from API error handling.
- **No `panic`/`recover` equivalent** — Python has no panic/recover; the closest pattern is explicit `raise` of typed exceptions and letting the central handler catch them.