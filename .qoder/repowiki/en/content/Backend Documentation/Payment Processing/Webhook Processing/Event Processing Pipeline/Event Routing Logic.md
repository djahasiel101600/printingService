# Event Routing Logic

<cite>
**Referenced Files in This Document**
- [webhook.py](file://backend/apps/payments/webhook.py)
- [views.py](file://backend/apps/payments/views.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [services.py](file://backend/apps/payments/services.py)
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

This document explains how the printing service receives, validates, parses, and routes PayMongo webhook events into business logic. The supported event types are:

| Event type | Meaning | Primary handler |
|---|---|---|
| `payment.paid` | A QR Ph payment completed successfully | `apply_payment_event` in the payment lifecycle |
| `payment.failed` | A payment attempt failed | `apply_payment_event` in the payment lifecycle |
| `qrph.expired` | A QR checkout expired without payment | `apply_payment_event` in the payment lifecycle |
| `refund.*` | Refund lifecycle events such as `refund.succeeded`, `refund.processing`, `refund.failed`, `refund.canceled` | `apply_refund_event` in the refund module |

The routing mechanism is intentionally durable: every incoming webhook is persisted before any money-moving operation occurs, duplicates are rejected or ignored safely, and worker retries do not cause double payments or refunds.

## Project Structure

Event routing lives in the `payments` Django app under `backend/apps/payments`. The relevant files are:

- `views.py`: HTTP entry point for the PayMongo webhook endpoint.
- `webhook.py`: Payload parsing, idempotency, payload hashing, deduplication, and dispatch to background processing.
- `lifecycle.py`: Payment state transitions for `payment.paid`, `payment.failed`, and `qrph.expired`.
- `refunds.py`: Refund request, gateway reconciliation, and refund webhook application.
- `services.py`: Public orchestration helpers used by views and tests.
- `models.py`: Domain models including `Payment`, `Refund`, and `WebhookEvent`.

```mermaid
graph TB
Provider["PayMongo"] --> WebhookView["WebhookView<br/>HTTP POST /webhook"]
WebhookView --> Signature["Signature verification"]
Signature --> Receive["receive_webhook<br/>parse + persist + deduplicate"]
Receive --> Enqueue["Background task<br/>process_webhook_event"]
Enqueue --> Router["Event router"]
Router --> PaymentRouter["payment.paid<br/>payment.failed<br/>qrph.expired"]
Router --> RefundRouter["refund.*"]
PaymentRouter --> Lifecycle["apply_payment_event"]
RefundRouter --> RefundHandler["apply_refund_event"]
Lifecycle --> PaymentModel["Payment model"]
RefundHandler --> RefundModel["Refund model"]
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [models.py:8-32](file://backend/apps/payments/models.py#L8-L32)

## Core Components

### Webhook HTTP Entry Point

`WebhookView` is the public endpoint that accepts PayMongo webhooks. It performs three responsibilities before routing:

1. Verifies that a webhook secret is configured.
2. Validates the `Paymongo-Signature` header against the raw request body.
3. Delegates persistence and deduplication to `webhook.receive_webhook`.

If signature validation fails, the view returns a 400 response with an `invalid_signature` code. If the webhook secret is missing, it returns a 503 response with `webhook_unavailable`. A payload conflict between two different signed payloads sharing the same provider event ID returns 409 with `webhook_event_conflict`.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)

### Payload Parsing and Deduplication

`parse_event` extracts four fields from the nested PayMongo webhook shape:

| Parsed field | Source path | Purpose |
|---|---|---|
| `event_id` | `data.id` | Provider identity used for deduplication |
| `event_type` | `data.attributes.type` | Routing key |
| `resource_type` | `data.attributes.data.type` | Resource category such as `payment_intent` |
| `resource` | `data.attributes.data.attributes` | Business payload |

`payload_hash` computes a SHA-256 digest of either the raw request body or a canonical JSON representation. `receive_webhook` uses this digest to detect payload conflicts: if the same `event_id` arrives with a different signed body, the event is rejected rather than silently overwritten.

Deduplication is database-backed through `WebhookEvent`. New events are enqueued for background processing; duplicate events are acknowledged but not reprocessed.

**Section sources**
- [webhook.py:35-52](file://backend/apps/payments/webhook.py#L35-L52)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)

### Event Router

`process_webhook_event` is the central dispatcher. It loads the persisted `WebhookEvent` row under a row lock, marks it `PROCESSING`, increments the attempt counter, and then branches on `event_type`:

- Events starting with `refund.` are routed to refund handling.
- `payment.paid`, `payment.failed`, and `qrph.expired` are routed to payment lifecycle handling.
- Unknown event types are marked `IGNORED`.

For payment events, the router resolves the target `Payment` row using `payment_intent_id`. If the resource type is `payment_intent` but no explicit intent ID is present, it falls back to the resource `id`. If no matching payment exists, the event is marked `IGNORED`.

For refund events, the router first tries to resolve a `Refund` by `gateway_refund_id`. If that fails, it looks up a `Payment` by `payment_id` and selects an active refund attached to that payment. If neither can be resolved, the event is marked `IGNORED`.

**Section sources**
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

### Payment Lifecycle Handler

`apply_payment_event` applies one validated payment event inside an atomic transaction with row locks on both the order and the payment. Its validation rules include:

| Rule | Condition | Error code |
|---|---|---|
| Order consistency | Payment belongs to the locked order | `payment_order_mismatch` |
| Amount match | `payment.paid` amount equals stored amount | `payment_amount_mismatch` |
| Currency match | `payment.paid` currency equals stored currency | `payment_currency_mismatch` |
| Intent match | Explicit intent ID matches stored intent | `payment_intent_mismatch` |
| Gateway payment uniqueness | Gateway payment ID is not already attached elsewhere | `duplicate_gateway_payment` |

For `payment.paid`, the handler:

1. Rejects duplicate paid or refunded states.
2. Updates the payment status to `PAID`.
3. Records `paid_at`, `gateway_status`, `last_gateway_event_at`, and clears `failure_code`.
4. Updates the order’s `amount_paid`.
5. Transitions the order to `PENDING_REVIEW` when appropriate.
6. Records a sales ledger entry.
7. Emits a payment notification.
8. Requests an automatic refund if the payment arrived late.

For `payment.failed` and `qrph.expired`, the handler rejects already-paid or refunded payments and updates the payment status to `FAILED` or `EXPIRED` accordingly.

**Section sources**
- [lifecycle.py:17-29](file://backend/apps/payments/lifecycle.py#L17-L29)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

### Refund Event Handler

`apply_refund_event` applies refund webhooks without assuming success. It validates:

| Rule | Condition | Error code |
|---|---|---|
| Amount match | Optional amount must equal stored refund amount | `refund_amount_mismatch` |
| Currency match | Optional currency must match payment currency | `refund_currency_mismatch` |
| Identity match | Resource ID must match stored gateway refund ID | `refund_identity_mismatch` |
| Payment match | Resource payment ID must match stored payment ID | `refund_payment_mismatch` |

Supported refund event types include:

| Event type | Behavior |
|---|---|
| `refund.succeeded` | Completes the refund and updates payment and order balances |
| `refund.pending` | Marks the refund as processing with retry scheduling |
| `refund.processing` | Marks the refund as processing with retry scheduling |
| `refund.failed` | Marks the refund as failed |
| `refund.canceled` or `refund.cancelled` | Marks the refund as canceled |
| Other refund events | Returns `ignored` |

**Section sources**
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

## Architecture Overview

The end-to-end flow begins with PayMongo sending a signed webhook. The server verifies the signature, persists the event, and delegates processing to a background worker. The worker routes the event to the correct handler based on its type, validates the payload, and mutates only consistent domain state.

```mermaid
sequenceDiagram
participant Provider as "PayMongo"
participant View as "WebhookView"
participant Webhook as "webhook.receive_webhook"
participant Worker as "process_webhook_event"
participant Router as "Event router"
participant Lifecycle as "apply_payment_event"
participant Refund as "apply_refund_event"
participant DB as "Database"
Provider->>View : "POST /webhook with signed payload"
View->>View : "Verify Paymongo-Signature"
View->>Webhook : "receive_webhook(payload)"
Webhook->>DB : "Persist WebhookEvent"
Webhook-->>View : "Event record"
View-->>Provider : "200 received"
Worker->>DB : "Load WebhookEvent under lock"
Worker->>Router : "Dispatch by event_type"
alt "payment.paid, payment.failed, qrph.expired"
Router->>Lifecycle : "Apply payment event"
Lifecycle->>DB : "Update Payment and Order"
else "refund.*"
Router->>Refund : "Apply refund event"
Refund->>DB : "Update Refund, Payment, and Order"
else "unknown"
Router->>DB : "Mark IGNORED"
end
Worker-->>Worker : "Record processed, ignored, or failed"
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

## Detailed Component Analysis

### Event Type Detection Logic

Event type detection is performed after payload parsing. The router checks whether the event type starts with `refund.` or exactly matches one of the supported payment event strings. Unknown types are treated as ignorable rather than fatal.

```mermaid
flowchart TD
Start(["Parsed event"]) --> CheckRefund{"Starts with refund."}
CheckRefund --> |Yes| ResolveRefund["Resolve Refund by gateway_refund_id or payment_id"]
ResolveRefund --> RefundFound{"Refund found?"}
RefundFound --> |No| Ignore["Mark IGNORED"]
RefundFound --> |Yes| ApplyRefund["apply_refund_event"]
CheckRefund --> |No| CheckPayment{"Is payment.paid,<br/>payment.failed, or qrph.expired?"}
CheckPayment --> |No| Ignore
CheckPayment --> |Yes| ResolvePayment["Resolve Payment by payment_intent_id"]
ResolvePayment --> PaymentFound{"Payment found?"}
PaymentFound --> |No| Ignore
PaymentFound --> |Yes| ApplyPayment["apply_payment_event"]
```

**Diagram sources**
- [webhook.py:110-149](file://backend/apps/payments/webhook.py#L110-L149)

### Resource Mapping

Resource mapping differs between payment and refund events:

| Event group | Resolution strategy | Fallback behavior |
|---|---|---|
| `payment.paid`, `payment.failed`, `qrph.expired` | Look up `Payment` by `payment_intent_id`; fall back to resource `id` when resource type is `payment_intent` | Mark event `IGNORED` if no payment exists |
| `refund.*` | Look up `Refund` by `gateway_refund_id`; otherwise look up `Payment` by `payment_id` and select an active refund | Mark event `IGNORED` if no refund can be resolved |

**Section sources**
- [webhook.py:114-149](file://backend/apps/payments/webhook.py#L114-L149)

### Handler Selection Patterns

The handler selection follows a clear pattern:

1. Parse the event.
2. Persist and deduplicate.
3. Load the event under a row lock.
4. Branch on event type.
5. Resolve the business resource.
6. Validate the payload.
7. Apply the transition atomically.
8. Record outcome and emit observability metrics.

```mermaid
classDiagram
class WebhookView {
+post(request) Response
}
class WebhookModule {
+parse_event(payload) dict
+payload_hash(payload, raw_body) str
+receive_webhook(payload, raw_body) tuple
+process_webhook_event(event_id) str
}
class LifecycleModule {
+apply_payment_event(payment, event_type, resource, event_time) str
}
class RefundModule {
+apply_refund_event(refund, event_type, resource) str
}
class PaymentModel {
+status
+amount
+currency
+payment_intent_id
+payment_id
}
class RefundModel {
+status
+amount
+gateway_refund_id
+payment_id
}
WebhookView --> WebhookModule : "delegates"
WebhookModule --> LifecycleModule : "routes payment events"
WebhookModule --> RefundModule : "routes refund events"
LifecycleModule --> PaymentModel : "mutates"
RefundModule --> RefundModel : "mutates"
RefundModel --> PaymentModel : "references"
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:35-184](file://backend/apps/payments/webhook.py#L35-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [models.py:8-32](file://backend/apps/payments/models.py#L8-L32)

### Payment Event Validation Rules

`payment.paid` performs the strictest validation because it moves money and changes order state. The amount must be an integer, not a boolean, and must exactly match the stored payment amount. The currency must match the stored currency. An explicit intent ID must match the stored intent ID. A gateway payment ID must not already belong to another payment.

`payment.failed` and `qrph.expired` are less strict about payload content because they represent terminal failure or expiry states. They still reject already-paid or refunded payments and update the payment status accordingly.

**Section sources**
- [lifecycle.py:105-212](file://backend/apps/payments/lifecycle.py#L105-L212)

### Refund Event Validation Rules

Refund events validate amount, currency, identity, and payment linkage. A successful refund completes the refund record, updates the payment status to `REFUNDED` or `PAID` depending on whether the full amount was refunded, reduces the order’s `amount_paid`, records a sales ledger entry, and emits observability events.

**Section sources**
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

### Error Handling for Malformed Events

Malformed or inconsistent events are handled at multiple layers:

| Layer | Failure mode | Outcome |
|---|---|---|
| Signature validation | Missing or invalid `Paymongo-Signature` | 400 `invalid_signature` |
| Secret configuration | Webhook secret not configured | 503 `webhook_unavailable` |
| Payload conflict | Same event ID with different signed body | 409 `webhook_event_conflict` |
| Persistence | Broker enqueue failure | Event remains unenqueued; reconciliation retries later |
| Payment event | Inconsistent amount, currency, intent, or gateway ID | `PaymentEventError` with error code |
| Refund event | Inconsistent amount, currency, identity, or payment ID | `ValueError` with descriptive message |
| Unknown event type | No matching handler | Event marked `IGNORED` |
| Missing resource | No matching payment or refund | Event marked `IGNORED` |

Failed events are recorded with their error codes and attempt counts. Processed and ignored events clear previous error codes and record processing timestamps.

**Section sources**
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)
- [webhook.py:80-97](file://backend/apps/payments/webhook.py#L80-L97)
- [webhook.py:150-184](file://backend/apps/payments/webhook.py#L150-L184)
- [lifecycle.py:17-23](file://backend/apps/payments/lifecycle.py#L17-L23)
- [refunds.py:426-437](file://backend/apps/payments/refunds.py#L426-L437)

### Relationship Between Event Types and Business Logic Handlers

| Event type | Handler | Business effect |
|---|---|---|
| `payment.paid` | `apply_payment_event` | Sets payment to `PAID`, updates order balance, transitions order to `PENDING_REVIEW`, records sales entry, notifies staff, requests refund for late payments |
| `payment.failed` | `apply_payment_event` | Sets payment to `FAILED` |
| `qrph.expired` | `apply_payment_event` | Sets payment to `EXPIRED` |
| `refund.succeeded` | `apply_refund_event` | Completes refund, updates payment and order balances |
| `refund.processing` | `apply_refund_event` | Schedules retry |
| `refund.pending` | `apply_refund_event` | Schedules retry |
| `refund.failed` | `apply_refund_event` | Marks refund failed |
| `refund.canceled` or `refund.cancelled` | `apply_refund_event` | Marks refund canceled |

**Section sources**
- [lifecycle.py:105-212](file://backend/apps/payments/lifecycle.py#L105-L212)
- [refunds.py:443-487](file://backend/apps/payments/refunds.py#L443-L487)

## Dependency Analysis

The routing layer depends on several modules:

- `views.py` depends on `webhook.py` for receive and process functions.
- `webhook.py` depends on `lifecycle.py` for payment events and `refunds.py` for refund events.
- `lifecycle.py` depends on `models.py` for `Payment` and `SalesEntry`.
- `refunds.py` depends on `models.py` for `Refund`, `Payment`, and `SalesEntry`.
- `services.py` provides compatibility wrappers that delegate to `lifecycle.py` and `refunds.py`.

```mermaid
graph LR
Views["views.py"] --> Webhook["webhook.py"]
Webhook --> Lifecycle["lifecycle.py"]
Webhook --> Refunds["refunds.py"]
Lifecycle --> Models["models.py"]
Refunds --> Models
Services["services.py"] --> Lifecycle
Services --> Refunds
```

**Diagram sources**
- [views.py:27-30](file://backend/apps/payments/views.py#L27-L30)
- [webhook.py:14-16](file://backend/apps/payments/webhook.py#L14-L16)
- [lifecycle.py:14](file://backend/apps/payments/lifecycle.py#L14)
- [refunds.py:18](file://backend/apps/payments/refunds.py#L18)
- [services.py:12-13](file://backend/apps/payments/services.py#L12-L13)

**Section sources**
- [views.py:27-30](file://backend/apps/payments/views.py#L27-L30)
- [webhook.py:14-16](file://backend/apps/payments/webhook.py#L14-L16)
- [lifecycle.py:14](file://backend/apps/payments/lifecycle.py#L14)
- [refunds.py:18](file://backend/apps/payments/refunds.py#L18)
- [services.py:12-13](file://backend/apps/payments/services.py#L12-L13)

## Performance Considerations

The routing design favors durability over speed:

- Webhook receipt is synchronous and atomic, ensuring no mutation happens before persistence.
- Background processing avoids blocking the HTTP response while applying business logic.
- Row-level locking prevents race conditions during duplicate delivery or concurrent retries.
- Deduplication is enforced at the database level using `get_or_create` on `WebhookEvent`.
- Payload hashing detects replay attacks where the same event ID is resubmitted with a different signed body.
- Ignored events avoid unnecessary work when no matching payment or refund exists.

For high-throughput environments, monitor webhook enqueue failures, payload conflicts, and failed event counters. Reconciliation workers should retry broker failures transparently.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

Common issues and their resolution paths:

| Symptom | Likely cause | Where to inspect |
|---|---|---|
| 400 `invalid_signature` | Missing or malformed `Paymongo-Signature` header | `views._signature_valid` |
| 503 `webhook_unavailable` | Webhook secret not configured | `WebhookView.post` |
| 409 `webhook_event_conflict` | Same event ID with different signed payload | `webhook.receive_webhook` |
| Event marked `IGNORED` | No matching payment or refund | `webhook.process_webhook_event` |
| Event marked `FAILED` | Invalid amount, currency, intent, or identity | `lifecycle.apply_payment_event` or `refunds.apply_refund_event` |
| Duplicate payment risk | Missing idempotency or deduplication | `WebhookEvent` persistence and `Payment.payment_id` uniqueness |
| Late payment refund loop | Payment arrived after order cancellation or pickup | `lifecycle.apply_payment_event` late-payment branch |

When debugging, check the `WebhookEvent` table for `status`, `attempt_count`, `error_code`, and `processed_at`. For payment issues, inspect the `Payment` row’s `status`, `gateway_status`, `failure_code`, and `last_gateway_event_at`. For refund issues, inspect the `Refund` row’s `status`, `gateway_refund_id`, `error_code`, and `next_retry_at`.

**Section sources**
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)
- [webhook.py:80-97](file://backend/apps/payments/webhook.py#L80-L97)
- [webhook.py:150-184](file://backend/apps/payments/webhook.py#L150-L184)
- [lifecycle.py:105-212](file://backend/apps/payments/lifecycle.py#L105-L212)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

## Conclusion

The event routing mechanism separates concerns cleanly:

- `WebhookView` handles HTTP concerns and signature verification.
- `webhook.py` handles parsing, persistence, deduplication, and dispatch.
- `lifecycle.py` handles payment state transitions with strict validation.
- `refunds.py` handles refund lifecycle events with safe completion logic.
- `models.py` defines the domain state mutated by these handlers.

The system is designed to tolerate duplicate deliveries, provider inconsistencies, and malformed payloads while preserving financial correctness. Adding a new event type requires extending the router, adding validation in the appropriate handler, and recording the outcome in the webhook event record.

[No sources needed since this section summarizes without analyzing specific files]