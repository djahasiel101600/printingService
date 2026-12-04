# Transaction Management

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/payments/models.py)
- [services.py](file://backend/apps/payments/services.py)
- [views.py](file://backend/apps/payments/views.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [checkout.py](file://backend/apps/payments/checkout.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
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
This document explains transaction management and financial operations for the printing service. It focuses on:
- Payment and Refund models
- The payment lifecycle and refund state machine
- Financial adjustment tracking
- The append-only sales ledger
- Audit trail, data consistency, rollback behavior, and reconciliation
- Practical examples for creating transactions, processing refunds, and generating financial reports

The system is designed so that money movement is durable, auditable, and reconcilable even when external providers fail or deliver duplicate events.

## Project Structure
The relevant backend module lives under `backend/apps/payments`. Key responsibilities are split across focused files:
- Data models and append-only ledger: `models.py`
- Checkout orchestration and QR Ph intent creation: `checkout.py`
- Shared payment lifecycle transitions: `lifecycle.py`
- Refund requests, gateway calls, completion, and reconciliation: `refunds.py`
- Webhook receipt, parsing, deduplication, and dispatch: `webhook.py`
- Public API endpoints, dashboard, and webhook signature verification: `views.py`
- Provider client wrapper: `paymongo.py`
- Service helpers used by views and tests: `services.py`
- Historical backfill migration for the ledger: `migrations/0004_backfill_sales_entries.py`

```mermaid
graph TB
Client["Client / Admin UI"] --> Views["views.py<br/>CheckoutView, SalesDashboardView,<br/>WebhookView, SalesEntryListView"]
Views --> Services["services.py"]
Services --> Checkout["checkout.py"]
Services --> Lifecycle["lifecycle.py"]
Services --> Refunds["refunds.py"]
Views --> Webhook["webhook.py"]
Webhook --> Lifecycle
Webhook --> Refunds
Checkout --> PayMongo["paymongo.py"]
Lifecycle --> Models["models.py"]
Refunds --> Models
Webhook --> Models
Views --> Models
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)
- [services.py:59-119](file://backend/apps/payments/services.py#L59-L119)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [models.py:8-37](file://backend/apps/payments/models.py#L8-L37)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-131](file://backend/apps/payments/models.py#L104-L131)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

**Section sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)
- [services.py:59-119](file://backend/apps/payments/services.py#L59-L119)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [models.py:8-37](file://backend/apps/payments/models.py#L8-L37)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-131](file://backend/apps/payments/models.py#L104-L131)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Core Components
- Payment: Represents a QR Ph checkout intent attached to an order. Tracks amount, currency, method, status, gateway identifiers, timestamps, failure codes, and raw provider responses. Enforces uniqueness and one active QR intent per order.
- Refund: Represents a request to return funds from a Payment. Supports partial refunds, idempotency keys, retry scheduling, and audit fields.
- FinancialAdjustment: An audited record of post-payment price changes. Captures signed delta, old/new subtotals, actor, and links to related Payment or Refund without silently mutating quotes.
- SalesEntry: Append-only ledger row written when money moves. Each payment and refund creates exactly one entry; rows survive order deletion through SET_NULL and snapshot fields.
- WebhookEvent: Durable, deduplicated event log for provider webhooks with payload hash and processing status.

Key design principles:
- Idempotency: Unique constraints and idempotency keys prevent duplicates.
- Atomicity: Row-level locks and transactions protect concurrent mutations.
- Auditability: Activity logging, snapshots, and append-only ledger ensure traceability.
- Reconciliation: Retry queues, next_retry_at scheduling, and explicit reconcile functions recover from transient failures.

**Section sources**
- [models.py:8-37](file://backend/apps/payments/models.py#L8-L37)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-131](file://backend/apps/payments/models.py#L104-L131)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Architecture Overview
The flow begins at the API layer and routes through services into domain logic. Provider interactions go through a dedicated client. Webhooks are received, validated, persisted, and processed asynchronously.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Views as "views.py"
participant Svc as "services.py"
participant Chk as "checkout.py"
participant PM as "paymongo.py"
participant LC as "lifecycle.py"
participant Mod as "models.py"
Client->>Views : POST /checkout
Views->>Svc : create_checkout(order, payment_type)
Svc->>Chk : get_or_create_checkout_intent(order, payment_type)
Chk->>PM : create_payment_intent()
Chk->>PM : create_payment_method()
Chk->>PM : attach_payment_method()
PM-->>Chk : intent, method, QR image URL
Chk->>Mod : persist Payment row
Chk-->>Views : Payment object
Views-->>Client : QR image URL and expiry
Note over Views,LC : Later, provider sends payment.paid webhook
Views->>Views : verify signature
Views->>Svc : receive_webhook(payload)
Svc->>LC : apply_payment_event(payment, "payment.paid", resource)
LC->>Mod : update Payment, Order, write SalesEntry
LC-->>Views : applied
Views-->>Client : 200 OK
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [services.py:59-92](file://backend/apps/payments/services.py#L59-L92)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [models.py:8-37](file://backend/apps/payments/models.py#L8-L37)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Detailed Component Analysis

### Payment Model and State Machine
Payment tracks the lifecycle of a QR Ph checkout. States include pending, paid, failed, expired, and refunded. Transitions are enforced by shared lifecycle logic and webhook processing.

```mermaid
stateDiagram-v2
[*] --> Pending : "create_checkout_intent()"
Pending --> Paid : "apply_payment_event('payment.paid')"
Pending --> Failed : "apply_payment_event('payment.failed')"
Pending --> Expired : "apply_payment_event('qrph.expired')"
Paid --> Refunded : "refund completes (full)"
Paid --> Paid : "partial refund"
Refunded --> [*]
Failed --> [*]
Expired --> [*]
```

Important behaviors:
- One active QR intent per order is enforced by a conditional unique constraint.
- Amount and currency mismatches raise explicit errors during event application.
- Late payments after cancellation or pickup selection are recorded but flagged and trigger automatic refund requests.

**Diagram sources**
- [models.py:8-37](file://backend/apps/payments/models.py#L8-L37)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)

**Section sources**
- [models.py:8-37](file://backend/apps/payments/models.py#L8-L37)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)

### Refund Model and State Machine
Refunds support partial and full returns. They track attempt counts, retry schedules, error codes, and audit fields. Terminal states are succeeded, failed, and canceled; unknown requires reconciliation.

```mermaid
stateDiagram-v2
[*] --> Requested : "request_refund()"
Requested --> Processing : "process_refund_now()"
Processing --> Succeeded : "gateway confirms success"
Processing --> Failed : "gateway rejects"
Processing --> Canceled : "duplicate or cancel"
Processing --> Unknown : "amount/currency mismatch"
Requested --> Succeeded : "cash refund completes immediately"
Succeeded --> [*]
Failed --> [*]
Canceled --> [*]
Unknown --> Processing : "reconcile_refund_now()"
```

Key guarantees:
- Idempotency keys prevent duplicate refund requests.
- Completed refunds cannot exceed the original payment amount.
- Cash refunds complete synchronously; gateway refunds are enqueued and retried with exponential backoff.

**Diagram sources**
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

**Section sources**
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

### Financial Adjustment Tracking
FinancialAdjustment records post-payment price changes with a signed delta and before/after subtotals. It never mutates the quote silently and links to the originating Payment or Refund for traceability.

Design highlights:
- Actor attribution and reason capture support compliance reviews.
- Delta is signed centavos added to the order subtotal.
- Old and new subtotals provide immutable evidence of change.

**Section sources**
- [models.py:104-131](file://backend/apps/payments/models.py#L104-L131)

### Sales Ledger System
SalesEntry is the shop’s book of record. Entries are appended when money moves and are never deleted. Net sales equal gross payments minus refunds. Deleting a paid order triggers a refund first, preserving both the ledger and net correctness.

Ledger methods:
- `record_payment`: Creates one payment entry per confirmed payment; idempotent against webhook retries.
- `record_refund`: Creates one refund entry per completed refund; supports partial refunds.

Reporting:
- `SalesDashboardView` aggregates gross, refunds, net, counts, daily totals, and per-method breakdowns.
- `SalesEntryListView` provides paginated access filtered by kind, method, and tracking ID search within a date window.

**Section sources**
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)
- [views.py:487-514](file://backend/apps/payments/views.py#L487-L514)

### Webhook Receipt and Deduplication
WebhookEvent persists every provider event with a payload hash and processes it asynchronously. Duplicate payloads with conflicting hashes are rejected. Processing updates Payment or Refund state and writes ledger entries.

```mermaid
flowchart TD
Start(["Receive webhook"]) --> Verify["Verify signature and secret"]
Verify --> |Invalid| Reject["Reject with code invalid_signature"]
Verify --> |Valid| Persist["Persist WebhookEvent with payload_hash"]
Persist --> Dedupe{"Duplicate event_id or payload_hash?"}
Dedupe --> |Yes| Ignore["Return existing event"]
Dedupe --> |No| Enqueue["Enqueue worker process_webhook_event"]
Enqueue --> Dispatch{"Event type?"}
Dispatch --> |payment.paid| ApplyPay["apply_payment_event(...)"]
Dispatch --> |payment.failed| ApplyFail["apply_payment_event(...)"]
Dispatch --> |qrph.expired| ApplyExp["apply_payment_event(...)"]
Dispatch --> |refund.*| ApplyRef["apply_refund_event(...)"]
ApplyPay --> Done(["Mark PROCESSED or IGNORED"])
ApplyFail --> Done
ApplyExp --> Done
ApplyRef --> Done
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

### Checkout Orchestration
Checkout creates or reuses a durable Payment row, then calls the provider to create an intent, payment method, and attachment. QR image URLs and expiry times are normalized and stored. Stale intents are superseded or expired.

Key behaviors:
- Two-phase atomicity: local row committed before provider calls; provider IDs saved as soon as known.
- Expiry handling normalizes ISO strings and numeric timestamps.
- Failure codes are captured without exposing raw provider text to clients.

**Section sources**
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [services.py:18-57](file://backend/apps/payments/services.py#L18-L57)

### Cash Payments and Manual Recording
Cash payments are recorded atomically with idempotency keys. The order balance is updated, pricing lock time is set if missing, and the order transitions to pending review. A sales entry is created and notifications are sent.

**Section sources**
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)

### Refund Processing and Reconciliation
Refund processing submits a gateway refund, validates amounts and currencies, handles transient failures with retry scheduling, and completes only on confirmed success. Reconciliation retrieves the current gateway state and applies the correct outcome.

```mermaid
flowchart TD
Req(["request_refund(payment)"]) --> Validate["Validate amount and idempotency key"]
Validate --> Create["Create Refund row"]
Create --> Method{"method == cash?"}
Method --> |Yes| CompleteCash["_complete_refund(refund)"]
Method --> |No| Enqueue["_enqueue_refund(refund_id)"]
Enqueue --> Process["process_refund_now(refund_id)"]
Process --> Gateway["PayMongoClient.create_refund(...)"]
Gateway --> Result{"Status"}
Result --> |success| Complete["_complete_refund(refund)"]
Result --> |pending| Schedule["Set PROCESSING + next_retry_at"]
Result --> |failed| Fail["Set FAILED + completed_at"]
Result --> |unknown| Recon["Set UNKNOWN + schedule reconcile"]
Complete --> Ledger["SalesEntry.record_refund(...)"]
Fail --> Audit["Audit failure"]
Recon --> Reconcile["reconcile_refund_now(refund_id)"]
```

**Diagram sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

**Section sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

## Dependency Analysis
The payments app depends on orders, accounts, activity logging, common utilities, and the PayMongo provider client. Views expose public and admin endpoints; services coordinate checkout and refunds; lifecycle and webhook modules enforce consistent state transitions.

```mermaid
graph LR
Orders["apps.orders.models.Order"] --> Payments["payments.models.Payment"]
Accounts["accounts.User"] --> Refunds["payments.models.Refund"]
Activity["apps.activitylog.services"] --> Refunds
Metrics["apps.common.metrics"] --> Webhook["payments.webhook"]
Observability["apps.common.observability"] --> Checkout["payments.checkout"]
Pricing["apps.pricing.models.PricingSettings"] --> Checkout
PayMongo["payments.paymongo.PayMongoClient"] --> Checkout
PayMongo --> Refunds
Lifecycle["payments.lifecycle"] --> Orders
Lifecycle --> Payments
Webhook --> Lifecycle
Webhook --> Refunds
Views["payments.views"] --> Services["payments.services"]
Views --> Webhook
Views --> Models["payments.models"]
```

**Diagram sources**
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)

**Section sources**
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)

## Performance Considerations
- Use indexed fields for frequent queries: `order`, `status`, `created_at`, `occurred_at`, `kind`, `tracking_id`, `payload_hash`, and `next_retry_at`.
- Prefer aggregation on the ledger rather than recomputing from Orders/Payments to avoid cascading deletes affecting reports.
- Keep provider calls serialized around checkout and webhook processing to prevent race conditions.
- Batch reconciliation jobs should target `next_retry_at` windows to minimize unnecessary provider calls.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid webhook signature: Ensure `PAYMONGO_WEBHOOK_SECRET` is configured and headers match expected format.
- Payload conflict: A reused event ID with a different payload is rejected; inspect `WebhookEvent.payload_hash`.
- Payment amount or currency mismatch: Event validation fails; confirm provider payload matches local Payment.
- Refund amount mismatch or currency mismatch: Refund processing sets `UNKNOWN` and schedules reconciliation.
- Gateway unavailable: Refund status remains `REQUESTED` with exponential backoff; retry automatically.
- Duplicate gateway refund: Local Refund is marked `CANCELED`; investigate provider-side duplication.
- Missing gateway refund ID: Reconciliation will call `process_refund_now` to submit the refund.

Operational checks:
- Use the test connection endpoint to validate PayMongo credentials and QR generation.
- Use simulation endpoints in mock mode to exercise payment confirmation flows safely.
- Inspect `WebhookEvent.status` and `error_code` for failed or ignored events.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [refunds.py:259-415](file://backend/apps/payments/refunds.py#L259-L415)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

## Conclusion
The transaction management system ensures durable, auditable, and reconcilable financial operations. Payments and refunds follow strict state machines with idempotency and atomicity. The append-only sales ledger provides a reliable source of truth for reporting, while webhook deduplication and reconciliation handle provider reliability. Financial adjustments are fully traced, and rollback mechanisms preserve consistency across all mutations.

[No sources needed since this section summarizes without analyzing specific files]