# Integration Patterns

<cite>
**Referenced Files in This Document**
- [epson.py](file://backend/apps/printing/epson.py)
- [views.py](file://backend/apps/printing/views.py)
- [settings.py](file://backend/print_service/settings.py)
- [requirements.txt](file://backend/requirements.txt)
- [views.py](file://backend/apps/payments/views.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [notifications.py](file://backend/apps/orders/services/notifications.py)
- [test_notifications.py](file://backend/apps/orders/test_notifications.py)
- [SETUP.md](file://SETUP.md)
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
This document explains the integration patterns used by the printing service, focusing on:
- Epson Connect API client for printer communication with device authorization flow and retry mechanisms
- PayMongo payment gateway integration including webhook handling, idempotency, and error recovery
- Email notification integration using Django’s email framework with configurable backends and deduplication
- Internal service communication between Django apps through well-defined interfaces and shared utilities
- Error handling strategies for external API failures, retry behavior, and fallbacks
- Authentication patterns for external services including OAuth flows, token refresh, and credential management
- Testing strategies for external integrations using mock clients and test doubles

## Project Structure
The backend is a Django application composed of feature apps under `backend/apps`. The printing service integrates with:
- Epson Connect API v2 for device authentication, job creation, file upload, execution, and status polling
- PayMongo for QR Ph checkout, payment method attachment, and webhook processing
- Django’s email subsystem for order notifications and receipts
- Shared utilities across apps such as logging, metrics, throttling, pagination, and observability

```mermaid
graph TB
subgraph "Django Backend"
Printing["apps.printing<br/>Epson client + views"]
Payments["apps.payments<br/>PayMongo client + webhooks"]
Orders["apps.orders<br/>Order lifecycle + notifications"]
Common["shared utilities<br/>logging, metrics, throttling"]
end
subgraph "External Services"
Epson["Epson Connect API v2"]
PayMongo["PayMongo Gateway"]
SMTP["SMTP / Email Backend"]
end
Printing --> Epson
Payments --> PayMongo
Orders --> SMTP
Printing --> Common
Payments --> Common
Orders --> Common
```

**Diagram sources**
- [epson.py:188-405](file://backend/apps/printing/epson.py#L188-L405)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [notifications.py:108-147](file://backend/apps/orders/services/notifications.py#L108-L147)

**Section sources**
- [settings.py:40-81](file://backend/print_service/settings.py#L40-L81)
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)

## Core Components
- EpsonConnect client: HTTP wrapper implementing device authorization code flow, token caching, rotating refresh tokens, capability queries, job lifecycle, file upload, and safe error classification.
- PayMongo client and webhook handler: Checkout intent creation, payment method attachment, signature verification, idempotent event processing, and structured error responses.
- Notification pipeline: Order status change and receipt emails with deduplication keys and context enrichment.
- Shared infrastructure: Redis-backed cache and locks, Celery broker configuration, Prometheus metrics, and request-scoped observability.

**Section sources**
- [epson.py:35-57](file://backend/apps/printing/epson.py#L35-L57)
- [epson.py:188-405](file://backend/apps/printing/epson.py#L188-L405)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [notifications.py:108-147](file://backend/apps/orders/services/notifications.py#L108-L147)

## Architecture Overview
The system composes three primary integration surfaces:
- Epson Connect: Device authorization via OAuth code flow; access token cached with short TTL; refresh token persisted securely; automatic retry on 401; content-type validation and JPEG transcoding for unsupported images.
- PayMongo: Checkout creates intent, attaches QR Ph method, returns QR image URL; webhook verifies signature, enforces timestamp tolerance, and processes events idempotently.
- Notifications: Status changes and receipts are sent via Django’s email backend; deduplication prevents duplicate messages when the same transition is repeated.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant Printing as "Printing Views"
participant Epson as "Epson Connect API"
participant Cache as "Redis Cache"
Admin->>Printing : GET /epson/auth-url
Printing->>Epson : POST /auth/token (client_credentials)
Epson-->>Printing : Application token
Printing->>Epson : GET /auth/authorize (device scope)
Epson-->>Printing : Authorization URL
Printing-->>Admin : Authorization URL
Note over Printing,Epson : Device signs in, receives code
Printing->>Epson : POST /auth/token (authorization_code)
Epson-->>Printing : Access + Refresh tokens
Printing->>Cache : Store access token (TTL)
Printing->>Epson : Persist rotated refresh token
```

**Diagram sources**
- [views.py:94-128](file://backend/apps/printing/views.py#L94-L128)
- [epson.py:211-263](file://backend/apps/printing/epson.py#L211-L263)
- [epson.py:316-353](file://backend/apps/printing/epson.py#L316-L353)

## Detailed Component Analysis

### Epson Connect Integration
The Epson client implements:
- Device authorization code flow only (no password grant).
- Application token acquisition via client credentials for preflight checks.
- Token caching with distributed lock to serialize refresh redemption.
- Automatic retry on 401 by forcing token refresh once.
- File upload with strict Content-Type enforcement and JPEG transcoding for unsupported formats.
- Mock mode backed by Django cache/Redis for full lifecycle simulation.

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
+create_job(job_name, print_mode, print_settings) EpsonJobResult
+upload_file(upload_uri, file_name, content) void
+execute_job(job_id) void
+cancel_job(job_id) void
+get_job_status(job_id) EpsonJobStatus
}
class EpsonError {
+status_code int
+code string
}
class EpsonJobResult {
+job_id string
+upload_uri string
}
class EpsonJobStatus {
+status string
+job_name string
+total_pages int
+start_date string
+update_date string
}
EpsonClient --> EpsonError : "raises"
EpsonClient --> EpsonJobResult : "returns"
EpsonClient --> EpsonJobStatus : "returns"
```

**Diagram sources**
- [epson.py:35-57](file://backend/apps/printing/epson.py#L35-L57)
- [epson.py:188-405](file://backend/apps/printing/epson.py#L188-L405)

```mermaid
flowchart TD
Start(["Create Job"]) --> Prepare["Prepare payload<br/>sniff extension"]
Prepare --> Allowed{"Allowed type?"}
Allowed --> |Yes| Upload["POST uploadUri<br/>with Content-Type"]
Allowed --> |No| Transcode["Transcode to JPEG"]
Transcode --> Uploaded{"Transcoded?"}
Uploaded --> |Yes| Upload
Uploaded --> |No| Error["Raise EpsonError"]
Upload --> Execute["POST jobs/{id}/print"]
Execute --> Status["GET jobs/{id}"]
Status --> End(["Done"])
Error --> End
```

**Diagram sources**
- [epson.py:433-588](file://backend/apps/printing/epson.py#L433-L588)

Key behaviors:
- Token refresh serialization uses a cache-backed lock with a local-threaded fallback for development.
- On 401, the client forces a refresh and retries exactly once.
- File upload requires explicit Content-Type from an allowed set; WebP/GIF are transcoded to JPEG where possible.
- Mock mode simulates job lifecycle transitions and stores state in cache/Redis.

**Section sources**
- [epson.py:144-169](file://backend/apps/printing/epson.py#L144-L169)
- [epson.py:172-185](file://backend/apps/printing/epson.py#L172-L185)
- [epson.py:211-263](file://backend/apps/printing/epson.py#L211-L263)
- [epson.py:316-353](file://backend/apps/printing/epson.py#L316-L353)
- [epson.py:389-405](file://backend/apps/printing/epson.py#L389-L405)
- [epson.py:443-513](file://backend/apps/printing/epson.py#L443-L513)
- [epson.py:515-588](file://backend/apps/printing/epson.py#L515-L588)

### PayMongo Payment Gateway Integration
PayMongo integration covers:
- Checkout endpoint that creates a payment intent, attaches a QR Ph payment method, and returns a QR image URL.
- Webhook receiver that validates signatures, enforces timestamp tolerance, and processes events idempotently.
- Structured error mapping for gateway rejections versus transient network failures.
- Admin “Test Connection” endpoint that exercises intent, payment method, and attach steps.

```mermaid
sequenceDiagram
participant Client as "Frontend"
participant Checkout as "CheckoutView"
participant PayMongo as "PayMongo API"
participant Webhook as "WebhookView"
Client->>Checkout : POST /payments/checkout
Checkout->>PayMongo : Create Intent
PayMongo-->>Checkout : Intent
Checkout->>PayMongo : Create Payment Method (QR Ph)
PayMongo-->>Checkout : Method
Checkout->>PayMongo : Attach Method
PayMongo-->>Checkout : Attached with QR image
Checkout-->>Client : QR image URL + expires_at
PayMongo->>Webhook : payment.paid (signed)
Webhook->>Webhook : Verify signature + timestamp
Webhook->>Webhook : Process idempotently
Webhook-->>PayMongo : 200 OK
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)

Idempotency and error recovery:
- Webhook signature verification supports multiple digest keys and a configurable timestamp tolerance.
- Duplicate or conflicting payloads return a conflict response rather than reprocessing.
- Checkout errors distinguish provider rejection from connectivity issues, returning actionable codes and appropriate HTTP statuses.

Configuration and testing:
- Mock mode toggles simulator behavior; live tests require secret key and webhook secret.
- Admin “Test Connection” runs intent, method, and attach steps and reports per-step results.

**Section sources**
- [views.py:35-53](file://backend/apps/payments/views.py#L35-L53)
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [SETUP.md:510-550](file://SETUP.md#L510-L550)

### Email Service Integration
Notifications use Django’s email framework:
- Order status change and payment receipt emails are constructed with enriched context.
- Deduplication keys prevent duplicate sends when the same status is repeated.
- Recipient resolution supports signed-in users and guests with email contact.

```mermaid
flowchart TD
Event(["Order status change"]) --> Context["Build context<br/>amount, method, paid_at"]
Context --> Dedup{"Dedup key exists?"}
Dedup --> |Yes| Skip["Skip send"]
Dedup --> |No| Send["Send via configured backend"]
Send --> Log["Record history + metrics"]
Skip --> Log
```

**Diagram sources**
- [notifications.py:108-147](file://backend/apps/orders/services/notifications.py#L108-L147)

Behavioral guarantees:
- Repeating the current status does not resend emails.
- Draft status is never announced.
- Staff notes are included in both plain and HTML parts when present.

**Section sources**
- [notifications.py:108-147](file://backend/apps/orders/services/notifications.py#L108-L147)
- [test_notifications.py:181-209](file://backend/apps/orders/test_notifications.py#L181-L209)

### Internal Service Communication Patterns
Cross-app communication follows consistent patterns:
- Views call app-level services and serializers for business logic.
- Shared utilities provide logging, metrics, throttling, pagination, and observability.
- Permissions and access checks are enforced at view boundaries.

Examples:
- Checkout validates order ownership and guest access before creating a payment.
- Activity logging records admin actions with request IDs and change snapshots.
- Metrics counters increment on webhook failures.

**Section sources**
- [views.py:16-31](file://backend/apps/payments/views.py#L16-L31)
- [views.py:177-204](file://backend/apps/payments/views.py#L177-L204)

### Error Handling Strategies
- Epson: Safe error classification with bounded codes; 401 triggers one forced refresh and retry; invalid print data is surfaced with user-friendly guidance.
- PayMongo: Provider errors mapped to readable JSON with distinct codes; network timeouts and server errors return 503; unexpected exceptions return 502 without leaking internals.
- Webhooks: Missing secret or invalid signature rejected with counters and events; duplicate payloads return 409.

These patterns avoid bare 500s on critical paths and provide actionable diagnostics.

**Section sources**
- [epson.py:172-185](file://backend/apps/printing/epson.py#L172-L185)
- [epson.py:389-405](file://backend/apps/printing/epson.py#L389-L405)
- [epson.py:541-559](file://backend/apps/printing/epson.py#L541-L559)
- [views.py:108-142](file://backend/apps/payments/views.py#L108-L142)
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)

### Authentication Patterns for External Services
- Epson Connect:
  - Device authorization code flow only; no password grant.
  - Application token via client credentials for preflight checks.
  - Access token cached with TTL; refresh token persisted securely; rotation handled on each redemption.
  - Redirect URI must match registered value; defaults to frontend callback path.
- PayMongo:
  - Secret key and webhook secret configured via environment.
  - Signature verification supports multiple digest keys and timestamp tolerance.

**Section sources**
- [epson.py:211-263](file://backend/apps/printing/epson.py#L211-L263)
- [epson.py:284-314](file://backend/apps/printing/epson.py#L284-L314)
- [epson.py:316-353](file://backend/apps/printing/epson.py#L316-L353)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [SETUP.md:381-411](file://SETUP.md#L381-L411)

### Testing Strategies for External Integrations
- Epson mock mode:
  - Simulates tokens, capabilities, job lifecycle, and index storage in cache/Redis.
  - Tests verify grant selection, redirect URI, and error conditions.
- PayMongo:
  - Admin “Test Connection” exercises intent, method, and attach steps with per-step reporting.
  - Tests assert attach payload shape and QR image presence.
- Notifications:
  - Assertions ensure no duplicate emails on repeated status and inclusion of staff notes.

**Section sources**
- [epson.py:59-141](file://backend/apps/printing/epson.py#L59-L141)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [test_notifications.py:181-209](file://backend/apps/orders/test_notifications.py#L181-L209)

## Dependency Analysis
External dependencies include:
- HTTP client library for Epson and PayMongo calls
- Redis for cache, locks, and Celery broker/backend
- Cryptography for field encryption
- PDF/image libraries for preview and transcoding
- Prometheus client for metrics

```mermaid
graph LR
Req["requests"] --> Epson["EpsonClient"]
Req --> PayMongo["PayMongoClient"]
Redis["RedisCache / Broker"] --> Epson
Redis --> PayMongo
Crypto["cryptography"] --> Settings["Field Encryption"]
Pillow["Pillow"] --> Epson
Prometheus["prometheus-client"] --> Metrics["Metrics Counters"]
```

**Diagram sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [settings.py:195-216](file://backend/print_service/settings.py#L195-L216)

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [settings.py:195-216](file://backend/print_service/settings.py#L195-L216)

## Performance Considerations
- Token caching reduces auth overhead; TTL is computed from provider expiry with a safety margin.
- Distributed locks serialize token refresh across workers; local fallback ensures thread safety in development.
- Upload timeout is configurable to accommodate large files.
- Webhook signature verification is constant-time and bounded by timestamp tolerance.
- Metrics counters track webhook failures for observability.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Epson credentials rejected during preflight:
  - Verify API Key, Client ID, and Client Secret in the developer portal and update backend configuration.
- Invalid redirect URI:
  - Ensure EPSON_REDIRECT_URI matches the exact registered URI; default derives from FRONTEND_URL.
- No device refresh token:
  - Complete the device authorization flow in Admin -> API Settings or enable mock mode for simulation.
- PayMongo webhook signature mismatch:
  - Confirm PAYMONGO_WEBHOOK_SECRET and timestamp tolerance; check header format.
- Checkout unavailable:
  - Distinguish provider rejection from connectivity failure; retry after transient errors.

**Section sources**
- [views.py:94-128](file://backend/apps/printing/views.py#L94-L128)
- [epson.py:211-263](file://backend/apps/printing/epson.py#L211-L263)
- [epson.py:284-314](file://backend/apps/printing/epson.py#L284-L314)
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)
- [views.py:108-142](file://backend/apps/payments/views.py#L108-L142)

## Conclusion
The printing service integrates robustly with Epson Connect and PayMongo using:
- Strict OAuth flows and secure token management
- Caching, locking, and retry strategies for resilience
- Idempotent webhook processing with signature verification
- Clear error classification and user-facing diagnostics
- Configurable backends and deduplicated notifications
- Comprehensive testing via mock modes and connection tests

These patterns ensure reliability, security, and maintainability across external integrations.