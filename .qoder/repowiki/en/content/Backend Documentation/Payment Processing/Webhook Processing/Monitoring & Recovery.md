# Monitoring & Recovery

<cite>
**Referenced Files in This Document**
- [webhook.py](file://backend/apps/payments/webhook.py)
- [metrics.py](file://backend/apps/common/metrics.py)
- [observability.py](file://backend/apps/common/observability.py)
- [logging.py](file://backend/print_service/logging.py)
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
This document explains the monitoring and recovery mechanisms for webhook processing, focusing on metrics collection with increment_counter, event emission through emit_event, structured logging, reconciliation of failed webhooks, retry behavior, and alerting strategies. It also provides operational guidance for monitoring webhook health, debugging failed events, and implementing custom observability hooks.

## Project Structure
The webhook monitoring and recovery logic spans a small set of focused modules:
- Webhook receipt, parsing, deduplication, and processing are implemented in the payments app’s webhook module.
- Metrics counters and Prometheus snapshots live in the common metrics module.
- Business-event emission is centralized in the common observability helper.
- Structured, redacted logging is provided by the shared logging utilities.

```mermaid
graph TB
subgraph "Payments"
W["Webhook Receiver<br/>receive_webhook()"]
P["Event Processor<br/>process_webhook_event()"]
end
subgraph "Common"
M["Metrics<br/>increment_counter()<br/>collect_queue_snapshot()"]
O["Observability<br/>emit_event()"]
L["Logging<br/>redact_data()<br/>JsonFormatter"]
end
W --> |enqueue task| P
W --> |counters| M
W --> |events| O
P --> |counters| M
P --> |events| O
O --> L
```

**Diagram sources**
- [webhook.py:25-97](file://backend/apps/payments/webhook.py#L25-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [metrics.py:22-38](file://backend/apps/common/metrics.py#L22-L38)
- [metrics.py:49-103](file://backend/apps/common/metrics.py#L49-L103)
- [observability.py:12-15](file://backend/apps/common/observability.py#L12-L15)
- [logging.py:51-84](file://backend/print_service/logging.py#L51-L84)

**Section sources**
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [metrics.py:1-112](file://backend/apps/common/metrics.py#L1-L112)
- [observability.py:1-16](file://backend/apps/common/observability.py#L1-L16)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)

## Core Components
- Webhook receiver and processor:
  - receive_webhook persists and deduplicates incoming provider events, computes payload hashes, emits business events, increments failure counters when needed, and enqueues background processing.
  - process_webhook_event applies idempotent state transitions, handles refunds and payment lifecycle events, updates attempt counts, and emits detailed success/failure events.
- Metrics:
  - increment_counter safely updates low-cardinality counters stored in cache; failures to update metrics never fail business operations.
  - collect_queue_snapshot aggregates lag and backlog across queues including payments (webhook events).
  - SnapshotCollector exposes Prometheus-compatible metrics for counters and queue health.
- Observability:
  - emit_event writes structured, low-cardinality business events via a dedicated logger, redacting sensitive fields before output.
- Logging:
  - Redaction rules sanitize sensitive values in messages and structured fields.
  - JsonFormatter produces machine-readable logs with timestamps, levels, request correlation IDs, and optional exception details.

**Section sources**
- [webhook.py:21-97](file://backend/apps/payments/webhook.py#L21-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [metrics.py:22-38](file://backend/apps/common/metrics.py#L22-L38)
- [metrics.py:49-103](file://backend/apps/common/metrics.py#L49-L103)
- [observability.py:12-15](file://backend/apps/common/observability.py#L12-L15)
- [logging.py:51-84](file://backend/print_service/logging.py#L51-L84)
- [logging.py:101-124](file://backend/print_service/logging.py#L101-L124)

## Architecture Overview
The webhook pipeline ensures durability and observability at every step:
- Ingestion: The receiver parses and hashes payloads, persists events, and enqueues processing.
- Processing: A worker applies business logic idempotently, updating statuses and emitting events.
- Observability: Counters and Prometheus gauges track failures and queue health; structured logs capture context with redaction.

```mermaid
sequenceDiagram
participant Provider as "PayMongo"
participant Receiver as "receive_webhook()"
participant Queue as "Task Queue"
participant Worker as "process_webhook_event()"
participant DB as "WebhookEvent"
participant Metrics as "increment_counter()"
participant Events as "emit_event()"
participant Log as "Structured Logger"
Provider->>Receiver : POST webhook payload
Receiver->>DB : Persist or get_or_create event
Receiver->>Queue : Enqueue event_id
Receiver->>Events : Emit "webhook.received" or "webhook.duplicate"
Note over Receiver,DB : Deduplication by provider + event_id or payload hash
Queue-->>Worker : Trigger with event_id
Worker->>DB : Lock and load event
Worker->>Worker : Parse event, route by type
Worker->>DB : Update status, attempts, error_code
alt Success or Ignored
Worker->>Events : Emit "webhook.processed" or "webhook.ignored"
else Failure
Worker->>Metrics : Increment failure counter
Worker->>Events : Emit "webhook.failed"
end
Worker->>Log : Write structured warning/info
```

**Diagram sources**
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)
- [metrics.py:22-38](file://backend/apps/common/metrics.py#L22-L38)
- [observability.py:12-15](file://backend/apps/common/observability.py#L12-L15)
- [logging.py:101-124](file://backend/print_service/logging.py#L101-L124)

## Detailed Component Analysis

### Webhook Receipt and Deduplication
- Parsing normalizes nested provider payloads into a stable shape.
- Payload hashing supports both raw body and canonical JSON forms.
- Persistence uses get_or_create keyed by provider and event_id; if no event_id, it falls back to payload_hash uniqueness.
- On first creation, the event is enqueued asynchronously; on conflict (same event_id but different payload), a failure counter is incremented and an event emitted.

```mermaid
flowchart TD
Start(["Receive webhook"]) --> Parse["Parse payload"]
Parse --> Hash["Compute payload hash"]
Hash --> Upsert{"Upsert event"}
Upsert --> |Created| Enqueue["Enqueue event_id"]
Upsert --> |Exists| CheckHash{"Payload hash matches?"}
CheckHash --> |No| FailCount["Increment failure counter"]
FailCount --> EmitReject["Emit 'webhook.rejected'"]
EmitReject --> RaiseConflict["Raise payload conflict"]
CheckHash --> |Yes| EmitDup["Emit 'webhook.duplicate'"]
Enqueue --> EmitReceived["Emit 'webhook.received'"]
EmitDup --> End(["Return event, created=false"])
EmitReceived --> End2(["Return event, created=true"])
```

**Diagram sources**
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)

**Section sources**
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)

### Event Processing and Reconciliation
- Idempotency: Already processed or ignored events return early without reapplication.
- Attempt tracking: Each attempt increments attempt_count and records status transitions.
- Routing:
  - Refund events resolve refunds by gateway_refund_id or fallback to payment intent lookup.
  - Payment lifecycle events apply business rules and map results to final statuses.
- Error handling:
  - Specific exceptions mark events as FAILED with truncated error codes and warnings.
  - Successful or ignored outcomes clear error_code and record processed_at.
- Observability:
  - Failed events increment failure counters and emit detailed failure events.
  - Processed or ignored events emit corresponding success/ignore events.

```mermaid
flowchart TD
Enter(["process_webhook_event(event_id)"]) --> Load["Lock and load event"]
Load --> StatusCheck{"Already PROCESSED/IGNORED?"}
StatusCheck --> |Yes| ReturnEarly["Return existing status"]
StatusCheck --> |No| MarkProcessing["Set PROCESSING, increment attempts"]
MarkProcessing --> Route{"Event type"}
Route --> |refund.*| ResolveRefund["Resolve refund by ID or payment"]
Route --> |payment.paid / payment.failed / qrph.expired| ResolvePayment["Resolve payment by intent"]
Route --> |other| Ignore["Mark IGNORED"]
ResolveRefund --> ApplyRefund["Apply refund event"]
ResolvePayment --> ApplyPayment["Apply payment event"]
ApplyRefund --> SaveOutcome["Save outcome"]
ApplyPayment --> SaveOutcome
Ignore --> SaveOutcome
SaveOutcome --> Outcome{"Processed or Ignored?"}
Outcome --> |Yes| ClearError["Clear error_code, set processed_at"]
Outcome --> |No| SetFailed["Set FAILED, truncate error_code"]
ClearError --> EmitSuccess["Emit processed/ignored event"]
SetFailed --> IncFail["Increment failure counter"]
IncFail --> EmitFail["Emit webhook.failed"]
EmitSuccess --> Exit(["Return status"])
EmitFail --> Exit
```

**Diagram sources**
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

**Section sources**
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

### Metrics Collection
- Low-cardinality counters:
  - printservice_webhook_failures_total tracks webhook processing failures.
  - Other counters include email, refund, and printing failures.
- Safe updates:
  - increment_counter ignores unknown names and non-positive amounts.
  - Cache-based storage avoids blocking business flows; metric errors are logged but not raised.
- Prometheus exposure:
  - SnapshotCollector yields counters and queue lag/backlog gauges.
  - Queue snapshots include payments (webhook events) with oldest-record age and count.

```mermaid
classDiagram
class Metrics {
+increment_counter(name, amount)
+collect_queue_snapshot() dict
+render_metrics() bytes
}
class SnapshotCollector {
+collect() Generator
}
Metrics --> SnapshotCollector : "uses"
```

**Diagram sources**
- [metrics.py:22-38](file://backend/apps/common/metrics.py#L22-L38)
- [metrics.py:49-103](file://backend/apps/common/metrics.py#L49-L103)
- [metrics.py:106-112](file://backend/apps/common/metrics.py#L106-L112)

**Section sources**
- [metrics.py:1-112](file://backend/apps/common/metrics.py#L1-L112)

### Event Emission and Logging Strategy
- emit_event writes structured business events to a dedicated logger with redacted fields.
- Sensitive data is sanitized recursively before logging, preventing secrets, tokens, emails, phones, and tracking IDs from leaking.
- JsonFormatter outputs JSON lines with timestamp, level, logger name, event name, message, request correlation ID, and optional exception details.

```mermaid
flowchart TD
Call(["emit_event(event, **fields)"]) --> Redact["Redact fields"]
Redact --> LogWrite["Log structured event"]
LogWrite --> Format["JsonFormatter builds JSON"]
Format --> Output(["Structured log line"])
```

**Diagram sources**
- [observability.py:12-15](file://backend/apps/common/observability.py#L12-L15)
- [logging.py:51-84](file://backend/print_service/logging.py#L51-L84)
- [logging.py:101-124](file://backend/print_service/logging.py#L101-L124)

**Section sources**
- [observability.py:1-16](file://backend/apps/common/observability.py#L1-L16)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)

## Dependency Analysis
- Webhook module depends on:
  - Common metrics for failure counting.
  - Common observability for event emission.
  - Django transactional primitives and timezone utilities.
  - Payments models and lifecycle/refund handlers.
- Metrics module depends on:
  - Django cache for counters.
  - Prometheus client for metric families.
  - Domain models for queue snapshots.
- Observability depends on:
  - Shared logging redaction utilities.

```mermaid
graph LR
Webhook["webhook.py"] --> Metrics["metrics.py"]
Webhook --> Observability["observability.py"]
Observability --> Logging["logging.py"]
Metrics --> Models["Domain Models"]
```

**Diagram sources**
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [metrics.py:1-112](file://backend/apps/common/metrics.py#L1-L112)
- [observability.py:1-16](file://backend/apps/common/observability.py#L1-L16)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)

**Section sources**
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [metrics.py:1-112](file://backend/apps/common/metrics.py#L1-L112)
- [observability.py:1-16](file://backend/apps/common/observability.py#L1-L16)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)

## Performance Considerations
- Counter updates use cache and ignore failures to avoid impacting business latency.
- Webhook processing is asynchronous; enqueue failures are logged and reconciled by later retries.
- Queue lag and backlog gauges help detect bottlenecks; monitor payments queue for stuck webhook events.
- Redaction adds minimal overhead but prevents expensive I/O from sensitive data leaks.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Monitor webhook health:
  - Track printservice_webhook_failures_total for failure trends.
  - Inspect printservice_queue_lag_seconds and printservice_queue_backlog for the payments queue to identify stuck events.
- Debug failed events:
  - Search structured logs for webhook.failed events; they include event_id, event_type, error_code, and attempt count.
  - Use request correlation IDs from logs to trace requests end-to-end.
- Operational procedures:
  - If enqueue fails, reconciliation will retry; verify broker connectivity and worker availability.
  - For payload conflicts, investigate provider-side changes or duplicate deliveries; check rejected events and error_code payload_conflict.
  - Review attempt_count and processed_at to determine whether retries occurred and when resolution happened.

**Section sources**
- [webhook.py:25-33](file://backend/apps/payments/webhook.py#L25-L33)
- [webhook.py:80-97](file://backend/apps/payments/webhook.py#L80-L97)
- [webhook.py:150-183](file://backend/apps/payments/webhook.py#L150-L183)
- [metrics.py:22-38](file://backend/apps/common/metrics.py#L22-L38)
- [metrics.py:49-103](file://backend/apps/common/metrics.py#L49-L103)
- [logging.py:101-124](file://backend/print_service/logging.py#L101-L124)

## Conclusion
The webhook system combines durable persistence, idempotent processing, robust metrics, and structured logging to ensure reliable payment event handling. By leveraging increment_counter and emit_event alongside Prometheus snapshots and redacted JSON logs, operators can monitor health, diagnose failures, and maintain high availability even under provider retries and transient infrastructure issues.

[No sources needed since this section summarizes without analyzing specific files]