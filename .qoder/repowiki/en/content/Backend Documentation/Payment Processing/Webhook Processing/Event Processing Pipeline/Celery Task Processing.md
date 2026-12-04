# Celery Task Processing

<cite>
**Referenced Files in This Document**
- [celery.py](file://backend/print_service/celery.py)
- [settings.py](file://backend/print_service/settings.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [models.py](file://backend/apps/payments/models.py)
- [views.py](file://backend/apps/payments/views.py)
- [docker-compose.yml](file://docker-compose.yml)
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
This document explains the Celery task processing system used to handle webhook events for payments. It covers how webhook events are queued as Celery tasks, task configuration, worker setup, queue routing, retry behavior with exponential backoff, error handling, idempotency guarantees, and recovery from worker failures. It also provides practical guidance for scheduling, monitoring, and debugging failed tasks.

## Project Structure
The Celery subsystem is centered around a shared application definition, Django settings, payment-related tasks, webhook persistence and processing logic, database models, HTTP webhook ingestion, and container orchestration.

```mermaid
graph TB
subgraph "Web Server"
V["payments.views<br/>receive_webhook"]
end
subgraph "Celery Application"
C["print_service.celery<br/>app + routes"]
T["apps.payments.tasks<br/>process_webhook_event"]
B["Celery Beat"]
end
subgraph "Queue Storage"
R["Redis Broker<br/>CELERY_BROKER_URL"]
RB["Redis Result Backend<br/>CELERY_RESULT_BACKEND"]
end
subgraph "Database"
M["WebhookEvent<br/>Payment / Refund"]
end
W["Webhook Payload"] --> V
V --> |"Persist WebhookEvent"| M
V --> |"Delay process_webhook_event"| R
R --> T
T --> |"Apply event"| M
T --> |"Metrics & observability"| R
B --> |"Schedule reconcile_*"| R
R --> T
```

**Diagram sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [settings.py:200-282](file://backend/print_service/settings.py#L200-L282)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)
- [webhook.py:25-97](file://backend/apps/payments/webhook.py#L25-L97)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [views.py:230-240](file://backend/apps/payments/views.py#L230-L240)
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-L195)

**Section sources**
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-L195)

## Core Components
- Celery application and routing: Defines the app, loads Django settings under the `CELERY` namespace, discovers tasks, sets default queues, routes specific tasks to dedicated queues, and configures durable delivery semantics.
- Payment tasks: Implements durable webhook processing, refund reconciliation, and scheduled reconciliation jobs.
- Webhook persistence and processing: Persists incoming payloads, deduplicates by provider event ID or payload hash, enqueues processing, and applies idempotent business logic.
- Database models: Provide durable state for `WebhookEvent`, `Payment`, and `Refund`, including constraints that enforce uniqueness and idempotency.
- Worker and scheduler orchestration: Docker Compose defines the web server, Celery worker, and Celery Beat services with environment-driven broker/backend URLs and queue subscriptions.

**Section sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)
- [webhook.py:25-184](file://backend/apps/payments/webhook.py#L25-L184)
- [models.py:8-167](file://backend/apps/payments/models.py#L8-L167)
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-L195)

## Architecture Overview
The webhook flow is designed for durability and idempotency:
1. The web endpoint receives the provider webhook payload and persists it as a `WebhookEvent`.
2. If the row is newly created, the endpoint asynchronously enqueues `process_webhook_event`.
3. A Celery worker consumes the task from the appropriate queue, marks the event as processing, and applies business logic.
4. On transient failures, tasks retry with exponential backoff; on permanent failures, the event is marked failed with diagnostics.
5. Scheduled reconciliation tasks requeue stalled or pending events when workers fail or brokers drop messages.

```mermaid
sequenceDiagram
participant Provider as "PayMongo"
participant Web as "payments.views.receive_webhook"
participant DB as "Django ORM"
participant Broker as "Redis Broker"
participant Worker as "Celery Worker"
participant Proc as "process_webhook_event"
Provider->>Web : POST webhook payload
Web->>DB : get_or_create WebhookEvent
alt New event
Web->>Broker : delay(process_webhook_event, event_id)
else Duplicate
Web-->>Provider : 200 OK (no enqueue)
end
Broker->>Worker : deliver task
Worker->>Proc : invoke with event_id
Proc->>DB : select_for_update(WebhookEvent)
Proc->>DB : apply_payment_event / apply_refund_event
Proc->>DB : update status, attempt_count, timestamps
Proc-->>Worker : return status
Worker-->>Broker : ack/nack per outcome
```

**Diagram sources**
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [tasks.py:20-33](file://backend/apps/payments/tasks.py#L20-L33)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

## Detailed Component Analysis

### Celery Application and Queue Routing
- The Celery app is initialized with the Django settings module and loads configuration under the `CELERY` namespace.
- Default queue is `default`; explicit routes send maintenance and printing/notifications tasks to dedicated queues.
- Global annotations enable late acknowledgment and rejection on worker loss, ensuring durable delivery semantics.

```mermaid
flowchart TD
Start(["App startup"]) --> LoadCfg["Load CELERY_* from Django settings"]
LoadCfg --> Routes["Define task_routes"]
Routes --> Annotate["Set acks_late + reject_on_worker_lost"]
Annotate --> Ready(["Workers subscribe to queues"])
```

**Diagram sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [settings.py:223-249](file://backend/print_service/settings.py#L223-L249)

**Section sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [settings.py:223-249](file://backend/print_service/settings.py#L223-L249)

### Webhook Ingestion and Enqueueing
- The view calls `receive_webhook`, which parses the payload, computes a stable hash, and persists the event atomically.
- Deduplication uses either provider event ID or payload hash.
- On first creation, the event is enqueued via `process_webhook_event.delay`; enqueue failures are logged and surfaced through metrics without blocking the webhook response.

```mermaid
flowchart TD
Receive(["HTTP POST webhook"]) --> Parse["parse_event(payload)"]
Parse --> Hash["payload_hash(raw_body or canonical)"]
Hash --> Persist["get_or_create WebhookEvent"]
Persist --> Created{"Created?"}
Created --> |Yes| Enqueue["delay(process_webhook_event, pk)"]
Created --> |No| CheckHash{"payload_hash match?"}
CheckHash --> |No| Conflict["Raise payload conflict"]
CheckHash --> |Yes| Done(["Return existing event"])
Enqueue --> Done
```

**Diagram sources**
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [views.py:230-240](file://backend/apps/payments/views.py#L230-L240)

**Section sources**
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [views.py:230-240](file://backend/apps/payments/views.py#L230-L240)

### Task Implementation: process_webhook_event
- The task wraps the synchronous `process_webhook_event` function, incrementing failure counters and emitting observability events on exceptions.
- The underlying function performs an atomic, idempotent workflow:
  - Locks the event row.
  - Skips already processed or ignored events.
  - Marks the event as processing and increments attempts.
  - Applies payment or refund business logic based on event type.
  - Updates status, timestamps, and error codes.
  - Emits metrics and observability events for success, ignore, or failure outcomes.

```mermaid
flowchart TD
Entry(["Task invoked"]) --> Wrap["Try apply_webhook_event(event_id)"]
Wrap --> Success{"Success?"}
Success --> |Yes| Return(["Return status"])
Success --> |No| Metrics["increment_counter + emit_event"]
Metrics --> Raise["Re-raise exception"]
```

**Diagram sources**
- [tasks.py:20-33](file://backend/apps/payments/tasks.py#L20-L33)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

**Section sources**
- [tasks.py:20-33](file://backend/apps/payments/tasks.py#L20-L33)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

### Retry Mechanisms and Exponential Backoff
- `process_webhook_event` has `max_retries=5` and `default_retry_delay=30`.
- `process_refund` and `reconcile_refund` use manual retries with exponential backoff capped at 300 seconds, distinguishing transient network/provider errors from permanent rejections.
- Transient errors trigger retries; non-transient errors are raised without retry.

```mermaid
flowchart TD
Start(["Retryable task"]) --> Attempt["Execute business logic"]
Attempt --> Ok{"Succeeded?"}
Ok --> |Yes| Done(["Exit"])
Ok --> |No| Classify{"Transient error?"}
Classify --> |Yes| Backoff["countdown = min(300, base * 2^retries)"]
Backoff --> Retry["self.retry(countdown)"]
Classify --> |No| Fail(["Raise final exception"])
```

**Diagram sources**
- [tasks.py:35-48](file://backend/apps/payments/tasks.py#L35-L48)
- [tasks.py:83-105](file://backend/apps/payments/tasks.py#L83-L105)

**Section sources**
- [tasks.py:35-48](file://backend/apps/payments/tasks.py#L35-L48)
- [tasks.py:83-105](file://backend/apps/payments/tasks.py#L83-L105)

### Error Handling Strategies
- Task-level wrapper increments global failure counters and emits structured observability events with context such as event ID, exception type, and refund ID.
- Webhook processing records detailed error codes and attempt counts on the `WebhookEvent` row.
- Payload conflicts raise a domain-specific exception and are counted as failures.

```mermaid
classDiagram
class WebhookEvent {
+provider
+event_id
+event_type
+payload_hash
+status
+attempt_count
+error_code
}
class ProcessTask {
+process_webhook_event(event_id)
+process_refund(refund_id)
+reconcile_refund(refund_id)
}
class Observability {
+increment_counter(name)
+emit_event(name, level, **ctx)
}
ProcessTask --> WebhookEvent : "reads/writes"
ProcessTask --> Observability : "metrics/events"
```

**Diagram sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [tasks.py:20-33](file://backend/apps/payments/tasks.py#L20-L33)
- [tasks.py:35-48](file://backend/apps/payments/tasks.py#L35-L48)
- [tasks.py:83-105](file://backend/apps/payments/tasks.py#L83-L105)

**Section sources**
- [tasks.py:20-33](file://backend/apps/payments/tasks.py#L20-L33)
- [webhook.py:150-184](file://backend/apps/payments/webhook.py#L150-L184)

### Idempotency Guarantees
- Persistence layer ensures duplicate provider events or identical payloads are not processed twice.
- Task execution locks the event row and skips already completed states.
- Refunds and payments use unique identifiers and constraints to prevent double application.

```mermaid
stateDiagram-v2
[*] --> RECEIVED
RECEIVED --> PROCESSING : "task acquires lock"
PROCESSING --> PROCESSED : "business logic succeeds"
PROCESSING --> IGNORED : "no matching resource"
PROCESSING --> FAILED : "exception recorded"
PROCESSED --> [*]
IGNORED --> [*]
FAILED --> PROCESSING : "retry or reconcile"
```

**Diagram sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

**Section sources**
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

### Recovery from Worker Failures
- Late acknowledgment and rejection on worker lost ensure tasks are redelivered if a worker dies mid-execution.
- Scheduled reconciliation tasks periodically scan for stalled or pending events and requeue them.
- Time limits and soft time limits protect long-running uploads while preserving recoverability.

```mermaid
flowchart TD
Schedule["Beat schedule"] --> Scan["Find stale/retryable rows"]
Scan --> Queue["delay(reconcile_* tasks)"]
Queue --> Worker["Worker picks up task"]
Worker --> Apply["Apply idempotent logic"]
Apply --> Update["Update status/timestamps"]
```

**Diagram sources**
- [settings.py:251-282](file://backend/print_service/settings.py#L251-L282)
- [tasks.py:50-80](file://backend/apps/payments/tasks.py#L50-L80)
- [celery.py:27](file://backend/print_service/celery.py#L27)

**Section sources**
- [settings.py:223-249](file://backend/print_service/settings.py#L223-L249)
- [settings.py:251-282](file://backend/print_service/settings.py#L251-L282)
- [tasks.py:50-80](file://backend/apps/payments/tasks.py#L50-L80)

### Worker Setup and Queue Management
- The worker service subscribes to `default`, `printing`, `notifications`, and `maintenance` queues.
- Concurrency and max-tasks-per-child are configurable via environment variables.
- Broker and result backend are isolated Redis databases for isolation and reliability.

```mermaid
graph LR
Broker["Redis Broker (db 2)"] --> QDefault["default"]
Broker --> QPrinting["printing"]
Broker --> QNotifications["notifications"]
Broker --> QMaintenance["maintenance"]
QDefault --> Worker["Celery Worker"]
QPrinting --> Worker
QNotifications --> Worker
QMaintenance --> Worker
```

**Diagram sources**
- [docker-compose.yml:125-143](file://docker-compose.yml#L125-L143)
- [celery.py:14-26](file://backend/print_service/celery.py#L14-L26)

**Section sources**
- [docker-compose.yml:125-143](file://docker-compose.yml#L125-L143)
- [celery.py:14-26](file://backend/print_service/celery.py#L14-L26)

## Dependency Analysis
- The webhook view depends on `webhook.receive_webhook`, which depends on `tasks.process_webhook_event` for asynchronous processing.
- Tasks depend on business modules (`lifecycle`, `refunds`) and models for state transitions.
- Settings define serialization, acceptance content, time limits, and beat schedules.
- Docker Compose wires environment variables for broker/backend URLs and worker command flags.

```mermaid
graph TB
Views["payments.views"] --> Webhook["webhook.receive_webhook"]
Webhook --> Tasks["tasks.process_webhook_event"]
Tasks --> Models["models.WebhookEvent/Payment/Refund"]
Tasks --> Lifecycle["lifecycle.apply_payment_event"]
Tasks --> Refunds["refunds.apply_refund_event"]
Settings["settings.CELERY_*"] --> App["celery.app"]
Compose["docker-compose.yml"] --> Worker["worker command"]
```

**Diagram sources**
- [views.py:230-240](file://backend/apps/payments/views.py#L230-L240)
- [webhook.py:25-97](file://backend/apps/payments/webhook.py#L25-L97)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)
- [docker-compose.yml:125-143](file://docker-compose.yml#L125-L143)

**Section sources**
- [views.py:230-240](file://backend/apps/payments/views.py#L230-L240)
- [webhook.py:25-97](file://backend/apps/payments/webhook.py#L25-L97)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)
- [docker-compose.yml:125-143](file://docker-compose.yml#L125-L143)

## Performance Considerations
- Use dedicated queues for high-volume or long-running workloads to isolate latency-sensitive requests.
- Keep prefetch multiplier low to avoid starving other queues.
- Tune time limits to accommodate external I/O while preventing indefinite hangs.
- Monitor broker backlog and worker concurrency; scale horizontally by adding worker instances.
- Ensure Redis broker/backend are sized appropriately for expected throughput and retention.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and remediation steps:
- Webhook not processed:
  - Verify `WebhookEvent` exists and its status is not stuck in `RECEIVED` or `PROCESSING`.
  - Confirm the worker is running and subscribed to the correct queue.
  - Inspect logs for enqueue failures and reconciler runs.
- Repeated retries:
  - Check for transient provider errors; verify exponential backoff parameters.
  - Validate that transient vs non-transient classification is correct.
- Stalled tasks after worker crash:
  - Ensure `acks_late` and `reject_on_worker_lost` are enabled.
  - Confirm beat schedules are running and reconcilers are queuing missed events.
- Monitoring:
  - Track failure counters and observability events emitted by tasks.
  - Review `WebhookEvent.error_code` and `attempt_count` for diagnosis.

**Section sources**
- [tasks.py:20-33](file://backend/apps/payments/tasks.py#L20-L33)
- [tasks.py:35-48](file://backend/apps/payments/tasks.py#L35-L48)
- [tasks.py:83-105](file://backend/apps/payments/tasks.py#L83-L105)
- [webhook.py:150-184](file://backend/apps/payments/webhook.py#L150-L184)
- [settings.py:251-282](file://backend/print_service/settings.py#L251-L282)

## Conclusion
The Celery-based webhook pipeline prioritizes durability and idempotency. Events are persisted before being enqueued, tasks are retried with bounded exponential backoff, and scheduled reconciliation recovers from worker failures. Proper queue routing, time limits, and observability provide operational visibility and resilience. Operators should monitor queues, worker health, and metrics to maintain reliable processing.

[No sources needed since this section summarizes without analyzing specific files]