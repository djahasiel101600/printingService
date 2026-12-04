# External Integrations

<cite>
**Referenced Files in This Document**
- [epson.py](file://backend/apps/printing/epson.py)
- [views.py](file://backend/apps/printing/views.py)
- [services.py](file://backend/apps/printing/services.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [openapi.spec](file://openapi.spec)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)

## Introduction
This document explains the external service integrations used by the printing service:
- Epson Connect API v2 for device authorization, capability discovery, print job submission, file upload, execution, cancellation, and status polling.
- PayMongo QR Ph payment integration for checkout creation, QR attachment, webhook handling, payment verification, and refund processing.

It covers configuration requirements, environment variables, error handling strategies, retry mechanisms, mock testing approaches, and production deployment considerations for both third-party dependencies.

## Project Structure
The relevant integration code is split across two Django apps:
- Printing app: Epson client, admin views, and durable job lifecycle services.
- Payments app: PayMongo client, checkout endpoints, webhook receiver, lifecycle transitions, and refund processing.

```mermaid
graph TB
subgraph "Printing App"
EPSON_CLIENT["EpsonClient<br/>auth, jobs, capabilities"]
PRINT_VIEWS["Admin Views<br/>auth flow, test, capabilities"]
PRINT_SERVICES["Durable Services<br/>create/upload/execute/poll/cancel"]
end
subgraph "Payments App"
PAYMONGO_CLIENT["PayMongoClient<br/>intent, method, attach, refund"]
PAYMENT_VIEWS["Checkout & Webhook Views"]
PAYMENT_LIFECYCLE["Lifecycle Transitions"]
REFUND_SERVICE["Refund Processing"]
end
OPENAPI["OpenAPI Spec<br/>Epson Connect v2 endpoints"]
OPENAPI --> EPSON_CLIENT
PRINT_VIEWS --> EPSON_CLIENT
PRINT_SERVICES --> EPSON_CLIENT
PAYMENT_VIEWS --> PAYMONGO_CLIENT
PAYMENT_LIFECYCLE --> PAYMONGO_CLIENT
REFUND_SERVICE --> PAYMONGO_CLIENT
```

**Diagram sources**
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [openapi.spec:846-2080](file://openapi.spec#L846-L2080)

**Section sources**
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [openapi.spec:846-2080](file://openapi.spec#L846-L2080)

## Core Components
- EpsonConnect client: OAuth/device token management, capability queries, job lifecycle, file upload, execution, cancellation, and status polling with robust retries and mock mode.
- Print job services: Durable state machine that creates, uploads, executes, polls, cancels, and reconciles print jobs with exponential backoff and lease-based concurrency control.
- PayMongo client: Payment intent creation, QR Ph payment method creation, QR attachment, refund creation/retrieval, and idempotency support.
- Payment webhook pipeline: Signature verification, durable event deduplication, idempotent application to payments, and refund event handling.
- Refund service: Idempotent refund requests, provider calls, reconciliation, and completion accounting.

**Section sources**
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)

## Architecture Overview
The system integrates two independent providers:
- Epson Connect v2: Device-scoped Bearer tokens plus an API key are required for every call. The client caches tokens, rotates refresh tokens, and supports a full mock mode.
- PayMongo: HTTP Basic authentication using a secret key; QR Ph workflow uses intents, payment methods, and attach to obtain a scannable QR image. Webhooks are signed and processed idempotently.

```mermaid
sequenceDiagram
participant Admin as "Shop Admin UI"
participant PrintViews as "Epson Admin Views"
participant Epson as "Epson Connect API v2"
participant Jobs as "Print Job Services"
Admin->>PrintViews : Start device authorization
PrintViews->>Epson : Application token (client credentials)
Epson-->>PrintViews : Application token
PrintViews->>Admin : Authorization URL + state
Admin->>Epson : User authorizes via browser
Epson-->>PrintViews : Authorization code
PrintViews->>Epson : Exchange code -> access + refresh tokens
Epson-->>PrintViews : Tokens persisted
Admin->>Jobs : Submit order for printing
Jobs->>Epson : Create job, upload file, execute, poll
Epson-->>Jobs : Status updates
Jobs-->>Admin : Order status reflects printer state
```

**Diagram sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)
- [services.py:854-1252](file://backend/apps/printing/services.py#L854-L1252)

## Detailed Component Analysis

### Epson Connect API v2 Integration
Responsibilities:
- Device authorization flow using the authorization-code grant.
- Capability discovery per print mode and default settings.
- Job creation, binary upload, execution, cancellation, and status polling.
- Token caching, rotation, and safe retry behavior.
- Mock mode for end-to-end testing without live credentials.

Key implementation points:
- Authorization URL generation and code exchange persist a rotating refresh token.
- Device and application tokens are cached with short TTLs and serialized refreshes.
- Upload requires explicit Content-Type and a strict `File=1.<ext>` query parameter.
- File validation sniffs magic bytes and transcodes unsupported images to JPEG.
- Execution may return transient errors; the service reconciles rather than resubmitting.
- Polling maps Epson statuses to internal states and aggregates order readiness.

```mermaid
classDiagram
class EpsonClient {
+redirect_uri() str
+get_authorization_url(state) str
+exchange_code(code) dict
+stored_refresh_token() str
+save_refresh_token(refresh_token) void
+get_device_token(force_refresh) str
+get_application_token(force_refresh) str
+get_device_info() dict
+get_capabilities(print_mode) dict
+get_default_settings() dict
+create_job(job_name, print_mode, print_settings) EpsonJobResult
+upload_file(upload_uri, file_name, content) void
+execute_job(job_id) void
+cancel_job(job_id) void
+get_job_status(job_id) EpsonJobStatus
}
class EpsonJobResult {
+job_id str
+upload_uri str
}
class EpsonJobStatus {
+status str
+job_name str
+total_pages int
+start_date str
+update_date str
}
EpsonClient --> EpsonJobResult : "returns"
EpsonClient --> EpsonJobStatus : "returns"
```

**Diagram sources**
- [epson.py:44-57](file://backend/apps/printing/epson.py#L44-L57)
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)

```mermaid
flowchart TD
Start(["Create Print Job"]) --> Create["POST /printing/jobs"]
Create --> Upload{"Upload Required?"}
Upload --> |Yes| Prepare["Sniff extension / transcode if needed"]
Prepare --> UploadBytes["POST uploadUri?File=1.ext"]
UploadBytes --> Execute["POST /printing/jobs/{id}/print"]
Upload --> |No| Execute
Execute --> Poll["GET /printing/jobs/{id}"]
Poll --> Completed{"Status completed?"}
Completed --> |Yes| Done(["Order Ready"])
Completed --> |No| Pending{"Pending/Processing?"}
Pending --> |Yes| Schedule["Schedule next poll"]
Schedule --> Poll
Pending --> |No| Error["Map error code and fail or reconcile"]
```

**Diagram sources**
- [epson.py:433-588](file://backend/apps/printing/epson.py#L433-L588)
- [services.py:854-1252](file://backend/apps/printing/services.py#L854-L1252)

Configuration and environment variables:
- EPSON_MOCK_MODE: Enable mock mode for development/testing.
- EPSON_API_BASE, EPSON_UPLOAD_BASE, EPSON_AUTH_BASE: Provider endpoints.
- EPSON_CLIENT_ID, EPSON_CLIENT_SECRET, EPSON_API_KEY: Credentials.
- EPSON_REDIRECT_URI: Explicit redirect URI; otherwise derived from FRONTEND_URL.
- EPSON_DEVICE_GRANT, EPSON_AUTH_CODE, EPSON_DEVICE_REFRESH_TOKEN: Alternate flows or bootstrap tokens.
- EPSON_PRINTER_NAME, EPSON_CAPABILITIES_CACHE_SECONDS, EPSON_POLL_INTERVAL_SECONDS, EPSON_RETRY_BASE_SECONDS, EPSON_RETRY_MAX_SECONDS, EPSON_JOB_LEASE_SECONDS, EPSON_STATUS_STALE_SECONDS, EPSON_UPLOAD_TIMEOUT_SECONDS, EPSON_TOKEN_LOCK_SECONDS, EPSON_MOCK_NAMESPACE, EPSON_MOCK_TTL_SECONDS: Operational tuning.

Error handling and retries:
- EpsonError wraps provider errors with bounded codes and status codes.
- _response_error sanitizes provider error strings.
- Token refresh on 401 with single retry.
- Exponential backoff with jitter for transient network/provider errors.
- Lease-based concurrency prevents duplicate work across workers.
- Reconciliation avoids double-submit when responses are lost.

Mock mode:
- EPSON_MOCK_MODE swaps in cache-backed job simulation.
- Capabilities, device info, token exchange, and job lifecycle are simulated.
- Useful for end-to-end tests without real credentials.

Production deployment considerations:
- Use RedisCache for distributed locks and token caching.
- Ensure EPSON_API_KEY is set; Epson requires it alongside Bearer tokens.
- Persist rotated refresh tokens securely; never mirror into plaintext caches.
- Tune timeouts and intervals according to printer responsiveness.

**Section sources**
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [openapi.spec:846-2080](file://openapi.spec#L846-L2080)

### PayMongo QR Ph Payment Integration
Responsibilities:
- Checkout creation: create intent, create QR Ph payment method, attach method to get QR image.
- Webhook handling: signature verification, durable deduplication, idempotent application.
- Payment verification: validate amounts, currency, intent identity, and avoid duplicates.
- Refund processing: idempotent request, provider call, reconciliation, and completion accounting.

Key implementation points:
- HTTP Basic auth with secret key; optional idempotency headers.
- QR image normalization ensures data URLs render correctly.
- Webhook payload hashing and event deduplication prevent double-processing.
- Lifecycle transitions lock rows and enforce business rules before mutating orders.
- Refunds use idempotency keys and reconcile unknown states safely.

```mermaid
sequenceDiagram
participant Client as "Customer Browser"
participant Checkout as "CheckoutView"
participant PM as "PayMongoClient"
participant Webhook as "WebhookView"
participant Lifecycle as "Payment Lifecycle"
Client->>Checkout : POST checkout(order_id, method=qrph)
Checkout->>PM : Create payment intent
PM-->>Checkout : Intent with client_key
Checkout->>PM : Create QR Ph payment method
PM-->>Checkout : Method ID
Checkout->>PM : Attach method -> QR image
PM-->>Checkout : QR image URL + expires_at
Checkout-->>Client : QR image, expiry, status
Note over PM : Later, PayMongo sends webhooks
PM-->>Webhook : payment.paid / payment.failed / qrph.expired
Webhook->>Lifecycle : apply_payment_event(payment, type, resource)
Lifecycle-->>Webhook : applied / ignored / duplicate
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [paymongo.py:94-182](file://backend/apps/payments/paymongo.py#L94-L182)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)

Configuration and environment variables:
- PAYMONGO_SECRET_KEY: Secret key for HTTP Basic auth.
- PAYMONGO_WEBHOOK_SECRET: Webhook signature verification secret.
- PAYMONGO_MOCK_MODE: Enable mock mode for demo/testing.
- PAYMONGO_SIMULATION_ENABLED: Allow simulating payment.paid in dev.
- FRONTEND_URL: Used for return_url and redirect targets.

Error handling and retries:
- PayMongoError wraps gateway failures with status codes.
- Checkout view surfaces provider errors as readable JSON responses.
- Webhook signature validation rejects invalid/expired signatures.
- Event deduplication prevents duplicate payments.
- Refund processing distinguishes transient vs definitive failures and schedules retries.

Mock mode:
- PAYMONGO_MOCK_MODE returns deterministic mock IDs and a placeholder QR image.
- SimulatePaymentView allows triggering payment.paid in dev environments.

Production deployment considerations:
- Always configure PAYMONGO_WEBHOOK_SECRET; otherwise webhooks are rejected.
- Validate signatures strictly and honor timestamp tolerance.
- Use idempotency keys for refunds to avoid duplicates.
- Monitor webhook failure counters and reconcile unknown refund states.

**Section sources**
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [views.py:56-369](file://backend/apps/payments/views.py#L56-L369)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)

## Dependency Analysis
External dependencies and their contracts:
- Epson Connect API v2: Requires Bearer device token and x-api-key. Endpoints include auth/token, devices/info, capability/{printMode}, capability/default, /printing/jobs, /data, /printing/jobs/{id}/print, /printing/jobs/{id}/cancel, and /printing/jobs/{id}.
- PayMongo API: Requires HTTP Basic with secret key. Endpoints include /payment_intents, /payment_methods, /payment_intents/{id}/attach, /refunds, and webhooks for payment and refund events.

```mermaid
graph LR
EPSON["Epson Connect API v2"]
PAYMONGO["PayMongo API"]
CLIENTS["EpsonClient / PayMongoClient"]
SERVICES["Print Services / Payment Lifecycle"]
CLIENTS --> EPSON
CLIENTS --> PAYMONGO
SERVICES --> CLIENTS
```

**Diagram sources**
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [openapi.spec:846-2080](file://openapi.spec#L846-L2080)

**Section sources**
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [openapi.spec:846-2080](file://openapi.spec#L846-L2080)

## Performance Considerations
- Epson token caching reduces auth overhead; keep TTLs below expiration with safety margins.
- Use RedisCache for distributed locks to serialize token refresh and coordination across workers.
- Exponential backoff with jitter prevents thundering herds during outages.
- Poll intervals should balance freshness against rate limits; tune EPSON_POLL_INTERVAL_SECONDS.
- Upload timeout should accommodate large files; tune EPSON_UPLOAD_TIMEOUT_SECONDS.
- PayMongo requests use short timeouts; surface transient errors gracefully and retry at higher layers.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Epson device not connected: Complete the authorization flow or set EPSON_MOCK_MODE=True.
- Invalid print data: Ensure files are PDF, JPG, or PNG; transcoding is attempted but not guaranteed.
- Printer unavailable: Network or provider outage; rely on retries and reconciliation.
- PayMongo checkout rejected: Check amount limits, method activation, and keys; logs contain provider details.
- Webhook signature invalid: Verify PAYMONGO_WEBHOOK_SECRET and timestamp tolerance.
- Duplicate webhook events: Deduplication is enforced; ignore duplicates safely.
- Refund amount mismatch: Ensure refund amount matches original payment and currency.

Operational checks:
- EpsonTestConnectionView validates application token, device token, device info, and capabilities.
- PayMongoTestConnectionView validates intent creation, payment method creation, and QR attachment.
- Use mock modes to simulate end-to-end flows without live credentials.

**Section sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [epson.py:172-185](file://backend/apps/printing/epson.py#L172-L185)
- [webhook.py:207-243](file://backend/apps/payments/webhook.py#L207-L243)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)

## Conclusion
The printing service integrates Epson Connect API v2 and PayMongo QR Ph through well-factored clients and durable workflows. Epson integration emphasizes secure device authorization, robust token management, careful file preparation, and resilient job lifecycle management. PayMongo integration focuses on secure checkout, reliable webhook processing, and audited refund accounting. Both integrations provide comprehensive mock modes, clear error signaling, and operational controls suitable for production deployments.

[No sources needed since this section summarizes without analyzing specific files]