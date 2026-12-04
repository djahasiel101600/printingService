# PayMongo Integration

<cite>
**Referenced Files in This Document**
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [checkout.py](file://backend/apps/payments/checkout.py)
- [views.py](file://backend/apps/payments/views.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [services.py](file://backend/apps/payments/services.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [models.py](file://backend/apps/payments/models.py)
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
This document explains the PayMongo QR Ph payment integration used by the printing service. It covers the payment client implementation, API communication patterns, and the complete checkout flow from intent creation to QR code generation and payment status synchronization with PayMongo’s gateway. Practical guidance is provided for initiating payments, handling QR codes, managing lifecycle states, and troubleshooting failures with retry mechanisms.

## Project Structure
The PayMongo integration lives under the payments application and is composed of:
- A low-level HTTP client that talks to PayMongo.
- A transactional checkout service that creates intents, attaches payment methods, and returns a scannable QR image URL.
- Webhook ingestion and idempotent event processing.
- Lifecycle transitions that update local state and order status.
- Refund orchestration and reconciliation.
- REST endpoints for checkout, settings, webhook delivery, admin diagnostics, and sales reporting.

```mermaid
graph TB
subgraph "Payments App"
Client["PayMongoClient<br/>HTTP + Basic Auth"]
Checkout["Checkout Service<br/>Intent -> Method -> Attach"]
Webhook["Webhook Receiver<br/>Signature + Dedupe"]
Lifecycle["Lifecycle Transitions<br/>Paid / Failed / Expired"]
Refunds["Refund Orchestration<br/>Request + Reconcile"]
Models["Payment / Refund / SalesEntry"]
end
subgraph "External"
PayMongo["PayMongo API<br/>payment_intents / payment_methods / attach / refunds"]
end
Client --> PayMongo
Checkout --> Client
Webhook --> Lifecycle
Lifecycle --> Models
Refunds --> Client
Refunds --> Models
```

**Diagram sources**
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

**Section sources**
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [checkout.py:1-268](file://backend/apps/payments/checkout.py#L1-L268)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)

## Core Components
- PayMongoClient: Low-level HTTP client implementing Basic authentication, idempotency headers, error normalization, mock mode, and the three core API calls (create intent, create QR Ph payment method, attach).
- Checkout Service: Transactional, idempotent workflow that ensures one active QR Ph intent per order, reuses existing resources when safe, generates the QR image URL, and persists provider resource IDs for retries.
- Webhook Ingestion: Signature verification, payload deduplication, durable persistence, and asynchronous processing via a task queue.
- Lifecycle Engine: Atomic state transitions for paid, failed, and expired events; validates amounts, currencies, and identity fields; updates orders, sales ledger, and notifications.
- Refund Pipeline: Request, process, reconcile, and apply refund webhooks with exponential backoff and idempotency.
- Models: Payment, Refund, WebhookEvent, SalesEntry, and PaymentSettings define durable state, constraints, and append-only accounting.

**Section sources**
- [paymongo.py:30-182](file://backend/apps/payments/paymongo.py#L30-L182)
- [checkout.py:27-239](file://backend/apps/payments/checkout.py#L27-L239)
- [webhook.py:21-184](file://backend/apps/payments/webhook.py#L21-L184)
- [lifecycle.py:17-215](file://backend/apps/payments/lifecycle.py#L17-L215)
- [refunds.py:24-548](file://backend/apps/payments/refunds.py#L24-L548)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

## Architecture Overview
The system separates concerns into thin layers:
- API layer exposes checkout, settings, webhook, admin test, simulation, and sales endpoints.
- Service layer orchestrates transactions, locking, and provider calls.
- Provider layer abstracts PayMongo HTTP calls and errors.
- Persistence layer models durable state and enforces uniqueness constraints.

```mermaid
sequenceDiagram
participant Frontend as "Frontend"
participant API as "CheckoutView"
participant Svc as "Checkout Service"
participant PM as "PayMongoClient"
participant DB as "Database"
participant WM as "WebhookReceiver"
participant LC as "LifecycleEngine"
Frontend->>API : POST /api/checkout {order_id, method=qrph, payment_type}
API->>Svc : create_checkout(order, payment_type)
Svc->>DB : Lock Order + Payment row
Svc->>PM : create_payment_intent(amount, description)
PM-->>Svc : intent {id, amount, status}
Svc->>DB : Persist intent id + gateway_status
Svc->>PM : create_payment_method(type=qrph, billing)
PM-->>Svc : pm {id}
Svc->>PM : attach(intent_id, pm_id, client_key, return_url)
PM-->>Svc : next_action.image_url, expires_at
Svc->>DB : Save qr_image_url, expiry, raw_response
Svc-->>API : Payment object
API-->>Frontend : {qr_image_url, expires_at, status}
Note over PM,DB : PayMongo sends webhooks asynchronously
PM-->>WM : payment.paid / payment.failed / qrph.expired
WM->>LC : apply_payment_event(payment, type, resource)
LC->>DB : Update Payment / Order / SalesEntry
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)

## Detailed Component Analysis

### PayMongoClient
Implements the provider contract:
- Authentication via HTTP Basic using the secret key.
- Idempotency-Key header support for safe retries.
- Error normalization into a typed exception carrying status codes.
- Mock mode that simulates all steps including a placeholder QR data URL.
- Methods:
  - create_payment_intent: Creates a PHP QR Ph intent with allowed payment methods.
  - create_payment_method: Creates a QR Ph payment method without amount/currency.
  - attach_payment_method: Attaches the method to the intent and returns normalized QR image URL and expiry.
  - create_refund / retrieve_refund: Refund submission and polling.

```mermaid
classDiagram
class PayMongoError {
+status_code int|None
}
class PayMongoClient {
+mock_mode bool
+secret_key string
+idempotency_key string
+create_payment_intent(amount, description, statement_descriptor) dict
+create_payment_method(amount, name, email, phone, expiry_seconds) dict
+attach_payment_method(intent_id, payment_method_id, client_key, return_url) dict
+create_refund(payment_id, amount, reason) dict
+retrieve_refund(refund_id) dict
-_auth_header() dict
-_request(method, path, payload) dict
-_normalise_qr_image(url) str
-_mock_qr(intent_id) str
}
PayMongoClient --> PayMongoError : "raises"
```

**Diagram sources**
- [paymongo.py:30-182](file://backend/apps/payments/paymongo.py#L30-L182)

**Section sources**
- [paymongo.py:30-182](file://backend/apps/payments/paymongo.py#L30-L182)

### Checkout Flow and QR Code Generation
The checkout service guarantees:
- One active QR Ph intent per order.
- Durable persistence of provider resource IDs before calling the gateway.
- Safe reuse of an existing pending intent if its amount matches.
- Expiration handling for stale checkouts.
- Normalized QR image URL suitable for direct rendering.

```mermaid
flowchart TD
Start(["Start get_or_create_checkout_intent"]) --> Validate["Validate order state and amount"]
Validate --> AmountOK{"Amount > 0?"}
AmountOK -- No --> FailNothing["Raise 'Nothing to pay'"]
AmountOK -- Yes --> LockRows["Lock Order + Payment rows"]
LockRows --> FindActive["Find active PENDING QR intent"]
FindActive --> ActiveFound{"Active found and same amount?"}
ActiveFound -- Yes --> Reuse["Reuse existing intent"]
ActiveFound -- No --> CreateRow["Create Payment row with idempotency_key"]
CreateRow --> CallProvider["Call PayMongoClient"]
Reuse --> CallProvider
CallProvider --> IntentOK{"Intent created?"}
IntentOK -- No --> FailIntent["Raise PayMongoError"]
IntentOK -- Yes --> MethodOK{"Payment method created?"}
MethodOK -- No --> FailMethod["Raise PayMongoError"]
MethodOK -- Yes --> AttachOK{"Attach succeeded and QR present?"}
AttachOK -- No --> FailAttach["Raise PayMongoError"]
AttachOK -- Yes --> Persist["Persist QR URL, expiry, raw_response"]
Persist --> Transition["Transition order to AWAITING_PAYMENT"]
Transition --> Emit["Emit checkout.completed event"]
Emit --> End(["Return Payment"])
FailIntent --> LogFail["Record failure_code + emit checkout.failed"]
FailMethod --> LogFail
FailAttach --> LogFail
LogFail --> RaiseErr["Re-raise original exception"]
```

**Diagram sources**
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)

**Section sources**
- [checkout.py:27-239](file://backend/apps/payments/checkout.py#L27-L239)

### Webhook Ingestion and Idempotent Processing
Webhooks are:
- Verified against a configured secret with timestamp tolerance.
- Deduplicated by event ID or payload hash.
- Persisted before any mutation.
- Processed asynchronously with retry-friendly semantics.

```mermaid
sequenceDiagram
participant PM as "PayMongo"
participant API as "WebhookView"
participant WH as "webhook.receive_webhook"
participant TQ as "Task Queue"
participant PROC as "process_webhook_event"
participant LC as "apply_payment_event"
PM-->>API : POST /webhook {payload, signature}
API->>API : _signature_valid(body, signature, secret)
API->>WH : receive_webhook(payload, raw_body)
WH->>WH : parse_event + payload_hash
WH->>WH : get_or_create(WebhookEvent)
WH->>TQ : enqueue(process_webhook_event)
TQ->>PROC : process_webhook_event(event_id)
PROC->>LC : apply_payment_event(payment, type, resource)
LC-->>PROC : applied / ignored / duplicate
PROC-->>API : 200 {event_id, duplicate}
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:21-184](file://backend/apps/payments/webhook.py#L21-L184)

### Payment Lifecycle States
Local states and transitions:
- Pending -> Paid on payment.paid with validated amount and currency.
- Pending -> Failed on payment.failed.
- Pending -> Expired on qrph.expired.
- Paid -> Refunded when refunds complete.
- Late payments after order completion trigger automatic refund requests.

```mermaid
stateDiagram-v2
[*] --> Pending
Pending --> Paid : "payment.paid"
Pending --> Failed : "payment.failed"
Pending --> Expired : "qrph.expired"
Paid --> Refunded : "refund.succeeded"
Paid --> Paid : "duplicate payment.paid"
Failed --> Failed : "ignored"
Expired --> Expired : "ignored"
Refunded --> Refunded : "ignored"
```

**Diagram sources**
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)

**Section sources**
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)

### Refund Orchestration
Refunds are:
- Idempotent by request or idempotency key.
- Enqueued for asynchronous processing.
- Retried with exponential backoff on transient errors.
- Reconciled by polling the gateway when needed.
- Applied only on confirmed success, updating payment, order, and sales ledger.

```mermaid
flowchart TD
Req(["request_refund(payment, reason, amount)"]) --> Validate["Validate amount and active refunds"]
Validate --> Create["Create Refund row with idempotency_key"]
Create --> Enqueue["Enqueue process_refund"]
Enqueue --> Submit["Submit gateway refund"]
Submit --> GatewayStatus{"Gateway status"}
GatewayStatus --> |Succeeded| Complete["_complete_refund"]
GatewayStatus --> |Pending/Processing| Retry["Set next_retry_at"]
GatewayStatus --> |Failed/Canceled| Fail["Mark FAILED/CANCELED"]
GatewayStatus --> |Unknown| Unknown["Set UNKNOWN + retry"]
Complete --> Ledger["Update Payment/Order/SalesEntry"]
Retry --> Enqueue
Fail --> Audit["Audit failure"]
Unknown --> Audit
```

**Diagram sources**
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)

**Section sources**
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)

### API Endpoints and Usage Patterns
Key endpoints:
- Checkout: Accepts order_id, method (qrph or pickup), and payment_type (full/partial). Returns QR image URL, expiry, and status.
- Payment Settings: Public read, admin write for allowing pay upon pickup.
- Webhook: Receives signed events and returns event identity and duplicate flag.
- Admin Test Connection: Runs full intent -> method -> attach sequence to validate credentials and QR generation.
- Simulation: DEV-only endpoint to simulate payment.paid in mock mode.

Practical usage:
- Initiate a QR Ph checkout by calling the checkout endpoint with the order and payment type.
- Render the returned qr_image_url directly in an <img> tag.
- Poll or listen for webhooks to update UI state.
- Use the admin test connection endpoint to verify configuration before going live.

**Section sources**
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)

## Dependency Analysis
High-level dependencies:
- Views depend on services and the PayMongo client for checkout and diagnostics.
- Checkout depends on PayMongoClient and lifecycle/order services.
- Webhook depends on lifecycle and refund modules.
- Lifecycle depends on order services and notification utilities.
- Refunds depend on PayMongoClient and sales ledger.

```mermaid
graph LR
Views["views.py"] --> Services["services.py"]
Views --> Checkout["checkout.py"]
Views --> WebhookMod["webhook.py"]
Views --> PayMongo["paymongo.py"]
Checkout --> PayMongo
Checkout --> Lifecycle["lifecycle.py"]
WebhookMod --> Lifecycle
WebhookMod --> Refunds["refunds.py"]
Lifecycle --> Models["models.py"]
Refunds --> Models
Refunds --> PayMongo
```

**Diagram sources**
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [checkout.py:1-268](file://backend/apps/payments/checkout.py#L1-L268)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)

**Section sources**
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [checkout.py:1-268](file://backend/apps/payments/checkout.py#L1-L268)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)

## Performance Considerations
- Database locking: The checkout and lifecycle paths use select_for_update to serialize concurrent mutations on orders and payments.
- Idempotency: Provider calls include idempotency keys to prevent duplicate charges and refunds.
- Asynchronous processing: Webhooks and refunds are enqueued to avoid blocking HTTP responses.
- Exponential backoff: Refund processing retries transient failures with increasing delays.
- QR expiry: Checkouts compute and persist expiry timestamps; stale checkouts are marked expired rather than retried indefinitely.
- Minimal payloads: Payment method creation omits unsupported attributes to reduce validation overhead.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid or missing webhook signature: Ensure PAYMONGO_WEBHOOK_SECRET is configured and the signature header includes a recent timestamp.
- Duplicate webhook events: The system deduplicates by event ID or payload hash; expect duplicate flags in responses.
- QR image not rendering: The client normalizes bare Base64 blobs into data URLs; ensure the frontend renders the returned qr_image_url directly.
- Checkout rejected by gateway: The view maps provider errors to user-friendly codes; inspect server logs for detailed messages while avoiding exposing raw gateway text to clients.
- Unreachable PayMongo: Network timeouts map to temporary unavailability; retry with backoff on the client side.
- Stale QR codes: If the checkout expires, start a new checkout to generate a fresh QR.
- Refund failures: Check attempt_count, next_retry_at, and error_code on the Refund row; use reconciliation to poll the gateway.

Operational tips:
- Use the admin “Test Connection” endpoint to validate intent, payment method, and attach steps end-to-end.
- In development, use the simulation endpoint to drive payment.paid through the same lifecycle rules.
- Monitor observability events such as checkout.failed, webhook.rejected, webhook.processed, and refund.process_failed.

**Section sources**
- [views.py:108-142](file://backend/apps/payments/views.py#L108-L142)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)
- [paymongo.py:44-84](file://backend/apps/payments/paymongo.py#L44-L84)
- [checkout.py:43-51](file://backend/apps/payments/checkout.py#L43-L51)
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [refunds.py:356-415](file://backend/apps/payments/refunds.py#L356-L415)

## Conclusion
The PayMongo integration implements a robust, idempotent QR Ph checkout with durable state, clear lifecycle transitions, and resilient webhook processing. The client abstracts provider details, the checkout service guarantees consistency, and the lifecycle engine ensures accurate financial records. With comprehensive error handling, retries, and admin diagnostics, the system supports reliable production operations while remaining approachable for developers.

[No sources needed since this section summarizes without analyzing specific files]