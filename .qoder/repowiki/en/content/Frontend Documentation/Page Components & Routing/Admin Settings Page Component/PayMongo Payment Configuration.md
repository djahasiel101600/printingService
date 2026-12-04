# PayMongo Payment Configuration

<cite>
**Referenced Files in This Document**
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [views.py](file://backend/apps/payments/views.py)
- [models.py](file://backend/apps/payments/models.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [AdminSettingsPage.tsx](file://frontend/src/pages/AdminSettingsPage.tsx)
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
This document explains the PayMongo payment configuration surface for the printing service. It covers:
- Mock mode versus live mode behavior.
- The admin connection test that validates PayMongo credentials and QR Ph capability.
- How shop payment settings are retrieved and updated, including the `allow_pay_on_pickup` option.
- Webhook signature verification and durable event processing.
- Error handling for failed tests and checkout failures.
- Guidance for transitioning from mock to live mode and security considerations for production.

## Project Structure
The PayMongo integration spans a small backend module and one admin frontend page:
- Backend client and API layer: `backend/apps/payments/paymongo.py`, `backend/apps/payments/views.py`.
- Persistent state and settings: `backend/apps/payments/models.py`.
- Webhook receipt and processing: `backend/apps/payments/webhook.py`.
- Admin UI for testing and toggles: `frontend/src/pages/AdminSettingsPage.tsx`.

```mermaid
graph TB
subgraph "Frontend"
Admin["AdminSettingsPage.tsx"]
end
subgraph "Backend Payments API"
Views["views.py<br/>Checkout / Settings / Test / Webhook"]
Client["paymongo.py<br/>PayMongoClient"]
Models["models.py<br/>PaymentSettings / Payment / WebhookEvent"]
Webhook["webhook.py<br/>receive_webhook / process_webhook_event"]
end
subgraph "External"
PayMongo["PayMongo API"]
end
Admin --> Views
Views --> Client
Client --> PayMongo
Views --> Models
Views --> Webhook
Webhook --> Models
```

**Diagram sources**
- [AdminSettingsPage.tsx:86-108](file://frontend/src/pages/AdminSettingsPage.tsx#L86-L108)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [models.py:169-188](file://backend/apps/payments/models.py#L169-L188)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)

**Section sources**
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [AdminSettingsPage.tsx:1-395](file://frontend/src/pages/AdminSettingsPage.tsx#L1-L395)

## Core Components
- PayMongoClient: HTTP wrapper around PayMongo’s Payment Intent and QR Ph flow. Supports an in-memory simulator when mock mode is enabled.
- PaymentSettingsView: Public read endpoint and admin-only write endpoint for `allow_pay_on_pickup`.
- PayMongoTestConnectionView: Admin endpoint that runs a three-step connection test mirroring real checkout.
- WebhookView: Signature-verified webhook receiver that persists events and enqueues processing.
- AdminSettingsPage: React page exposing mock-mode toggle, connection test, and pay-on-pickup switch.

Key responsibilities:
- Mock vs live routing inside the client.
- Credential validation through a real or simulated intent/method/attach sequence.
- Durable, idempotent webhook handling with signature checks.
- Shop-wide setting persistence and audit logging.

**Section sources**
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [models.py:169-188](file://backend/apps/payments/models.py#L169-L188)
- [AdminSettingsPage.tsx:86-108](file://frontend/src/pages/AdminSettingsPage.tsx#L86-L108)

## Architecture Overview
The configuration and testing path flows from the admin UI to the backend API, then into the PayMongo client and optionally the live gateway.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant API as "views.py"
participant Client as "paymongo.py"
participant Gateway as "PayMongo API"
Admin->>API : POST /admin/paymongo/test-connection/{mock_mode}
API->>Client : new PayMongoClient(mock_mode)
alt mock_mode = true
Client-->>API : Simulated intent / method / attach
else mock_mode = false
Client->>Gateway : Create intent, create method, attach
Gateway-->>Client : Real resources and QR image
end
API-->>Admin : {overall, mock_mode, tests}
```

**Diagram sources**
- [AdminSettingsPage.tsx:86-92](file://frontend/src/pages/AdminSettingsPage.tsx#L86-L92)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)

## Detailed Component Analysis

### PayMongoClient: Live vs Mock Behavior
The client centralizes all PayMongo calls and switches behavior based on mock mode:
- Authentication uses Basic auth with the configured secret key.
- In mock mode, every call returns deterministic fake IDs and a placeholder QR data URL.
- In live mode, it performs:
  - Create payment intent with QR Ph allowed.
  - Create QR Ph payment method with optional billing fields.
  - Attach payment method to obtain next_action and normalized QR image URL.
  - Refund creation and retrieval.

```mermaid
classDiagram
class PayMongoClient {
+bool mock_mode
+string secret_key
+create_payment_intent(amount, description, statement_descriptor) dict
+create_payment_method(amount, name, email, phone, expiry_seconds) dict
+attach_payment_method(intent_id, payment_method_id, client_key, return_url) dict
+create_refund(payment_id, amount, reason) dict
+retrieve_refund(refund_id) dict
-_request(method, path, payload) dict
-_auth_header() dict
-_normalise_qr_image(url) string
-_mock_qr(intent_id) string
}
```

**Diagram sources**
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)

Behavior highlights:
- Mock mode always succeeds and never touches the live gateway.
- Live mode sends only supported attributes; empty billing fields are omitted to avoid validation errors.
- QR image normalization ensures both data URLs and bare Base64 blobs render correctly.

**Section sources**
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)

### Connection Testing Endpoint
The admin connection test mirrors the customer checkout flow:
- Creates a payment intent.
- Creates a QR Ph payment method.
- Attaches the method and verifies a usable QR image.
- Returns per-test status and an overall result.

Mock mode is blocked in production unless explicitly permitted by environment configuration. When mock mode is requested in production, the endpoint rejects the request.

```mermaid
flowchart TD
Start(["POST /admin/paymongo/test-connection"]) --> CheckProd{"Production mode?"}
CheckProd --> |Yes and mock_mode=true| Reject["Return 403 mock_unavailable"]
CheckProd --> |No or mock_mode=false| Init["Create PayMongoClient"]
Init --> TestIntent["Test 1: create_payment_intent"]
TestIntent --> TestMethod["Test 2: create_payment_method"]
TestMethod --> Attach{"Both succeeded?"}
Attach --> |Yes| TestAttach["Test 3: attach_payment_method"]
Attach --> |No| SkipAttach["Mark attach skipped"]
TestAttach --> Summarize["Compute overall success"]
SkipAttach --> Summarize
Summarize --> End(["Return {overall, mock_mode, tests}"])
```

**Diagram sources**
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)

Error handling:
- Each step is wrapped in try/except so partial failures do not mask earlier results.
- Failures are logged server-side and surfaced as per-test codes without leaking raw provider text.

**Section sources**
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)

### Payment Settings Retrieval and Update
Shop payment options are stored in a singleton row and exposed via a public GET and admin-only PUT:
- GET returns `allow_pay_on_pickup` and `updated_at`.
- PUT accepts a boolean, validates it, persists changes, and logs activity.

The checkout serializer enforces that “pay upon pickup” is disabled at the shop level before allowing the pickup method.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant API as "PaymentSettingsView"
participant DB as "PaymentSettings"
Admin->>API : GET /payments/settings/
API->>DB : get_solo()
DB-->>API : allow_pay_on_pickup, updated_at
API-->>Admin : Settings object
Admin->>API : PUT /payments/settings/{allow_pay_on_pickup}
API->>API : Validate boolean
API->>DB : Save updated value
API-->>Admin : Updated settings
```

**Diagram sources**
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [models.py:169-188](file://backend/apps/payments/models.py#L169-L188)

Validation and audit:
- Non-boolean values return a 400 error and are recorded in the activity log.
- Successful updates record before/after values and timestamps.

**Section sources**
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [models.py:169-188](file://backend/apps/payments/models.py#L169-L188)

### Webhook Endpoint and Signature Verification
Webhooks are received, verified, persisted, and processed asynchronously:
- The endpoint requires a configured webhook secret and validates the signature header.
- Events are deduplicated by provider event ID or payload hash.
- Processing is queued and retried safely under duplicate delivery.

```mermaid
sequenceDiagram
participant PM as "PayMongo"
participant API as "WebhookView"
participant W as "webhook.receive_webhook"
participant Q as "Queue Worker"
participant L as "lifecycle.apply_payment_event"
PM->>API : POST webhook with signature
API->>API : Verify secret and signature
API->>W : receive_webhook(payload, raw_body)
W->>W : Persist and deduplicate
W-->>API : Event record
API-->>PM : 200 received
W->>Q : Enqueue process_webhook_event
Q->>L : Apply event (payment.paid / failed / qrph.expired)
L-->>Q : Status
Q->>W : Mark processed / ignored / failed
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

Security details:
- Missing secret returns 503 with a non-sensitive error.
- Invalid or expired signatures return 400.
- Payload conflicts raise a conflict response to prevent replay with different content.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

### Frontend Admin Controls
The admin page exposes:
- A PayMongo mock-mode toggle.
- A “Test PayMongo Connection” button that posts the current mock-mode flag.
- A “Allow Pay upon pickup” switch that reads and writes `/payments/settings/`.

The default is live mode for the connection test so that credential problems are detected rather than hidden by the simulator.

```mermaid
flowchart LR
Toggle["Toggle PayMongo Mock Mode"] --> Test["Test PayMongo Connection"]
Test --> Result["Display overall + per-test status"]
Switch["Switch Allow Pay upon Pickup"] --> Update["PUT /payments/settings/"]
Update --> Confirm["Show updated settings"]
```

**Diagram sources**
- [AdminSettingsPage.tsx:86-108](file://frontend/src/pages/AdminSettingsPage.tsx#L86-L108)
- [AdminSettingsPage.tsx:273-313](file://frontend/src/pages/AdminSettingsPage.tsx#L273-L313)
- [AdminSettingsPage.tsx:316-347](file://frontend/src/pages/AdminSettingsPage.tsx#L316-L347)

**Section sources**
- [AdminSettingsPage.tsx:86-108](file://frontend/src/pages/AdminSettingsPage.tsx#L86-L108)
- [AdminSettingsPage.tsx:273-313](file://frontend/src/pages/AdminSettingsPage.tsx#L273-L313)
- [AdminSettingsPage.tsx:316-347](file://frontend/src/pages/AdminSettingsPage.tsx#L316-L347)

## Dependency Analysis
- views.py depends on:
  - paymongo.PayMongoClient for gateway calls.
  - models.PaymentSettings for shop settings.
  - webhook.receive_webhook for durable event ingestion.
- paymongo.py depends on:
  - Django settings for mock mode, secret key, and frontend URL used during attach.
- webhook.py depends on:
  - lifecycle.apply_payment_event and refund handlers for business logic.
  - models.WebhookEvent for persistence and deduplication.

```mermaid
graph LR
Views["views.py"] --> Client["paymongo.py"]
Views --> Models["models.py"]
Views --> Webhook["webhook.py"]
Webhook --> Lifecycle["lifecycle.apply_payment_event"]
Webhook --> Models
Client --> Settings["Django settings"]
```

**Diagram sources**
- [views.py:27-31](file://backend/apps/payments/views.py#L27-L31)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [paymongo.py:21-23](file://backend/apps/payments/paymongo.py#L21-L23)
- [webhook.py:14-16](file://backend/apps/payments/webhook.py#L14-L16)

**Section sources**
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)

## Performance Considerations
- The connection test issues up to three gateway calls; keep retries minimal and rely on short timeouts.
- Webhook processing is asynchronous to avoid blocking the webhook receiver.
- Deduplication prevents duplicate mutations on repeated deliveries.
- QR image normalization avoids extra network requests by accepting already-renderable data URLs.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

Common issues and resolutions:
- Mock unavailable in production:
  - Cause: Requested mock mode while running in production.
  - Resolution: Disable mock mode or adjust environment configuration to permit simulation where appropriate.
- Connection test fails at intent creation:
  - Likely invalid secret key or account restrictions.
  - Action: Verify credentials and ensure QR Ph is enabled in the PayMongo dashboard.
- Connection test fails at payment method creation:
  - Often caused by unsupported attributes or missing billing fields.
  - Action: Ensure only supported fields are sent; omit empty email/phone.
- Connection test fails at attach:
  - The most common failure even when earlier steps pass.
  - Action: Confirm client_key and return_url are present and valid; verify QR image presence.
- Webhook rejected due to missing secret:
  - Configure PAYMONGO_WEBHOOK_SECRET.
- Webhook rejected due to invalid signature:
  - Verify timestamp tolerance and that the correct secret is used.
- Pay upon pickup disabled:
  - Update `/payments/settings/` to enable the option before customers can select it.

Operational tips:
- Always run the connection test in live mode once credentials are set to validate the full flow.
- Monitor webhook failures and duplicate events in logs and metrics.
- Use the admin UI to confirm settings changes took effect immediately.

**Section sources**
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)

## Conclusion
The PayMongo configuration surface provides a safe, auditable way to test and operate payments:
- Mock mode enables rapid development without touching real money.
- The connection test validates the complete QR Ph flow against live credentials.
- Shop settings are centrally managed and enforced at checkout time.
- Webhooks are secured, deduplicated, and processed reliably.
For production, prefer live mode testing after credentials are configured, keep webhook secrets secure, and monitor failures closely. Transitioning from mock to live should include a successful live connection test and confirmation that webhooks are signed and delivered to the configured endpoint.

[No sources needed since this section summarizes without analyzing specific files]