# Payment Processing Schema

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/payments/models.py)
- [orders_models.py](file://backend/apps/orders/models.py)
- [pricing_models.py](file://backend/apps/pricing/models.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [views.py](file://backend/apps/payments/views.py)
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
This document describes the payment processing data model and its integration with PayMongo QR Ph payments, refunds, webhooks, and financial reporting. It explains how payments relate to orders, how partial payments are supported, how pricing flows into payable amounts, and how webhook reconciliation ensures idempotent, auditable money movement.

## Project Structure
The payment schema lives primarily in the payments app, with relationships to orders and pricing:
- Payments app models define Payment, Refund, FinancialAdjustment, WebhookEvent, PaymentSettings, and SalesEntry.
- Orders app defines Order, including payment type, method, subtotal, amount paid, and derived balance.
- Pricing app defines PriceRule and PricingSettings that influence order subtotals and partial payment rules.
- PayMongo client, webhook processor, refund service, lifecycle transitions, and API views implement the runtime behavior around these models.

```mermaid
graph TB
subgraph "Payments App"
P["Payment"]
R["Refund"]
F["FinancialAdjustment"]
W["WebhookEvent"]
S["SalesEntry"]
PS["PaymentSettings"]
end
subgraph "Orders App"
O["Order"]
end
subgraph "Pricing App"
PR["PriceRule"]
PPS["PricingSettings"]
end
subgraph "External"
PM["PayMongo API"]
end
O --> P
P --> R
P --> S
R --> S
O --> S
P --> W
P --> PM
R --> PM
O -.-> PR
O -.-> PPS
PS -.-> O
```

**Diagram sources**
- [models.py:8-167](file://backend/apps/payments/models.py#L8-L167)
- [orders_models.py:27-138](file://backend/apps/orders/models.py#L27-L138)
- [pricing_models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)

**Section sources**
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [orders_models.py:27-138](file://backend/apps/orders/models.py#L27-L138)
- [pricing_models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)

## Core Components
- Payment: Represents a PayMongo Payment Intent or local cash/pickup settlement attached to an order. Tracks intent IDs, gateway IDs, status, QR image URL, expiry, timestamps, failure codes, and raw provider payload.
- Refund: Represents a full or partial refund request against a Payment, with gateway linkage, retry scheduling, and audit fields.
- FinancialAdjustment: Audited post-payment price changes that never silently mutate quotes; snapshots old/new subtotals and ties to a Payment or Refund.
- WebhookEvent: Durable, deduplicated receipt of PayMongo events with payload hashing and idempotency constraints.
- PaymentSettings: Shop-wide toggle for allowing pay upon pickup.
- SalesEntry: Append-only sales ledger capturing every confirmed payment and refund, with tracking_id snapshot and signed amount semantics.

Key relationships:
- Order has many Payments (one active QR Ph intent per order while pending).
- Payment has many Refunds.
- Payment and Refund both have many SalesEntry rows.
- FinancialAdjustment references Order and optionally Payment/Refund.

Data integrity highlights:
- Unique constraints on non-empty gateway IDs and intent IDs.
- One active QR Ph intent per order.
- Unique sales entries per payment/refund kind.
- Payload hash uniqueness when event_id is missing.

**Section sources**
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

## Architecture Overview
The system integrates three external/internal concerns:
- Checkout flow creates a PayMongo Payment Intent, attaches a QR Ph payment method, and returns a scannable QR image URL with expiry.
- Webhooks receive provider events, persist them idempotently, and apply state transitions to Payment and Order, then record SalesEntry.
- Refunds can be initiated by staff or automatically (e.g., unexpected late payment), calling the gateway, reconciling via webhooks or polling, and updating Payment/Order/SalesEntry.

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "CheckoutView"
participant Service as "Checkout Service"
participant PM as "PayMongo API"
participant DB as "Database"
participant WH as "WebhookProcessor"
participant LC as "Lifecycle"
participant LEDGER as "SalesEntry"
Client->>API : POST /checkout {order_id, method, payment_type}
API->>Service : create_checkout(order, payment_type)
Service->>PM : Create PaymentIntent (amount, currency, qrph)
PM-->>Service : intent_id, client_key
Service->>PM : Create QR Ph PaymentMethod
PM-->>Service : payment_method_id
Service->>PM : Attach PaymentMethod -> next_action.image_url
PM-->>Service : image_url, expires_at
Service->>DB : Persist Payment (intent_id, qr_image_url, checkout_expires_at)
API-->>Client : {qr_image_url, expires_at, status}
Note over PM,DB : Provider sends webhook
PM->>WH : payment.paid / payment.failed / qrph.expired
WH->>DB : Upsert WebhookEvent (deduplicate)
WH->>LC : apply_payment_event(payment, event_type, resource)
LC->>DB : Update Payment/Order (status, amount_paid, timestamps)
LC->>LEDGER : record_payment(payment)
WH-->>Client : 200 received
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)
- [webhook.py:55-183](file://backend/apps/payments/webhook.py#L55-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [models.py:264-286](file://backend/apps/payments/models.py#L264-L286)

## Detailed Component Analysis

### Payment Model
Purpose:
- Captures a single payment attempt tied to an Order, whether through PayMongo QR Ph or locally recorded cash/pickup.

Important fields:
- order: Foreign key to Order.
- idempotency_key: Idempotency key for retries.
- payment_intent_id: PayMongo intent identifier.
- payment_id: PayMongo payment resource ID.
- amount: Positive integer in centavos.
- currency: Default PHP.
- method: Default qrph; also supports cash/pickup flows.
- status: pending, paid, failed, expired, refunded.
- gateway_status, last_gateway_event_at: Provider-side status and timestamp.
- superseded_at: Marks replacement intents.
- failure_code: Error code from provider or internal logic.
- qr_image_url: Base64/data URL or HTTP URL for the QR Ph image.
- checkout_expires_at: Expiry of the generated QR session.
- paid_at: Time of successful payment.
- refund_status: Partial or full refund state.
- raw_response: JSON payload snapshot.

Constraints and indexes:
- Unique non-empty payment_intent_id and payment_id.
- One active QR Ph intent per order while pending and not superseded.
- Indexes on (order, status) and (status, created_at).

Derived behavior:
- Status transitions occur via lifecycle.apply_payment_event.
- SalesEntry.record_payment writes the ledger once per payment.

**Section sources**
- [models.py:8-62](file://backend/apps/payments/models.py#L8-L62)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [models.py:264-274](file://backend/apps/payments/models.py#L264-L274)

### Refund Model
Purpose:
- Represents a refund request against a Payment, supporting partial refunds, retries, and reconciliation.

Important fields:
- payment: FK to Payment.
- amount: Centavos refunded.
- reason: Human-readable reason.
- method: gateway or cash.
- idempotency_key: Unique per operation.
- gateway_refund_id: Provider refund ID.
- status: requested, processing, succeeded, failed, canceled, unknown.
- requested_at, completed_at: Lifecycle timestamps.
- attempt_count, next_retry_at: Retry scheduling.
- error_code: Failure diagnostics.
- requested_by: Actor who initiated the refund.
- request_id: Correlation ID.

Constraints:
- Unique non-empty gateway_refund_id.

Behavior:
- request_refund enforces remaining balance and active refund checks.
- process_refund_now calls PayMongo.create_refund with idempotency keys.
- _complete_refund updates Payment.status/refund_status, Order.amount_paid, and records SalesEntry.record_refund.
- apply_refund_event handles provider refund webhooks safely.
- reconcile_refund_now polls provider to resolve unknown states.

**Section sources**
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:201-256](file://backend/apps/payments/refunds.py#L201-L256)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:418-533](file://backend/apps/payments/refunds.py#L418-L533)

### FinancialAdjustment Model
Purpose:
- Audits post-payment price changes without mutating historical quotes.

Important fields:
- order: FK to Order.
- actor: User who made the adjustment.
- reason: Explanation text.
- delta: Signed centavos added to order subtotal.
- old_subtotal, new_subtotal: Snapshots before/after.
- payment, refund: Optional linkage to related money movement.
- created_at: Audit timestamp.

Design notes:
- Never silently mutates quote; always captures deltas and snapshots.

**Section sources**
- [models.py:104-131](file://backend/apps/payments/models.py#L104-L131)

### WebhookEvent Model
Purpose:
- Durable, deduplicated receipt of PayMongo events.

Important fields:
- provider: Default paymongo.
- event_id: Provider event ID.
- event_type: Event category.
- payload_hash: SHA-256 digest of canonical payload.
- payload: Full JSON payload.
- status: received, processing, processed, failed, ignored.
- received_at, processed_at: Lifecycle timestamps.
- attempt_count, error_code: Diagnostics.

Constraints:
- Unique (provider, event_id) when event_id present.
- Unique (provider, payload_hash) when event_id absent.

Processing:
- receive_webhook persists and deduplicates, then enqueues async processing.
- process_webhook_event applies payment or refund events, marks status, and emits observability metrics.

**Section sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

### PaymentSettings Model
Purpose:
- Shop-wide configuration for allowing pay upon pickup.

Important fields:
- allow_pay_on_pickup: Boolean flag.
- updated_at: Last modification time.

Access:
- GET public; PUT restricted to shop admins.

**Section sources**
- [models.py:169-188](file://backend/apps/payments/models.py#L169-L188)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)

### SalesEntry Model
Purpose:
- Append-only sales ledger representing money moved.

Important fields:
- payment, refund: Optional FKs to source transactions.
- order: Optional FK to Order (SET_NULL on delete).
- kind: payment or refund.
- amount: Positive centavos; sign determined by kind.
- method: Snapshot of payment method.
- tracking_id: Snapshot of order tracking ID.
- reason: Short descriptor.
- occurred_at: When money moved.
- created_at: Audit timestamp.

Methods:
- record_payment(payment): Idempotent ledger entry for confirmed payments.
- record_refund(refund, reason): Idempotent ledger entry for completed refunds.

Constraints:
- Unique sales entry per payment/refund with matching kind.

**Section sources**
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### Order Relationships and Partial Payments
Order fields relevant to payments:
- payment_type: full or partial.
- payment_method: qrph, pickup, cash.
- subtotal: Final payable centavos.
- gross_subtotal, discount_total: Breakdown components.
- amount_paid: Total centavos paid so far.
- balance_due: Derived as max(0, subtotal - amount_paid).
- is_paid_in_full: True if subtotal zero or amount_paid >= subtotal.
- refunded_amount: Sum of succeeded refunds across order’s payments.

Partial payment support:
- Checkout requires payment_type when using QR Ph.
- PricingSettings.min_partial_percent controls minimum down payment percentage.
- On payment.paid, Order.amount_paid increases; if balance remains, order moves to pending review with a note indicating down payment.

**Section sources**
- [orders_models.py:27-138](file://backend/apps/orders/models.py#L27-L138)
- [orders_models.py:150-173](file://backend/apps/orders/models.py#L150-L173)
- [pricing_models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [lifecycle.py:137-186](file://backend/apps/payments/lifecycle.py#L137-L186)

### PayMongo Integration Fields and QR Ph Codes
PayMongo client methods:
- create_payment_intent(amount, description, statement_descriptor): Returns intent_id, client_key, amount, status, next_action.
- create_payment_method(amount, name, email, phone, expiry_seconds): Creates QR Ph payment method; excludes unsupported attributes.
- attach_payment_method(intent_id, payment_method_id, client_key, return_url): Returns next_action with normalized image_url and expires_at.
- create_refund(payment_id, amount, reason): Initiates refund.
- retrieve_refund(refund_id): Reconciles refund status.

QR Ph handling:
- QR image URL normalization ensures data URLs render correctly.
- checkout_expires_at stored on Payment tracks session validity.

**Section sources**
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [models.py:19-34](file://backend/apps/payments/models.py#L19-L34)

### Webhook Reconciliation Process
Reception:
- WebhookView verifies signature and delegates to webhook.receive_webhook.
- receive_webhook computes payload_hash, upserts WebhookEvent, and enqueues async processing.

Processing:
- process_webhook_event locks the event row, parses event_type, and routes to payment or refund handlers.
- For payment events, lifecycle.apply_payment_event validates amounts/currencies/intents and updates Payment/Order and SalesEntry.
- For refund events, refunds.apply_refund_event validates identity and updates Refund status.

Idempotency:
- Duplicate events are detected via unique constraints and payload hashes.
- PaymentEventError and ValueError propagate failures and mark events as failed.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-183](file://backend/apps/payments/webhook.py#L55-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

### Data Integrity Constraints
- Payment:
  - Unique non-empty payment_intent_id and payment_id.
  - One active QR Ph intent per order while pending and not superseded.
- Refund:
  - Unique non-empty gateway_refund_id.
- WebhookEvent:
  - Unique (provider, event_id) when event_id present.
  - Unique (provider, payload_hash) when event_id absent.
- SalesEntry:
  - Unique per payment/refund with matching kind.
- Order:
  - Amount paid clamped to subtotal; balance due computed.

These constraints prevent double-counting, duplicate gateway operations, and inconsistent state under concurrent webhook delivery.

**Section sources**
- [models.py:38-58](file://backend/apps/payments/models.py#L38-L58)
- [models.py:91-98](file://backend/apps/payments/models.py#L91-L98)
- [models.py:152-163](file://backend/apps/payments/models.py#L152-L163)
- [models.py:235-249](file://backend/apps/payments/models.py#L235-L249)

### Security Considerations for Financial Data
- Webhook signature verification uses HMAC-SHA256 with configurable tolerance window.
- PayMongo client uses HTTP Basic auth with secret key; errors are logged server-side but not exposed to clients.
- Raw provider payloads are stored in JSON fields for audit; sensitive values should be minimized.
- Refund requests require idempotency keys and validate remaining balances.
- Sales dashboard endpoints are admin-only; settings write endpoints enforce shop admin permissions.

**Section sources**
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [paymongo.py:60-84](file://backend/apps/payments/paymongo.py#L60-L84)
- [refunds.py:126-198](file://backend/apps/payments/refunds.py#L126-L198)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)

## Dependency Analysis
High-level dependencies:
- Payment depends on Order and PayMongo client for QR Ph workflows.
- Refund depends on Payment and PayMongo client for refund operations.
- WebhookEvent depends on lifecycle and refund services for event application.
- SalesEntry depends on Payment and Refund for ledger recording.
- Order depends on PricingSettings indirectly via payment_type validation and partial payment rules.

```mermaid
classDiagram
class Order {
+tracking_id
+subtotal
+amount_paid
+payment_type
+payment_method
+balance_due()
+is_paid_in_full()
+refunded_amount()
}
class Payment {
+idempotency_key
+payment_intent_id
+payment_id
+amount
+currency
+method
+status
+qr_image_url
+checkout_expires_at
+paid_at
+refund_status
+raw_response
}
class Refund {
+amount
+reason
+method
+idempotency_key
+gateway_refund_id
+status
+attempt_count
+next_retry_at
+error_code
+request_id
}
class WebhookEvent {
+provider
+event_id
+event_type
+payload_hash
+payload
+status
+received_at
+processed_at
+attempt_count
+error_code
}
class SalesEntry {
+kind
+amount
+method
+tracking_id
+occurred_at
+record_payment(payment)
+record_refund(refund, reason)
}
class PayMongoClient {
+create_payment_intent(...)
+create_payment_method(...)
+attach_payment_method(...)
+create_refund(...)
+retrieve_refund(...)
}
Order "1" --> "many" Payment : "has"
Payment "1" --> "many" Refund : "has"
Payment "1" --> "many" SalesEntry : "records"
Refund "1" --> "many" SalesEntry : "records"
Payment --> PayMongoClient : "uses"
Refund --> PayMongoClient : "uses"
WebhookEvent --> Payment : "applies"
WebhookEvent --> Refund : "applies"
```

**Diagram sources**
- [orders_models.py:27-138](file://backend/apps/orders/models.py#L27-L138)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)

**Section sources**
- [orders_models.py:27-138](file://backend/apps/orders/models.py#L27-L138)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)

## Performance Considerations
- Use database indexes on frequently filtered fields:
  - Payment: (order, status), (status, created_at).
  - WebhookEvent: payload_hash, event_id.
  - SalesEntry: occurred_at, kind.
- Avoid float arithmetic for monetary values; all amounts are integers in centavos.
- Enforce idempotency at both API and database levels to reduce redundant work during webhook retries.
- Prefer atomic transactions and row locking (select_for_update) around critical paths like payment confirmation and refund completion.
- Keep webhook processing asynchronous where possible to avoid blocking request cycles.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid webhook signature:
  - Ensure PAYMONGO_WEBHOOK_SECRET is configured and header parsing tolerates multiple digest formats.
  - Check timestamp tolerance setting.
- Duplicate webhook events:
  - Verify payload_hash uniqueness and event_id uniqueness constraints.
  - Inspect WebhookEvent.status for duplicates.
- Payment amount mismatch:
  - Validate resource.amount equals Payment.amount and currency matches.
  - Review lifecycle.apply_payment_event error codes.
- Refund amount or currency mismatch:
  - Confirm Refund.amount and Payment.currency match provider response.
  - Check refunds.apply_refund_event validations.
- QR image not rendering:
  - Ensure image_url is normalized to data URL or HTTP URL.
  - In mock mode, verify placeholder generation.

Operational tips:
- Use the admin “Test Connection” endpoint to exercise intent, payment method, and attach steps.
- Use simulation only in mock mode to confirm payment.paid flow end-to-end.
- Monitor counters and events emitted for webhook and refund failures.

**Section sources**
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:55-183](file://backend/apps/payments/webhook.py#L55-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-533](file://backend/apps/payments/refunds.py#L418-L533)

## Conclusion
The payment schema centers on a robust Payment model linked to Orders, with explicit support for QR Ph checkout, partial payments, and comprehensive refund handling. WebhookEvent ensures durable, idempotent reconciliation, while SalesEntry provides an append-only ledger for accurate financial reporting. Constraints and validations protect data integrity, and security measures safeguard sensitive financial operations. Together, these components form a reliable foundation for payment processing in the printing service.

[No sources needed since this section summarizes without analyzing specific files]