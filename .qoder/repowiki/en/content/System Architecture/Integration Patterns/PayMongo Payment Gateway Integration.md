# PayMongo Payment Gateway Integration

<cite>
**Referenced Files in This Document**
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [checkout.py](file://backend/apps/payments/checkout.py)
- [views.py](file://backend/apps/payments/views.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [services.py](file://backend/apps/payments/services.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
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

This document explains the PayMongo payment gateway integration used by the printing service, with a focus on QR Ph payments. It covers how a checkout request becomes a durable payment record, how a QR code is generated, how customer scans are tracked through webhooks, and how refunds, cancellations, partial payments, retries, and idempotency are handled.

The implementation separates concerns into:

- A low-level HTTP client for PayMongo.
- Transactional checkout logic that creates or reuses one active QR Ph intent per order.
- Webhook ingestion, signature verification, payload deduplication, and durable processing.
- Lifecycle transitions that validate provider events before mutating orders and money records.
- Refund orchestration with retry, reconciliation, and audit logging.
- Append-only financial ledgers so revenue remains traceable even when orders are deleted.

The documentation is written for both developers integrating the API and operators monitoring production payments.

## Project Structure

The payment feature lives under `backend/apps/payments`. The most relevant files are:

| File | Responsibility |
|---|---|
| `paymongo.py` | PayMongo HTTP client, authentication, mock mode, QR image normalization, refund helpers. |
| `checkout.py` | Idempotent checkout workflow, amount calculation, stale-intent expiration, QR generation. |
| `views.py` | REST endpoints for checkout, webhook reception, settings, connection testing, simulation, and sales dashboards. |
| `webhook.py` | Payload parsing, idempotent persistence, conflict detection, background processing dispatch. |
| `lifecycle.py` | Atomic payment state transitions, cash recording, late-payment handling, sales entry creation. |
| `refunds.py` | Refund requests, gateway submission, retry scheduling, completion, reconciliation, and ledger updates. |
| `tasks.py` | Celery tasks for webhook processing, refund processing, and periodic reconciliation. |
| `services.py` | Public orchestration wrappers and expiry normalization. |
| `models.py` | Payment, Refund, WebhookEvent, SalesEntry, and shop-wide settings. |

```mermaid
graph TB
Client["Frontend or Admin UI"]
CheckoutView["CheckoutView<br/>POST /api/payments/checkout"]
SettingsView["PaymentSettingsView"]
WebhookView["WebhookView<br/>POST /webhook"]
TestView["PayMongoTestConnectionView"]
SimulateView["SimulatePaymentView"]
Services["services.py"]
Checkout["checkout.py"]
ClientLayer["paymongo.py"]
Webhook["webhook.py"]
Lifecycle["lifecycle.py"]
Refunds["refunds.py"]
Tasks["tasks.py"]
Database["Django models<br/>Payment, Refund, WebhookEvent, SalesEntry"]
Client --> CheckoutView
Client --> SettingsView
Client --> TestView
Client --> SimulateView
CheckoutView --> Services
CheckoutView --> WebhookView
SettingsView --> Database
TestView --> ClientLayer
SimulateView --> Lifecycle
Services --> Checkout
Services --> Lifecycle
Services --> Refunds
Checkout --> ClientLayer
Checkout --> Database
WebhookView --> Webhook
Webhook --> Lifecycle
Webhook --> Refunds
Webhook --> Tasks
Tasks --> Lifecycle
Tasks --> Refunds
Lifecycle --> Database
Refunds --> ClientLayer
Refunds --> Database
```

**Diagram sources**
- [views.py:56-344](file://backend/apps/payments/views.py#L56-L344)
- [checkout.py:77-268](file://backend/apps/payments/checkout.py#L77-L268)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

**Section sources**
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [checkout.py:1-268](file://backend/apps/payments/checkout.py#L1-L268)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)

## Core Components

### PayMongo HTTP Client

`PayMongoClient` implements the provider contract used by checkout and refunds. It:

- Uses HTTP Basic authentication with the secret key as the username.
- Supports an optional `Idempotency-Key` header for repeat-safe provider calls.
- Normalizes invalid JSON responses and raises `PayMongoError` with the original status code.
- Provides mock-mode behavior for development without live keys.
- Normalizes `next_action.code.image_url`, accepting data URLs, HTTP URLs, or bare Base64 blobs.

Key methods include:

| Method | Purpose |
|---|---|
| `create_payment_intent` | Creates a PHP QR Ph intent with allowed payment method `qrph`. |
| `create_payment_method` | Creates a QR Ph payment method with billing details and optional expiry. |
| `attach_payment_method` | Attaches the payment method to the intent and returns the QR image URL and expiry. |
| `create_refund` | Requests a refund against a confirmed payment. |
| `retrieve_refund` | Queries an existing refund for reconciliation. |

The client deliberately omits empty `client_key` and `return_url` values because PayMongo rejects them. It also avoids sending `amount` or `currency` to the payment-method endpoint because QR Ph carries the amount on the intent.

**Section sources**
- [paymongo.py:30-182](file://backend/apps/payments/paymongo.py#L30-L182)

### Checkout Workflow

The checkout flow is implemented in `checkout.py` and exposed through `CheckoutView`. It supports two modes:

1. **QR Ph checkout**: Creates or reuses a durable payment row, generates a PayMongo intent, attaches a QR Ph payment method, and returns the QR image URL and expiry.
2. **Pay upon pickup**: Records the customer's choice and transitions the order if allowed by shop settings.

Important behaviors:

- Only orders in `DRAFT` or `AWAITING_PAYMENT` with `processing_status == "ready"` can start a checkout.
- Partial payments use the configured minimum percentage but never fall below 100 centavos.
- Active pending QR intents are superseded when the amount changes.
- Expired intents are marked `expired` instead of silently creating new payables.
- Provider failures are recorded as `failure_code` values and surfaced as user-readable error codes.
- Successful checkouts transition the order to `AWAITING_PAYMENT`.

```mermaid
flowchart TD
Start(["Checkout Request"]) --> Validate["Validate order, user access, and processing status"]
Validate --> Method{"Payment method"}
Method --> |Pickup| PickupCheck["Allow pay-on-pickup?"]
PickupCheck --> |No| PickupDisabled["Return disabled error"]
PickupCheck --> |Yes| RecordPickup["Record pickup selection and transition order"]
Method --> |QR Ph| Amount["Compute full or partial amount"]
Amount --> Zero{"Amount greater than zero?"}
Zero --> |No| NothingToPay["Raise nothing-to-pay error"]
Zero --> |Yes| LockOrder["Lock order and expire stale intents"]
LockOrder --> ReuseIntent{"Active reusable intent exists?"}
ReuseIntent --> |Yes| Reuse["Reuse existing payment row"]
ReuseIntent --> |No| CreateRow["Create durable Payment row with idempotency key"]
CreateRow --> Intent["Create PayMongo payment intent"]
Reuse --> Intent
Intent --> MethodStep["Create QR Ph payment method"]
MethodStep --> Attach["Attach payment method and obtain QR image"]
Attach --> Save["Persist QR image, expiry, gateway status, and raw response"]
Save --> Transition["Transition order to AWAITING_PAYMENT"]
Transition --> Return(["Return QR image URL and expiry"])
RecordPickup --> ReturnPickup(["Return pickup confirmation"])
```

**Diagram sources**
- [checkout.py:77-268](file://backend/apps/payments/checkout.py#L77-L268)
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)

**Section sources**
- [checkout.py:23-268](file://backend/apps/payments/checkout.py#L23-L268)
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)

### Webhook Ingestion and Signature Verification

`WebhookView` receives PayMongo events and performs three security steps before any business logic runs:

1. Rejects requests when `PAYMONGO_WEBHOOK_SECRET` is missing.
2. Verifies the `Paymongo-Signature` header using timestamp tolerance and HMAC-SHA256.
3. Persists and deduplicates the event before enqueuing it for processing.

Signature validation accepts multiple digest keys, including `v1`, `te`, and `li`, and compares timestamps against a configurable tolerance. Invalid signatures return `400` with `invalid_signature`. Missing secrets return `503` with `webhook_unavailable`.

Payload conflicts occur when the same provider event ID arrives with a different signed body. That case returns `409` with `webhook_event_conflict`.

```mermaid
sequenceDiagram
participant Provider as "PayMongo"
participant View as "WebhookView"
participant Verify as "_signature_valid"
participant Store as "webhook.receive_webhook"
participant Queue as "Celery task"
participant Worker as "process_webhook_event"
Provider->>View : POST webhook with signature and payload
View->>Verify : Validate timestamp and HMAC
Verify-->>View : True or False
alt Invalid signature
View-->>Provider : 400 invalid_signature
else Valid signature
View->>Store : Persist and deduplicate payload
Store-->>View : Event and duplicate flag
View->>Queue : Enqueue event_id
View-->>Provider : 200 received
Queue->>Worker : process_webhook_event(event_id)
Worker->>Worker : Apply lifecycle or refund event
Worker-->>Queue : Processed, ignored, or failed
end
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:21-97](file://backend/apps/payments/webhook.py#L21-L97)

### Payment Lifecycle Transitions

`lifecycle.apply_payment_event` is the authoritative place where provider events become local state. It validates amounts, currency, intent identity, and duplicate gateway IDs before transitioning a payment.

Supported events:

| Event | Local Effect |
|---|---|
| `payment.paid` | Marks payment paid, updates order balance, transitions order to `PENDING_REVIEW`, records sales entry, and may request a refund for unexpected late payments. |
| `payment.failed` | Marks payment failed and sets failure code. |
| `qrph.expired` | Marks payment expired and sets checkout-expired failure code. |

Late payments are detected when a payment has been superseded, the order is already cancelled, or the order chose pay-upon-pickup. In those cases, the system records the late payment, keeps the order unchanged, and automatically requests a refund.

Cash payments use the same lifecycle path through `record_cash_payment`, which is idempotent by `idempotency_key`.

```mermaid
stateDiagram-v2
[*] --> Pending
Pending --> Paid : "payment.paid"
Pending --> Failed : "payment.failed"
Pending --> Expired : "qrph.expired"
Paid --> Refunded : "refund.succeeded"
Paid --> Paid : "duplicate payment.paid"
Failed --> Failed : "ignored after paid"
Expired --> Expired : "ignored after paid"
Refunded --> Refunded : "ignored after refunded"
```

**Diagram sources**
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [models.py:8-62](file://backend/apps/payments/models.py#L8-L62)

**Section sources**
- [lifecycle.py:17-215](file://backend/apps/payments/lifecycle.py#L17-L215)
- [models.py:8-62](file://backend/apps/payments/models.py#L8-L62)

### Refund Orchestration

Refunds are modeled separately from payments. A `Refund` tracks amount, reason, gateway reference, attempt count, retry schedule, and outcome. Refunds can be:

- Full or partial.
- Gateway-backed or cash-backed.
- Retried with exponential backoff for transient failures.
- Reconciled against PayMongo when the gateway reference already exists.

The refund flow includes:

1. Validation of remaining balance and active refund state.
2. Creation or reuse of a refund row with a unique idempotency key.
3. Asynchronous gateway submission.
4. Status mapping for succeeded, pending, processing, failed, canceled, and unknown outcomes.
5. Completion only after confirmed success.
6. Ledger update through `SalesEntry.record_refund`.

```mermaid
flowchart TD
Request["Refund request"] --> Validate["Validate payment, amount, and active refunds"]
Validate --> Key{"Idempotency key provided?"}
Key --> |Yes| Reuse["Reuse existing refund if compatible"]
Key --> |No| Create["Create Refund row"]
Create --> Dispatch["Enqueue refund task"]
Reuse --> Dispatch
Dispatch --> Gateway["Call PayMongo create_refund"]
Gateway --> Result{"Gateway result"}
Result --> |Succeeded| Complete["_complete_refund"]
Result --> |Pending or Processing| Schedule["Set next_retry_at"]
Result --> |Transient error| Backoff["Mark REQUESTED with retry delay"]
Result --> |Rejected| Fail["Mark FAILED or CANCELED"]
Complete --> Ledger["Update payment, order, and sales ledger"]
Schedule --> Reconcile["Reconcile later"]
Backoff --> Reconcile
Fail --> Audit["Audit failure"]
```

**Diagram sources**
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [tasks.py:35-105](file://backend/apps/payments/tasks.py#L35-L105)

**Section sources**
- [refunds.py:24-548](file://backend/apps/payments/refunds.py#L24-L548)
- [tasks.py:35-105](file://backend/apps/payments/tasks.py#L35-L105)

## Architecture Overview

The architecture follows a layered pattern:

- **API layer**: Django REST views handle input validation, authorization, throttling, and user-facing errors.
- **Service layer**: `services.py` exposes stable wrappers for checkout, pickup selection, manual payment, payment marking, and refunds.
- **Domain layer**: `checkout.py`, `lifecycle.py`, and `refunds.py` enforce business rules, transactional integrity, and idempotency.
- **Integration layer**: `paymongo.py` communicates with PayMongo and provides mock behavior.
- **Persistence layer**: `models.py` defines durable rows for payments, refunds, webhook events, and append-only sales entries.
- **Background layer**: `tasks.py` queues webhook processing, refund processing, and reconciliation jobs.

```mermaid
graph LR
API["REST Views"]
Service["Orchestration Services"]
Domain["Checkout, Lifecycle, Refunds"]
Provider["PayMongoClient"]
Queue["Celery Tasks"]
Storage["Database Models"]
API --> Service
API --> Queue
Service --> Domain
Domain --> Provider
Domain --> Storage
Queue --> Domain
Queue --> Storage
```

**Diagram sources**
- [views.py:56-344](file://backend/apps/payments/views.py#L56-L344)
- [services.py:59-119](file://backend/apps/payments/services.py#L59-L119)
- [checkout.py:77-268](file://backend/apps/payments/checkout.py#L77-L268)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

## Detailed Component Analysis

### QR Ph Payment Flow

The QR Ph flow begins at `CheckoutView.post`. It validates the request, checks order eligibility, selects the payment method, and delegates to `services.create_checkout`. For QR Ph, this calls `get_or_create_checkout_intent`, which:

1. Locks the order.
2. Computes the amount.
3. Expires stale pending QR intents.
4. Reuses or creates a durable payment row.
5. Calls PayMongo to create an intent, create a QR Ph payment method, and attach the method.
6. Stores the QR image URL, expiry, gateway status, and raw provider response.
7. Transitions the order to `AWAITING_PAYMENT`.

The frontend receives `qr_image_url`, `expires_at`, `amount`, `payment_type`, and `mock_mode`.

```mermaid
sequenceDiagram
participant Frontend as "Frontend"
participant Checkout as "CheckoutView"
participant Service as "services.create_checkout"
participant Intent as "get_or_create_checkout_intent"
participant Client as "PayMongoClient"
participant DB as "Payment row"
Frontend->>Checkout : POST checkout with order_id and payment_type
Checkout->>Service : Create checkout
Service->>Intent : Get or create checkout intent
Intent->>DB : Lock order and persist payment row
Intent->>Client : Create payment intent
Client-->>Intent : Intent ID and status
Intent->>Client : Create QR Ph payment method
Client-->>Intent : Payment method ID
Intent->>Client : Attach payment method
Client-->>Intent : QR image URL and expires_at
Intent->>DB : Save QR image, expiry, gateway status
Intent-->>Service : Payment object
Service-->>Checkout : Payment object
Checkout-->>Frontend : QR image URL, expiry, and status
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [services.py:59-63](file://backend/apps/payments/services.py#L59-L63)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)

**Section sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)

### Webhook Handling and Idempotency

Webhook handling is split between synchronous ingestion and asynchronous processing.

Ingestion:

- Validates the webhook secret.
- Verifies the signature.
- Parses the event.
- Persists the event with a unique provider event ID or payload hash.
- Detects payload conflicts.
- Enqueues processing.

Processing:

- Loads the event under row lock.
- Skips already processed or ignored events.
- Routes refund events to `apply_refund_event`.
- Routes payment events to `apply_payment_event`.
- Records attempts, errors, and metrics.

Idempotency is enforced at three levels:

1. Unique provider event ID or payload hash.
2. Duplicate payment or refund state checks.
3. Unique gateway payment and refund references.

```mermaid
flowchart TD
Receive["Receive webhook"] --> Secret{"Secret configured?"}
Secret --> |No| RejectMissing["Reject with webhook_unavailable"]
Secret --> |Yes| Sign{"Signature valid?"}
Sign --> |No| RejectSign["Reject with invalid_signature"]
Sign --> |Yes| Parse["Parse event and compute payload hash"]
Parse --> Persist["Persist WebhookEvent"]
Persist --> Conflict{"Same event ID with different payload?"}
Conflict --> |Yes| RejectConflict["Reject with webhook_event_conflict"]
Conflict --> |No| Enqueue["Enqueue worker"]
Enqueue --> Load["Load event under lock"]
Load --> Type{"Event type"}
Type --> |Refund| RefundApply["apply_refund_event"]
Type --> |Payment| PaymentApply["apply_payment_event"]
Type --> |Other| Ignore["Mark ignored"]
RefundApply --> Done["Mark processed or failed"]
PaymentApply --> Done
Ignore --> Done
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:21-184](file://backend/apps/payments/webhook.py#L21-L184)

### Error Recovery and Retry Strategy

The system distinguishes between transient and terminal errors.

For checkout:

- Network timeouts, rate limits, and server errors map to `payment_unavailable`.
- Provider validation errors map to `checkout_rejected`.
- Unknown exceptions map to `checkout_unavailable`.
- Provider failures are stored as `failure_code` so the same checkout can be retried safely.

For webhooks:

- Enqueue failures are logged and reconciled by `reconcile_webhooks`.
- Task failures increment counters and emit observability events.
- Events remain in `RECEIVED` or `PROCESSING` until successfully processed or explicitly ignored.

For refunds:

- Transient network or provider errors set `REQUESTED` with an exponential backoff.
- Non-transient errors mark `FAILED` or `CANCELED`.
- Reconciliation queries PayMongo when a gateway refund ID exists.
- Unknown statuses are retried with a fixed interval.

```mermaid
flowchart TD
Failure["External failure"] --> Classify{"Transient?"}
Classify --> |Yes| Retry["Retry with backoff"]
Classify --> |No| Terminal["Mark terminal state"]
Retry --> Queue["Queue or schedule retry"]
Queue --> Reconcile["Periodic reconciliation"]
Reconcile --> Success["Eventually succeed"]
Terminal --> Audit["Audit and expose error_code"]
```

**Diagram sources**
- [checkout.py:43-51](file://backend/apps/payments/checkout.py#L43-L51)
- [views.py:117-142](file://backend/apps/payments/views.py#L117-L142)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)

**Section sources**
- [checkout.py:43-51](file://backend/apps/payments/checkout.py#L43-L51)
- [views.py:117-142](file://backend/apps/payments/views.py#L117-L142)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)

### Security Considerations

Security controls are applied at several layers:

| Concern | Implementation |
|---|---|
| Webhook origin | HMAC-SHA256 signature verified against `PAYMONGO_WEBHOOK_SECRET`. |
| Timestamp replay | Configurable tolerance window rejects stale signatures. |
| Payload tampering | Payload hash is persisted; conflicting payloads raise `WebhookPayloadConflict`. |
| Sensitive keys | Secret key is read from settings and used only for HTTP Basic authentication. |
| Provider errors | Raw gateway text is logged server-side but not returned to clients. |
| Access control | Checkout is public but order ownership is validated; admin endpoints require authentication and shop-admin permission. |
| Financial records | `SalesEntry` is append-only and survives order deletion. |

The `_signature_valid` helper parses comma-separated key-value pairs, extracts the timestamp, computes the expected digest, and compares it using constant-time comparison.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:48-97](file://backend/apps/payments/webhook.py#L48-L97)
- [paymongo.py:60-84](file://backend/apps/payments/paymongo.py#L60-L84)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### Testing Strategies

The repository includes test utilities and endpoints designed for safe testing:

- `ScriptedPayMongoClient` in shared testing utilities allows scripted provider behavior.
- `PayMongoTestConnectionView` exercises intent creation, payment method creation, and attachment.
- `SimulatePaymentView` simulates `payment.paid` in mock mode without touching live PayMongo.
- Tests patch `PayMongoClient._request` to assert exact API payloads and paths.
- Mock mode returns deterministic intent IDs, payment method IDs, and placeholder QR images.

Recommended testing approach:

1. Run tests with `PAYMONGO_MOCK_MODE=True`.
2. Use the connection test endpoint to verify credentials or mock behavior.
3. Use the simulate endpoint to advance a payment to paid.
4. Assert order status, payment status, sales entries, and notifications.
5. Verify that duplicate webhooks do not double-charge.
6. Verify that expired checkouts cannot be reused.

**Section sources**
- [views.py:246-344](file://backend/apps/payments/views.py#L246-L344)
- [tests.py:36-150](file://backend/apps/payments/tests.py#L36-L150)
- [paymongo.py:86-91](file://backend/apps/payments/paymongo.py#L86-L91)

## Dependency Analysis

The payment module depends on order state, pricing configuration, activity logging, metrics, observability, and external PayMongo services.

```mermaid
graph TB
Payments["payments app"]
Orders["orders.models.Order"]
Pricing["pricing.models.PricingSettings"]
Activity["activitylog.services.log_activity"]
Metrics["common.metrics.increment_counter"]
Observability["common.observability.emit_event"]
PayMongo["PayMongo HTTP API"]
Celery["Celery broker"]
Payments --> Orders
Payments --> Pricing
Payments --> Activity
Payments --> Metrics
Payments --> Observability
Payments --> PayMongo
Payments --> Celery
```

**Diagram sources**
- [checkout.py:1-268](file://backend/apps/payments/checkout.py#L1-L268)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)

Key dependency characteristics:

- **Low coupling within the app**: `services.py` wraps domain functions, keeping views thin.
- **High cohesion around payment state**: `lifecycle.py` centralizes transitions.
- **Clear external boundary**: `paymongo.py` isolates HTTP calls and mock behavior.
- **Reliable background work**: `tasks.py` uses bounded retries and reconciliation.
- **Auditable finances**: `SalesEntry` decouples accounting from deletable entities.

Potential risks:

- Direct imports from `apps.orders` and `apps.common` create cross-app dependencies.
- Background tasks depend on a working Celery broker; enqueue failures are logged but require reconciliation.
- Webhook processing assumes PayMongo event shapes; malformed payloads should be rejected rather than mutated.

**Section sources**
- [checkout.py:1-268](file://backend/apps/payments/checkout.py#L1-L268)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)

## Performance Considerations

The implementation favors durability over speed in critical paths:

- Order and payment rows are locked with `select_for_update` during checkout and lifecycle transitions.
- Provider resource IDs are saved immediately after each step so partial progress can be retried.
- Webhook processing is offloaded to Celery to keep webhook responses fast.
- Expiry normalization degrades gracefully when PayMongo returns unexpected formats.
- Sales dashboard reads aggregated ledger rows instead of recomputing from mutable orders.

Optimization opportunities:

- Cache `PricingSettings.get_solo()` and `PaymentSettings.get_solo()` where called repeatedly in hot paths.
- Batch reconciliation jobs to avoid overwhelming the database or PayMongo.
- Monitor `printservice_webhook_failures_total` and `printservice_refund_failures_total` counters.
- Add Prometheus or OpenTelemetry instrumentation for checkout latency and provider timeout rates.
- Consider connection pooling for the `requests` client if throughput increases.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

Common issues and their likely causes:

| Symptom | Likely Cause | Recommended Action |
|---|---|---|
| Webhook returns `webhook_unavailable` | `PAYMONGO_WEBHOOK_SECRET` is missing | Configure the webhook secret and redeploy. |
| Webhook returns `invalid_signature` | Wrong secret, clock skew, or tampered body | Check secret, time synchronization, and raw payload. |
| Webhook returns `webhook_event_conflict` | Same event ID with different payload | Inspect `WebhookEvent.payload_hash` and reject inconsistent providers. |
| Checkout returns `payment_unavailable` | Timeout, rate limit, or server error | Retry after backoff and monitor provider health. |
| Checkout returns `checkout_rejected` | Provider validation error | Inspect order amount, billing fields, and PayMongo account activation. |
| QR image is broken | Bare Base64 without data URL prefix | Rely on `_normalise_qr_image`; verify PayMongo response shape. |
| Payment never completes | Webhook stuck in `RECEIVED` or `PROCESSING` | Run `reconcile_webhooks` and inspect `WebhookEvent.attempt_count`. |
| Refund never completes | Broker failure or provider unavailable | Run `reconcile_refunds` and check `next_retry_at`. |
| Duplicate charge suspected | Duplicate webhook or checkout retry | Verify idempotency keys, event IDs, and payment state. |

Useful diagnostic endpoints:

- `PayMongoTestConnectionView`: Validates intent, payment method, and attachment.
- `SimulatePaymentView`: Advances a mock payment to paid.
- `SalesDashboardView`: Reads append-only ledger totals and recent entries.

**Section sources**
- [views.py:207-344](file://backend/apps/payments/views.py#L207-L344)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [tasks.py:50-105](file://backend/apps/payments/tasks.py#L50-L105)
- [models.py:133-287](file://backend/apps/payments/models.py#L133-L287)

## Conclusion

The PayMongo integration implements a robust, auditable QR Ph payment flow. It separates provider communication from business rules, enforces idempotency at every mutation point, and treats webhooks as durable events rather than trusted commands.

Key strengths include:

- One active QR Ph intent per order with explicit supersession and expiration.
- Signature-verified webhook ingestion with payload hashing and conflict detection.
- Atomic lifecycle transitions that validate amount, currency, and identity.
- Refund orchestration with retry, reconciliation, and ledger updates.
- Append-only sales records that survive order deletion.

Operators should monitor webhook and refund failure counters, reconcile stuck events, and use the connection test and simulation endpoints during development. Developers should treat provider errors as retryable when transient and surface clear error codes to clients while preserving detailed logs server-side.

[No sources needed since this section summarizes without analyzing specific files]