---
kind: error_handling
name: Django/DRF Exception Handling and Customer-Safe Error Responses
category: error_handling
scope:
    - '**'
source_files:
    - backend/apps/common/exceptions.py
    - backend/print_service/settings.py
    - backend/print_service/middleware.py
    - backend/print_service/logging.py
    - backend/apps/accounts/services.py
    - backend/apps/accounts/token_views.py
    - backend/apps/catalogue/validators.py
    - backend/apps/orders/services/document_preview.py
    - backend/apps/orders/services/file_edits.py
    - backend/apps/orders/services/lifecycle.py
    - backend/apps/payments/paymongo.py
    - backend/apps/printing/epson.py
---

## System Overview

The backend is a Django + Django REST Framework (DRF) application. Error handling is centralized through a custom DRF `EXCEPTION_HANDLER` that wraps the default handler, sanitizes responses for clients, and emits structured logs with a per-request correlation ID. Middleware adds request-ID propagation and an extra catch-all path for exceptions that escape the DRF pipeline.

## Key Files

- `backend/print_service/settings.py` — registers `REST_FRAMEWORK.EXCEPTION_HANDLER = "apps.common.exceptions.customer_exception_handler"` (line 132).
- `backend/apps/common/exceptions.py` — defines `customer_exception_handler`, `_safe_response`, and special-cases `FileEditError` / `PreviewError`.
- `backend/print_service/middleware.py` — `RequestIdMiddleware` injects `request_id`, logs completed requests, and implements `process_exception` to return a uniform `{detail, code, request_id}` JSON body with status 500 for `/api/*` and `/webhook` paths.
- `backend/print_service/logging.py` — provides `redact_text` used to scrub sensitive URL fragments before logging.
- Per-domain error classes scattered under `apps/*/services.py` (see below).

## Architecture and Conventions

### Custom exception handler
`customer_exception_handler(exc, context)` in `apps/common/exceptions.py`:

1. Extracts `request`, `view`, and `path`; resolves `request.request_id` (set by middleware).
2. Special-cases `FileEditError` and `PreviewError`: logs a `warning` with event `file.processing_rejected` and returns a stable 400 response with body `{detail: "The file could not be processed. Check the file and try again.", code: "invalid_file", request_id}`.
3. Delegates everything else to DRF's built-in `exception_handler`. If it returns `None` (unhandled), logs an `error` with event `api.exception` and returns a stable 500 response `{detail: "The request could not be completed. Please try again later.", code: "internal_error", request_id}`.
4. For any response with `status_code >= 500`, re-logs as `api.exception` and replaces the body with the same stable 500 message/code.
5. For `status_code >= 400`, logs a `warning` with event `api.rejected`.
6. Appends `request_id` to `response.data` (when dict) and sets the `X-Request-ID` header on every response.

### Middleware-level fallback
`RequestIdMiddleware.process_exception` catches exceptions that bypass DRF entirely. It logs `http.exception` and, for paths starting with `/api/` or exactly `/webhook`, returns a uniform `{detail, code: "internal_error", request_id}` JSON with status 500; otherwise returns `None` to let Django render its default error page.

### Domain-specific sentinel errors
Business logic raises typed exceptions rather than bare strings. Observed patterns include:

| Module | Exception class | Base type | Purpose |
|---|---|---|---|
| `apps/accounts/services.py` | `VerificationError` | `ValueError` | Email verification token lifecycle |
| `apps/orders/services/__init__.py` | `DeletionBlocked` | `Exception` |
| `apps/orders/services/adjustments.py` | `AdjustmentRejected` | `ValueError` |
| `apps/orders/services/document_preview.py` | `PreviewError` | `Exception` (special-cased in handler) |
| `apps/orders/services/document_render.py` | `DocumentRenderError` | `Exception` |
| `apps/orders/services/file_edits.py` | `FileEditError` | `Exception` (special-cased in handler) |
| `apps/orders/services/lifecycle.py` | `TransitionRejected` | `ValueError` |
| `apps/orders/services/print_prep.py` | `PrintPreparationError` | `Exception` |
| `apps/orders/services/processing.py` | `ProcessingError` | `Exception` |
| `apps/orders/services/repricing.py` | `PricingLocked` | `ValueError` |
| `apps/orders/services/validation.py` | `UploadValidationError` | `Exception` |
| `apps/payments/checkout.py` | `OrderNotPayable` | `Exception` |
| `apps/payments/lifecycle.py` | `PaymentEventError` | `Exception` |
| `apps/payments/paymongo.py` | `PayMongoError` | `Exception` |
| `apps/payments/webhook.py` | `WebhookPayloadConflict` | `ValueError` |
| `apps/printing/epson.py` | `EpsonError` | `Exception` |
| `apps/printing/services.py` | `_LeaseLost`, `_CancellationRequested` | `Exception` (private) |
| `apps/promotions/services.py` | `PromotionError` | `ValueError` |

The convention is clear: business-rule violations raise `ValueError` subclasses (e.g. `VerificationError`, `AdjustmentRejected`, `TransitionRejected`, `PricingLocked`, `WebhookPayloadConflict`, `PromotionError`); I/O and processing failures raise plain `Exception` subclasses (`*Error`). Only `FileEditError` and `PreviewError` are wired into the central handler to produce a user-friendly 400 `invalid_file` response — other domain errors flow through DRF's default handler and become standard DRF error bodies.

### DRF validation and permission errors
Validation errors use DRF's `rest_framework.exceptions.ValidationError` (raised from `apps/catalogue/models.py`, `apps/catalogue/services.py`, `apps/catalogue/validators.py`). Permission errors use `rest_framework.exceptions.PermissionDenied` (used in `apps/accounts/token_views.py`). These are handled by DRF's default handler and then pass through `customer_exception_handler`, which appends `request_id` and logs them as `api.rejected`.

### Logging and observability
All error paths log structured events via the project logger:
- `file.processing_rejected` (warning)
- `api.exception` (error) — unhandled or server errors
- `api.rejected` (warning) — 4xx responses
- `http.exception` (middleware, logged via `log.exception`) 
- `http.request_completed` (info) — normal completion

Every log entry carries `event`, `method`, `path` (redacted), and `exception_type`; server errors additionally carry `status_code` and `view`.

### Frontend-facing contract
Successful and failed API responses share a consistent shape when produced by the handler:
```json
{"detail": "...", "code": "invalid_file|internal_error", "request_id": "..."}
```
Clients can rely on `code` distinguishing client vs. server errors, and `request_id` for tracing.

## Conventions and Constraints

- **Centralized handler**: All DRF exceptions funnel through `apps.common.exceptions.customer_exception_handler`, registered in `print_service/settings.py` under `REST_FRAMEWORK.EXCEPTION_HANDLER`.
- **Stable messages**: The handler never echoes raw exception messages to clients for 5xx or unhandled cases; it returns fixed text (`"The request could not be completed. Please try again later."`) with `code: "internal_error"`.
- **Request correlation**: Every response carries `X-Request-ID` and a `request_id` field in the JSON body; the ID comes from the `HTTP_X_REQUEST_ID` header (validated against `^[A-Za-z0-9._-]{1,128}$`) or a generated UUID.
- **Path redaction**: Sensitive URL fragments are passed through `redact_text` before being logged.
- **Domain error typing**: Business rule violations raise `ValueError` subclasses; I/O/processing failures raise `Exception` subclasses. Only `FileEditError` and `PreviewError` receive special-cased friendly 400 responses; all others follow DRF defaults.
- **Silent auditing**: In `apps/activitylog/services.py`, activity logging is wrapped in `try/except Exception` so audit failures cannot break requests.
- **Middleware fallback**: `RequestIdMiddleware.process_exception` guarantees a uniform JSON 500 for `/api/*` and `/webhook` even when exceptions escape DRF.