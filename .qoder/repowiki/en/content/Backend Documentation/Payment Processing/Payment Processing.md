# Payment Processing

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/payments/models.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [checkout.py](file://backend/apps/payments/checkout.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
- [services.py](file://backend/apps/payments/services.py)
- [views.py](file://backend/apps/payments/views.py)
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
10. [Appendices](#appendices)

## Introduction
This document explains the payment processing system that integrates PayMongo QR Ph for printing orders. It covers:
- The end-to-end payment flow from checkout to confirmation and refund
- Webhook handling, signature verification, and idempotent event application
- Refund lifecycle with asynchronous reconciliation
- Security measures, error recovery, and monitoring strategies
- Practical examples for initiating payments, verifying webhooks, and reconciling status

The implementation is built on Django REST Framework, Celery tasks, and a durable database ledger for financial accuracy.

## Project Structure
The payment subsystem lives under `backend/apps/payments`. Key responsibilities:
- API endpoints for checkout, settings, webhook ingestion, sales dashboards, and admin diagnostics
- PayMongo client abstraction for intent, payment method attachment, and refunds
- Transactional checkout orchestration with idempotency and expiry handling
- Lifecycle transitions for payment events and cash payments
- Refund request, processing, and reconciliation
- Celery tasks for durable webhook processing and refund retries
- Append-only sales ledger for auditability

```mermaid
graph TB
subgraph "API Layer"
CV["CheckoutView"]
WV["WebhookView"]
PSV["PaymentSettingsView"]
SDV["SalesDashboardView"]
SEL["SalesEntryListView"]
PT["PayMongoTestConnectionView"]
SP["SimulatePaymentView"]
end
subgraph "Services & Orchestration"
SVC["services.py"]
CHK["checkout.py"]
LIF["lifecycle.py"]
RFD["refunds.py"]
end
subgraph "Gateway Client"
PM["paymongo.py"]
end
subgraph "Persistence"
MOD["models.py"]
end
subgraph "Async"
TSK["tasks.py"]
end
CV --> SVC
SVC --> CHK
SVC --> LIF
SVC --> RFD
CHK --> PM
LIF --> MOD
RFD --> PM
WV --> TSK
TSK --> WV
TSK --> RFD
SDV --> MOD
SEL --> MOD
PT --> PM
SP --> LIF
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)
- [services.py:59-119](file://backend/apps/payments/services.py#L59-L119)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:418-548](file://backend/apps/payments/refunds.py#L418-L548)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

**Section sources**
- [urls.py:1-29](file://backend/apps/payments/urls.py#L1-L29)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)

## Core Components
- Payment model: stores intent IDs, gateway IDs, amounts, statuses, QR image URL, expiry, and failure codes. Includes constraints ensuring one active QR Ph intent per order and unique gateway identifiers.
- Refund model: tracks refund requests, gateway IDs, retry scheduling, and completion state.
- SalesEntry: append-only ledger recording payments and refunds; never deleted, survives order deletion via SET_NULL and snapshot fields.
- PayMongoClient: HTTP client for intents, payment methods, attach, and refunds; supports mock mode and idempotency keys.
- Checkout service: transactional creation/reuse of checkout intents, QR generation, expiry management, and order transitions.
- Lifecycle: applies provider events (paid, failed, expired), records cash payments, and triggers late-payment refunds.
- Refunds: request, process, reconcile, and complete refunds with robust validation and retry logic.
- Webhook pipeline: signature verification, durable event storage, deduplication, and async processing.
- Tasks: Celery workers for webhook processing, refund processing, and periodic reconciliation.

**Section sources**
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [lifecycle.py:31-215](file://backend/apps/payments/lifecycle.py#L31-L215)
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)

## Architecture Overview
The system separates concerns across API, services, gateway client, persistence, and async workers.

```mermaid
sequenceDiagram
participant Client as "Frontend / Admin"
participant API as "CheckoutView"
participant Svc as "services.create_checkout"
participant Chk as "checkout.get_or_create_checkout_intent"
participant PM as "PayMongoClient"
participant DB as "Database"
participant WH as "WebhookView"
participant Task as "Celery Worker"
participant Lif as "lifecycle.apply_payment_event"
participant Ref as "refunds.request_refund"
Client->>API : POST /payments/checkout/
API->>Svc : create_checkout(order, payment_type)
Svc->>Chk : get_or_create_checkout_intent(...)
Chk->>PM : create_payment_intent(...)
PM-->>Chk : intent {id, client_key}
Chk->>PM : create_payment_method(...)
PM-->>Chk : pm {id}
Chk->>PM : attach_payment_method(intent_id, pm_id, client_key, return_url)
PM-->>Chk : next_action.image_url + expires_at
Chk->>DB : persist Payment row (intent_id, qr_image_url, expires_at)
Chk-->>API : Payment object
API-->>Client : QR image URL, amount, expiry
Note over PM,DB : Provider sends webhooks asynchronously
PM-->>WH : POST /payments/webhook/ (payment.paid / failed / expired)
WH->>Task : enqueue process_webhook_event(event_id)
Task->>WH : apply_webhook_event(event_id)
WH->>Lif : apply_payment_event(payment, event_type, resource)
Lif->>DB : update Payment, Order, SalesEntry
Lif->>Ref : request_refund() if late payment
Client->>API : GET /admin/sales/dashboard/
API->>DB : read SalesEntry ledger
DB-->>API : gross, refunds, net, daily
API-->>Client : dashboard data
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [services.py:59-63](file://backend/apps/payments/services.py#L59-L63)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-182](file://backend/apps/payments/paymongo.py#L94-L182)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)

## Detailed Component Analysis

### PayMongo Integration and Client
The client abstracts PayMongo’s QR Ph workflow:
- Create payment intent with allowed method QR Ph
- Create QR Ph payment method with optional billing details
- Attach payment method to intent to obtain QR image URL and expiry
- Create and retrieve refunds

It normalizes QR image URLs, handles Basic auth, adds Idempotency-Key headers when provided, and raises typed errors with status codes. Mock mode returns deterministic placeholders for development.

```mermaid
classDiagram
class PayMongoClient {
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
```

**Diagram sources**
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)

**Section sources**
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)

### Checkout Flow and Idempotency
Checkout ensures:
- One durable, reusable QR Ph operation per order
- Expiry handling and supersession of stale intents
- Atomic persistence of provider resource IDs before returning results
- Safe transition of order states to AWAITING_PAYMENT
- Error classification and observability events

Idempotency is achieved by storing an idempotency key per Payment row and reusing it for provider calls. If a response is lost, retries use the same key rather than creating duplicate payables.

```mermaid
flowchart TD
Start(["get_or_create_checkout_intent"]) --> ValidateOrder["Validate order status and processing_status"]
ValidateOrder --> AmountCalc["Compute amount (full or partial)"]
AmountCalc --> ExpireStale["Expire stale PENDING intents"]
ExpireStale --> ReuseCheck{"Active PENDING intent exists?"}
ReuseCheck --> |Yes| CheckAmount["Compare amount; supersede if changed"]
ReuseCheck --> |No| CreatePayment["Create Payment row with idempotency_key"]
CheckAmount --> LockAgain["Lock Order + Payment again"]
CreatePayment --> LockAgain
LockAgain --> ValidState{"Still payable and not superseded?"}
ValidState --> |No| Fail["Raise OrderNotPayable"]
ValidState --> |Yes| HasQR{"Existing QR valid and not expired?"}
HasQR --> |Yes| ReturnPayment["Return existing Payment"]
HasQR --> |No| CallProvider["Call PayMongo: intent -> payment_method -> attach"]
CallProvider --> Persist["Persist intent_id, qr_image_url, expires_at"]
Persist --> Transition["Transition order to AWAITING_PAYMENT"]
Transition --> ReturnPayment
Fail --> End(["Exit"])
ReturnPayment --> End
```

**Diagram sources**
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)

**Section sources**
- [checkout.py:1-268](file://backend/apps/payments/checkout.py#L1-L268)

### Webhook Handling and Signature Verification
Webhook ingestion:
- Verifies HMAC signature against configured secret with timestamp tolerance
- Persists event payload and computes payload hash for deduplication
- Enqueues worker task; rejects payload conflicts
- Applies refund or payment events atomically with row locks
- Records attempts, errors, and emits observability events

```mermaid
sequenceDiagram
participant PM as "PayMongo"
participant WV as "WebhookView"
participant WH as "webhook.receive_webhook"
participant T as "process_webhook_event"
participant AP as "apply_payment_event"
participant AR as "apply_refund_event"
PM->>WV : POST /payments/webhook/
WV->>WV : _signature_valid(body, header, secret)
WV->>WH : receive_webhook(payload, raw_body)
WH->>WH : payload_hash + get_or_create(WebhookEvent)
WH->>T : enqueue(task)
WV-->>PM : 200 {event_id, duplicate}
T->>AP : apply_payment_event(payment, type, resource)
AP-->>T : applied/duplicate/ignored
T->>AR : apply_refund_event(refund, type, resource)
AR-->>T : applied/duplicate/ignored
T->>T : mark processed/failed/ignored + emit metrics
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

**Section sources**
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)

### Payment Lifecycle Transitions
Lifecycle functions:
- Apply payment.paid with strict validation of amount, currency, intent ID, and gateway ID uniqueness
- Handle payment.failed and qrph.expired without regressing paid/refunded states
- Record cash payments idempotently and transition orders
- Trigger automatic refund for unexpected late payments

```mermaid
flowchart TD
Enter(["apply_payment_event"]) --> LockRows["Lock Order + Payment"]
LockRows --> Type{"Event type"}
Type --> |payment.paid| ValidatePaid["Validate amount/currency/intent/gateway"]
ValidatePaid --> UpdatePaid["Set PAID, paid_at, gateway_status, last_gateway_event_at"]
UpdatePaid --> LateCheck{"Late payment?"}
LateCheck --> |Yes| MarkLate["Mark failure_code + notify + request_refund"]
LateCheck --> |No| TransitionOrder["Transition order to PENDING_REVIEW or record history"]
TransitionOrder --> Ledger["Record SalesEntry + notify"]
MarkLate --> Ledger
Type --> |payment.failed| SetFailed["Set FAILED + gateway_status + failure_code"]
Type --> |qrph.expired| SetExpired["Set EXPIRED + gateway_status + failure_code"]
SetFailed --> Exit(["Return applied/ignored"])
SetExpired --> Exit
Ledger --> Exit
```

**Diagram sources**
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)

**Section sources**
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)

### Refund Processing and Reconciliation
Refund operations:
- Request refunds with idempotency and remaining balance checks
- Process refunds via PayMongo with transient error backoff
- Complete refunds only on confirmed success; update Payment and Order balances
- Reconcile pending refunds by polling gateway status
- Emit audit logs and observability events at each stage

```mermaid
flowchart TD
Req(["request_refund"]) --> Dedupe["Deduplicate by idempotency_key"]
Dedupe --> Balance["Compute remaining unrefunded amount"]
Balance --> ActiveCheck{"Active refund in progress?"}
ActiveCheck --> |Yes| ReturnActive["Return active refund"]
ActiveCheck --> |No| CreateRefund["Create Refund row"]
CreateRefund --> Method{"Cash or Gateway?"}
Method --> |Cash| CompleteCash["_complete_refund immediately"]
Method --> |Gateway| Enqueue["Enqueue process_refund"]
Enqueue --> Process["process_refund_now -> _process_refund_now"]
Process --> Provider["PayMongoClient.create_refund"]
Provider --> Status{"Status mapping"}
Status --> |succeeded| Complete["_complete_refund"]
Status --> |pending/processing| Schedule["Set PROCESSING + next_retry_at"]
Status --> |failed/canceled| Fail["Set FAILED/CANCELED + completed_at"]
Status --> |unknown| Unknown["Set UNKNOWN + next_retry_at"]
Complete --> Exit(["Return Refund"])
Schedule --> Exit
Fail --> Exit
Unknown --> Exit
CompleteCash --> Exit
```

**Diagram sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:418-548](file://backend/apps/payments/refunds.py#L418-L548)

**Section sources**
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)

### Asynchronous Task Processing
Celery tasks:
- process_webhook_event: durable webhook application with retries
- process_refund: gateway refund submission with exponential backoff
- reconcile_webhooks: backlog of received/processing events older than cutoff
- reconcile_refunds: queue processing or reconciliation based on gateway_refund_id presence
- reconcile_refund: poll gateway for refund status with transient error handling

```mermaid
sequenceDiagram
participant Scheduler as "Scheduler"
participant T as "Celery Tasks"
participant W as "webhook.process_webhook_event"
participant R as "refunds.process_refund_now"
participant G as "PayMongoClient"
Scheduler->>T : reconcile_webhooks()
T->>W : process_webhook_event(event_id)
W-->>T : status
Scheduler->>T : reconcile_refunds()
T->>R : process_refund(refund_id)
R->>G : create_refund(...)
G-->>R : result
R-->>T : updated Refund
Scheduler->>T : reconcile_refund(refund_id)
T->>G : retrieve_refund(...)
G-->>T : status
T->>R : apply_refund_event(...)
```

**Diagram sources**
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)

**Section sources**
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)

### Data Models and Financial Ledger
Key models:
- Payment: intent and gateway identifiers, amount, currency, method, status, QR image URL, expiry, failure code, raw response
- Refund: amount, reason, idempotency key, gateway refund ID, status, retry schedule
- SalesEntry: append-only ledger with kind (+/-), amount, method, tracking_id snapshot, occurred_at
- WebhookEvent: provider, event_id, payload_hash, payload, status, attempt_count, error_code
- PaymentSettings: shop-wide options like allow_pay_on_pickup

Constraints ensure:
- Unique non-empty payment_intent_id and payment_id
- One active QR Ph intent per order
- Unique non-empty gateway_refund_id
- Unique sales entries per payment/refund

**Section sources**
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

## Dependency Analysis
High-level dependencies:
- Views depend on services and models
- Services orchestrate checkout, lifecycle, and refunds
- Checkout and refunds depend on PayMongoClient
- Webhook view enqueues tasks; tasks call webhook and refund processors
- Lifecycle updates orders, payments, and sales ledger
- Refunds update payments, orders, and sales ledger

```mermaid
graph LR
V["views.py"] --> S["services.py"]
S --> C["checkout.py"]
S --> L["lifecycle.py"]
S --> R["refunds.py"]
C --> P["paymongo.py"]
R --> P
W["webhook.py"] --> T["tasks.py"]
T --> W
T --> R
L --> M["models.py"]
R --> M
C --> M
V --> M
```

**Diagram sources**
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [checkout.py:1-268](file://backend/apps/payments/checkout.py#L1-L268)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)

**Section sources**
- [urls.py:1-29](file://backend/apps/payments/urls.py#L1-L29)

## Performance Considerations
- Database locking: select_for_update used around critical sections to prevent race conditions during checkout, lifecycle, and refund processing.
- Indexes: payment_order_status_idx, payment_status_created_idx, sales_occurred_kind_idx, and unique constraints optimize queries and enforce invariants.
- Exponential backoff: refund retries use increasing delays capped at 300 seconds to handle transient failures gracefully.
- Batch reconciliation: tasks process up to 200 events/refunds per run to avoid overwhelming workers.
- QR expiry normalization: parse_expiry accepts multiple formats to avoid checkout failures due to API changes.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid webhook signature: verify PAYMONGO_WEBHOOK_SECRET configuration and timestamp tolerance; check Paymongo-Signature header format.
- Duplicate webhook events: system deduplicates by event_id or payload_hash; expect duplicate responses.
- Checkout rejected: inspect failure_code on Payment; distinguish between payment_unavailable (transient) and checkout_rejected (provider validation).
- QR image missing: attach step must return image_url; test connection endpoint validates full flow including attach.
- Refund amount mismatch: ensure refund amount equals original payment amount or remaining balance; unknown status triggers reconciliation.
- Late payment: unexpected_late_payment triggers automatic refund request; monitor failure_code and refund status.

Monitoring and debugging:
- Observability events: webhook.received, webhook.duplicate, webhook.processed, webhook.failed, refund.requested, refund.processed, refund.succeeded, refund.reconcile_unknown.
- Metrics counters: printservice_webhook_failures_total, printservice_refund_failures_total.
- Sales dashboard: read append-only SalesEntry for accurate revenue and refund totals even after order deletion.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)

## Conclusion
The payment system provides a secure, idempotent, and auditable integration with PayMongo QR Ph. It emphasizes durability through atomic transactions, deduplicated webhook processing, append-only financial ledgers, and robust retry mechanisms. The architecture cleanly separates API, orchestration, gateway client, persistence, and async workers, enabling reliable payment initiation, webhook verification, and refund reconciliation.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Practical Examples

- Initiate a QR Ph checkout:
  - Endpoint: POST /payments/checkout/
  - Payload includes order_id, method=qrph, and payment_type (full or partial)
  - Response includes payment_id, amount, qr_image_url, expires_at, and status
  - Reference: [views.py:56-157](file://backend/apps/payments/views.py#L56-L157), [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)

- Verify webhook signatures:
  - Header Paymongo-Signature contains t=<unix>,te=<hmac>,li=<hmac>
  - System computes HMAC over "<timestamp>.<raw_body>" and compares digests
  - Reference: [views.py:347-368](file://backend/apps/payments/views.py#L347-L368), [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)

- Reconcile payment status:
  - Read SalesEntry ledger for accurate totals independent of order deletions
  - Use /admin/sales/dashboard/ with date range filters
  - Reference: [views.py:409-484](file://backend/apps/payments/views.py#L409-L484), [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

- Test PayMongo connectivity:
  - Endpoint: POST /admin/paymongo/test-connection/
  - Validates intent creation, payment method creation, and attach step
  - Reference: [views.py:246-319](file://backend/apps/payments/views.py#L246-L319), [paymongo.py:94-182](file://backend/apps/payments/paymongo.py#L94-L182)