# Printing Integration

<cite>
**Referenced Files in This Document**
- [epson.py](file://backend/apps/printing/epson.py)
- [services.py](file://backend/apps/printing/services.py)
- [models.py](file://backend/apps/printing/models.py)
- [tasks.py](file://backend/apps/printing/tasks.py)
- [views.py](file://backend/apps/printing/views.py)
- [serializers.py](file://backend/apps/printing/serializers.py)
- [urls.py](file://backend/apps/printing/urls.py)
- [openapi.spec](file://openapi.spec)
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
This document explains the Epson printer integration used by the on-demand printing service. It covers the Epson Connect API v2 client, device authorization flow, print job submission, file upload, execution, status polling, cancellation, and reconciliation. It also documents the print service communication layer, durable job queue management, retry and rate-limit handling, error classification, and operational troubleshooting guidance. The implementation is designed to be resilient across worker restarts, broker failures, and transient network issues while keeping the order lifecycle consistent with the product requirements.

## Project Structure
The Epson integration lives under the `printing` application:

- HTTP endpoints for capabilities, device info, authorization setup, connection testing, and admin print-job listing are exposed through Django REST views and URL routing.
- The Epson Connect API v2 client encapsulates authentication, capability queries, job creation, file upload, execution, cancellation, and status retrieval.
- The print service orchestrates durable job stages, segmentation, retries, leasing, cancellation, polling, and order-status aggregation.
- Celery tasks wrap each stage so that work survives process or broker failures.
- Models capture every durable state, including snapshots of artifacts, settings, pages, run identity, lease ownership, and error metadata.

```mermaid
graph TB
Client["Client / Admin UI"] --> Views["REST Views<br/>capabilities, auth, test, jobs"]
Views --> Services["Print Service<br/>submission, retry, poll, cancel, reconcile"]
Services --> Tasks["Celery Tasks<br/>process, poll, cancel, sync, reconcile"]
Services --> EpsonClient["EpsonClient<br/>auth, create, upload, execute, poll"]
EpsonClient --> EpsonAPI["Epson Connect API v2"]
Services --> Models["PrintJob / EpsonCredential"]
Tasks --> Models
Services --> Metrics["Metrics & Events"]
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:1153-1252](file://backend/apps/printing/services.py#L1153-L1252)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

**Section sources**
- [urls.py:1-22](file://backend/apps/printing/urls.py#L1-L22)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [models.py:1-133](file://backend/apps/printing/models.py#L1-L133)

## Core Components
- Epson Connect API v2 client: token acquisition, device/application tokens, capability lookup, job creation, binary upload, execution, cancellation, and status polling.
- Print service: durable stage machine, artifact validation, mixed-color PDF segmentation, retry scheduling, lease-based concurrency control, cancellation coordination, polling, reconciliation, and order-status aggregation.
- Celery task wrappers: durable scheduling for processing, polling, cancellation, synchronization, and reconciliation.
- Data models: `PrintJob` tracks per-segment Epson jobs; `EpsonCredential` stores the rotating refresh token securely.
- Admin APIs: capabilities, device info, authorization URL generation, code exchange, connection testing, and print-job listing with optional manual sync.

Key responsibilities:
- Never send a stale or changed artifact to the printer.
- Avoid duplicate remote job creation when responses are lost.
- Treat 4xx provider errors as definitive unless they indicate temporary throttling.
- Keep order status consistent even when older active jobs remain in flight.
- Surface bounded, non-sensitive error codes and human-friendly messages.

**Section sources**
- [epson.py:35-588](file://backend/apps/printing/epson.py#L35-L588)
- [services.py:79-127](file://backend/apps/printing/services.py#L79-L127)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:1153-1252](file://backend/apps/printing/services.py#L1153-L1252)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

## Architecture Overview
The system separates concerns into three layers:

1. HTTP layer: public and admin endpoints expose capabilities, device information, authorization flows, connection tests, and print-job listings.
2. Service layer: durable orchestration of print jobs, including segmentation, retries, leases, cancellation, polling, and reconciliation.
3. Provider layer: Epson Connect API v2 calls wrapped by the client with token caching, automatic 401 recovery, content-type enforcement, and safe error mapping.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant Views as "REST Views"
participant Service as "Print Service"
participant Task as "Celery Task"
participant Epson as "EpsonClient"
participant API as "Epson Connect API v2"
Admin->>Views : Request capabilities or start authorization
Views->>Epson : get_capabilities() / get_authorization_url()
Epson->>API : GET capability or authorize
API-->>Epson : Capability payload or redirect
Views-->>Admin : Capability data or authorization URL
Admin->>Views : Approve order -> submit
Views->>Service : submit_order_to_printer(order)
Service->>Task : enqueue process_print_job_task(job_id)
Task->>Service : process_print_job(job_id)
Service->>Epson : create_job(), upload_file(), execute_job()
Epson->>API : POST jobs, POST data, POST print
API-->>Epson : jobId, uploadUri, executed
Service->>Task : schedule poll_print_job_task(job_id)
Task->>Service : poll_print_job(job_id)
Service->>Epson : get_job_status(jobId)
Epson->>API : GET jobs/{id}
API-->>Epson : status, totalPages
Service->>Service : aggregate order status
Service-->>Admin : Updated order and job status
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:1153-1252](file://backend/apps/printing/services.py#L1153-L1252)
- [services.py:1255-1304](file://backend/apps/printing/services.py#L1255-L1304)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [epson.py:433-588](file://backend/apps/printing/epson.py#L433-L588)

## Detailed Component Analysis

### Epson Connect API v2 Client
The client implements the documented endpoints and security scheme:

- Device authorization uses the authorization-code flow because Epson Connect API v2 does not support password grants.
- Application tokens use client credentials for non-device operations.
- Device tokens are cached and rotated safely; refresh tokens are persisted encrypted.
- Upload requires an explicit Content-Type from the accepted set and a strict `File=1.<ext>` query parameter.
- A mock mode supports end-to-end testing without real credentials.

```mermaid
classDiagram
class EpsonClient {
+redirect_uri
+get_authorization_url(state)
+exchange_code(code)
+stored_refresh_token()
+save_refresh_token(refresh_token)
+get_device_token(force_refresh)
+get_application_token(force_refresh)
+get_device_info()
+get_capabilities(print_mode)
+get_default_settings()
+create_job(job_name, print_mode, print_settings)
+upload_file(upload_uri, file_name, content)
+execute_job(job_id)
+cancel_job(job_id)
+get_job_status(job_id)
}
class EpsonError {
+status_code
+code
}
class EpsonJobResult {
+job_id
+upload_uri
}
class EpsonJobStatus {
+status
+job_name
+total_pages
+start_date
+update_date
}
EpsonClient --> EpsonError : raises
EpsonClient --> EpsonJobResult : returns
EpsonClient --> EpsonJobStatus : returns
```

**Diagram sources**
- [epson.py:35-58](file://backend/apps/printing/epson.py#L35-L58)
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)

Key behaviors:
- Token caching avoids repeated refreshes while honoring forced refresh paths.
- A 401 response triggers one automatic token refresh and retry.
- Upload validates magic bytes, normalizes extensions, and transcodes unsupported images to JPEG.
- Error bodies are sanitized to bounded codes and never leak tokens.

**Section sources**
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)
- [epson.py:389-588](file://backend/apps/printing/epson.py#L389-L588)

### Device Authorization Flow
Device authorization is required before any device-scoped call. The flow is:

1. Generate an authorization URL with a CSRF-safe state value.
2. Direct the operator to sign in with the Epson account owning the printer.
3. Exchange the returned code for access and refresh tokens.
4. Persist the rotating refresh token securely.
5. Use the stored refresh token for subsequent device-token requests.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant AuthView as "EpsonAuthUrlView"
participant Cred as "EpsonCredential"
participant Client as "EpsonClient"
participant Epson as "Epson Connect API v2"
Admin->>AuthView : GET admin/epson/auth-url/
AuthView->>Cred : Save pending_state
AuthView->>Client : get_authorization_url(state)
Client-->>AuthView : authorization_url
AuthView-->>Admin : authorization_url, redirect_uri, state
Admin->>Epson : Open authorization_url and sign in
Epson-->>Admin : Redirect with code
Admin->>AuthView : POST admin/epson/exchange-code/{code,state}
AuthView->>Client : exchange_code(code)
Client->>Epson : POST /auth/token (authorization_code)
Epson-->>Client : access_token, refresh_token
Client->>Cred : save_refresh_token(refresh_token)
AuthView-->>Admin : Connected confirmation
```

**Diagram sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:224-314](file://backend/apps/printing/epson.py#L224-L314)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

Operational notes:
- Always preflight the application token before generating the authorization URL so credential problems surface early.
- Validate the state value to prevent CSRF-style misuse.
- Store only the rotating refresh token; do not mirror it into plaintext caches.

**Section sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:224-314](file://backend/apps/printing/epson.py#L224-L314)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

### Print Job Submission and Segmentation
Submission prepares printable segments, persists durable job rows, and enqueues processing. Mixed Auto-mode PDFs are split into contiguous mono/color segments because Epson applies `colorMode` per job. Copies and collation are handled explicitly to match expected output.

```mermaid
flowchart TD
Start(["submit_order_to_printer"]) --> Prepare["prepare_order_for_print"]
Prepare --> Segment["_file_segments"]
Segment --> Mode{"Explicit color/mono?"}
Mode --> |Yes| Whole["One whole-file segment"]
Mode --> |No| Analyze["Analyze page modes"]
Analyze --> Duplex{"Duplex?"}
Duplex --> |Yes| GroupSheets["Group by physical sheet"]
Duplex --> |No| GroupPages["Group by logical page"]
GroupSheets --> Collate{"Collated copies?"}
GroupPages --> Collate
Collate --> |Yes| EmitSegments["Emit copy-position-segment triples"]
Collate --> |No| EmitUncollated["Emit position-copy triples"]
Whole --> Persist["Persist PrintJob rows"]
EmitSegments --> Persist
EmitUncollated --> Persist
Persist --> Enqueue["Enqueue process_print_job_task"]
Enqueue --> End(["Return jobs"])
```

**Diagram sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:136-317](file://backend/apps/printing/services.py#L136-L317)

Important details:
- Every segment captures a snapshot of settings, artifact signature, checksum, and page ranges.
- A maximum number of Epson jobs per order prevents runaway segmentation.
- Failed preparation segments become immediately failed jobs with bounded error codes.

**Section sources**
- [services.py:136-317](file://backend/apps/printing/services.py#L136-L317)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)

### Durable Stage Machine and Retry Policy
Each print job advances through durable stages. Leases ensure only one worker owns a job at a time. Retries use exponential backoff with jitter and respect attempt limits. Transient errors are retried; definitive 4xx errors fail fast except where the spec indicates temporary throttling.

```mermaid
stateDiagram-v2
[*] --> Created
Created --> Creating : "process"
Creating --> Submitted : "remote job created"
Submitted --> Uploading : "upload"
Uploading --> Uploaded : "upload success"
Uploaded --> Executing : "execute"
Executing --> Executed : "execute success"
Executed --> Polling : "poll"
Polling --> Completed : "printer completed"
Polling --> Printing : "pending/processing"
Printing --> Polling : "poll again"
Polling --> OnHold : "printer reported error"
Polling --> Canceled : "canceled/expired"
Created --> Failed : "definitive failure"
Creating --> Failed : "definitive failure"
Executing --> Reconciling : "lost response"
Reconciling --> Polling : "reconcile"
Reconciling --> OnHold : "exhausted"
Canceled --> [*]
Completed --> [*]
Failed --> [*]
OnHold --> [*]
```

**Diagram sources**
- [models.py:10-75](file://backend/apps/printing/models.py#L10-L75)
- [services.py:1153-1252](file://backend/apps/printing/services.py#L1153-L1252)
- [services.py:959-1072](file://backend/apps/printing/services.py#L959-L1072)

Retry characteristics:
- Base delay and ceiling come from configuration.
- Jitter reduces thundering herds.
- Attempt counts and next-retry timestamps survive broker and worker failures.
- Cancellation takes precedence over further processing.

**Section sources**
- [services.py:79-134](file://backend/apps/printing/services.py#L79-L134)
- [services.py:1153-1252](file://backend/apps/printing/services.py#L1153-L1252)

### Status Polling and Reconciliation
Polling reads the remote job status and maps it to local states. Reconciliation recovers abandoned leases, missing dispatches, and stale remote statuses. Order status is derived from the latest submission run while still respecting earlier active jobs.

```mermaid
sequenceDiagram
participant Scheduler as "Reconciler / Sync"
participant Task as "poll_print_job_task"
participant Service as "poll_print_job"
participant Epson as "EpsonClient"
participant API as "Epson Connect API v2"
Scheduler->>Task : apply_async(job_id)
Task->>Service : poll_print_job(job_id)
Service->>Epson : get_job_status(epson_job_id)
Epson->>API : GET /printing/jobs/{id}
API-->>Epson : status, totalPages
Service->>Service : map status, update lease, schedule next poll
Service->>Scheduler : return poll_at or completion
Scheduler->>Scheduler : aggregate order status
```

**Diagram sources**
- [services.py:1255-1304](file://backend/apps/printing/services.py#L1255-L1304)
- [services.py:1376-1418](file://backend/apps/printing/services.py#L1376-L1418)
- [services.py:1471-1529](file://backend/apps/printing/services.py#L1471-L1529)
- [tasks.py:53-79](file://backend/apps/printing/tasks.py#L53-L79)

Order aggregation rules:
- Active jobs keep the order in printing or queued states.
- All-completed latest runs mark the order ready only after older active jobs finish.
- Printer-reported errors move the order on hold with a clear note.
- Cancellations distinguish shop-initiated versus printer-dropped outcomes.

**Section sources**
- [services.py:579-657](file://backend/apps/printing/services.py#L579-L657)
- [services.py:1376-1418](file://backend/apps/printing/services.py#L1376-L1418)
- [services.py:1471-1529](file://backend/apps/printing/services.py#L1471-L1529)

### Cancellation and Safety Guarantees
Cancellation marks intent, invalidates leases, and attempts to cancel the remote job when possible. If no remote ID exists, the job is canceled locally unless the create outcome is unknown, in which case the job remains on hold for reconciliation.

```mermaid
flowchart TD
Start(["request_order_print_cancellation"]) --> Lock["Select active jobs"]
Lock --> Mark["Set cancel_requested, clear lease"]
Mark --> HasRemote{"Has epson_job_id?"}
HasRemote --> |No| LocalCancel["Cancel locally unless creating with unknown outcome"]
HasRemote --> |Yes| QueueCancel["Queue cancel_print_job_task"]
LocalCancel --> Done(["Jobs updated"])
QueueCancel --> Done
```

**Diagram sources**
- [services.py:1421-1468](file://backend/apps/printing/services.py#L1421-L1468)
- [services.py:1075-1124](file://backend/apps/printing/services.py#L1075-L1124)

Safety guarantees:
- A lost create response never becomes a silent duplicate.
- A canceled order cannot hide an uncertain remote job.
- Lease invalidation ensures another worker can take over safely.

**Section sources**
- [services.py:1075-1124](file://backend/apps/printing/services.py#L1075-L1124)
- [services.py:1421-1468](file://backend/apps/printing/services.py#L1421-L1468)

### Admin APIs and Connection Diagnostics
Admin endpoints provide:
- Capabilities per print mode, cached for responsiveness.
- Device info for display and diagnostics.
- Authorization URL generation and code exchange.
- Connection testing covering application token, device token, device info, and capabilities.
- Print-job listing with optional manual sync.

```mermaid
graph LR
AdminUI["Admin UI"] --> Cap["GET /printing/capabilities/?print_mode="]
AdminUI --> Info["GET /admin/printer/"]
AdminUI --> AuthURL["GET /admin/epson/auth-url/"]
AdminUI --> Exchange["POST /admin/epson/exchange-code/"]
AdminUI --> Test["POST /admin/epson/test-connection/"]
AdminUI --> Jobs["GET /admin/print-jobs/"]
Jobs --> Sync["POST /admin/print-jobs/?order=<id>"]
```

**Diagram sources**
- [urls.py:13-21](file://backend/apps/printing/urls.py#L13-L21)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)

**Section sources**
- [urls.py:1-22](file://backend/apps/printing/urls.py#L1-L22)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)

## Dependency Analysis
The printing module depends on:

- Epson Connect API v2 endpoints defined in the OpenAPI specification.
- Django settings for base URLs, credentials, cache, and retry behavior.
- Celery for durable task scheduling.
- Order and activity subsystems for lifecycle transitions and auditability.
- Encryption utilities for storing the rotating refresh token.

```mermaid
graph TB
Printing["printing app"] --> EpsonSpec["openapi.spec"]
Printing --> Settings["Django settings"]
Printing --> Celery["Celery tasks"]
Printing --> Orders["orders models/services"]
Printing --> Activity["activitylog services"]
Printing --> Crypto["encryption utility"]
Printing --> Cache["Django cache"]
```

**Diagram sources**
- [epson.py:1-31](file://backend/apps/printing/epson.py#L1-L31)
- [services.py:1-36](file://backend/apps/printing/services.py#L1-L36)
- [tasks.py:1-21](file://backend/apps/printing/tasks.py#L1-L21)
- [models.py:1-8](file://backend/apps/printing/models.py#L1-L8)

**Section sources**
- [epson.py:1-31](file://backend/apps/printing/epson.py#L1-L31)
- [services.py:1-36](file://backend/apps/printing/services.py#L1-L36)
- [tasks.py:1-21](file://backend/apps/printing/tasks.py#L1-L21)
- [models.py:1-8](file://backend/apps/printing/models.py#L1-L8)

## Performance Considerations
- Capability responses are cached to reduce provider load during form rendering.
- Device and application tokens are cached with safe expiration margins.
- Upload timeouts are configurable because large files may exceed default request limits.
- Poll intervals and retry delays are configurable to balance responsiveness and provider load.
- Lease-based claiming prevents concurrent workers from racing on the same job.
- Segmentation avoids unnecessary splits when all pages share the same color mode.
- Aggregation avoids overriding user-decided order states such as rejected or completed.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

Common issues and resolutions:

- No device refresh token configured:
  - Complete the authorization flow via the admin endpoint or enable mock mode for development.
  - Verify the application credentials before starting the flow.

- Invalid or rotated application credentials:
  - Use the connection test endpoint to validate application token, device token, device info, and capabilities.
  - Update the API key, client ID, and client secret in the backend configuration.

- File rejected by the printer:
  - Ensure the payload is PDF, JPG, or PNG. WebP and GIF are transcoded to JPEG when possible; otherwise replace the file.
  - Confirm the uploaded file matches the expected format and is not empty.

- Rate limiting or temporary unavailability:
  - Transient errors trigger exponential backoff with jitter.
  - Definitive 4xx errors fail fast except for known throttling codes.
  - Reconciliation reschedules work if broker delivery fails.

- Stale or changed print artifact:
  - Artifact signatures and checksums are validated before upload.
  - Replace the source file and reprint when the artifact is missing or stale.

- Order stuck in printing or queued:
  - Trigger a manual print-job sync or rely on periodic reconciliation.
  - Check whether older active jobs are still running; readiness waits for them.

- Cancellation uncertainty:
  - If no remote ID exists and create outcome is unknown, the job stays on hold until reconciliation establishes the outcome.
  - Do not assume success or issue a second create automatically.

**Section sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [epson.py:490-559](file://backend/apps/printing/epson.py#L490-L559)
- [services.py:79-134](file://backend/apps/printing/services.py#L79-L134)
- [services.py:1127-1151](file://backend/apps/printing/services.py#L1127-L1151)
- [services.py:1471-1529](file://backend/apps/printing/services.py#L1471-L1529)

## Conclusion
The Epson integration combines a robust API client with a durable, lease-aware stage machine. It handles device authorization, segmented print jobs, resilient retries, cancellation safety, and consistent order-state aggregation. With configurable caching, polling, and retry behavior, plus comprehensive admin diagnostics, the system remains reliable under transient failures while preserving correctness and auditability.

[No sources needed since this section summarizes without analyzing specific files]