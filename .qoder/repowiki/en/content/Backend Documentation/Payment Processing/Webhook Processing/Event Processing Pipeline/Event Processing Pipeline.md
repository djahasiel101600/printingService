# Event Processing Pipeline

<cite>
**Referenced Files in This Document**
- [celery.py](file://backend/print_service/celery.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [services.py](file://backend/apps/payments/services.py)
- [models.py](file://backend/apps/payments/models.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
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
This document explains the asynchronous event processing pipeline used for payment-related events. It covers how Celery tasks queue and process webhook events, how events are routed by type, how status transitions are enforced, and how idempotency, retries, error handling, transaction boundaries, database locking, and recovery work together to keep payments reliable.

The pipeline is centered on durable webhook receipt, deduplication, task queuing, and stateful processing of payment and refund events. The primary event types handled include `payment.paid`, `payment.failed`, `qrph.expired`, and refund lifecycle events.

## Project Structure
The relevant code lives under the payments application and the shared Celery configuration:

- Celery application and routing: `backend/print_service/celery.py`
- Task definitions and reconciliation jobs: `backend/apps/payments/tasks.py`
- Webhook receipt, parsing, routing, and idempotent processing: `backend/apps/payments/webhook.py`
- Payment orchestration helpers and service wrappers: `backend/apps/payments/services.py`
- Domain models including payment intent, refund, webhook event, sales ledger, and settings: `backend/apps/payments/models.py`
- PayMongo client and mock support: `backend/apps/payments/paymongo.py`
- Public API views that create checkout sessions and expose settings: `backend/apps/payments/views.py`

```mermaid
graph TB
Client["Client or Gateway"] --> Webhook["Webhook Endpoint<br/>receive_webhook()"]
Webhook --> Enqueue["Celery Queue<br/>process_webhook_event.delay()"]
Enqueue --> Worker["Celery Worker"]
Worker --> Process["process_webhook_event()<br/>select_for_update + apply_payment_event()"]
Process --> PaymentModel["Payment Model<br/>status transitions"]
Process --> RefundModel["Refund Model<br/>refund lifecycle"]
Process --> SalesLedger["SalesEntry Ledger<br/>append-only records"]
Reconcile["reconcile_webhooks()<br/>reconcile_refunds()"] --> Enqueue
```

**Diagram sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [webhook.py:55-183](file://backend/apps/payments/webhook.py#L55-L183)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

**Section sources**
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)

## Core Components
- Celery application and routing define queues and worker behavior.
- Webhook receipt persists and deduplicates provider events before any mutation.
- Celery tasks wrap webhook processing and refunds with retry and observability.
- Models define durable states for payments, refunds, webhook events, and append-only sales entries.
- Services provide safe wrappers around lifecycle logic and gateway interactions.

Key responsibilities:
- Durable event storage and payload hashing ensure idempotent receipt.
- Routing distinguishes refund events from payment events and maps them to correct handlers.
- Status transitions are enforced within atomic transactions and row-level locks.
- Retry policies handle transient failures while marking permanent errors.

**Section sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [webhook.py:55-183](file://backend/apps/payments/webhook.py#L55-L183)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

## Architecture Overview
The pipeline follows a durable, idempotent design:

1. Provider sends webhook payloads to the endpoint.
2. Payload is parsed, hashed, and persisted as a `WebhookEvent`.
3. If created, the event is enqueued via Celery; duplicates are recorded without re-enqueueing.
4. A Celery worker picks up the task, locks the row, and applies business logic.
5. Payment or refund handlers update related models and append audit entries.
6. Final status is written atomically; metrics and observability events are emitted.
7. Reconciliation tasks recover stuck or failed events and refunds.

```mermaid
sequenceDiagram
participant Provider as "PayMongo"
participant API as "Webhook Endpoint"
participant DB as "Django ORM"
participant Broker as "Celery Broker"
participant Worker as "Celery Worker"
participant Handler as "apply_payment_event / apply_refund_event"
Provider->>API : POST webhook payload
API->>DB : get_or_create WebhookEvent (deduplicate)
API-->>Provider : 200 OK
API->>Broker : process_webhook_event.delay(event_id)
Broker-->>Worker : task delivery
Worker->>DB : select_for_update(WebhookEvent)
Worker->>Handler : route by event_type
Handler->>DB : update Payment/Refund/SalesEntry
Handler-->>Worker : result or exception
Worker->>DB : commit final status
Worker-->>Broker : ack or retry
```

**Diagram sources**
- [webhook.py:55-183](file://backend/apps/payments/webhook.py#L55-L183)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

## Detailed Component Analysis

### Celery Configuration and Queues
The Celery app loads Django settings, autodiscovers tasks, and defines default queues. Maintenance-heavy tasks are routed to a dedicated maintenance queue, while printing and notification tasks use their own queues. Default annotations enable late acknowledgment and rejection on worker loss, improving resilience.

- Default queue: `default`
- Maintenance queue: `maintenance`
- Printing queue: `printing`
- Notifications queue: `notifications`
- Task annotations: `acks_late=True`, `reject_on_worker_lost=True`

Routing rules:
- `apps.orders.tasks.cleanup_*`, `purge_*`, `requeue_*` → `maintenance`
- `apps.printing.tasks.reconcile_*` → `maintenance`
- `apps.payments.tasks.reconcile_*` → `maintenance`
- `apps.notifications.tasks.reconcile_*` → `maintenance`
- `apps.printing.tasks.*` → `printing`
- `apps.notifications.tasks.*` → `notifications`
- `apps.orders.tasks.*` → `default`
- `apps.payments.tasks.*` → `default`

**Section sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)

### Webhook Receipt and Deduplication
Receipt logic parses the payload, computes a hash, and persists a `WebhookEvent` using `get_or_create` with unique constraints on provider/event_id or provider/payload_hash. If an event already exists but the payload hash differs, it raises a conflict and emits failure metrics. On creation, the event is enqueued after commit.

Key behaviors:
- Parse event fields into normalized structure
- Compute canonical payload hash
- Persist with uniqueness guarantees
- Emit duplicate vs new received metrics
- Enqueue only once per unique event

**Section sources**
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

### Task Wrappers and Retries
Task functions wrap core processing and refund operations. They increment counters and emit observability events on failures. Refund tasks implement exponential backoff with bounded countdowns and distinguish transient provider errors from permanent rejections.

- `process_webhook_event`: wraps `apply_webhook_event`, increments failure counter, emits task_failed event, and re-raises for Celery retry.
- `process_refund`: calls `process_refund_now`, catches network exceptions, emits retry event, and retries with exponential delay capped at 300 seconds.
- `reconcile_webhooks`: scans stale RECEIVED/PROCESSING events older than 5 minutes and re-enqueues up to 200 at a time.
- `reconcile_refunds`: finds pending/processing/unknown refunds due for retry and dispatches either direct processing or reconciliation based on gateway refund ID.
- `reconcile_refund`: calls `reconcile_refund_now`, classifies transient vs non-transient errors, emits reconcile_failed event, and retries with exponential delay capped at 300 seconds.

**Section sources**
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)

### Event Routing Logic
Routing occurs inside the webhook processor:

- Refund events (`refund.*`) are matched by gateway refund ID or linked payment’s active refund. If no matching refund exists, the event is ignored.
- Payment events (`payment.paid`, `payment.failed`, `qrph.expired`) are matched by payment intent ID or resource ID when the resource type is a payment intent. If no payment exists, the event is ignored.
- Unknown event types are ignored.

After routing, the handler updates the event status to PROCESSED, IGNORED, or FAILED and emits appropriate observability events.

```mermaid
flowchart TD
Start(["Receive Event"]) --> Parse["Parse event_type and resource"]
Parse --> IsRefund{"event_type starts with 'refund.'?"}
IsRefund --> |Yes| FindRefund["Find Refund by gateway_refund_id or linked Payment"]
FindRefund --> RefundFound{"Refund found?"}
RefundFound --> |No| Ignore["Set status = IGNORED"]
RefundFound --> |Yes| ApplyRefund["apply_refund_event(refund, event_type, resource)"]
ApplyRefund --> MarkProcessed["Set status = PROCESSED"]
IsRefund --> |No| IsPayment{"event_type in {payment.paid, payment.failed, qrph.expired}?"}
IsPayment --> |Yes| FindPayment["Find Payment by payment_intent_id or resource.id"]
FindPayment --> PaymentFound{"Payment found?"}
PaymentFound --> |No| Ignore
PaymentFound --> |Yes| ApplyPayment["apply_payment_event(payment, event_type, resource)"]
ApplyPayment --> Result{"Result == 'ignored'?"}
Result --> |Yes| SetIgnored["Set status = IGNORED"]
Result --> |No| SetProcessed["Set status = PROCESSED"]
IsPayment --> |No| Ignore
Ignore --> End(["Persist and Emit Metrics"])
MarkProcessed --> End
SetProcessed --> End
SetIgnored --> End
```

**Diagram sources**
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

**Section sources**
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

### Idempotency Guarantees
Idempotency is enforced at multiple layers:

- WebhookEvent uniqueness: provider + event_id or provider + payload_hash prevents duplicate processing.
- Payload conflict detection: if an existing event has a different payload hash, a conflict is raised and metrics are emitted.
- Atomic processing: each task uses `transaction.atomic()` and `select_for_update()` to lock the row during processing.
- Payment intent uniqueness: non-empty payment_intent_id and payment_id are constrained to be unique.
- One active QR Ph intent per order: ensures only one pending QR intent per order unless superseded.
- Append-only sales ledger: `SalesEntry.record_payment` and `record_refund` check existence before creating rows.

These mechanisms ensure repeated deliveries or worker retries do not cause double-charges or inconsistent state.

**Section sources**
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [models.py:44-58](file://backend/apps/payments/models.py#L44-L58)
- [models.py:154-163](file://backend/apps/payments/models.py#L154-L163)
- [models.py:264-286](file://backend/apps/payments/models.py#L264-L286)

### Transaction Boundaries and Database Locking
Processing is wrapped in atomic transactions and uses `select_for_update()` to lock the `WebhookEvent` row before mutating related entities. This prevents concurrent workers from processing the same event simultaneously and ensures consistent state transitions.

- `process_webhook_event` acquires a lock on the event row.
- Payment and refund handlers operate within the same transactional context.
- Order and payment services elsewhere in the codebase also use `select_for_update()` to protect critical sections.

**Section sources**
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

### Status Transitions
The pipeline enforces clear status transitions:

- WebhookEvent: RECEIVED → PROCESSING → PROCESSED | IGNORED | FAILED
- Payment: PENDING → PAID | FAILED | EXPIRED | REFUNDED
- Refund: REQUESTED → PROCESSING → SUCCEEDED | FAILED | CANCELED | UNKNOWN

Transitions are applied atomically and accompanied by metrics and observability events. Failed events record error codes and attempt counts for diagnostics.

```mermaid
stateDiagram-v2
[*] --> RECEIVED
RECEIVED --> PROCESSING : "task picks up event"
PROCESSING --> PROCESSED : "successful application"
PROCESSING --> IGNORED : "no matching entity or handler returns ignored"
PROCESSING --> FAILED : "exception or validation error"
PROCESSED --> [*]
IGNORED --> [*]
FAILED --> PROCESSING : "retry or reconciliation"
```

**Diagram sources**
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

**Section sources**
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [models.py:8-37](file://backend/apps/payments/models.py#L8-L37)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

### Error Handling Strategies
Error handling combines task-level retries, observability, and reconciliation:

- Task wrappers increment failure counters and emit structured events with exception types and error codes.
- Network errors and provider errors trigger exponential backoff with bounded delays.
- Permanent errors (e.g., rejected refunds) are not retried indefinitely.
- Reconciliation tasks periodically scan for stuck events and refunds and re-enqueue them.

**Section sources**
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)

### Recovery from Processing Failures
Recovery is achieved through two reconciliation tasks:

- `reconcile_webhooks`: finds events in RECEIVED or PROCESSING older than 5 minutes and re-enqueues them.
- `reconcile_refunds`: finds refunds in REQUESTED, PROCESSING, or UNKNOWN states due for retry and dispatches appropriate processing or reconciliation tasks.

This ensures that broker failures, worker crashes, or transient errors do not leave events unprocessed.

**Section sources**
- [tasks.py:50-80](file://backend/apps/payments/tasks.py#L50-L80)

### Examples of Event Type Routing
- `payment.paid`: Matches a payment by intent ID or resource ID, applies payment lifecycle, and sets status to PROCESSED or IGNORED depending on handler result.
- `payment.failed`: Same routing as paid; marks payment as failed and updates related state.
- `qrph.expired`: Routes to payment handler to mark checkout expired without affecting already paid or refunded states.
- Refund events: Matched by gateway refund ID or linked payment’s active refund; applied via refund lifecycle and marked accordingly.

**Section sources**
- [webhook.py:114-147](file://backend/apps/payments/webhook.py#L114-L147)

## Dependency Analysis
The payments module depends on:

- Celery for task execution and routing
- Django ORM for transactional persistence and locking
- PayMongo client for gateway interactions
- Common metrics and observability utilities for monitoring

```mermaid
graph LR
Celery["Celery App<br/>celery.py"] --> Tasks["Tasks<br/>tasks.py"]
Tasks --> Webhook["Webhook Processor<br/>webhook.py"]
Webhook --> Models["Models<br/>models.py"]
Webhook --> Services["Services<br/>services.py"]
Services --> PayMongo["PayMongo Client<br/>paymongo.py"]
Views["Views<br/>views.py"] --> Services
```

**Diagram sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [webhook.py:55-183](file://backend/apps/payments/webhook.py#L55-L183)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [services.py:59-119](file://backend/apps/payments/services.py#L59-L119)
- [paymongo.py:94-115](file://backend/apps/payments/paymongo.py#L94-L115)
- [views.py:150-172](file://backend/apps/payments/views.py#L150-L172)

**Section sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [webhook.py:55-183](file://backend/apps/payments/webhook.py#L55-L183)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [services.py:59-119](file://backend/apps/payments/services.py#L59-L119)
- [paymongo.py:94-115](file://backend/apps/payments/paymongo.py#L94-L115)
- [views.py:150-172](file://backend/apps/payments/views.py#L150-L172)

## Performance Considerations
- Use dedicated queues for maintenance tasks to avoid blocking default workers.
- Limit reconciliation batches to 200 items to prevent long-running tasks.
- Leverage `acks_late` and `reject_on_worker_lost` to improve worker resilience.
- Prefer append-only ledger writes to reduce contention and simplify auditing.
- Monitor failure counters and observability events to detect bottlenecks early.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and remedies:

- Duplicate webhooks: Check `WebhookEvent.payload_hash` and `provider:event_id` uniqueness. Conflicts raise `WebhookPayloadConflict` and emit `webhook.rejected`.
- Stuck events: Run `reconcile_webhooks` to re-enqueue stale RECEIVED/PROCESSING events.
- Refund retries: Inspect `next_retry_at` and `attempt_count`; run `reconcile_refunds` to dispatch pending refunds.
- Provider outages: Observe `printservice_refund_failures_total` and `refund.task_retry` events; transient errors trigger exponential backoff.
- Payment mismatches: Verify `payment_intent_id` and `payment_id` constraints; unknown resources are ignored safely.

**Section sources**
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [tasks.py:50-104](file://backend/apps/payments/tasks.py#L50-L104)
- [models.py:154-163](file://backend/apps/payments/models.py#L154-L163)

## Conclusion
The asynchronous event processing pipeline provides durable, idempotent, and observable handling of payment and refund events. Celery routing, atomic transactions, row-level locking, and reconciliation tasks ensure reliability even under retries and failures. Clear status transitions and append-only ledgers maintain auditability and financial integrity. Monitoring and error classification help operators diagnose and recover from transient issues efficiently.

[No sources needed since this section summarizes without analyzing specific files]