# Payment Lifecycle

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/payments/models.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [views.py](file://backend/apps/payments/views.py)
- [services.py](file://backend/apps/payments/services.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [0004_backfill_sales_entries.py](file://backend/apps/payments/migrations/0004_backfill_sales_entries.py)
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
This document explains the payment lifecycle management system for QR Ph payments. It covers the Payment model states, allowed transitions, validation rules, idempotency guarantees, webhook processing, error recovery, and concurrency controls. The goal is to make the end-to-end flow from checkout creation to completion clear and safe under concurrent access and provider retries.

## Project Structure
The payment subsystem lives under `backend/apps/payments`. The most relevant files are:
- Data models and constraints: `models.py`
- State machine and transactional transitions: `lifecycle.py`
- Webhook receipt, deduplication, and worker processing: `webhook.py`
- HTTP endpoints for checkout, settings, webhooks, admin tests, and sales reporting: `views.py`
- Service wrappers used by views and tests: `services.py`
- PayMongo client with intent, payment method, and attach behavior: `paymongo.py`
- Sales ledger backfill migration: `migrations/0004_backfill_sales_entries.py`

```mermaid
graph TB
Client["Client or Admin"] --> Checkout["CheckoutView<br/>POST /checkout"]
Checkout --> Services["services.create_checkout"]
Services --> CheckoutIntent["checkout.get_or_create_checkout_intent"]
CheckoutIntent --> PayMongo["PayMongoClient"]
PayMongo --> Intent["Payment Intent"]
PayMongo --> Method["QR Ph Payment Method"]
PayMongo --> Attach["Attach -> QR image URL"]
Attach --> Store["Payment row created"]
Store --> Display["Return QR image URL and expiry"]
Provider["PayMongo"] --> Webhook["WebhookView<br/>POST /webhook"]
Webhook --> Dedupe["webhook.receive_webhook"]
Dedupe --> Queue["Queue process_webhook_event"]
Queue --> Worker["process_webhook_event"]
Worker --> Lifecycle["lifecycle.apply_payment_event"]
Lifecycle --> Order["Order state update"]
Lifecycle --> Ledger["SalesEntry record"]
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [paymongo.py:94-161](file://backend/apps/payments/paymongo.py#L94-L161)

**Section sources**
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [paymongo.py:94-161](file://backend/apps/payments/paymongo.py#L94-L161)

## Core Components
- Payment model: stores intent identifiers, amount, currency, status, gateway metadata, QR image URL, expiration, paid timestamp, refund linkage, and raw provider response.
- Refund model: tracks refund requests, gateway IDs, retry counters, and completion timestamps.
- WebhookEvent model: durable, deduplicated event storage with payload hashing and unique constraints.
- SalesEntry model: append-only ledger that records every money movement exactly once.
- Lifecycle functions: atomic transition logic for cash payments and provider events.
- Webhook pipeline: signature verification, deduplication, queueing, and idempotent processing.
- PayMongo client: creates intents, QR Ph payment methods, and attaches methods to obtain QR images.

Key data integrity features:
- Unique constraints on non-empty gateway IDs and intent IDs.
- One active QR Ph intent per order while pending and not superseded.
- Payload hash uniqueness when no provider event ID exists.
- Append-only sales entries with unique constraints per payment/refund.

**Section sources**
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Architecture Overview
The system separates concerns into HTTP entry points, service orchestration, provider integration, durable event storage, and an atomic state machine.

```mermaid
sequenceDiagram
participant C as "Client"
participant V as "CheckoutView"
participant S as "services"
participant PM as "PayMongoClient"
participant DB as "Database"
participant W as "WebhookView"
participant WH as "webhook"
participant L as "lifecycle"
C->>V : POST checkout {order_id, method=qrph}
V->>S : create_checkout(order, payment_type)
S->>PM : create_payment_intent(amount, description)
PM-->>S : intent {id, client_key, status}
S->>PM : create_payment_method(amount, billing, expiry_seconds)
PM-->>S : method {id}
S->>PM : attach_payment_method(intent_id, method_id, client_key, return_url)
PM-->>S : next_action.image_url, expires_at
S->>DB : Create Payment row (PENDING)
S-->>V : Payment summary
V-->>C : 201 {qr_image_url, expires_at, status}
Note over PM,DB : Customer scans QR and pays via PayMongo
PM->>W : POST webhook {event, signature}
W->>WH : receive_webhook(payload, raw_body)
WH->>DB : Insert WebhookEvent (deduplicate)
WH->>WH : Enqueue process_webhook_event
WH-->>W : 200 {event_id, duplicate}
WH->>L : apply_payment_event(payment, event_type, resource)
L->>DB : Lock Order + Payment, validate, mutate
L->>DB : Update Order, write SalesEntry, notify
L-->>WH : applied | ignored | duplicate
WH-->>DB : Mark event PROCESSED/IGNORED/FAILED
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [paymongo.py:94-161](file://backend/apps/payments/paymongo.py#L94-L161)

## Detailed Component Analysis

### Payment Model States and Transitions
The Payment model defines five statuses:
- PENDING: awaiting scan or payment action.
- PAID: confirmed payment recorded.
- FAILED: provider rejected the payment.
- EXPIRED: QR checkout expired without payment.
- REFUNDED: money returned to the customer.

Allowed transitions enforced by the lifecycle layer:
- PENDING → PAID on a validated `payment.paid` event.
- PENDING → FAILED on `payment.failed`.
- PENDING → EXPIRED on `qrph.expired`.
- PAID → REFUNDED through the refund workflow.
- PAID and REFUNDED are terminal; failure/expiry events are ignored if already terminal.

Validation rules during `payment.paid`:
- Amount must match the stored amount.
- Currency must match the stored currency.
- Payment intent ID must match if present.
- Gateway payment ID must not collide with another payment.
- Late payments after order cancellation or pickup selection are flagged and trigger a refund request.

```mermaid
stateDiagram-v2
[*] --> PENDING
PENDING --> PAID : "payment.paid"
PENDING --> FAILED : "payment.failed"
PENDING --> EXPIRED : "qrph.expired"
PAID --> REFUNDED : "refund.succeeded"
FAILED --> [*]
EXPIRED --> [*]
REFUNDED --> [*]
```

**Diagram sources**
- [models.py:11-16](file://backend/apps/payments/models.py#L11-L16)
- [lifecycle.py:105-212](file://backend/apps/payments/lifecycle.py#L105-L212)

**Section sources**
- [models.py:11-16](file://backend/apps/payments/models.py#L11-L16)
- [lifecycle.py:105-212](file://backend/apps/payments/lifecycle.py#L105-L212)

### QR Ph Payment Flow
The QR Ph flow proceeds as follows:
1. Client calls checkout with order ID and payment type.
2. Server validates order eligibility and processing readiness.
3. A PayMongo payment intent is created.
4. A QR Ph payment method is created with optional billing fields and expiry seconds.
5. The payment method is attached to the intent to obtain the QR image URL and expiry.
6. A Payment row is persisted in PENDING state.
7. The client displays the QR image and waits for PayMongo webhooks.
8. On success, the webhook updates the Payment to PAID and transitions the Order.

Idempotency and safety:
- Only one active QR Ph intent per order while pending and not superseded.
- Non-empty intent and gateway IDs are unique.
- Webhook payloads are hashed and deduplicated before mutation.
- Payment mutations occur under row locks to prevent race conditions.

```mermaid
flowchart TD
Start(["Checkout Request"]) --> Validate["Validate order status and processing"]
Validate --> Intent["Create PayMongo intent"]
Intent --> Method["Create QR Ph payment method"]
Method --> Attach["Attach method to intent"]
Attach --> Persist["Persist Payment (PENDING)"]
Persist --> Display["Return QR image URL and expiry"]
Display --> Wait["Customer scans QR"]
Wait --> Webhook{"Provider webhook"}
Webhook --> |paid| Paid["Apply payment.paid"]
Webhook --> |failed| Failed["Apply payment.failed"]
Webhook --> |expired| Expired["Apply qrph.expired"]
Paid --> Done(["Order updated, sales recorded"])
Failed --> Done
Expired --> Done
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [paymongo.py:94-161](file://backend/apps/payments/paymongo.py#L94-L161)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

**Section sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [paymongo.py:94-161](file://backend/apps/payments/paymongo.py#L94-L161)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

### Idempotency Handling
Idempotency is enforced at multiple layers:
- Database-level unique constraints on intent IDs, gateway payment IDs, and one active QR Ph intent per order.
- WebhookEvent deduplication by provider event ID or payload hash.
- Lifecycle checks reject duplicate paid events and ignore failed/expired events for terminal states.
- Cash payments use an idempotency key to ensure exactly one successful recording per operation.

Practical implications:
- Repeated checkout attempts for the same order are prevented while a QR Ph intent is active.
- Duplicate webhooks do not double-record payments or refunds.
- Staff cash payments cannot be duplicated by the same idempotency key.

**Section sources**
- [models.py:44-58](file://backend/apps/payments/models.py#L44-L58)
- [models.py:154-163](file://backend/apps/payments/models.py#L154-L163)
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:105-212](file://backend/apps/payments/lifecycle.py#L105-L212)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)

### Webhook Processing and Error Recovery
Webhook handling includes:
- Signature verification against a configured secret with timestamp tolerance.
- Event persistence and deduplication before any mutation.
- Asynchronous processing via a queued task with retry-friendly design.
- Row locking around Order and Payment during mutation.
- Status tracking for received, processing, processed, failed, and ignored events.

Error recovery:
- If enqueue fails, reconciliation will retry later.
- Failed events retain error codes and attempt counts.
- Payload conflicts raise a conflict error rather than mutating state.
- Unknown or mismatched resources are marked ignored instead of failing loudly.

```mermaid
flowchart TD
Receive["Receive webhook"] --> Verify["Verify signature and timestamp"]
Verify --> Parse["Parse event and compute payload hash"]
Parse --> Dedupe{"Unique event_id or payload_hash?"}
Dedupe --> |No| Conflict["Reject with payload conflict"]
Dedupe --> |Yes| Persist["Insert WebhookEvent"]
Persist --> Enqueue["Enqueue worker"]
Enqueue --> Process["Lock event, mark PROCESSING"]
Process --> Route{"Event type"}
Route --> |refund.*| Refund["Find refund, apply_refund_event"]
Route --> |payment.paid| Paid["Validate amounts, lock rows, apply"]
Route --> |payment.failed| Failed["Set FAILED"]
Route --> |qrph.expired| Expired["Set EXPIRED"]
Route --> |other| Ignore["Mark IGNORED"]
Paid --> Done["PROCESSED"]
Failed --> Done
Expired --> Done
Refund --> Done
Ignore --> Done
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

### Concurrency Control and Data Consistency
Concurrency safeguards:
- `select_for_update()` locks both Order and Payment rows during lifecycle mutations.
- Atomic transactions wrap all state changes and ledger writes.
- Unique constraints prevent duplicate gateway IDs, intent IDs, and active QR Ph intents.
- SalesEntry uses unique constraints per payment/refund to guarantee exactly-once ledger entries.

Consistency guarantees:
- Payment amount and currency are validated against provider payloads.
- Late payments are detected and handled without regressing terminal states.
- Order balance and pricing lock timestamps are updated atomically with payment confirmation.
- Notifications and ledger entries are written within the same transactional boundary.

**Section sources**
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [models.py:44-58](file://backend/apps/payments/models.py#L44-L58)
- [models.py:240-249](file://backend/apps/payments/models.py#L240-L249)

### Managing Expired Payments
Expiration handling:
- When `qrph.expired` arrives, the Payment transitions to EXPIRED with a corresponding gateway status and failure code.
- Expired events are ignored if the Payment is already PAID or REFUNDED.
- The checkout endpoint returns the QR image URL and expiry so clients can inform users about time limits.

Operational guidance:
- Clients should poll or listen for webhook updates to detect expiration.
- Expired orders remain payable; a new checkout can create a fresh intent once the previous one is superseded or completed.

**Section sources**
- [lifecycle.py:198-212](file://backend/apps/payments/lifecycle.py#L198-L212)
- [views.py:144-157](file://backend/apps/payments/views.py#L144-L157)

### Examples of Creating Payment Intents and Handling Status Updates
Creating a payment intent:
- Use the checkout endpoint with `method=qrph` and a valid `payment_type`.
- The server creates an intent, a QR Ph payment method, and attaches the method to obtain the QR image URL.
- The response includes `qr_image_url`, `expires_at`, and current `status`.

Handling status updates:
- Webhooks deliver `payment.paid`, `payment.failed`, or `qrph.expired`.
- The lifecycle validates and applies transitions atomically.
- Sales entries are recorded exactly once per payment.

Managing expired payments:
- Expiration sets the Payment to EXPIRED and logs a failure code.
- Orders can be rechecked out to generate a new QR Ph intent.

**Section sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

## Dependency Analysis
The payment module depends on:
- Order model and services for state transitions and notifications.
- PayMongo client for intent, payment method, and attach operations.
- WebhookEvent and Refund models for durable event handling and refund tracking.
- SalesEntry for append-only financial reporting.

```mermaid
graph LR
Views["views.py"] --> Services["services.py"]
Services --> Lifecycle["lifecycle.py"]
Services --> Checkout["checkout module"]
Services --> Refunds["refunds module"]
Views --> Webhook["webhook.py"]
Webhook --> Lifecycle
Webhook --> Models["models.py"]
Lifecycle --> Models
Lifecycle --> OrderServices["orders.services.lifecycle"]
Lifecycle --> Notifications["orders.services.notifications"]
Views --> PayMongo["paymongo.py"]
Models --> SalesEntry["SalesEntry"]
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [paymongo.py:94-161](file://backend/apps/payments/paymongo.py#L94-L161)

**Section sources**
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [paymongo.py:94-161](file://backend/apps/payments/paymongo.py#L94-L161)

## Performance Considerations
- Use database indexes on frequently queried fields such as status, created_at, and order+status combinations.
- Keep webhook processing asynchronous to avoid blocking HTTP responses.
- Prefer row-level locks only around critical sections to minimize contention.
- Avoid sending unnecessary fields to the provider to reduce payload size and validation overhead.
- Monitor webhook failures and duplicate rates to detect integration issues early.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid webhook signature: verify the secret configuration and timestamp tolerance.
- Payload conflict: indicates reused event ID with different payload; reject and log.
- Payment amount or currency mismatch: check provider payload and local Payment values.
- Duplicate gateway payment ID: investigate existing Payment rows and reconcile.
- Unreachable provider: surface a readable error and suggest retry later.
- Missing QR image: use the admin test connection endpoint to validate intent, method, and attach steps.

Operational tips:
- Inspect WebhookEvent status and error_code for failed events.
- Use the sales dashboard to confirm ledger entries and net revenue.
- For development, simulate payment.paid in mock mode to exercise the full lifecycle.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

## Conclusion
The payment lifecycle system enforces strict state transitions, robust validation, and strong idempotency guarantees. QR Ph checkout integrates cleanly with PayMongo, while webhooks are durably stored, deduplicated, and processed atomically. Concurrency is controlled with row locks and unique constraints, ensuring data consistency even under retries and concurrent access. The append-only sales ledger provides a reliable book of record for revenue and refunds.

[No sources needed since this section summarizes without analyzing specific files]