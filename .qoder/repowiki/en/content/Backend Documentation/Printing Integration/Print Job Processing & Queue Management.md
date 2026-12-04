# Print Job Processing & Queue Management

<cite>
**Referenced Files in This Document**
- [tasks.py](file://backend/apps/printing/tasks.py)
- [services.py](file://backend/apps/printing/services.py)
- [models.py](file://backend/apps/printing/models.py)
- [views.py](file://backend/apps/printing/views.py)
- [settings.py](file://backend/print_service/settings.py)
- [docker-compose.yml](file://docker-compose.yml)
- [Print_Service_PRD.md](file://Print_Service_PRD.md)
- [test_segmentation.py](file://backend/apps/printing/test_segmentation.py)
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
This document explains how print jobs are submitted, queued, executed, polled, and reconciled for the Epson Connect printing service. It focuses on the Celery task workflow, durable job state machine, retry and failure handling, order status aggregation, cancellation, segmentation, and integration with order management and printer capabilities.

The system is designed so that no network call to the printer happens directly from a request handler. Instead, approved orders are converted into durable `PrintJob` rows, which are then processed by background tasks. Every stage transition is persisted, retried, and recoverable through periodic reconciliation.

## Project Structure
The print queue implementation lives under the `printing` Django app:

- `models.py` defines the durable `PrintJob` state machine, including stages, statuses, lease fields, snapshots, and run-based segmentation.
- `services.py` contains the core workflow: segment preparation, job creation, upload, execution, polling, cancellation, aggregation, synchronization, and reconciliation.
- `tasks.py` exposes Celery entry points and schedules the next stage using either an ETA or a poll/process trigger.
- `views.py` provides admin endpoints for listing jobs, triggering sync, and managing Epson device credentials and capabilities.
- `settings.py` configures Redis as both broker and result backend.
- `docker-compose.yml` supplies environment variables for Epson authentication and other runtime settings.
- `Print_Service_PRD.md` documents the end-to-end order lifecycle, printer mapping, and status definitions used by this subsystem.

```mermaid
graph TB
Client["Client / Admin UI"] --> API["REST Endpoints<br/>views.py"]
API --> Service["Printing Services<br/>services.py"]
Service --> CeleryTasks["Celery Tasks<br/>tasks.py"]
CeleryTasks --> Service
Service --> DB[("Database<br/>PrintJob rows")]
Service --> Epson["Epson Connect API v2"]
Service --> OrderModel["Order Model<br/>apps.orders.models"]
```

**Diagram sources**
- [views.py:231-267](file://backend/apps/printing/views.py#L231-L267)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)

**Section sources**
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)
- [services.py:1-38](file://backend/apps/printing/services.py#L1-L38)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [settings.py:195-216](file://backend/print_service/settings.py#L195-L216)
- [docker-compose.yml:53-76](file://docker-compose.yml#L53-L76)
- [Print_Service_PRD.md:228-255](file://Print_Service_PRD.md#L228-L255)

## Core Components
- **PrintJob model**: Represents one Epson Connect job, possibly one page segment or copy. It tracks stage, status, attempt count, retry schedule, idempotency key, artifact snapshots, lease ownership, run grouping, and timestamps.
- **Service layer**: Implements submission, segmentation, remote create/upload/execute, polling, cancellation, aggregation, synchronization, and reconciliation.
- **Celery tasks**: Wrap service functions and reschedule the next step using `retry_at`, `poll_at`, or `process_at`.
- **Admin views**: Expose printer capabilities, device info, connection tests, credential flows, and manual job sync.
- **Configuration**: Broker/backend use Redis; Epson settings, retry timing, polling intervals, and capability cache TTL are environment-driven.

Key responsibilities:
- Convert an approved order into one or more durable `PrintJob` rows.
- Advance each row through a durable stage machine.
- Retry transient failures with exponential backoff.
- Reconcile abandoned leases, missing dispatches, and stale remote statuses.
- Aggregate per-run job states into a single order status.

**Section sources**
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:1153-1252](file://backend/apps/printing/services.py#L1153-L1252)
- [services.py:1255-1325](file://backend/apps/printing/services.py#L1255-L1325)
- [services.py:1376-1529](file://backend/apps/printing/services.py#L1376-L1529)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)

## Architecture Overview
The architecture separates HTTP requests from long-running printer operations. Requests enqueue work; Celery workers claim durable rows and perform provider calls. A lease mechanism prevents concurrent reprocessing, while retries and reconciliation ensure recovery after worker restarts or broker message loss.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant API as "views.py"
participant Service as "services.py"
participant Celery as "tasks.py"
participant Worker as "Celery Worker"
participant Epson as "Epson Connect API"
participant DB as "Database"
Admin->>API : Approve order and submit to printer
API->>Service : submit_order_to_printer(order)
Service->>DB : Create PrintJob rows (stages, snapshots, run_id)
Service->>Celery : Enqueue process_print_job_task(job_id)
Celery->>Worker : process_print_job_task(job_id)
Worker->>Service : process_print_job(job_id)
Service->>DB : Claim job with lease
Service->>Epson : Create job, upload file, execute
Epson-->>Service : Remote job identity and status
Service->>DB : Persist stage/status, schedule poll
Service->>Celery : Enqueue poll_print_job_task(job_id)
Celery->>Worker : poll_print_job_task(job_id)
Worker->>Service : poll_print_job(job_id)
Service->>Epson : Get job status
Epson-->>Service : completed / printing / error
Service->>DB : Update status, aggregate order
Note over Service,DB : Periodic reconcile_print_jobs recovers lost work
```

**Diagram sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:1153-1252](file://backend/apps/printing/services.py#L1153-L1252)
- [services.py:1255-1325](file://backend/apps/printing/services.py#L1255-L1325)
- [services.py:1471-1529](file://backend/apps/printing/services.py#L1471-L1529)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)

## Detailed Component Analysis

### PrintJob State Machine
`PrintJob` models two orthogonal dimensions:
- **Stage**: Internal processing stage such as created, creating, uploading, uploaded, executing, executed, polling, canceling, reconciling, completed, failed, canceled.
- **Status**: External outcome such as created, submitted, executed, printing, completed, on_hold, canceled, failed.

Important durability features:
- `idempotency_key` prevents duplicate submissions.
- `attempt_count` and `next_retry_at` control retries.
- `lease_expires_at` and `lease_token` prevent concurrent processing.
- `artifact_signature` and `artifact_checksum` protect against source changes between submission and execution.
- `run_id` groups segments belonging to one logical print run; aggregation uses only the latest run.
- `segment_index`, `copy_index`, and `segment_count` describe segmented output.

```mermaid
classDiagram
class PrintJob {
+order
+order_file
+epson_job_id
+stage
+status
+attempt_count
+next_retry_at
+idempotency_key
+last_error_code
+remote_status_at
+upload_uri
+artifact_signature
+artifact_checksum
+output_pages_snapshot
+cancel_requested
+lease_expires_at
+lease_token
+printer_name
+print_mode
+print_settings_snapshot
+pages_snapshot
+run_id
+segment_index
+copy_index
+segment_count
+is_reprint
+epson_status
+pages_printed
+error_message
+submitted_at
+completed_at
+created_at
+updated_at
}
```

**Diagram sources**
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)

**Section sources**
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)

### Submission Workflow
When an order is approved for printing, the service:
1. Prepares printable files.
2. Computes segments based on color mode, copies, duplex, collation, and reverse order.
3. Snapshots print settings, artifact signature, and checksum.
4. Creates one `PrintJob` per segment/copy.
5. Dispatches each job to Celery after commit.
6. Logs activity and emits observability events.

A maximum number of Epson jobs per order is enforced; exceeding it fails closed with a clear error code.

```mermaid
flowchart TD
Start(["Approve order"]) --> Prepare["Prepare printable files"]
Prepare --> Segment["Compute segments"]
Segment --> Limit{"Within job limit?"}
Limit --> |No| FailLimit["Fail segment with job_limit_exceeded"]
Limit --> |Yes| Snapshot["Snapshot settings, signature, checksum"]
Snapshot --> CreateJobs["Create PrintJob rows"]
CreateJobs --> Dispatch["Enqueue process_print_job_task"]
Dispatch --> Log["Log activity and emit event"]
FailLimit --> Log
Log --> End(["Return jobs"])
```

**Diagram sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:425-455](file://backend/apps/printing/services.py#L425-L455)

**Section sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:425-455](file://backend/apps/printing/services.py#L425-L455)

### Task Scheduling and Retries
Celery tasks wrap service functions and reschedule the next step:
- `process_print_job_task` advances create/upload/execute or reconciliation.
- `poll_print_job_task` polls remote status and may switch back to processing if needed.
- `cancel_print_job_task` attempts cancellation or falls back to polling.
- `_schedule_result` reads `retry_at`, `poll_at`, or `process_at` and enqueues the appropriate task.

Retries use exponential backoff with jitter, bounded by configuration. Transient errors are retried; definitive printer rejections fail fast. If scheduling fails, the job remains visible for reconciliation.

```mermaid
flowchart TD
Task["Celery task receives job_id"] --> Call["Call service function"]
Call --> Result{"Result has next step?"}
Result --> |retry_at| ScheduleRetry["Enqueue same task at retry_at"]
Result --> |poll_at| SchedulePoll["Enqueue poll task at poll_at"]
Result --> |process_at| ScheduleProcess["Enqueue process task now"]
Result --> |none| Done(["Task complete"])
ScheduleRetry --> Done
SchedulePoll --> Done
ScheduleProcess --> Done
```

**Diagram sources**
- [tasks.py:26-85](file://backend/apps/printing/tasks.py#L26-L85)
- [services.py:1328-1373](file://backend/apps/printing/services.py#L1328-L1373)

**Section sources**
- [tasks.py:26-85](file://backend/apps/printing/tasks.py#L26-L85)
- [services.py:1328-1373](file://backend/apps/printing/services.py#L1328-L1373)

### Processing and Polling Lifecycle
`process_print_job` claims a job and transitions it through stages:
- Created or creating with a remote ID: reconcile by polling.
- Created: create remote job, upload, execute, then schedule polling.
- Uploading or uploaded: upload/execute and schedule polling.
- Executing, reconciling, executed, or polling: poll remote status.

`poll_print_job` handles pending printer states, completion, cancellation, hardware errors, and unknown states requiring reconciliation.

```mermaid
stateDiagram-v2
[*] --> Created
Created --> Creating : "create remote job"
Creating --> Uploaded : "upload succeeded"
Uploaded --> Executed : "execute succeeded"
Executed --> Printing : "remote status pending/processing"
Printing --> Completed : "remote status completed"
Printing --> OnHold : "hardware error"
Printing --> Canceled : "canceled/expired"
Created --> Failed : "definitive rejection"
Creating --> Failed : "definitive rejection"
Executing --> Reconciling : "lost response"
Reconciling --> Printing : "reconciled"
Reconciling --> OnHold : "cannot resolve"
Printing --> Canceled : "shop requested cancel"
Canceled --> [*]
Completed --> [*]
Failed --> [*]
OnHold --> [*]
```

**Diagram sources**
- [services.py:1153-1252](file://backend/apps/printing/services.py#L1153-L1252)
- [services.py:1255-1325](file://backend/apps/printing/services.py#L1255-L1325)
- [services.py:959-1072](file://backend/apps/printing/services.py#L959-L1072)

**Section sources**
- [services.py:1153-1252](file://backend/apps/printing/services.py#L1153-L1252)
- [services.py:1255-1325](file://backend/apps/printing/services.py#L1255-L1325)
- [services.py:959-1072](file://backend/apps/printing/services.py#L959-L1072)

### Cancellation and Lease Safety
Cancellation is durable:
- The order-level cancellation intent is persisted.
- Active jobs are marked `cancel_requested` and their lease is cleared so another worker can take over.
- Jobs without a remote ID are immediately canceled when safe.
- Jobs with a remote ID enter `canceling`; if the cancel call fails due to 403, the system falls back to polling to determine the real outcome.
- A lease token ensures only the claiming worker updates state.

```mermaid
flowchart TD
RequestCancel["Request order cancellation"] --> Mark["Mark active jobs cancel_requested"]
Mark --> HasRemoteID{"Has epson_job_id?"}
HasRemoteID --> |No| ImmediateCancel["Cancel locally if safe"]
HasRemoteID --> |Yes| Canceling["Set stage=canceling and enqueue cancel task"]
Canceling --> CancelAPI["Call Epson cancel"]
CancelAPI --> Success{"Cancel succeeded?"}
Success --> |Yes| Canceled["Set status=canceled"]
Success --> |No| Fallback["Fallback to poll for final status"]
Fallback --> Canceled
ImmediateCancel --> Canceled
```

**Diagram sources**
- [services.py:1421-1468](file://backend/apps/printing/services.py#L1421-L1468)
- [services.py:1075-1124](file://backend/apps/printing/services.py#L1075-L1124)

**Section sources**
- [services.py:1421-1468](file://backend/apps/printing/services.py#L1421-L1468)
- [services.py:1075-1124](file://backend/apps/printing/services.py#L1075-L1124)

### Segmentation and Copies
Mixed-color PDFs are split into contiguous segments because Epson’s `colorMode` applies to the whole job. Segments respect:
- Duplex grouping by physical sheet.
- Collated vs uncollated ordering.
- Reverse order preference.
- Copy expansion.
- Maximum jobs per order.

Each segment becomes its own `PrintJob` with `segment_index`, `copy_index`, and `segment_count`.

```mermaid
flowchart TD
Input["Prepared PDF + spec"] --> ModeAnalysis["Analyze effective page modes"]
ModeAnalysis --> SingleMode{"All pages same mode?"}
SingleMode --> |Yes| WholeFile["One job for whole file"]
SingleMode --> |No| Group["Group by contiguous mode and duplex sheets"]
Group --> Expand["Expand by copies and collation"]
Expand --> Jobs["Create one PrintJob per segment/copy"]
WholeFile --> Jobs
```

**Diagram sources**
- [services.py:136-173](file://backend/apps/printing/services.py#L136-L173)
- [services.py:243-317](file://backend/apps/printing/services.py#L243-L317)
- [services.py:425-455](file://backend/apps/printing/services.py#L425-L455)

**Section sources**
- [services.py:136-173](file://backend/apps/printing/services.py#L136-L173)
- [services.py:243-317](file://backend/apps/printing/services.py#L243-L317)
- [services.py:425-455](file://backend/apps/printing/services.py#L425-L455)

### Order Status Aggregation
Order status is derived from the latest print run:
- Any active job keeps the order printing or queued.
- All completed jobs mark the order printed-ready, but only after older active jobs finish.
- Failure or on-hold marks the order on hold.
- Cancellation across the run marks the order print-cancelled once no active jobs remain.
- Terminal order states like pending review, rejected, revision requested, completed, and print-cancelled are not overridden by printer polling.

```mermaid
flowchart TD
Run["Latest run jobs"] --> CheckActive{"Any active job?"}
CheckActive --> |Yes| QueuedOrPrinting["Order = ApprovedQueued or Printing"]
CheckActive --> |No| CheckProblem{"Failure or OnHold?"}
CheckProblem --> |Yes| OnHold["Order = OnHold"]
CheckProblem --> |No| CheckCanceled{"Any canceled?"}
CheckCanceled --> |Yes| PrintCancelled["Order = PrintCancelled"]
CheckCanceled --> |No| CheckCompleted{"All completed?"}
CheckCompleted --> |Yes| PrintedReady["Order = PrintedReady"]
CheckCompleted --> |No| QueuedOrPrinting
```

**Diagram sources**
- [services.py:599-657](file://backend/apps/printing/services.py#L599-L657)
- [test_segmentation.py:236-295](file://backend/apps/printing/test_segmentation.py#L236-L295)

**Section sources**
- [services.py:599-657](file://backend/apps/printing/services.py#L599-L657)
- [test_segmentation.py:236-295](file://backend/apps/printing/test_segmentation.py#L236-L295)

### Synchronization and Reconciliation
Two mechanisms keep the system consistent:
- `sync_print_jobs_now` performs synchronous scanning for eager tests or explicit maintenance.
- `reconcile_print_jobs` scans non-terminal jobs, skips leased or future-retry rows, and enqueues the correct task based on stage and staleness.

Reconciliation also handles:
- Abandoned leases.
- Missing dispatches.
- Stale remote statuses.
- Ambiguous create outcomes where no remote ID exists.

```mermaid
flowchart TD
Scan["Scan non-terminal jobs"] --> LeaseCheck{"Lease active or retry later?"}
LeaseCheck --> |Yes| Skip["Skip until lease expires or retry time passes"]
LeaseCheck --> |No| StageCheck{"Which stage?"}
StageCheck --> |Canceling or cancel_requested| EnqueueCancel["Enqueue cancel task"]
StageCheck --> |Created/Creatinng with remote ID| EnqueuePoll["Enqueue poll task"]
StageCheck --> |Processing stages| EnqueueProcess["Enqueue process task"]
StageCheck --> |Executed/Polling/Failing| EnqueuePoll
EnqueueCancel --> Aggregate["Aggregate affected orders"]
EnqueuePoll --> Aggregate
EnqueueProcess --> Aggregate
Aggregate --> Done(["Counts returned"])
```

**Diagram sources**
- [services.py:1376-1409](file://backend/apps/printing/services.py#L1376-L1409)
- [services.py:1471-1529](file://backend/apps/printing/services.py#L1471-L1529)

**Section sources**
- [services.py:1376-1409](file://backend/apps/printing/services.py#L1376-L1409)
- [services.py:1471-1529](file://backend/apps/printing/services.py#L1471-L1529)

### Integration with Order Management and Notifications
- Submission logs activity and emits observability events tied to the order tracking ID.
- Aggregation uses the order lifecycle transition helper to update order status consistently.
- The PRD defines order statuses such as pending review, approved/queued, printing, printed-ready, on hold, revision requested, rejected, cancelled, and completed.
- Notification behavior is driven by order status changes and contact channels defined elsewhere in the application.

**Section sources**
- [services.py:339-401](file://backend/apps/printing/services.py#L339-L401)
- [services.py:599-657](file://backend/apps/printing/services.py#L599-L657)
- [Print_Service_PRD.md:228-255](file://Print_Service_PRD.md#L228-L255)

## Dependency Analysis
The print queue depends on:
- Django ORM for durable state.
- Celery for asynchronous task execution.
- Redis as broker and result backend.
- Epson Connect API v2 for job creation, upload, execution, status, and cancellation.
- Order models for lifecycle transitions and tracking IDs.
- Activity logging and observability utilities for audit and metrics.

```mermaid
graph LR
Views["views.py"] --> Services["services.py"]
Services --> Models["models.py"]
Services --> Orders["apps.orders.models"]
Services --> Epson["EpsonClient"]
Services --> Celery["tasks.py"]
Celery --> Services
Settings["settings.py"] --> Celery
Compose["docker-compose.yml"] --> Settings
```

**Diagram sources**
- [views.py:231-267](file://backend/apps/printing/views.py#L231-L267)
- [services.py:1-38](file://backend/apps/printing/services.py#L1-L38)
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)
- [settings.py:195-216](file://backend/print_service/settings.py#L195-L216)
- [docker-compose.yml:53-76](file://docker-compose.yml#L53-L76)

**Section sources**
- [views.py:231-267](file://backend/apps/printing/views.py#L231-L267)
- [services.py:1-38](file://backend/apps/printing/services.py#L1-L38)
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)
- [settings.py:195-216](file://backend/print_service/settings.py#L195-L216)
- [docker-compose.yml:53-76](file://docker-compose.yml#L53-L76)

## Performance Considerations
- **Segmentation reduces retries and improves throughput** by keeping Epson job-wide settings consistent and avoiding mixed-mode jobs.
- **Maximum jobs per order** protects against runaway copy counts and printer limits.
- **Exponential backoff with jitter** avoids thundering herds during transient printer outages.
- **Lease-based concurrency control** prevents duplicate processing and race conditions.
- **Poll interval and stale thresholds** balance responsiveness with provider rate limits.
- **Capabilities caching** reduces repeated Epson capability lookups.
- **Batch aggregation** updates order status once per job change rather than on every intermediate step.

Recommended tuning parameters:
- `EPSON_RETRY_BASE_SECONDS` and `EPSON_RETRY_MAX_SECONDS` for retry growth.
- `EPSON_POLL_INTERVAL_SECONDS` for polling cadence.
- `EPSON_STATUS_STALE_SECONDS` for reconciliation freshness.
- `EPSON_CAPABILITIES_CACHE_SECONDS` for capability cache TTL.
- `CELERY_TASK_TIME_LIMIT` combined with lease seconds for safe worker timeouts.

**Section sources**
- [services.py:129-133](file://backend/apps/printing/services.py#L129-L133)
- [services.py:425-455](file://backend/apps/printing/services.py#L425-L455)
- [services.py:1059-1072](file://backend/apps/printing/services.py#L1059-L1072)
- [services.py:1471-1529](file://backend/apps/printing/services.py#L1471-L1529)
- [views.py:30-59](file://backend/apps/printing/views.py#L30-L59)
- [settings.py:195-216](file://backend/print_service/settings.py#L195-L216)

## Troubleshooting Guide
Common issues and recovery steps:

- **Printer temporarily unreachable**:
  - Symptom: transient network or provider error.
  - Behavior: job is retried with exponential backoff.
  - Action: verify printer connectivity and broker availability; reconciliation will resume work automatically.

- **Stale or missing print artifact**:
  - Symptom: artifact signature or checksum mismatch.
  - Behavior: job fails with a clear user-facing message.
  - Action: replace the source file and resubmit the failed segment.

- **Definitive printer rejection**:
  - Symptom: client error from Epson (for example, invalid data or unsupported setting).
  - Behavior: job fails without retry.
  - Action: review print settings and file format; adjust specification and resubmit.

- **Ambiguous create outcome**:
  - Symptom: create response was lost and no remote ID exists.
  - Behavior: job is placed on hold with guidance to review the printer queue before resubmission.
  - Action: inspect the Epson queue; do not blindly resubmit.

- **Lost lease or worker restart**:
  - Symptom: job appears stuck after restart.
  - Behavior: reconciliation detects stale leases and re-enqueues the correct task.
  - Action: ensure reconciliation runs periodically; monitor `reconcile_print_jobs` counts.

- **Cancellation conflicts**:
  - Symptom: cancel call returns 403 because the job may already be completed.
  - Behavior: system falls back to polling to determine the real outcome.
  - Action: check order status; if still uncertain, allow reconciliation to finalize.

Operational checks:
- Use the admin endpoint to list print jobs and trigger a manual sync.
- Use the Epson test connection view to validate application token, device token, device info, and capabilities.
- Monitor metrics counters and observability events emitted during submission, retries, and failures.

**Section sources**
- [services.py:79-127](file://backend/apps/printing/services.py#L79-L127)
- [services.py:746-794](file://backend/apps/printing/services.py#L746-L794)
- [services.py:1127-1151](file://backend/apps/printing/services.py#L1127-L1151)
- [services.py:1471-1529](file://backend/apps/printing/services.py#L1471-L1529)
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [views.py:231-267](file://backend/apps/printing/views.py#L231-L267)

## Conclusion
The print queue is built around durable state, safe concurrency, and robust recovery. Orders are converted into segmented `PrintJob` rows, advanced by Celery tasks, and reconciled when workers or brokers fail. Retries are bounded and jittered; cancellations are durable and lease-safe; order status reflects the latest print run while protecting terminal decisions. With proper configuration and monitoring, the system reliably bridges order management, payment assurance, and Epson Connect printing.