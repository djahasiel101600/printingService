# Webhook Handling

<cite>
**Referenced Files in This Document**
- [webhook.py](file://backend/apps/payments/webhook.py)
- [views.py](file://backend/apps/payments/views.py)
- [urls.py](file://backend/apps/payments/urls.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
- [models.py](file://backend/apps/payments/models.py)
- [tests.py](file://backend/apps/payments/tests.py)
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

This document describes the webhook handling implementation for PayMongo payment notifications. It explains how the endpoint receives events, verifies signatures, validates payloads, applies idempotent processing, and transitions local payment state. It also documents supported event types, payload structure, error responses, retry behavior, security considerations, and testing strategies.

The webhook is designed to be safe under duplicate delivery, worker retries, and provider retransmission. It persists every received event before mutating payment state, rejects conflicting payloads, and routes processing through a durable task queue with reconciliation.

## Project Structure

The webhook functionality lives in the payments application:

- The HTTP endpoint is defined as `WebhookView` in `views.py`.
- URL routing maps `/payments/webhook/` to that view in `urls.py`.
- Payload parsing, deduplication, and asynchronous processing live in `webhook.py`.
- Payment lifecycle transitions are implemented in `lifecycle.py`.
- Celery tasks handle durable processing and reconciliation in `tasks.py`.
- PayMongo client helpers and mock mode live in `paymongo.py`.
- Persistence models including `Payment`, `Refund`, and `WebhookEvent` live in `models.py`.
- Tests demonstrate signed webhook submission and rejection behavior in `tests.py`.

```mermaid
graph TB
Provider["PayMongo"] --> Endpoint["WebhookView<br/>POST /api/payments/webhook/"]
Endpoint --> Signature["Signature verification"]
Signature --> Receive["receive_webhook()"]
Receive --> Deduplicate["WebhookEvent persistence<br/>and deduplication"]
Deduplicate --> Task["process_webhook_event()<br/>Celery task"]
Task --> Process["process_webhook_event()<br/>business logic"]
Process --> Lifecycle["apply_payment_event()<br/>or refund handler"]
Lifecycle --> Models["Payment / Refund / SalesEntry"]
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

**Section sources**
- [urls.py:14-22](file://backend/apps/payments/urls.py#L14-L22)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)

## Core Components

### Webhook HTTP Endpoint

`WebhookView` accepts POST requests from PayMongo at `/api/payments/webhook/`. Its responsibilities include:

- Rejecting requests when `PAYMONGO_WEBHOOK_SECRET` is missing.
- Verifying the `Paymongo-Signature` header against the raw request body.
- Persisting and deduplicating the event through `receive_webhook()`.
- Returning a stable 200 response containing the persisted event identifier and whether it was a duplicate.
- Returning 409 when an existing event ID has a conflicting payload hash.

The signature verifier supports multiple digest keys, including legacy `v1`, test `te`, and live `li` values. It enforces a configurable timestamp tolerance before computing the HMAC.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)

### Event Parsing and Deduplication

`parse_event()` extracts a normalized event object from nested PayMongo payload structures. It returns:

- `event_id`
- `event_type`
- `resource_type`
- `resource`

`payload_hash()` computes a SHA-256 digest of either the raw request body or a canonical JSON representation.

`receive_webhook()` performs atomic persistence and deduplication:

- It parses the event.
- It computes the payload digest.
- It creates or retrieves a `WebhookEvent` row using provider and event identity.
- If the same event ID arrives with a different payload, it raises `WebhookPayloadConflict`.
- On first creation, it schedules background processing via `_enqueue_event()`.
- It emits observability events for received, duplicate, rejected, and enqueue failures.

**Section sources**
- [webhook.py:35-52](file://backend/apps/payments/webhook.py#L35-L52)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)

### Background Processing

Background processing is intentionally decoupled from the HTTP request. `_enqueue_event()` calls `process_webhook_event.delay(event_id)` and logs if queuing fails. A reconciliation task can later requeue stuck events.

`process_webhook_event(event_id)` is both the Celery task entry point and the business function used by the task. It:

- Locks the event row.
- Skips already processed or ignored events.
- Marks the event as processing and increments attempt count.
- Parses the stored payload.
- Routes refund events or payment events.
- Applies lifecycle transitions.
- Records success, ignore, or failure status.
- Emits metrics and observability events.

**Section sources**
- [webhook.py:25-33](file://backend/apps/payments/webhook.py#L25-L33)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [tasks.py:20-32](file://backend/apps/payments/tasks.py#L20-L32)
- [tasks.py:50-61](file://backend/apps/payments/tasks.py#L50-L61)

### Payment Lifecycle Transitions

`apply_payment_event()` validates and mutates payment state atomically. For `payment.paid`, it validates amount, currency, intent identifiers, and gateway payment uniqueness before marking the payment paid, updating order totals, transitioning order status, recording sales entries, notifying recipients, and requesting refunds for unexpected late payments.

For `payment.failed` and `qrph.expired`, it marks the payment failed or expired without reapplying if already paid or refunded.

Unknown or inconsistent events return `"ignored"` or raise `PaymentEventError`.

**Section sources**
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

## Architecture Overview

The webhook architecture separates validation, persistence, and mutation into distinct layers.

```mermaid
sequenceDiagram
participant Provider as "PayMongo"
participant View as "WebhookView"
participant Verify as "_signature_valid()"
participant Store as "receive_webhook()"
participant Queue as "process_webhook_event()"
participant Worker as "Celery worker"
participant Logic as "process_webhook_event()"
participant State as "lifecycle.apply_payment_event()"
participant DB as "Database"
Provider->>View : POST /api/payments/webhook/
View->>Verify : Validate Paymongo-Signature
Verify-->>View : True or False
alt Invalid signature
View-->>Provider : 400 invalid_signature
else Valid signature
View->>Store : receive_webhook(payload, raw_body)
Store->>DB : Create or find WebhookEvent
Store-->>View : event, created
View-->>Provider : 200 received
Store->>Queue : process_webhook_event.delay(event_id)
Queue->>Worker : Celery task execution
Worker->>Logic : process_webhook_event(event_id)
Logic->>State : apply_payment_event(payment, event_type, resource)
State->>DB : Update Payment, Order, SalesEntry
Logic-->>Worker : PROCESSED, IGNORED, or FAILED
end
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [tasks.py:20-32](file://backend/apps/payments/tasks.py#L20-L32)

## Detailed Component Analysis

### Webhook Endpoint Behavior

| Aspect | Behavior |
|---|---|
| Path | `/api/payments/webhook/` |
| Method | POST |
| Authentication | None; relies on signature verification |
| Required Header | `Paymongo-Signature` |
| Missing Secret Response | 503 with code `webhook_unavailable` |
| Invalid Signature Response | 400 with code `invalid_signature` |
| Conflicting Payload Response | 409 with code `webhook_event_conflict` |
| Success Response | 200 with `event_id` and `duplicate` flag |

The endpoint never exposes internal exception details. It records failures through counters and observability events.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)

### Signature Verification Flow

```mermaid
flowchart TD
Start(["Request Received"]) --> ReadHeader["Read Paymongo-Signature header"]
ReadHeader --> ParseParts["Parse comma-separated key=value pairs"]
ParseParts --> ExtractTimestamp["Extract t value"]
ExtractTimestamp --> ToleranceCheck{"Within PAYMONGO_WEBHOOK_TOLERANCE_SECONDS?"}
ToleranceCheck --> |No| Reject["Return invalid_signature"]
ToleranceCheck --> |Yes| BuildSigned["Build '<timestamp>.' + raw_body"]
BuildSigned --> ComputeHMAC["Compute SHA-256 HMAC with secret"]
ComputeHMAC --> CompareKeys["Compare v1, te, li keys"]
CompareKeys --> Match{"Any key matches?"}
Match --> |No| Reject
Match --> |Yes| Accept["Accept webhook"]
```

**Diagram sources**
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)

### Payload Validation and Idempotency

Idempotency is enforced at two levels:

1. **HTTP layer**: Duplicate event IDs with identical payloads are accepted but marked as duplicates.
2. **Business layer**: Payment lifecycle functions reject duplicate paid states, mismatched amounts, mismatched currencies, mismatched intent identifiers, and duplicate gateway payment identifiers.

If an event ID is reused with a different payload, `receive_webhook()` raises `WebhookPayloadConflict`, which the view converts into a 409 conflict response.

**Section sources**
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

### Supported Webhook Event Types

| Event Type | Local Effect | Notes |
|---|---|---|
| `payment.paid` | Marks payment paid, updates order totals, transitions order, records sales entry, notifies recipient | Validates amount, currency, intent ID, and gateway payment uniqueness |
| `payment.failed` | Marks payment failed | Ignored if already paid or refunded |
| `qrph.expired` | Marks payment expired | Ignored if already paid or refunded |
| `refund.*` | Applies refund event to matching refund or pending refund | Looks up refund by gateway refund ID or payment refund |

Unsupported event types are recorded as ignored.

**Section sources**
- [webhook.py:114-149](file://backend/apps/payments/webhook.py#L114-L149)
- [lifecycle.py:105-214](file://backend/apps/payments/lifecycle.py#L105-L214)

### Payload Structure

The webhook parser expects a nested PayMongo-style payload. The normalized result contains:

| Field | Source | Description |
|---|---|---|
| `event_id` | `data.id` | Provider event identifier, truncated to 128 characters |
| `event_type` | `data.attributes.type` | Event type string |
| `resource_type` | `data.attributes.data.type` | Resource type such as `payment_intent` |
| `resource` | `data.attributes.data.attributes` | Resource attributes used by lifecycle handlers |

Payment events use `payment_intent_id` or `id` depending on resource type. Refund events use `id` or `payment_id` to locate the related refund.

**Section sources**
- [webhook.py:35-45](file://backend/apps/payments/webhook.py#L35-L45)
- [webhook.py:114-149](file://backend/apps/payments/webhook.py#L114-L149)

### Retry and Reconciliation Mechanisms

Retries are handled by Celery:

- `process_webhook_event` has `max_retries=5` and `default_retry_delay=30`.
- Failures increment webhook failure counters and emit observability events.
- `reconcile_webhooks` finds events stuck in `received` or `processing` for more than five minutes and requeues them.

Refund reconciliation uses exponential backoff for transient provider errors and distinguishes transient failures from permanent rejections.

**Section sources**
- [tasks.py:20-32](file://backend/apps/payments/tasks.py#L20-L32)
- [tasks.py:50-61](file://backend/apps/payments/tasks.py#L50-L61)
- [tasks.py:64-80](file://backend/apps/payments/tasks.py#L64-L80)
- [tasks.py:83-104](file://backend/apps/payments/tasks.py#L83-L104)

### Error Handling

| Scenario | Response or Behavior |
|---|---|
| Missing webhook secret | 503 with code `webhook_unavailable` |
| Invalid or expired signature | 400 with code `invalid_signature` |
| Duplicate event ID with conflicting payload | 409 with code `webhook_event_conflict` |
| Unknown event type | Event marked as ignored |
| Payment event inconsistency | Event marked as failed with error code |
| Refund event inconsistency | Event marked as failed with error code |
| Task failure | Counter incremented, observability event emitted, task retried |

**Section sources**
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)
- [webhook.py:80-97](file://backend/apps/payments/webhook.py#L80-L97)
- [webhook.py:150-183](file://backend/apps/payments/webhook.py#L150-L183)
- [tasks.py:20-32](file://backend/apps/payments/tasks.py#L20-L32)

### Security Considerations

- The endpoint does not use session authentication; trust is established through `Paymongo-Signature`.
- The webhook secret must be configured as `PAYMONGO_WEBHOOK_SECRET`.
- Timestamp tolerance prevents replay attacks beyond the configured window.
- HMAC comparison uses constant-time comparison for each candidate digest key.
- Internal exceptions are not exposed to providers.
- Failed webhooks are counted and emitted as observability events.
- Mock mode and simulation endpoints are restricted by environment settings.

**Section sources**
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [urls.py:24-28](file://backend/apps/payments/urls.py#L24-L28)

### Testing Strategies

Tests demonstrate:

- Signed webhook submission using `t=<timestamp>,te=<digest>`.
- Rejection of unsigned requests.
- Routing of the webhook path.
- Admin connection testing that exercises intent creation, payment method creation, and attachment.
- Simulation endpoint availability only under mock mode and non-production environments.

Recommended testing practices:

- Always sign webhook payloads during tests.
- Include both valid and invalid timestamps.
- Test duplicate event ID behavior.
- Test unknown event types.
- Verify that failed signatures return 400.
- Verify that missing secrets return 503.
- Use the admin test-connection endpoint to validate live credentials without affecting production orders.

**Section sources**
- [tests.py:65-72](file://backend/apps/payments/tests.py#L65-L72)
- [tests.py:303-315](file://backend/apps/payments/tests.py#L303-L315)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)

## Dependency Analysis

```mermaid
graph LR
Views["views.WebhookView"] --> Signature["_signature_valid()"]
Views --> WebhookModule["webhook.receive_webhook()"]
WebhookModule --> Models["models.WebhookEvent"]
WebhookModule --> Tasks["tasks.process_webhook_event()"]
Tasks --> Business["webhook.process_webhook_event()"]
Business --> Lifecycle["lifecycle.apply_payment_event()"]
Business --> Refunds["refunds.apply_refund_event()"]
Lifecycle --> Models
Lifecycle --> Orders["orders.models.Order"]
Lifecycle --> Sales["models.SalesEntry"]
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

**Section sources**
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)

## Performance Considerations

- Signature verification is lightweight and operates on the raw request body.
- Payload hashing uses SHA-256 over either raw bytes or canonical JSON.
- Database writes are wrapped in atomic transactions.
- Payment mutations use row-level locking to prevent concurrent race conditions.
- Background processing avoids blocking the HTTP response.
- Reconciliation limits batch size to 200 events per run.
- Celery retries use bounded exponential backoff for refunds and fixed delays for webhooks.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

Common issues and their likely causes:

| Symptom | Likely Cause | Resolution |
|---|---|---|
| 503 `webhook_unavailable` | `PAYMONGO_WEBHOOK_SECRET` is empty | Configure the webhook secret |
| 400 `invalid_signature` | Missing, malformed, or expired signature | Ensure correct header and timestamp tolerance |
| 409 `webhook_event_conflict` | Same event ID with different payload | Inspect provider payload integrity and deduplication |
| Event stays `processing` | Worker unavailable or broker failure | Run `reconcile_webhooks` and check Celery workers |
| Event marked `failed` | Payment event inconsistency | Check amount, currency, intent ID, and gateway payment uniqueness |
| Refund event ignored | No matching refund found | Verify refund lookup by gateway refund ID or payment |
| Webhook not queued | Broker or task failure | Check enqueue logging and observability events |

**Section sources**
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)
- [webhook.py:80-97](file://backend/apps/payments/webhook.py#L80-L97)
- [webhook.py:150-183](file://backend/apps/payments/webhook.py#L150-L183)
- [tasks.py:20-32](file://backend/apps/payments/tasks.py#L20-L32)
- [tasks.py:50-61](file://backend/apps/payments/tasks.py#L50-L61)

## Conclusion

The webhook implementation provides secure, durable, and idempotent handling of PayMongo payment notifications. Signature verification protects the endpoint, while persistent event records and background processing ensure reliable delivery even under retries and provider retransmissions. Lifecycle validation prevents inconsistent state changes, and reconciliation tasks recover from transient failures. Testing utilities and strict error responses make integration predictable and observable.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Configuration Keys

| Key | Purpose |
|---|---|
| `PAYMONGO_WEBHOOK_SECRET` | Shared secret for HMAC signature verification |
| `PAYMONGO_WEBHOOK_TOLERANCE_SECONDS` | Allowed clock skew for webhook timestamps |
| `PAYMONGO_MOCK_MODE` | Enables in-memory PayMongo simulator |
| `PAYMONGO_SIMULATION_ENABLED` | Enables development-only webhook simulation endpoint |
| `PRODUCTION_MODE` | Restricts simulation and mock features in production |

**Section sources**
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [urls.py:24-28](file://backend/apps/payments/urls.py#L24-L28)