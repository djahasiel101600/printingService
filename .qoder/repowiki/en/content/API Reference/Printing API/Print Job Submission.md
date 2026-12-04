# Print Job Submission

<cite>
**Referenced Files in This Document**
- [openapi.spec](file://openapi.spec)
- [views.py](file://backend/apps/printing/views.py)
- [urls.py](file://backend/apps/printing/urls.py)
- [models.py](file://backend/apps/printing/models.py)
- [services.py](file://backend/apps/printing/services.py)
- [epson.py](file://backend/apps/printing/epson.py)
- [tasks.py](file://backend/apps/printing/tasks.py)
- [serializers.py](file://backend/apps/printing/serializers.py)
- [Print_Service_PRD.md](file://Print_Service_PRD.md)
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

This document describes the print job submission and management API surface implemented by the printing service. It focuses on how an approved order becomes one or more Epson Connect print jobs, how files are uploaded, how jobs move through their lifecycle, and how failures, retries, cancellations, and concurrent processing are handled.

The implementation is a Django application with:

- REST endpoints for printer capabilities, device configuration, admin print-job listing, and status synchronization.
- A durable Celery-based workflow that creates remote Epson jobs, uploads files, executes them, polls their status, and reconciles lost work.
- A model layer representing each print job segment, its retry state, snapshots of print settings, and cancellation intent.
- An Epson Connect client that implements the documented v2 endpoints, token flows, file upload rules, and mock mode for testing.

The goal is to make it possible for shop staff and automated clients to understand exactly what happens when an order is released to the printer, what request and response shapes are involved, and how to recover from errors.

**Section sources**
- [Print_Service_PRD.md:68-111](file://Print_Service_PRD.md#L68-L111)
- [openapi.spec:1-20](file://openapi.spec#L1-L20)

## Project Structure

The printing subsystem lives under `backend/apps/printing`. Its responsibilities are divided as follows:

| File | Responsibility |
|---|---|
| `urls.py` | Registers public and admin paths for capabilities, Epson connection setup, and print-job listing. |
| `views.py` | HTTP handlers for printer capabilities, device information, Epson authorization, connection testing, and print-job listing/sync. |
| `models.py` | Defines `PrintJob`, its lifecycle stages and statuses, and the singleton Epson credential row. |
| `services.py` | Core business logic: segmentation, artifact validation, job creation, retry scheduling, polling, cancellation, aggregation, and reconciliation. |
| `epson.py` | Epson Connect API v2 client, OAuth flows, capability/device queries, job creation, binary upload, execution, cancellation, and status polling. |
| `tasks.py` | Celery task wrappers that schedule retries, polling, sync, and reconciliation. |
| `serializers.py` | DRF serializer used when returning print-job records. |

```mermaid
graph TB
Client["Client or Admin UI"]
Urls["URL Router<br/>urls.py"]
Views["API Views<br/>views.py"]
Services["Business Logic<br/>services.py"]
Tasks["Celery Tasks<br/>tasks.py"]
Epson["Epson Connect Client<br/>epson.py"]
Database["Django Models<br/>models.py"]
Printer["Epson Connect API"]
Client --> Urls
Urls --> Views
Views --> Services
Views --> Database
Services --> Database
Services --> Tasks
Tasks --> Services
Services --> Epson
Epson --> Printer
```

**Diagram sources**
- [urls.py:1-21](file://backend/apps/printing/urls.py#L1-L21)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [models.py:1-133](file://backend/apps/printing/models.py#L1-L133)

**Section sources**
- [urls.py:1-21](file://backend/apps/printing/urls.py#L1-L21)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [models.py:1-133](file://backend/apps/printing/models.py#L1-L133)

## Core Components

### Print Job Model

A `PrintJob` represents one printable unit sent to Epson. A single prepared order file can become multiple jobs because Epson applies `colorMode` per job, not per page. Mixed color-mode PDFs are split into segments; copies and duplex sheets are also represented as separate rows so every physical output can be tracked.

Key fields include:

| Field | Purpose |
|---|---|
| `order` | Parent order reference. |
| `order_file` | Prepared print artifact. |
| `epson_job_id` | Remote Epson job identifier. |
| `stage` | Internal workflow stage such as created, uploading, executing, polling, canceling, completed, or failed. |
| `status` | Business status such as created, submitted, executed, printing, completed, on hold, canceled, or failed. |
| `attempt_count` | Number of attempts for this stage. |
| `next_retry_at` | When a transient failure should be retried. |
| `idempotency_key` | Prevents duplicate submissions. |
| `artifact_signature` and `artifact_checksum` | Verify the exact artifact before any remote call. |
| `print_settings_snapshot` | Frozen Epson print settings. |
| `pages_snapshot` and `output_pages_snapshot` | Which source and output pages belong to this job. |
| `run_id` | Groups jobs belonging to one submission attempt. |
| `segment_index`, `copy_index`, `segment_count` | Describe multi-segment, multi-copy output. |
| `cancel_requested` | External cancellation intent. |
| `lease_expires_at` and `lease_token` | Multi-worker lease ownership. |

The model also defines terminal and active status sets used by aggregation logic. Terminal states are `completed`, `failed`, and `canceled`; active states include `created`, `submitted`, `executed`, and `printing`.

**Section sources**
- [models.py:10-104](file://backend/apps/printing/models.py#L10-L104)

### Epson Credential Model

`EpsonCredential` is a singleton holding the encrypted refresh token. Epson rotates the refresh token on every redemption, so the value must survive restarts and be shared across workers. The view layer uses it during the authorization-code flow and token exchange.

**Section sources**
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

### Epson Connect Client

`EpsonClient` wraps Epson Connect API v2. It handles:

- Application-token acquisition via client credentials.
- Device-token acquisition via refresh token or authorization code.
- Token caching and distributed lock coordination.
- Capability and device-info queries.
- Job creation.
- Binary upload to the returned `uploadUri`.
- Job execution.
- Job cancellation.
- Job status polling.

It also supports mock mode, which stores simulated jobs in cache and advances them through a documented lifecycle without real hardware.

Supported upload content types are derived from Epson's accepted media types and Appendix G:

| Extension | Content Type |
|---|---|
| `pdf` | `application/pdf` |
| `jpg` | `image/jpeg` |
| `jpeg` | `image/jpeg` |
| `png` | `image/png` |

Unsupported image formats such as WebP or GIF may be transcoded to JPEG when possible. If the payload cannot be identified or converted, the client raises a bounded error instead of sending bytes the printer will reject.

**Section sources**
- [epson.py:35-588](file://backend/apps/printing/epson.py#L35-L588)

### Print Job Service Layer

`services.py` contains the durable workflow. Its main entry point is `submit_order_to_printer`, which:

1. Prepares the order for printing.
2. Determines the printer name.
3. Builds one or more `_PrintSegment` descriptors.
4. Validates artifacts and computes checksums.
5. Persists `PrintJob` rows inside a transaction.
6. Dispatches jobs either inline for eager tests or as Celery tasks after commit.
7. Logs activity and emits observability events.

Segmentation logic ensures:

- Explicit mono or color files remain one job each.
- Auto-mode mixed PDFs are split into contiguous color-mode groups.
- Duplex jobs group by physical sheet.
- Collated output completes one full document before the next copy.
- Uncollated output keeps all copies of a segment together.
- A maximum of 24 Epson jobs per order is enforced.

Retry behavior uses exponential backoff with jitter, bounded by configuration. Transient network and provider errors are distinguished from permanent failures.

**Section sources**
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)

### Celery Task Wrappers

`tasks.py` exposes durable Celery tasks for:

- Processing a print job through its stage machine.
- Polling Epson job status.
- Canceling a print job.
- Syncing print-job status for an order or all orders.
- Reconciling jobs whose scheduled work was lost.

Each wrapper schedules the next step using either an ETA or a recurring poll task. Failed scheduling increments metrics and emits an event rather than silently dropping work.

**Section sources**
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)

## Architecture Overview

The submission architecture separates HTTP handling, durable workflow state, and external provider calls.

```mermaid
sequenceDiagram
participant Admin as "Admin or Automated Client"
participant View as "PrintJobViewSet<br/>views.py"
participant Service as "submit_order_to_printer<br/>services.py"
participant DB as "PrintJob<br/>models.py"
participant Task as "process_print_job_task<br/>tasks.py"
participant Epson as "EpsonClient<br/>epson.py"
participant Provider as "Epson Connect API"
Admin->>View : "List or sync print jobs"
View->>DB : "Query persisted jobs"
View-->>Admin : "Paginated job list"
Admin->>Service : "Submit order to printer"
Service->>DB : "Create PrintJob rows"
Service->>Task : "Enqueue process_print_job"
Task->>Service : "process_print_job(job_id)"
Service->>Epson : "create_job"
Epson->>Provider : "POST /printing/jobs"
Provider-->>Epson : "{jobId, uploadUri}"
Service->>Epson : "upload_file(uploadUri, content)"
Epson->>Provider : "POST uploadUri?File=1.ext"
Service->>Epson : "execute_job(jobId)"
Epson->>Provider : "POST /printing/jobs/{jobId}/print"
Service->>Epson : "get_job_status(jobId)"
Epson->>Provider : "GET /printing/jobs/{jobId}"
Provider-->>Epson : "Status payload"
Service->>DB : "Update stage, status, and retry fields"
```

**Diagram sources**
- [views.py:231-267](file://backend/apps/printing/views.py#L231-L267)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)
- [epson.py:433-588](file://backend/apps/printing/epson.py#L433-L588)

## Detailed Component Analysis

### Print Job Creation

Creation begins with `submit_order_to_printer`. It does not immediately contact Epson in production. Instead, it persists durable job rows and enqueues background work. This design makes the workflow recoverable after worker restarts or broker failures.

Important behaviors:

- Order preparation runs before job rows are created.
- Each segment receives frozen print settings and artifact metadata.
- Jobs with immediate preparation errors are marked failed without enqueueing.
- A new `run_id` groups every job created by one submission.
- The endpoint logs attempted, executed, queued, and failed counts.

```mermaid
flowchart TD
Start(["Order release"]) --> Prepare["Prepare order for print"]
Prepare --> Segment["Build print segments"]
Segment --> Validate{"Artifact valid?"}
Validate --> |No| FailJob["Mark job failed<br/>record error code"]
Validate --> |Yes| Persist["Persist PrintJob rows"]
Persist --> Dispatch{"Eager test mode?"}
Dispatch --> |Yes| Inline["Run process_print_job inline"]
Dispatch --> |No| Enqueue["Enqueue Celery task after commit"]
Inline --> NextStage["Advance through create/upload/execute/poll"]
Enqueue --> NextStage
NextStage --> Done(["Job completed, failed, or queued for retry"])
```

**Diagram sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:324-337](file://backend/apps/printing/services.py#L324-L337)

**Section sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)

### File Upload Handling

File upload is performed against the `uploadUri` returned by Epson. The client validates the payload before upload:

1. Empty payloads are rejected.
2. Magic bytes identify PDF, JPEG, PNG, WebP, or GIF.
3. Accepted extensions map directly to Epson content types.
4. Unsupported images are transcoded to JPEG when possible.
5. Unrecognized or unconvertible payloads raise a bounded error.
6. The query parameter is always `File=1.<extension>`, never the customer's original filename.

This prevents Epson from storing a misleading filename and later rejecting the job with `invalid_print_data`.

```mermaid
flowchart TD
Input["Binary payload"] --> CheckEmpty{"Empty?"}
CheckEmpty --> |Yes| Reject["Reject empty payload"]
CheckEmpty --> |No| Sniff["Sniff magic bytes"]
Sniff --> Known{"Known extension?"}
Known --> |PDF/JPG/PNG| Upload["Upload with matching Content-Type"]
Known --> |WebP/GIF| Transcode["Transcode to JPEG"]
Transcode --> ConvertSuccess{"Conversion succeeded?"}
ConvertSuccess --> |Yes| Upload
ConvertSuccess --> |No| Report["Report non-printable format"]
Known --> |Unknown| Report
Upload --> Done(["Epson accepts the file"])
```

**Diagram sources**
- [epson.py:443-539](file://backend/apps/printing/epson.py#L443-L539)

**Section sources**
- [epson.py:191-201](file://backend/apps/printing/epson.py#L191-L201)
- [epson.py:443-539](file://backend/apps/printing/epson.py#L443-L539)

### Job Queue Management

Jobs are managed through three durable mechanisms:

1. **Database state**: `stage`, `status`, `attempt_count`, `next_retry_at`, `lease_expires_at`, and `lease_token` describe where a job is and whether a worker owns it.
2. **Celery scheduling**: Tasks return dictionaries containing `retry_at`, `poll_at`, or `process_at`. The wrapper reschedules the appropriate task.
3. **Reconciliation**: A dedicated task reclaims unscheduled work so lost broker messages do not leave jobs permanently stuck.

Lease semantics prevent two workers from processing the same stage simultaneously. Lease updates fail atomically if another worker claimed or canceled the job.

**Section sources**
- [services.py:659-800](file://backend/apps/printing/services.py#L659-L800)
- [tasks.py:26-85](file://backend/apps/printing/tasks.py#L26-L85)

### Job Lifecycle States

The system distinguishes internal stages from business statuses.

| Stage | Meaning |
|---|---|
| `created` | Row exists but no work has started. |
| `creating` | Remote job is being created. |
| `uploading` | File is being uploaded. |
| `uploaded` | Upload completed. |
| `executing` | Job is being released to the printer. |
| `executed` | Epson acknowledged execution. |
| `polling` | Status is being polled. |
| `canceling` | Cancellation is in progress. |
| `reconciling` | Lost work is being recovered. |
| `completed` | Final success. |
| `failed` | Permanent failure. |
| `canceled` | Final cancellation. |

| Status | Meaning |
|---|---|
| `created` | Queued but not yet processed. |
| `submitted` | Submitted to Epson. |
| `executed` | Executed by Epson. |
| `printing` | Currently printing. |
| `completed` | Finished successfully. |
| `on_hold` | Requires attention due to a printer issue. |
| `canceled` | Canceled by the shop or dropped by the printer. |
| `failed` | Failed after retries were exhausted. |

Aggregation maps the latest run's jobs onto order lifecycle states such as approved/queued, printing, printed-ready, on-hold, or print-cancelled. Older active jobs delay readiness even when the current run completes.

```mermaid
stateDiagram-v2
[*] --> Created
Created --> Creating : "enqueue process"
Creating --> Uploading : "remote job created"
Uploading --> Uploaded : "file uploaded"
Uploaded --> Executing : "release to printer"
Executing --> Executed : "provider acknowledged"
Executed --> Polling : "poll status"
Polling --> Completed : "printer completed"
Polling --> Printing : "printer started"
Printing --> Completed : "printer finished"
Polling --> OnHold : "media or marker issue"
Polling --> Failed : "transient limit reached"
Created --> Canceling : "cancel requested"
Canceling --> Canceled : "provider confirmed"
Polling --> Canceled : "printer dropped job"
Failed --> [*]
Canceled --> [*]
Completed --> [*]
```

**Diagram sources**
- [models.py:10-35](file://backend/apps/printing/models.py#L10-L35)
- [services.py:579-657](file://backend/apps/printing/services.py#L579-L657)

**Section sources**
- [models.py:10-104](file://backend/apps/printing/models.py#L10-L104)
- [services.py:579-657](file://backend/apps/printing/services.py#L579-L657)

### Request and Response Schemas

#### Capabilities Endpoint

The capabilities endpoint returns supported paper sizes, types, qualities, sources, color modes, and duplex options for a given print mode. It caches results and degrades gracefully when the printer is unavailable.

| Aspect | Value |
|---|---|
| Method | GET |
| Path | `/printing/capabilities/` |
| Authentication | Public |
| Query parameter | `print_mode` (document or photo) |
| Success response | `{ printMode, ...capabilities }` |
| Unavailable response | `{ detail, code }` with HTTP 503 |

**Section sources**
- [views.py:21-59](file://backend/apps/printing/views.py#L21-L59)

#### Admin Print-Job Listing

The admin endpoint lists persisted print jobs and optionally filters by order. It supports pagination through the shared paginator.

| Aspect | Value |
|---|---|
| Method | GET |
| Path | `/admin/print-jobs/` |
| Authentication | Shop staff |
| Query parameter | `order` (numeric order ID) |
| Success response | Paginated print-job records |
| Invalid order response | `{ detail: "Order must be a numeric ID." }` with HTTP 400 |
| Missing order response | `{ detail: "Order not found" }` with HTTP 404 |

**Section sources**
- [views.py:231-253](file://backend/apps/printing/views.py#L231-L253)
- [serializers.py:6-15](file://backend/apps/printing/serializers.py#L6-L15)

#### Print-Job Status Sync

A POST to the same admin path triggers a status sync. It can target a specific order or all orders.

| Aspect | Value |
|---|---|
| Method | POST |
| Path | `/admin/print-jobs/` |
| Authentication | Shop staff |
| Query parameter | `order` (optional numeric order ID) |
| Success response | `{ detail: "Print job statuses synced." }` |
| Missing order response | `{ detail: "Order not found" }` with HTTP 404 |

**Section sources**
- [views.py:255-267](file://backend/apps/printing/views.py#L255-L267)

#### Epson Connection Testing

The connection test endpoint verifies application tokens, device tokens, device info, and capabilities. It reports per-test status and an overall result.

| Aspect | Value |
|---|---|
| Method | POST |
| Path | `/admin/epson/test-connection/` |
| Authentication | Shop admin |
| Request body | Optional `mock_mode` boolean |
| Success response | Per-test results and overall status |
| Production mock rejection | `{ detail, code: "mock_unavailable" }` with HTTP 403 |

**Section sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)

#### Epson Authorization Flow

Two endpoints support connecting a real Epson device:

| Endpoint | Method | Purpose |
|---|---|---|
| `/admin/epson/auth-url/` | GET | Returns authorization URL, redirect URI, and CSRF state |
| `/admin/epson/exchange-code/` | POST | Exchanges the authorization code and stores the refresh token |

Missing or mismatched credentials produce clear 400 responses instead of exposing raw Epson errors.

**Section sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)

#### Epson Connect API v2 Schemas

The OpenAPI specification defines core schemas used by the Epson provider:

| Schema | Type | Description |
|---|---|---|
| `jobId` | string | Printing job ID |
| `scheduleJobId` | string | Scheduled print job ID |
| `jobName` | string | 1 to 256 characters |
| `paperSize` | enum | Supported paper sizes |
| `paperType` | enum | Supported paper types |
| `paperSource` | enum | Paper feed devices |
| `printQuality` | enum | High, normal, draft |
| `doubleSided` | enum | none, long, short |
| `colorMode` | enum | color, mono |
| `status` | enum | Lifecycle status including pending, processing, completed, canceled, expired |
| `printMode` | enum | document, photo |
| `printType` | enum | ImmediatePrint, SchedulePrint |
| `borderless` | boolean | Edgeless printing flag |
| `reverseOrder` | boolean | Reverse page order |
| `copies` | integer | 1 to 99 copies |
| `collate` | boolean | Block or page collation |
| `uploadFile` | object | Binary file field |

Request bodies accept `application/octet-stream`, `application/pdf`, `image/jpeg`, and `image/png`.

**Section sources**
- [openapi.spec:45-289](file://openapi.spec#L45-L289)

### Job Prioritization

There is no explicit priority queue in the current implementation. Ordering is based on persistence and processing order:

- Print jobs are ordered by `-created_at` and `-id`.
- Within a run, segment and copy indices determine logical ordering.
- Reversed submission order respects the `reverseOrder` setting.
- Collation determines whether copies are grouped by document or by segment.
- A per-order limit of 24 Epson jobs prevents runaway segmentation from monopolizing the printer.

If higher-priority jobs are required, the natural place to add that logic is the job selection and dispatch path in `services.py`, while preserving idempotency and audit logging.

**Section sources**
- [services.py:274-317](file://backend/apps/printing/services.py#L274-L317)
- [services.py:421-455](file://backend/apps/printing/services.py#L421-L455)
- [views.py:240-253](file://backend/apps/printing/views.py#L240-L253)

### Retry Mechanisms

Retries are exponential with jitter and bounded by configuration:

| Setting | Role |
|---|---|
| `EPSON_RETRY_BASE_SECONDS` | Base delay for the first retry |
| `EPSON_RETRY_MAX_SECONDS` | Ceiling for exponential growth |
| `EPSON_MAX_STAGE_ATTEMPTS` | Maximum attempts before permanent failure |
| `EPSON_JOB_LEASE_SECONDS` | Worker lease duration |
| `CELERY_TASK_TIME_LIMIT` | Task timeout plus safety margin |

Transient errors include timeouts, connection errors, rate limits, server errors, and specific Epson codes such as `printer_lock_timeout` and `job_not_found`. Permanent errors include stale artifacts, missing files, invalid print data, authentication failures, and exhaustion of retry attempts.

When retries are exhausted, the job is marked failed, the lease is cleared, metrics are incremented, and a `printer.job_failed` event is emitted.

**Section sources**
- [services.py:79-133](file://backend/apps/printing/services.py#L79-L133)
- [services.py:767-794](file://backend/apps/printing/services.py#L767-L794)

### Failure Handling

Failure handling is layered:

1. **Preparation failures** mark individual segments failed without contacting Epson.
2. **Network failures** are mapped to safe error codes.
3. **Provider errors** preserve bounded codes and status codes.
4. **Stale artifacts** are detected by signature and checksum before upload.
5. **Cancellation requests** are checked at lease boundaries.
6. **Lost work** is reclaimed by reconciliation.
7. **Order aggregation** converts job outcomes into order lifecycle states.

Human-readable messages are produced by `_safe_printer_error`, which maps internal codes to actionable text.

**Section sources**
- [services.py:79-127](file://backend/apps/printing/services.py#L79-L127)
- [services.py:746-794](file://backend/apps/printing/services.py#L746-L794)

### Cancellation Requests

Cancellation is cooperative. A job can be marked `cancel_requested`, and the service checks this flag before releasing or uploading. If the job already has a remote job ID, cancellation is delegated to Epson. Lease-aware refresh ensures cancellation intent is observed without abandoning an in-flight provider operation.

Printer-dropped jobs are treated as canceled only when the shop did not explicitly request cancellation. This distinction is exposed through `is_printer_cancelled`.

**Section sources**
- [models.py:93-97](file://backend/apps/printing/models.py#L93-L97)
- [services.py:709-740](file://backend/apps/printing/services.py#L709-L740)
- [epson.py:561-569](file://backend/apps/printing/epson.py#L561-L569)

## Dependency Analysis

The printing app depends on several internal and external systems.

```mermaid
graph LR
PrintingApp["Printing App"]
OrdersApp["Orders App"]
CommonApp["Common App"]
ActivityLog["Activity Log Service"]
Metrics["Metrics Counter"]
Observability["Observability Events"]
EpsonClient["Epson Connect Client"]
EpsonAPI["Epson Connect API"]
Celery["Celery Broker"]
Cache["Django Cache"]
Database["PostgreSQL"]
PrintingApp --> OrdersApp
PrintingApp --> CommonApp
PrintingApp --> ActivityLog
PrintingApp --> Metrics
PrintingApp --> Observability
PrintingApp --> EpsonClient
EpsonClient --> EpsonAPI
PrintingApp --> Celery
EpsonClient --> Cache
PrintingApp --> Database
```

**Diagram sources**
- [services.py:1-36](file://backend/apps/printing/services.py#L1-L36)
- [epson.py:1-33](file://backend/apps/printing/epson.py#L1-L33)
- [tasks.py:1-22](file://backend/apps/printing/tasks.py#L1-L22)

### Coupling and Cohesion

- `views.py` is thin and delegates to services and models.
- `services.py` contains most business rules, making it the highest-cohesion module.
- `epson.py` isolates provider-specific HTTP, token, and error handling.
- `tasks.py` provides durable boundaries around long-running work.
- `models.py` captures both runtime state and durable snapshots.

Potential coupling points:

- Services import order lifecycle transitions and print-preparation helpers.
- The Epson client reads Django settings and cache.
- Tasks import services and emit cross-app events.

There are no obvious circular imports within the printing app itself. Cross-app dependencies are directional: printing depends on orders, common, activity log, metrics, and observability.

**Section sources**
- [services.py:1-36](file://backend/apps/printing/services.py#L1-L36)
- [epson.py:1-33](file://backend/apps/printing/epson.py#L1-L33)
- [tasks.py:1-22](file://backend/apps/printing/tasks.py#L1-L22)

## Performance Considerations

### Large File Uploads

Large PDFs and images should be handled with streaming or chunked transfer wherever possible. Current upload behavior:

- The entire prepared artifact is read into memory before upload.
- For segmented jobs, a subset of PDF pages is extracted into a new buffer.
- Transcoding images allocates additional memory.
- Upload timeout is configurable through `EPSON_UPLOAD_TIMEOUT_SECONDS`.

Recommendations:

- Keep prepared artifacts below the configured upload timeout.
- Split large orders into smaller orders when possible.
- Avoid unnecessary transcoding by ensuring source files match Epson's accepted formats.
- Monitor `printservice_epson_failures_total` for upload-related failures.
- Use the staging or media directories shown in the repository structure for persistent artifacts rather than in-memory buffers.

**Section sources**
- [epson.py:490-539](file://backend/apps/printing/epson.py#L490-L539)
- [services.py:176-226](file://backend/apps/printing/services.py#L176-L226)

### Concurrent Job Processing

Concurrency is protected by:

- Database-level leases.
- Distributed cache locks for token rotation.
- Celery task isolation.
- Transactional job creation.
- Atomic lease updates.

Recommended operational settings:

- Set `EPSON_JOB_LEASE_SECONDS` above the longest expected provider call.
- Set `CELERY_TASK_TIME_LIMIT` below the lease ceiling.
- Limit concurrent Celery workers to avoid overwhelming Epson rate limits.
- Use Redis-backed cache for distributed locking in production.
- Enable reconciliation to recover from broker or worker crashes.

**Section sources**
- [epson.py:144-170](file://backend/apps/printing/epson.py#L144-L170)
- [services.py:667-714](file://backend/apps/printing/services.py#L667-L714)
- [tasks.py:26-44](file://backend/apps/printing/tasks.py#L26-L44)

### Throughput Limits

The service enforces a maximum of 24 Epson jobs per order. This protects pricing integrity and printer capacity. Mixed-color PDFs with many copies can easily exceed this limit, so segmentation should be reviewed before increasing the cap.

**Section sources**
- [services.py:38](file://backend/apps/printing/services.py#L38)
- [services.py:423-439](file://backend/apps/printing/services.py#L423-L439)

## Troubleshooting Guide

### Common Errors and Resolutions

| Symptom | Likely Cause | Resolution |
|---|---|---|
| `printer_unavailable` | Network timeout or server error | Retry automatically; check printer connectivity and Epson API availability |
| `printer_rate_limited` | Epson rate limit | Reduce concurrency and rely on exponential backoff |
| `printer_forbidden` | Invalid credentials or revoked token | Re-run Epson connection test and refresh tokens |
| `printer_job_not_found` | Job already consumed or expired | Treat as terminal; do not resurrect |
| `stale_artifact` | Source file changed after snapshot | Replace the prepared layout and resubmit |
| `artifact_missing` | Print artifact no longer available | Restore the prepared layout before retry |
| `invalid_print_data` | Unsupported or corrupted file | Convert to PDF, JPG, or PNG and replace the file |
| `job_limit_exceeded` | More than 24 Epson jobs | Reduce copies or split the order |
| `printing_unavailable` | Scheduler or provider temporarily down | Rely on reconciliation and retry scheduling |

### Debugging Steps

1. Run the Epson connection test endpoint to validate application and device tokens.
2. Check the admin print-job list for the latest `stage`, `status`, `last_error_code`, and `next_retry_at`.
3. Inspect activity logs for `order.printer_submit` and `printer.job_failed` events.
4. Trigger a manual sync for the affected order.
5. If a job is stuck, run the reconciliation task to reclaim unscheduled work.
6. For repeated transient failures, review retry base, max attempts, lease seconds, and task time limits.

**Section sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [services.py:79-127](file://backend/apps/printing/services.py#L79-L127)
- [services.py:767-794](file://backend/apps/printing/services.py#L767-L794)

## Conclusion

The print job submission system is designed around durability, clarity, and resilience. HTTP endpoints expose printer capabilities, device configuration, and job listing. The durable service layer transforms approved orders into one or more Epson jobs, validates artifacts, manages retries, and aggregates outcomes back into order lifecycle states.

For API consumers, the important contracts are:

- Capabilities drive the guided form.
- Admin endpoints list and sync print jobs.
- Epson Connect v2 schemas define job IDs, print settings, upload formats, and lifecycle statuses.
- Retries are exponential and bounded.
- Cancellations are lease-aware and cooperative.
- Large files require careful sizing and format selection.
- Concurrency is protected by leases, transactions, and Celery scheduling.

Future enhancements could include explicit job prioritization, streaming uploads for very large PDFs, richer cancellation confirmation, and finer-grained per-endpoint rate limiting.