# Payments API

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/payments/views.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [checkout.py](file://backend/apps/payments/checkout.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [services.py](file://backend/apps/payments/services.py)
- [models.py](file://backend/apps/payments/models.py)
- [urls.py](file://backend/apps/payments/urls.py)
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
This document provides detailed API documentation for payment processing endpoints that integrate with PayMongo QR Ph payments. It covers:
- QR Ph payment initiation (checkout)
- Payment status checking and order state transitions
- Webhook handling for payment confirmations, failures, and expiry
- Refund processing and reconciliation
- Request/response schemas for checkout, webhook payloads, and refund operations
- PayMongo integration patterns, webhook signature verification, and error handling

The implementation is a Django REST application where the payment module exposes public and admin endpoints, interacts with PayMongo through an internal client, and persists durable records for auditability and idempotency.

## Project Structure
The payment subsystem lives under `backend/apps/payments` and is organized by responsibility:
- HTTP layer: views and URL routing
- Provider integration: PayMongo client
- Orchestration: checkout lifecycle, webhook parsing, and event application
- Persistence: models for payments, refunds, webhook events, sales ledger, and settings
- Utilities: services helpers and task wiring

```mermaid
graph TB
subgraph "HTTP Layer"
V1["CheckoutView"]
V2["WebhookView"]
V3["PaymentSettingsView"]
V4["PayMongoTestConnectionView"]
V5["SimulatePaymentView"]
V6["SalesDashboardView"]
V7["SalesEntryListView"]
end
subgraph "Orchestration"
C["checkout.get_or_create_checkout_intent"]
L["lifecycle.apply_payment_event"]
W["webhook.receive_webhook / process_webhook_event"]
R["refunds.request_refund / process_refund_now"]
S["services.* wrappers"]
end
subgraph "Provider"
PM["PayMongoClient"]
end
subgraph "Persistence"
M1["Payment"]
M2["Refund"]
M3["WebhookEvent"]
M4["SalesEntry"]
M5["PaymentSettings"]
end
V1 --> C
V2 --> W
V4 --> PM
V5 --> L
C --> PM
W --> L
W --> R
R --> PM
L --> M1
L --> M4
R --> M2
R --> M4
W --> M3
V3 --> M5
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [models.py:8-167](file://backend/apps/payments/models.py#L8-L167)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

**Section sources**
- [urls.py:1-29](file://backend/apps/payments/urls.py#L1-L29)
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)

## Core Components
- Checkout endpoint creates or reuses a QR Ph checkout intent, attaches a QR Ph payment method, and returns a scannable QR image URL plus expiration.
- Webhook endpoint verifies signatures, deduplicates events, and applies payment/refund events to local state.
- Refund endpoints request gateway refunds, reconcile provider status, and update financial records.
- Admin endpoints test PayMongo connectivity and simulate payment completion in mock mode.
- Sales dashboard reads an append-only ledger for accurate reporting even after deletions.

Key behaviors:
- Idempotent checkout via per-payment idempotency keys.
- Durable webhook persistence with payload hashing and conflict detection.
- Atomic lifecycle transitions with row-level locking.
- Clear error codes surfaced to clients without leaking provider internals.

**Section sources**
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [models.py:8-167](file://backend/apps/payments/models.py#L8-L167)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Architecture Overview
The payment flow consists of three main paths:
- Customer checkout: create intent -> create QR Ph payment method -> attach -> return QR image URL and metadata.
- Webhook processing: verify signature -> persist event -> apply payment/refund event -> update orders and sales ledger.
- Refund processing: request refund -> reconcile provider -> complete refund -> update payment and order balances.

```mermaid
sequenceDiagram
participant Client as "Client App"
participant API as "CheckoutView"
participant Checkout as "checkout.get_or_create_checkout_intent"
participant PM as "PayMongoClient"
participant DB as "Database"
Client->>API : POST /payments/checkout/ {order_id, method, payment_type}
API->>DB : Validate order & permissions
API->>Checkout : Create/reuse checkout intent
Checkout->>PM : Create payment intent
PM-->>Checkout : Intent {id, client_key, amount}
Checkout->>PM : Create payment method (QR Ph)
PM-->>Checkout : Method {id}
Checkout->>PM : Attach payment method
PM-->>Checkout : next_action.image_url, expires_at
Checkout->>DB : Persist Payment + QR URL + expiry
Checkout-->>API : Payment object
API-->>Client : 201 {method : "qrph", payment_id, amount_peso, qr_image_url, expires_at, status}
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)

## Detailed Component Analysis

### QR Ph Payment Initiation (Checkout)
- Endpoint: `POST /payments/checkout/`
- Purpose: Start a QR Ph checkout for an order, returning a scannable QR image URL and expiration.
- Input schema:
  - `order_id`: integer (required)
  - `method`: string, one of `qrph`, `pickup` (default `qrph`)
  - `payment_type`: string, one of `full`, `partial` (required when `method=qrph`)
  - `tracking_id`: string (optional, guest access)
  - `contact`: string (optional, guest access)
- Success response (201):
  - `method`: string (`qrph` or `pickup`)
  - `payment_id`: string (local payment ID)
  - `amount`: integer (centavos)
  - `amount_peso`: number (PHP)
  - `payment_type`: string
  - `qr_image_url`: string (data URL or HTTPS)
  - `expires_at`: string (ISO datetime)
  - `status`: string (local payment status)
  - `mock_mode`: boolean
- Error responses:
  - 409 `order_not_payable` when order is not payable or files still processing
  - 409 `files_processing` when order processing is not complete
  - 400 `checkout_rejected` when PayMongo rejects the request
  - 503 `payment_unavailable` when PayMongo is unreachable or times out
  - 502 `checkout_unavailable` for unexpected server errors

Implementation highlights:
- Validates order ownership or guest access.
- Enforces minimum partial payment percentage from pricing settings.
- Creates or reuses a durable Payment row with an idempotency key.
- Calls PayMongo to create intent, QR Ph payment method, and attach; normalizes QR image URL.
- Transitions order to awaiting payment on success.

```mermaid
flowchart TD
Start(["POST /payments/checkout/"]) --> Validate["Validate request<br/>and order eligibility"]
Validate --> |Not payable| Err409["Return 409 order_not_payable"]
Validate --> |Ready| BuildAmount["Compute amount (full/partial)"]
BuildAmount --> EnsureIntent["Ensure durable Payment row<br/>with idempotency key"]
EnsureIntent --> CreateIntent["Create PayMongo intent"]
CreateIntent --> CreateMethod["Create QR Ph payment method"]
CreateMethod --> Attach["Attach payment method"]
Attach --> QRValid{"QR image present?"}
QRValid --> |No| ErrFail["Set failure_code and raise"]
QRValid --> |Yes| Save["Persist QR URL + expiry"]
Save --> Transition["Transition order to AWAITING_PAYMENT"]
Transition --> Return201["Return 201 with QR details"]
ErrFail --> ReturnError["Return provider-aware error"]
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)

**Section sources**
- [views.py:35-53](file://backend/apps/payments/views.py#L35-L53)
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:27-51](file://backend/apps/payments/checkout.py#L27-L51)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)

### Webhook Handling for Payment Confirmations
- Endpoint: `POST /payments/webhook/`
- Purpose: Receive signed PayMongo webhooks for `payment.paid`, `payment.failed`, and `qrph.expired`.
- Security:
  - Requires `PAYMONGO_WEBHOOK_SECRET` configured.
  - Verifies signature header format `t=<unix>,te=<hmac>` (also supports legacy `v1`).
  - Rejects if timestamp is outside tolerance (default 300 seconds).
- Payload shape:
  - Top-level `data.id` used for deduplication.
  - `data.attributes.type` identifies event type.
  - `data.attributes.data.attributes` contains resource attributes.
- Response:
  - 200 with `detail`, `event_id`, and `duplicate` flag.
  - 400 `invalid_signature` for bad/missing signature.
  - 409 `webhook_event_conflict` if payload hash conflicts with stored event.
  - 503 `webhook_unavailable` if secret is missing.

Processing logic:
- Persists event with payload hash and provider event ID.
- Enqueues background worker to apply event.
- Applies payment events to Payment and Order, updates sales ledger, and notifies stakeholders.
- Handles failed/expired states without regressing paid/refunded.

```mermaid
sequenceDiagram
participant PM as "PayMongo"
participant API as "WebhookView"
participant WH as "webhook.receive_webhook"
participant PROC as "process_webhook_event"
participant LIFE as "apply_payment_event"
participant DB as "Database"
PM->>API : POST /payments/webhook/ (signed)
API->>API : Verify signature & timestamp
API->>WH : receive_webhook(payload, raw_body)
WH->>DB : get_or_create WebhookEvent (dedupe)
WH-->>API : event, created
API-->>PM : 200 {event_id, duplicate}
PROC->>DB : select_for_update(WebhookEvent)
PROC->>LIFE : apply_payment_event(payment, event_type, resource)
LIFE->>DB : Update Payment, Order, SalesEntry
LIFE-->>PROC : applied/duplicate/ignored
PROC->>DB : Mark event processed/ignored
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:35-52](file://backend/apps/payments/webhook.py#L35-L52)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

### Refund Processing
- Endpoints:
  - Internal orchestration via `services.refund_payment` and `services.refund_order`.
  - Background processing via `process_refund_now` and `reconcile_refund_now`.
- Purpose:
  - Request a refund against a PayMongo payment.
  - Reconcile provider status and complete refund locally.
  - Update Payment, Order, and SalesEntry consistently.
- Behavior:
  - Idempotent by idempotency key.
  - Supports partial refunds up to unrefunded balance.
  - Cash refunds are completed immediately; gateway refunds are queued.
  - Handles transient provider errors with retry scheduling.

```mermaid
flowchart TD
Req(["Request refund"]) --> Validate["Validate amount & remaining balance"]
Validate --> Create["Create Refund row (idempotent)"]
Create --> Method{"Cash or Gateway?"}
Method --> |Cash| Complete["Complete refund locally"]
Method --> |Gateway| Queue["Enqueue process_refund"]
Queue --> Submit["Submit gateway refund"]
Submit --> Status{"Provider status"}
Status --> |Succeeded| Complete
Status --> |Pending/Processing| Schedule["Schedule retry"]
Status --> |Failed/Canceled| Fail["Mark failed/canceled"]
Complete --> Update["Update Payment, Order, SalesEntry"]
Fail --> Update
```

**Diagram sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

**Section sources**
- [services.py:102-118](file://backend/apps/payments/services.py#L102-L118)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

### PayMongo Integration Patterns
- Authentication: HTTP Basic using secret key.
- Workflow:
  - Create payment intent with amount, currency PHP, and allowed method `qrph`.
  - Create QR Ph payment method with billing fields (name, email, phone) and optional expiry.
  - Attach payment method to intent to obtain QR image URL and expiry.
  - Handle webhooks for payment confirmation, failure, and expiry.
  - Create refunds for rejected/cancelled paid orders.
- Mock mode:
  - Simulates all steps without live keys, including a placeholder QR data URL.
  - Useful for development and testing.

```mermaid
classDiagram
class PayMongoClient {
+create_payment_intent(amount, description, statement_descriptor) dict
+create_payment_method(amount, name, email, phone, expiry_seconds) dict
+attach_payment_method(intent_id, payment_method_id, client_key, return_url) dict
+create_refund(payment_id, amount, reason) dict
+retrieve_refund(refund_id) dict
-_request(method, path, payload) dict
-_auth_header() dict
-_normalise_qr_image(url) str
}
```

**Diagram sources**
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)

**Section sources**
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)

### Payment Settings and Admin Tools
- Payment settings:
  - GET/PUT `/payments/settings/` toggles pay-on-pickup availability.
  - Public read, admin write.
- Connection test:
  - POST `/admin/paymongo/test-connection/` runs intent, payment method, and attach tests.
  - Returns pass/fail per step and overall result.
- Simulation:
  - POST `/payments/webhook/simulate/` (dev only) marks a payment paid using mock mode.

**Section sources**
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)
- [urls.py:1-29](file://backend/apps/payments/urls.py#L1-L29)

## Dependency Analysis
- Views depend on services and modules for orchestration.
- Checkout depends on PayMongo client and lifecycle transitions.
- Webhook depends on signature validation, event persistence, and lifecycle/refund processors.
- Refunds depend on PayMongo client and sales ledger recording.
- Models provide constraints ensuring one active QR Ph intent per order and unique gateway IDs.

```mermaid
graph LR
V["views.py"] --> S["services.py"]
V --> CH["checkout.py"]
V --> WH["webhook.py"]
V --> PM["paymongo.py"]
CH --> PM
WH --> LC["lifecycle.py"]
WH --> RF["refunds.py"]
RF --> PM
LC --> M["models.py"]
RF --> M
WH --> M
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [models.py:8-167](file://backend/apps/payments/models.py#L8-L167)

**Section sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [models.py:8-167](file://backend/apps/payments/models.py#L8-L167)

## Performance Considerations
- Use idempotency keys for checkout and refunds to avoid duplicate charges.
- Prefer backend polling or webhook-driven updates over frequent client polling.
- Keep QR image URLs short and rely on data URLs returned by the provider.
- Limit date ranges on sales queries (max 366 days) to prevent heavy scans.
- Leverage indexes on Payment and SalesEntry for fast lookups by status and occurred_at.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid signature:
  - Ensure `PAYMONGO_WEBHOOK_SECRET` is set and matches the value configured in PayMongo.
  - Check timestamp tolerance and header format.
- Payment unavailable:
  - Indicates network timeout, rate limit, or provider outage; retry later.
- Checkout rejected:
  - Provider rejected due to configuration or limits; check PayMongo logs and merchant activation.
- QR image missing:
  - Attach step did not return an image; use the connection test endpoint to validate the full flow.
- Duplicate webhook event:
  - System deduplicates by provider event ID and payload hash; expect `duplicate=true`.
- Refund amount mismatch:
  - Refund amount must match the unrefunded balance; adjust request accordingly.

Operational tips:
- Use `/admin/paymongo/test-connection/` to validate credentials and flow.
- In mock mode, use `/payments/webhook/simulate/` to advance payment state safely.
- Monitor metrics counters for webhook and refund failures.

**Section sources**
- [views.py:117-142](file://backend/apps/payments/views.py#L117-L142)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)

## Conclusion
The Payments API provides a robust, idempotent, and auditable integration with PayMongo for QR Ph payments. It enforces secure webhook handling, atomic lifecycle transitions, and consistent financial records. The included admin tools simplify troubleshooting and development, while clear error codes help clients handle failures gracefully.

[No sources needed since this section summarizes without analyzing specific files]