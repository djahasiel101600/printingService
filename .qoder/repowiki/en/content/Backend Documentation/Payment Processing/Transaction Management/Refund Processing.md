# Refund Processing

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/payments/models.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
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

## Introduction
This document explains the refund processing system for payments made through PayMongo. It covers the Refund model states, full and partial refunds, gateway integration, retry and reconciliation mechanisms, failure handling, audit trail, compliance considerations, and financial reconciliation. The goal is to help both technical and non-technical readers understand how refunds are initiated, tracked, completed, and audited end-to-end.

## Project Structure
Refund functionality lives under the payments application:
- Data models define Payment, Refund, SalesEntry, and related entities.
- Refund orchestration logic handles creation, validation, gateway calls, retries, webhooks, and completion.
- PayMongo client abstracts HTTP calls and mock mode.
- Webhook ingestion persists events idempotently and dispatches them to payment or refund handlers.
- Views expose endpoints for checkout, settings, webhook reception, sales dashboards, and admin utilities.

```mermaid
graph TB
subgraph "Payments App"
M["Models<br/>Payment, Refund, SalesEntry"]
R["Refund Orchestration<br/>request_refund, process_refund_now,<br/>apply_refund_event, reconcile"]
C["PayMongo Client<br/>create_refund, retrieve_refund"]
W["Webhook Ingestion<br/>receive_webhook, process_webhook_event"]
V["API Views<br/>WebhookView, SalesDashboardView"]
end
V --> W
W --> R
R --> C
R --> M
W --> M
V --> M
```

**Diagram sources**
- [models.py:8-130](file://backend/apps/payments/models.py#L8-L130)
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)

**Section sources**
- [models.py:8-130](file://backend/apps/payments/models.py#L8-L130)
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)

## Core Components
- Refund model: tracks per-payment refund requests with amount, reason, method, idempotency key, gateway identifiers, status, attempts, and scheduling fields.
- Payment model: stores intent/payment IDs, amounts, currency, status, QR metadata, and refund-related fields.
- SalesEntry ledger: append-only record of money movement; records payments and refunds exactly once.
- Refund orchestration: validates inputs, enforces idempotency, computes remaining balances, submits to PayMongo, schedules retries, applies webhooks, and completes refunds.
- PayMongo client: wraps API calls for refunds and retrieval, supports mock mode, and normalizes responses.
- Webhook pipeline: verifies signatures, deduplicates events, and routes refund events to the refund handler.

Key responsibilities:
- Idempotent initiation via unique idempotency keys.
- Partial vs full refund enforcement against succeeded totals.
- Retry with exponential backoff for transient failures.
- Reconciliation by polling gateway state when needed.
- Audit logging and event emission at every critical step.
- Financial reconciliation through SalesEntry.

**Section sources**
- [models.py:8-130](file://backend/apps/payments/models.py#L8-L130)
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [paymongo.py:172-182](file://backend/apps/payments/paymongo.py#L172-L182)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)

## Architecture Overview
The refund lifecycle spans request creation, asynchronous processing, gateway interaction, webhook updates, and finalization.

```mermaid
sequenceDiagram
participant Admin as "Admin / System"
participant API as "Refund API"
participant Orchestrator as "refunds.py"
participant Queue as "Task Queue"
participant Worker as "process_refund task"
participant Gateway as "PayMongoClient"
participant DB as "Database"
participant Ledger as "SalesEntry"
Admin->>API : "Initiate refund (payment_id, amount?, reason)"
API->>Orchestrator : "request_refund(...)"
Orchestrator->>DB : "Create Refund row (REQUESTED)"
Orchestrator->>Queue : "Enqueue process_refund(refund_id)"
Note over Orchestrator,DB : "Cash refunds complete immediately"
Queue-->>Worker : "process_refund.delay(refund_id)"
Worker->>Orchestrator : "process_refund_now(refund_id)"
Orchestrator->>Gateway : "create_refund(payment_id, amount, reason)"
alt Transient error
Gateway-->>Orchestrator : "Error (408/429/5xx)"
Orchestrator->>DB : "Set REQUESTED + next_retry_at"
else Success or pending
Gateway-->>Orchestrator : "Result {id, status, amount, currency}"
Orchestrator->>DB : "PROCESSING or SUCCEEDED"
Orchestrator->>Ledger : "Record refund entry"
end
Gateway-->>API : "Webhook refund.succeeded/pending/failed/canceled"
API->>Orchestrator : "apply_refund_event(...)"
Orchestrator->>DB : "Update status, set completed_at"
Orchestrator->>Ledger : "Record refund entry (once)"
```

**Diagram sources**
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [paymongo.py:172-182](file://backend/apps/payments/paymongo.py#L172-L182)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Detailed Component Analysis

### Refund Model States and Lifecycle
States:
- REQUESTED: Created and awaiting processing.
- PROCESSING: Submitted to gateway or awaiting confirmation.
- SUCCEEDED: Money returned; payment and order balances updated; sales ledger entry created.
- FAILED: Non-transient rejection; completed_at recorded.
- CANCELED: Duplicate gateway refund or explicit cancellation path.
- UNKNOWN: Amount/currency mismatch or unknown provider status; scheduled for reconciliation.

Transitions:
- REQUESTED -> PROCESSING on submit.
- PROCESSING -> SUCCEEDED on success or webhook.
- PROCESSING -> FAILED/CANCELED on non-transient errors or duplicate detection.
- PROCESSING -> REQUESTED on transient errors with next_retry_at.
- Any active state -> UNKNOWN on mismatches or unknown statuses; scheduled for reconciliation.

```mermaid
stateDiagram-v2
[*] --> REQUESTED : "request_refund()"
REQUESTED --> PROCESSING : "submit to gateway"
PROCESSING --> SUCCEEDED : "gateway success or webhook"
PROCESSING --> FAILED : "non-transient error"
PROCESSING --> CANCELED : "duplicate gateway refund"
PROCESSING --> REQUESTED : "transient error + schedule retry"
PROCESSING --> UNKNOWN : "amount/currency/status mismatch"
REQUESTED --> UNKNOWN : "reconcile unknown"
SUCCEEDED --> [*]
FAILED --> [*]
CANCELED --> [*]
UNKNOWN --> PROCESSING : "reconcile_refund_now()"
```

**Diagram sources**
- [refunds.py:24-33](file://backend/apps/payments/refunds.py#L24-L33)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

**Section sources**
- [models.py:64-102](file://backend/apps/payments/models.py#L64-L102)
- [refunds.py:24-33](file://backend/apps/payments/refunds.py#L24-L33)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

### Partial vs Full Refunds
- Full refund: Requesting without an explicit amount uses the unrefunded balance (original amount minus already succeeded refunds). If a prior successful refund equals the full amount, it is reused.
- Partial refund: Explicitly specifying a positive amount not exceeding the remaining balance creates a new refund row. Completed totals cannot exceed the original payment amount.
- Cash method: Cash-backed payments bypass the gateway and complete immediately.

Validation rules:
- Amount must be a whole number of centavos.
- Amount must be positive and not exceed the unrefunded balance.
- Active refund conflicts are detected; different amounts for the same payment raise an error.

**Section sources**
- [refunds.py:126-198](file://backend/apps/payments/refunds.py#L126-L198)
- [refunds.py:201-256](file://backend/apps/payments/refunds.py#L201-L256)

### Gateway Integration with PayMongo
- Refund submission: POST /refunds with payment_id, amount, and reason.
- Retrieval: GET /refunds/{refund_id} for reconciliation.
- Mock mode: Returns deterministic results for development and testing.
- Error classification:
  - Transient: 408, 429, or server errors (>=500) trigger retry with exponential backoff capped at 300 seconds.
  - Non-transient: Other errors mark the refund as failed.

Idempotency:
- Each refund carries an idempotency key passed to the gateway to prevent duplicate charges.
- Duplicate gateway refund IDs cancel the current refund and avoid double issuance.

**Section sources**
- [paymongo.py:172-182](file://backend/apps/payments/paymongo.py#L172-L182)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)

### Retry Mechanisms and Reconciliation
- Exponential backoff: On transient errors, next_retry_at is scheduled using min(300, 30 * 2^attempt_count).
- Pending/processing: Scheduled for re-check after a short interval.
- Unknown state: Marked with next_retry_at for reconciliation.
- Reconciliation: retrieve_refund maps provider status to local state and applies the appropriate transition.

```mermaid
flowchart TD
Start(["Retry/Reconcile"]) --> CheckStatus{"Status?"}
CheckStatus --> |REQUESTED| Submit["Submit refund to gateway"]
CheckStatus --> |PROCESSING| Poll["Poll gateway status"]
CheckStatus --> |UNKNOWN| Reconcile["retrieve_refund()"]
Submit --> Result{"Result"}
Result --> |Transient| Schedule["Set next_retry_at"]
Result --> |Pending| SetProcessing["Set PROCESSING + next_retry_at"]
Result --> |Success| Complete["Complete refund"]
Result --> |Failed| Fail["Mark FAILED"]
Poll --> StatusMap{"Provider status"}
StatusMap --> |succeeded| Complete
StatusMap --> |pending/processing| SetProcessing
StatusMap --> |failed/canceled| Fail
StatusMap --> |unknown| SetUnknown["Set UNKNOWN + next_retry_at"]
Reconcile --> Apply["apply_refund_event(...)"]
Apply --> Complete
```

**Diagram sources**
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

**Section sources**
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

### Failure Handling and Edge Cases
- Duplicate idempotency key: Returns existing refund if it belongs to the same payment and amount; otherwise raises an error.
- Duplicate gateway refund ID: Marks current refund as CANCELED to avoid double refunds.
- Amount/currency mismatch: Sets UNKNOWN and schedules reconciliation.
- Missing gateway payment reference: Marks FAILED with a specific error code.
- Transient network/provider errors: Retries with backoff; emits metrics and events.
- Non-transient provider errors: Marks FAILED and records error_code.

Audit trail:
- Every significant action logs before/after snapshots, actor, outcome, and error codes.
- Events are emitted for monitoring and observability.

**Section sources**
- [refunds.py:126-198](file://backend/apps/payments/refunds.py#L126-L198)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

### Initiating Refunds and Tracking Status
Initiation:
- Use request_refund with payment, optional amount, reason, actor, idempotency_key, and request_id.
- For orders, refund_order requests remaining refunds across all paid payments safely.

Tracking:
- Inspect Refund.status, gateway_refund_id, attempt_count, next_retry_at, and error_code.
- Sales dashboard shows net figures derived from the append-only SalesEntry ledger.

Example references:
- Initiation and reuse logic: [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- Order-level refund helper: [refunds.py:536-548](file://backend/apps/payments/refunds.py#L536-L548)
- Sales dashboard aggregation: [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)

**Section sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:536-548](file://backend/apps/payments/refunds.py#L536-L548)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)

### Audit Trail Maintenance and Compliance
- Activity logging captures before/after snapshots for refund operations, including payment and order context.
- Webhook events are persisted with payload hashes to ensure idempotency and integrity.
- SalesEntry is append-only; rows are never deleted, preserving a permanent book of record even if orders are removed.
- Refund entries use kind REFUND with signed amounts; net sales equal payments minus refunds.

Compliance considerations:
- Keep reasons and actors attached to refunds for traceability.
- Preserve gateway identifiers and error codes for dispute resolution.
- Ensure webhook signature verification and payload conflict detection.

**Section sources**
- [refunds.py:41-76](file://backend/apps/payments/refunds.py#L41-L76)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### Financial Reconciliation Processes
- SalesEntry.record_payment and record_refund create exactly one entry per payment/refund.
- SalesDashboardView aggregates gross, refunds, and net totals by day and method.
- Deleting a paid order triggers a refund first, ensuring net sales remain correct while retaining audit trails.

**Section sources**
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)

## Dependency Analysis
Refund processing depends on:
- Models for persistence and constraints.
- PayMongo client for gateway communication.
- Webhook pipeline for durable event handling.
- Task queue for asynchronous processing and retries.
- Metrics and observability for monitoring.

```mermaid
graph LR
Refunds["refunds.py"] --> Models["models.py"]
Refunds --> PayMongo["paymongo.py"]
Webhook["webhook.py"] --> Refunds
Webhook --> Models
Views["views.py"] --> Webhook
Views --> Models
```

**Diagram sources**
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)

**Section sources**
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)

## Performance Considerations
- Database locking: select_for_update ensures safe concurrent access during refund creation and processing.
- Idempotency keys: Prevent duplicate gateway calls and redundant work.
- Asynchronous processing: Enqueueing avoids blocking HTTP requests.
- Backoff limits: Cap retry intervals to prevent long-lived queues.
- Append-only ledger: SalesEntry avoids expensive mutations and preserves history.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Duplicate idempotency key: Verify the key belongs to the same payment and amount; reuse existing refund.
- Duplicate gateway refund ID: Current refund is canceled; investigate upstream duplication.
- Amount/currency mismatch: Marked UNKNOWN; schedule reconciliation and verify input values.
- Provider unavailable: Transient errors trigger retries; check network and gateway health.
- Missing gateway payment reference: Marked FAILED; ensure payment has a valid gateway payment_id.
- Webhook signature invalid: Reject and log; verify secret configuration and timestamp tolerance.

Operational tips:
- Use the sales dashboard to reconcile daily totals.
- Monitor metrics and events for refund failures and unknown states.
- Leverage mock mode for end-to-end testing without live keys.

**Section sources**
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)

## Conclusion
The refund system provides robust, auditable, and reconcilable processing for both full and partial refunds. It integrates securely with PayMongo, handles retries and edge cases gracefully, and maintains a permanent financial ledger. By following the documented workflows and troubleshooting steps, teams can confidently manage refunds while meeting compliance and operational requirements.