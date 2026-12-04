# State Management & Transitions

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/payments/models.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
- [views.py](file://backend/apps/payments/views.py)
- [tests.py](file://backend/apps/payments/tests.py)
- [metrics.py](file://backend/apps/common/metrics.py)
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
This document explains the webhook event state machine and its transitions, focusing on durability, concurrency control, and auditability. It covers the WebhookEvent model states (RECEIVED, PROCESSING, PROCESSED, IGNORED, FAILED), the transition rules enforced by the webhook processor, atomic transaction boundaries, database locking strategies, idempotency guarantees, rollback behavior, and recovery from partial processing. It also documents how metrics and audit trails are maintained around webhook processing.

## Project Structure
The webhook handling logic spans a small set of focused modules:
- Data model and constraints for durable, deduplicated webhook records
- HTTP endpoint that receives provider webhooks and enqueues them for processing
- Background task that claims, processes, and finalizes webhook events with retry and lease semantics
- Metrics integration for observability

```mermaid
graph TB
A["Provider Webhook<br/>HTTP Endpoint"] --> B["Webhook Event Model<br/>(RECEIVED / PROCESSING / PROCESSED / IGNORED / FAILED)"]
A --> C["Background Task<br/>(Claim + Process)"]
C --> D["Business Handlers<br/>(Payment Intent / Refund / etc.)"]
D --> E["Sales Ledger<br/>(Append-only Audit Trail)"]
C --> F["Metrics & Events<br/>(Observability)"]
```

[No sources needed since this diagram shows conceptual workflow, not actual code structure]

## Core Components
- WebhookEvent model defines the state machine and uniqueness constraints to ensure idempotent processing.
- Webhook HTTP view validates signatures, persists incoming payloads as RECEIVED, and delegates processing to background tasks.
- Background task claims events atomically, transitions to PROCESSING, invokes business handlers, and commits terminal states (PROCESSED, IGNORED, or FAILED).
- Metrics module exposes counters for active and failed webhook events.

Key responsibilities:
- Idempotency via unique constraints on provider+event_id and provider+payload_hash when event_id is empty.
- Atomic state transitions within transactions.
- Concurrency protection using select_for_update where row-level locks are required.
- Retry and lease-based safety for long-running or failing deliveries.
- Append-only sales ledger for financial audit trail.

**Section sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [webhook.py:100-180](file://backend/apps/payments/webhook.py#L100-L180)
- [tasks.py:1-138](file://backend/apps/payments/tasks.py#L1-L138)
- [metrics.py:60-80](file://backend/apps/common/metrics.py#L60-L80)

## Architecture Overview
The system uses an asynchronous, durable queue pattern:
- The HTTP endpoint receives webhooks, verifies signatures, and inserts a WebhookEvent row as RECEIVED.
- A Celery worker claims rows atomically, sets status to PROCESSING, and runs handler logic.
- On success, the row becomes PROCESSED; on policy decisions, IGNORED; on errors, FAILED with retry/backoff.
- Financial side effects are recorded in an append-only SalesEntry ledger.

```mermaid
sequenceDiagram
participant Provider as "PayMongo"
participant View as "Webhook View"
participant DB as "Database"
participant Task as "Celery Worker"
participant Handler as "Business Handler"
participant Ledger as "Sales Ledger"
Provider->>View : POST /webhook {payload}
View->>DB : Insert WebhookEvent (RECEIVED)
View-->>Provider : 202 Accepted
Note over View,DB : Deduplication via unique constraints
Task->>DB : SELECT ... FOR UPDATE (claim)
Task->>DB : Update status=PROCESSING
Task->>Handler : process(event)
alt Success
Handler->>Ledger : record_payment/refund (append-only)
Handler-->>Task : ok
Task->>DB : Update status=PROCESSED
else Ignored by policy
Handler-->>Task : ignored
Task->>DB : Update status=IGNORED
else Error
Handler-->>Task : exception
Task->>DB : Update status=FAILED (or PENDING backoff)
Task->>Task : schedule retry
end
```

**Diagram sources**
- [webhook.py:100-180](file://backend/apps/payments/webhook.py#L100-L180)
- [tasks.py:1-138](file://backend/apps/payments/tasks.py#L1-L138)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

## Detailed Component Analysis

### WebhookEvent Model and State Machine
States:
- RECEIVED: Row persisted after signature verification and payload hashing.
- PROCESSING: Claimed by a worker; protected by lease/token and attempt tracking.
- PROCESSED: Business logic completed successfully; side effects committed.
- IGNORED: Policy decision to skip processing (e.g., non-actionable events).
- FAILED: Processing error; may be retried based on attempt count and backoff.

Constraints and idempotency:
- UniqueConstraint(provider, event_id) when event_id is present.
- UniqueConstraint(provider, payload_hash) when event_id is absent.
These constraints prevent duplicate processing across retries and concurrent workers.

Audit fields:
- received_at, processed_at, attempt_count, error_code provide an audit trail for each event.

```mermaid
stateDiagram-v2
[*] --> RECEIVED : "HTTP endpoint persists payload"
RECEIVED --> PROCESSING : "Worker claims row"
PROCESSING --> PROCESSED : "Handler succeeds"
PROCESSING --> IGNORED : "Policy decides to ignore"
PROCESSING --> FAILED : "Handler raises error"
FAILED --> PROCESSING : "Retry with backoff"
IGNORED --> [*]
PROCESSED --> [*]
```

**Diagram sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [webhook.py:100-180](file://backend/apps/payments/webhook.py#L100-L180)
- [tasks.py:1-138](file://backend/apps/payments/tasks.py#L1-L138)

**Section sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

### Webhook HTTP Endpoint and Transaction Boundaries
Responsibilities:
- Verify webhook signature.
- Persist WebhookEvent as RECEIVED.
- Enqueue background processing.

Transaction boundaries:
- Persistence of the WebhookEvent row occurs within a transaction to guarantee durability before acknowledgment.
- Deduplication is enforced at the database level via unique constraints, ensuring idempotent ingestion even under concurrent requests.

Concurrent access protection:
- While the HTTP path does not lock rows, it relies on unique constraints to avoid duplicates.
- Actual row-level locking happens during claim in the worker.

```mermaid
flowchart TD
Start(["Receive Webhook"]) --> Verify["Verify Signature"]
Verify --> Valid{"Valid?"}
Valid --> |No| Reject["Return 400 Invalid Signature"]
Valid --> |Yes| Upsert["Upsert WebhookEvent (RECEIVED)<br/>Unique Constraints Apply"]
Upsert --> Enqueue["Enqueue Background Task"]
Enqueue --> Ack["Return 202 Accepted"]
```

**Diagram sources**
- [views.py:150-172](file://backend/apps/payments/views.py#L150-L172)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

**Section sources**
- [views.py:150-172](file://backend/apps/payments/views.py#L150-L172)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

### Background Task: Claiming, Processing, and Finalization
Claiming:
- The worker selects eligible rows (PENDING/RECEIVED or expired leases) and updates status to PROCESSING atomically.
- Lease token and expiration protect against concurrent reprocessing if a worker dies mid-processing.

Processing:
- The handler executes business logic (e.g., payment confirmation, refund recording).
- Side effects are written inside the same transactional boundary as the final state update.

Finalization:
- On success: status becomes PROCESSED; processed_at updated.
- On policy ignore: status becomes IGNORED.
- On error: status becomes FAILED; attempt_count incremented; next_retry_at scheduled based on backoff.

Retry and recovery:
- Failed events are retried up to a maximum number of attempts with exponential backoff.
- Reconciliation tasks recover stale leases and due events.

```mermaid
flowchart TD
Enter(["deliver_webhook_event(outbox_id)"]) --> Claim["Update status=PROCESSING<br/>if eligible"]
Claim --> Eligible{"Claimed?"}
Eligible --> |No| ExitEarly["Return current status"]
Eligible --> |Yes| RunHandler["Invoke business handler"]
RunHandler --> Outcome{"Outcome"}
Outcome --> |Success| SetProcessed["Set status=PROCESSED<br/>processed_at=now"]
Outcome --> |Ignored| SetIgnored["Set status=IGNORED"]
Outcome --> |Error| DecideRetry{"Attempts >= Max?"}
DecideRetry --> |Yes| SetFailed["Set status=FAILED<br/>last_error_code"]
DecideRetry --> |No| SetPending["Set status=PENDING<br/>next_retry_at=backoff"]
SetProcessed --> Done(["Exit"])
SetIgnored --> Done
SetFailed --> Done
SetPending --> Retry["Schedule Retry"] --> Done
```

**Diagram sources**
- [tasks.py:1-138](file://backend/apps/payments/tasks.py#L1-L138)
- [webhook.py:100-180](file://backend/apps/payments/webhook.py#L100-L180)

**Section sources**
- [tasks.py:1-138](file://backend/apps/payments/tasks.py#L1-L138)
- [webhook.py:100-180](file://backend/apps/payments/webhook.py#L100-L180)

### Concurrency Protection and Database Locking
- Row-level locking is achieved via select_for_update in critical paths where multiple workers might contend for the same resource (for example, order-related operations elsewhere in the app).
- For webhook events, atomic claiming uses conditional updates combined with lease tokens and expiration timestamps to avoid double-processing without explicit select_for_update on the event row itself.
- Unique constraints enforce idempotency at the database layer, preventing duplicate processing even under high concurrency.

Best practices observed:
- Use select_for_update around shared resources (orders, payments) to serialize conflicting writes.
- Combine select_for_update with short-lived transactions to minimize lock contention.
- Prefer conditional updates with lease tokens for distributed workers to reduce lock duration.

**Section sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [tasks.py:1-138](file://backend/apps/payments/tasks.py#L1-L138)

### Rollback Scenarios and Partial Processing Recovery
- If a handler fails before committing, the transaction rolls back, leaving the event in PROCESSING or transitioning to FAILED depending on attempt thresholds.
- Retries will re-run the handler; idempotency constraints and checks ensure no duplicate side effects.
- Lease expiration allows other workers to pick up stalled events, enabling recovery from worker crashes.
- The append-only SalesEntry ledger ensures financial records remain consistent even if higher-level entities change later.

Recovery patterns:
- Automatic retry with backoff for transient failures.
- Reconciliation tasks reschedule due events and recover leased-but-abandoned rows.
- Manual inspection via metrics and admin tools for stuck or failed events.

**Section sources**
- [tasks.py:1-138](file://backend/apps/payments/tasks.py#L1-L138)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### Audit Trail Maintenance and State Persistence
- Each WebhookEvent captures received_at, processed_at, attempt_count, and error_code for traceability.
- SalesEntry provides an immutable ledger of financial movements tied to payments and refunds.
- Metrics emit events for webhook lifecycle stages (received, processing, processed, ignored, failed) to support monitoring and alerting.

Persistence strategy:
- All state changes are committed atomically with their side effects.
- Deduplication constraints ensure that retries do not create duplicate records.
- Append-only ledger prevents accidental loss of historical financial data.

**Section sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [metrics.py:60-80](file://backend/apps/common/metrics.py#L60-L80)

## Dependency Analysis
The following diagram maps key dependencies between components involved in webhook state management.

```mermaid
graph LR
M["payments.models.WebhookEvent"] --> W["payments.webhook (processor)"]
V["payments.views (endpoint)"] --> M
T["payments.tasks (worker)"] --> W
M --> S["payments.models.SalesEntry"]
CM["common.metrics"] --> W
CM --> T
```

**Diagram sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [webhook.py:100-180](file://backend/apps/payments/webhook.py#L100-L180)
- [tasks.py:1-138](file://backend/apps/payments/tasks.py#L1-L138)
- [metrics.py:60-80](file://backend/apps/common/metrics.py#L60-L80)

**Section sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [webhook.py:100-180](file://backend/apps/payments/webhook.py#L100-L180)
- [tasks.py:1-138](file://backend/apps/payments/tasks.py#L1-L138)
- [metrics.py:60-80](file://backend/apps/common/metrics.py#L60-L80)

## Performance Considerations
- Keep transactions short to reduce lock contention; perform I/O outside of locked sections when possible.
- Use conditional updates and lease tokens to minimize time spent holding locks.
- Indexes on status and retry fields improve claim performance.
- Batch reconciliation tasks to avoid overwhelming the queue.
- Monitor metrics for backlog growth and failure rates to tune retry intervals and worker concurrency.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Duplicate processing: Ensure unique constraints on provider+event_id and provider+payload_hash are intact; verify deduplication logic in ingestion.
- Stuck in PROCESSING: Check lease expiration and reconcile tasks; confirm workers are running and healthy.
- Frequent failures: Inspect error_code and attempt_count; adjust retry backoff and handler robustness.
- Missing financial records: Validate SalesEntry creation paths and idempotency checks.

Operational tips:
- Use metrics endpoints to track RECEIVED/PROCESSING counts and failure rates.
- Review logs for enqueue failures and reconciliation events.
- Manually re-enqueue failed events if necessary, ensuring idempotency.

**Section sources**
- [tests.py:532-567](file://backend/apps/payments/tests.py#L532-L567)
- [metrics.py:60-80](file://backend/apps/common/metrics.py#L60-L80)

## Conclusion
The webhook event state machine is designed for durability, idempotency, and observability. States are enforced through database constraints and atomic transitions, while lease-based claiming protects against concurrent reprocessing. Failures trigger retries with backoff, and an append-only sales ledger preserves the financial audit trail. Metrics and structured events enable proactive monitoring and rapid recovery from partial processing scenarios.

[No sources needed since this section summarizes without analyzing specific files]