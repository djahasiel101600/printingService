# Background Task Processing

<cite>
**Referenced Files in This Document**
- [celery.py](file://backend/print_service/celery.py)
- [tasks.py](file://backend/apps/printing/tasks.py)
- [services.py](file://backend/apps/printing/services.py)
- [tasks.py](file://backend/apps/orders/tasks.py)
- [processing.py](file://backend/apps/orders/services/processing.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [tasks.py](file://backend/apps/notifications/tasks.py)
- [requirements.txt](file://backend/requirements.txt)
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
This document explains the background task processing system built with Celery and Redis for a printing service. It covers task definitions for file processing, preview generation, color analysis, print preparation, payment webhook handling, refund reconciliation, and email delivery. It also documents queuing strategies, retry mechanisms, error handling, monitoring, progress tracking, failure recovery, debugging, and performance optimization.

The system separates short-lived HTTP work from long-running or network-bound work by enqueueing tasks into dedicated queues. Each task is durable: it records state in the database, retries transient failures, and can be recovered by periodic reconciliation.

## Project Structure
Celery is configured centrally and discovers tasks per application. Queues are assigned by module and function name. The main modules involved are:

- `backend/print_service/celery.py`: Celery app configuration, default queue, routing, and worker annotations.
- `backend/apps/printing/tasks.py` and `services.py`: Epson print job submission, polling, cancellation, segmentation, and reconciliation.
- `backend/apps/orders/tasks.py` and `apps/orders/services/processing.py`: Asynchronous order processing, page counting, rendering, color analysis, and print artifact preparation.
- `backend/apps/payments/tasks.py`, `webhook.py`, and `refunds.py`: Durable webhook receipt, idempotent processing, refund requests, provider calls, and reconciliation.
- `backend/apps/notifications/tasks.py`: Email outbox delivery with lease-based concurrency control and exponential backoff.

```mermaid
graph TB
subgraph "Django Application"
Orders["Orders App<br/>File processing"]
Printing["Printing App<br/>Epson jobs"]
Payments["Payments App<br/>Webhooks & refunds"]
Notifications["Notifications App<br/>Email delivery"]
end
subgraph "Celery"
Broker["Redis Broker"]
WorkerDefault["Worker: default"]
WorkerPrinting["Worker: printing"]
WorkerNotifications["Worker: notifications"]
WorkerMaintenance["Worker: maintenance"]
end
Orders --> |"process_order_task"| Broker
Printing --> |"print tasks"| Broker
Payments --> |"webhook & refund tasks"| Broker
Notifications --> |"email delivery"| Broker
Broker --> WorkerDefault
Broker --> WorkerPrinting
Broker --> WorkerNotifications
Broker --> WorkerMaintenance
```

**Diagram sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [tasks.py:7-24](file://backend/apps/orders/tasks.py#L7-L24)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [tasks.py:24-137](file://backend/apps/notifications/tasks.py#L24-L137)

**Section sources**
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)

## Core Components
- Celery application and routing:
  - Default queue is `default`.
  - Printing tasks route to `printing`.
  - Notification tasks route to `notifications`.
  - Order and payment tasks route to `default`.
  - Maintenance functions such as cleanup, purge, requeue, and reconcile tasks route to `maintenance`.
  - Global annotations enable late acknowledgment and rejection on worker loss.

- Printing pipeline:
  - Tasks wrap services that segment PDFs, compute checksums, submit to Epson, poll status, cancel jobs, and reconcile stuck jobs.
  - Retry scheduling uses ETA values returned by services; failed stages record error codes and next retry times.

- Order processing pipeline:
  - Enqueues `process_order_task` after committing DB changes.
  - Computes page counts, renders PDFs when needed, analyzes colors, builds prepared artifacts, updates pricing, and transitions order lifecycle.
  - Stalled processing is reclaimed by a periodic task.

- Payment webhooks and refunds:
  - Webhooks are persisted, deduplicated, and enqueued for idempotent processing.
  - Refund requests create durable rows and enqueue gateway calls.
  - Reconciliation tasks requeue pending events and refunds.

- Email delivery:
  - Lease-based claim prevents duplicate delivery.
  - Exponential backoff and terminal failure states are recorded.
  - A reconciliation task requeues due deliveries and recovers lost leases.

**Section sources**
- [celery.py:10-27](file://backend/print_service/celery.py#L10-L27)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [tasks.py:7-24](file://backend/apps/orders/tasks.py#L7-L24)
- [processing.py:73-124](file://backend/apps/orders/services/processing.py#L73-L124)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [tasks.py:24-137](file://backend/apps/notifications/tasks.py#L24-L137)

## Architecture Overview
The architecture follows a durable, event-driven pattern:

- Producers enqueue tasks after successful transaction commits.
- Workers consume tasks from dedicated queues.
- Long-running operations persist intermediate state and schedule future steps using Celery ETA or database-backed reconciliation.
- External providers (Epson, PayMongo, SMTP) are called inside tasks with bounded retries and safe error codes.
- Observability emits structured events and metrics for every important transition.

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "Django View"
participant Queue as "Redis Broker"
participant Worker as "Celery Worker"
participant Service as "Business Service"
participant Provider as "External Provider"
Client->>API : "Submit order / request refund / upload file"
API->>Queue : "Enqueue task after commit"
Note over Queue : "Routing selects queue by task name"
Worker->>Service : "Execute task handler"
Service->>Provider : "Call printer / payment gateway / mail server"
Provider-->>Service : "Result or transient error"
Service->>Queue : "Schedule next stage via ETA or enqueue reconciliation"
Service-->>Worker : "Return result or raise"
Worker-->>API : "Task completion reflected in DB"
```

**Diagram sources**
- [celery.py:14-27](file://backend/print_service/celery.py#L14-L27)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [processing.py:101-124](file://backend/apps/orders/services/processing.py#L101-L124)
- [webhook.py:25-32](file://backend/apps/payments/webhook.py#L25-L32)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [tasks.py:24-137](file://backend/apps/notifications/tasks.py#L24-L137)

## Detailed Component Analysis

### Printing Pipeline: File Segmentation, Preview, Color Analysis, Print Preparation
The printing pipeline prepares files, segments mixed-mode PDFs, submits jobs to Epson, polls for completion, cancels jobs, and reconciles stuck work.

Key responsibilities:
- Segment PDFs into contiguous mono/color groups respecting duplex sheets and copies.
- Snapshot print settings and artifact checksums to ensure reproducible submissions.
- Submit jobs, poll status, handle cancellations, and aggregate run-level order status.
- Schedule next stages using ETA values returned by services.
- Record safe error codes and emit observability events.

```mermaid
flowchart TD
Start(["Start process_print_job"]) --> Prepare["Prepare order and segment files"]
Prepare --> CheckReady{"Print-ready?"}
CheckReady --> |No| FailPrep["Mark failed with safe code"]
CheckReady --> |Yes| CreateJobs["Create PrintJob rows with snapshots"]
CreateJobs --> Dispatch["Dispatch to queue or run inline"]
Dispatch --> Submit["Submit to Epson"]
Submit --> Result{"Transient error?"}
Result --> |Yes| Retry["Schedule retry with ETA"]
Result --> |No| Poll["Poll job status"]
Poll --> Status{"Completed?"}
Status --> |No| Poll
Status --> |Yes| Aggregate["Aggregate run status"]
Aggregate --> End(["Order status updated"])
FailPrep --> End
Retry --> End
```

**Diagram sources**
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [services.py:136-173](file://backend/apps/printing/services.py#L136-L173)
- [services.py:243-317](file://backend/apps/printing/services.py#L243-L317)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:599-657](file://backend/apps/printing/services.py#L599-L657)

Practical usage patterns:
- Invocation: call the service layer to prepare and dispatch print jobs; tasks execute asynchronously.
- Progress: inspect `PrintJob` rows for stage, attempt count, error code, and next retry time.
- Failure recovery: use reconciliation tasks to reclaim unscheduled or stalled stages.

**Section sources**
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [services.py:136-173](file://backend/apps/printing/services.py#L136-L173)
- [services.py:243-317](file://backend/apps/printing/services.py#L243-L317)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:599-657](file://backend/apps/printing/services.py#L599-L657)

### Order Processing: Page Counting, Rendering, Color Analysis, Print Artifact Preparation
Order processing computes page counts, optionally renders PDFs, analyzes content for color modes, builds prepared artifacts, updates pricing, and transitions order lifecycle.

Key responsibilities:
- Enqueue processing after committing DB changes.
- Compute signatures to invalidate stale work.
- Render documents when required and analyze images/PDFs.
- Build final artifacts and store checksums.
- Recalculate quotes and finalize promotions safely.
- Mark orders ready or failed with stable error codes.

```mermaid
flowchart TD
Start(["Start process_order_task"]) --> MarkStarted["Mark order processing started"]
MarkStarted --> ReadSource["Read source and validate digest"]
ReadSource --> Analyze{"File type"}
Analyze --> |PDF| AnalyzePDF["Analyze PDF pages"]
Analyze --> |Image| AnalyzeImage["Analyze image"]
Analyze --> |Document| RenderOrCount["Render PDF or count pages"]
AnalyzePDF --> SaveResults["Save results and build artifact"]
AnalyzeImage --> SaveResults
RenderOrCount --> SaveResults
SaveResults --> Pricing{"Pricing locked?"}
Pricing --> |Yes| Recalc["Recalculate quote"]
Pricing --> |No| Reprice["Reprice order"]
Reprice --> Transition["Transition order lifecycle"]
Recalc --> Transition
Transition --> Ready(["Order marked ready"])
```

**Diagram sources**
- [tasks.py:7-24](file://backend/apps/orders/tasks.py#L7-L24)
- [processing.py:73-124](file://backend/apps/orders/services/processing.py#L73-L124)
- [processing.py:174-233](file://backend/apps/orders/services/processing.py#L174-L233)
- [processing.py:267-367](file://backend/apps/orders/services/processing.py#L267-L367)
- [processing.py:404-430](file://backend/apps/orders/services/processing.py#L404-L430)

Practical usage patterns:
- Invocation: call the queue entry point to start asynchronous processing.
- Progress: read `Order.processing_status`, `OrderFile.processing_status`, and `color_analysis`.
- Failure recovery: use the stall reclamation task to requeue pending work.

**Section sources**
- [tasks.py:7-24](file://backend/apps/orders/tasks.py#L7-L24)
- [processing.py:73-124](file://backend/apps/orders/services/processing.py#L73-L124)
- [processing.py:174-233](file://backend/apps/orders/services/processing.py#L174-L233)
- [processing.py:267-367](file://backend/apps/orders/services/processing.py#L267-L367)
- [processing.py:404-430](file://backend/apps/orders/services/processing.py#L404-L430)

### Payment Webhooks and Refunds: Idempotent Processing and Reconciliation
Payment webhooks are received, parsed, deduplicated, and enqueued for durable processing. Refunds are requested, audited, and reconciled against the provider.

Key responsibilities:
- Persist webhook events and reject payload conflicts.
- Apply payment and refund events idempotently.
- Enqueue refund processing after commit.
- Handle transient provider errors with exponential backoff.
- Reconcile pending events and refunds periodically.

```mermaid
sequenceDiagram
participant Gateway as "PayMongo"
participant API as "Webhook Endpoint"
participant Queue as "Redis Broker"
participant Worker as "Celery Worker"
participant Service as "Webhook Service"
participant Refund as "Refund Service"
Gateway->>API : "POST webhook payload"
API->>API : "Parse and hash payload"
API->>Queue : "Enqueue process_webhook_event"
Worker->>Service : "Apply event idempotently"
Service->>Refund : "If refund event, apply or lookup"
Refund->>Gateway : "Retrieve or create refund"
Gateway-->>Refund : "Status or transient error"
Refund->>Queue : "Requeue if transient"
Service-->>Worker : "Mark processed or ignored"
```

**Diagram sources**
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-316](file://backend/apps/payments/refunds.py#L259-L316)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

Practical usage patterns:
- Invocation: receive webhooks through the endpoint; tasks process them asynchronously.
- Progress: inspect `WebhookEvent.status`, `attempt_count`, and `error_code`.
- Failure recovery: run reconciliation tasks to requeue pending events and refunds.

**Section sources**
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:259-316](file://backend/apps/payments/refunds.py#L259-L316)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

### Email Delivery: Lease-Based Concurrency and Backoff
Email delivery claims an outbox row, renders templates, sends messages, and records outcomes. Leases prevent duplicate delivery across workers.

Key responsibilities:
- Claim only PENDING or expired-lease PROCESSING rows.
- Render text and HTML templates and send emails.
- Update attempts, lease token, and next retry time.
- Emit events for start, failure, lease loss, and success.
- Reconcile due deliveries and recover lost leases.

```mermaid
flowchart TD
Start(["Start deliver_email"]) --> Claim["Claim outbox row with lease"]
Claim --> Render["Render templates"]
Render --> Send["Send email"]
Send --> Success{"Sent?"}
Success --> |Yes| MarkSent["Mark SENT and clear lease"]
Success --> |No| Error{"Terminal attempt?"}
Error --> |Yes| MarkFailed["Mark FAILED and stop retry"]
Error --> |No| ScheduleRetry["Set next_retry_at and retry"]
MarkSent --> End(["Done"])
MarkFailed --> End
ScheduleRetry --> End
```

**Diagram sources**
- [tasks.py:24-137](file://backend/apps/notifications/tasks.py#L24-L137)

Practical usage patterns:
- Invocation: enqueue `deliver_email` with an outbox ID.
- Progress: check `EmailOutbox.status`, `attempts`, `lease_expires_at`, and `next_retry_at`.
- Failure recovery: run `reconcile_email_outbox` to requeue due items.

**Section sources**
- [tasks.py:24-137](file://backend/apps/notifications/tasks.py#L24-L137)

## Dependency Analysis
Celery routes tasks to queues based on module and function names. Global annotations configure late acknowledgment and rejection on worker loss. Dependencies between modules are explicit: tasks import services, models, and utilities; services import clients and external libraries.

```mermaid
graph LR
Celery["Celery Config"] --> Routing["Task Routes"]
Routing --> Default["Queue: default"]
Routing --> Printing["Queue: printing"]
Routing --> Notifications["Queue: notifications"]
Routing --> Maintenance["Queue: maintenance"]
OrdersTasks["orders.tasks"] --> Default
PaymentsTasks["payments.tasks"] --> Default
PrintingTasks["printing.tasks"] --> Printing
NotificationsTasks["notifications.tasks"] --> Notifications
PrintingServices["printing.services"] --> Epson["Epson Client"]
PaymentsWebhook["payments.webhook"] --> PayMongo["PayMongo Client"]
PaymentsRefunds["payments.refunds"] --> PayMongo
```

**Diagram sources**
- [celery.py:14-27](file://backend/print_service/celery.py#L14-L27)
- [tasks.py:7-24](file://backend/apps/orders/tasks.py#L7-L24)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [tasks.py:20-104](file://backend/apps/payments/tasks.py#L20-L104)
- [tasks.py:24-137](file://backend/apps/notifications/tasks.py#L24-L137)

**Section sources**
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)

## Performance Considerations
- Queue isolation:
  - Use separate workers for `printing`, `notifications`, `default`, and `maintenance` to avoid contention.
  - Route heavy I/O tasks to dedicated queues.

- Retry strategy:
  - Use exponential backoff with ceilings for transient provider errors.
  - Prefer database-backed retry scheduling (`next_retry_at`) alongside Celery ETA for resilience.

- Concurrency control:
  - Use lease tokens and conditional updates to prevent duplicate processing.
  - Limit concurrent consumers per queue based on resource limits.

- Bounded work:
  - Cap jobs per order and segment large PDFs to avoid oversized payloads.
  - Use pagination in reconciliation loops.

- Observability:
  - Emit structured events for every critical transition.
  - Track counters for failures and retries.

- Resource management:
  - Set task time limits and worker timeouts.
  - Avoid holding locks during long external calls; release leases before provider calls.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and recovery steps:

- Stalled order processing:
  - Symptom: orders remain `pending` beyond expected time.
  - Action: run the stall reclamation task to requeue pending work.
  - Inspect `Order.processing_status`, `processing_key`, and `updated_at`.

- Failed print jobs:
  - Symptom: jobs stuck in `CREATED` or `SUBMITTED` without progress.
  - Action: run print job reconciliation to reclaim unscheduled stages.
  - Inspect `PrintJob.stage`, `attempt_count`, `last_error_code`, and `next_retry_at`.

- Webhook not processed:
  - Symptom: webhook events remain `RECEIVED` or `PROCESSING`.
  - Action: run webhook reconciliation to enqueue pending events.
  - Inspect `WebhookEvent.status`, `attempt_count`, and `error_code`.

- Refund stuck:
  - Symptom: refunds remain `REQUESTED`, `PROCESSING`, or `UNKNOWN`.
  - Action: run refund reconciliation to query provider and update status.
  - Inspect `Refund.status`, `gateway_refund_id`, `next_retry_at`, and `error_code`.

- Email delivery failures:
  - Symptom: emails remain `PENDING` or `PROCESSING` with expired leases.
  - Action: run email outbox reconciliation to requeue due deliveries.
  - Inspect `EmailOutbox.status`, `attempts`, `lease_expires_at`, and `next_retry_at`.

**Section sources**
- [processing.py:127-171](file://backend/apps/orders/services/processing.py#L127-L171)
- [tasks.py:82-84](file://backend/apps/printing/tasks.py#L82-L84)
- [tasks.py:50-61](file://backend/apps/payments/tasks.py#L50-L61)
- [tasks.py:64-80](file://backend/apps/payments/tasks.py#L64-L80)
- [tasks.py:113-137](file://backend/apps/notifications/tasks.py#L113-L137)

## Conclusion
The background task system uses Celery and Redis to provide durable, observable, and resilient processing for file preparation, print submission, payment webhooks, refunds, and email delivery. Tasks are routed to dedicated queues, employ bounded retries, and rely on database-backed state for recovery. Monitoring and reconciliation ensure that transient failures do not block the pipeline. By following the invocation, progress, and recovery patterns described here, teams can operate the system reliably under load and recover from failures gracefully.

[No sources needed since this section summarizes without analyzing specific files]