# Epson Connect API Integration

<cite>
**Referenced Files in This Document**
- [epson.py](file://backend/apps/printing/epson.py)
- [services.py](file://backend/apps/printing/services.py)
- [tasks.py](file://backend/apps/printing/tasks.py)
- [views.py](file://backend/apps/printing/views.py)
- [models.py](file://backend/apps/printing/models.py)
- [openapi.spec](file://openapi.spec)
- [Print_Service_PRD.md](file://Print_Service_PRD.md)
- [SETUP.md](file://SETUP.md)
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
This document explains the Epson Connect API integration pattern used by the printing service. It covers device authorization, print job submission, status polling, retry and backoff behavior, configuration through environment variables, and operational troubleshooting guidance. The implementation targets Epson Connect API v2.0 and is designed to be resilient across worker restarts, network failures, and printer-side errors.

## Project Structure
The Epson integration lives under the printing application:
- HTTP endpoints for capabilities, device info, authentication setup, connection testing, and admin job listing are exposed through views.
- A thin HTTP client wraps Epson Connect API v2 endpoints and manages tokens.
- Durable background tasks drive the multi-stage print workflow with retries and reconciliation.
- Models persist job state, credentials, snapshots, leases, and audit fields.

```mermaid
graph TB
Client["Admin / Frontend"] --> Views["API Views<br/>capabilities, auth, test, jobs"]
Views --> Services["Print Services<br/>submit, poll, cancel, reconcile"]
Services --> Tasks["Celery Tasks<br/>process, poll, cancel, sync, reconcile"]
Services --> EpsonClient["EpsonClient<br/>token, upload, execute, status"]
EpsonClient --> EpsonAPI["Epson Connect API v2"]
Services --> DB[("Database<br/>PrintJob, EpsonCredential")]
EpsonClient --> Cache[("Cache<br/>tokens, mock state")]
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-1530](file://backend/apps/printing/services.py#L404-L1530)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

**Section sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [models.py:1-133](file://backend/apps/printing/models.py#L1-L133)

## Core Components
- EpsonClient: HTTP wrapper for Epson Connect API v2, token management (device and application), file upload, job execution, and status polling. Includes a mock mode for end-to-end testing without real credentials.
- Print services: Multi-stage durable workflow that creates remote jobs, uploads files, executes them, polls status, handles cancellation, and reconciles stale or abandoned work. Implements exponential backoff and transient error classification.
- Celery tasks: Lightweight wrappers that schedule next steps via ETA and emit observability events when scheduling fails.
- Views: Admin-facing endpoints for capabilities, device info, OAuth flow initiation and exchange, connection testing, and job listing/sync.
- Models: PrintJob tracks lifecycle stages, attempts, retries, snapshots, leases, and outcomes; EpsonCredential stores the rotating refresh token securely.

Key responsibilities:
- Authorization: Device authorization code flow plus application-token preflight checks.
- Job lifecycle: Create → Upload → Execute → Poll → Complete/Cancel/On Hold.
- Resilience: Lease-based claiming, idempotency keys, checksum validation, retry with jitter, reconciliation, and safe cancellation.

**Section sources**
- [epson.py:35-589](file://backend/apps/printing/epson.py#L35-L589)
- [services.py:79-1530](file://backend/apps/printing/services.py#L79-L1530)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

## Architecture Overview
The system separates concerns into HTTP endpoints, durable task orchestration, a provider client, and persistent state.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant Views as "API Views"
participant Services as "Print Services"
participant Tasks as "Celery Tasks"
participant Epson as "EpsonClient"
participant API as "Epson Connect API v2"
participant DB as "Database"
Admin->>Views : GET /capabilities?print_mode=document
Views->>Epson : get_capabilities(print_mode)
Epson->>API : GET /printing/capability/{printMode}
API-->>Epson : capabilities
Epson-->>Views : capabilities
Views-->>Admin : capabilities
Admin->>Views : POST /admin/orders/{id}/actions/submit
Views->>Services : submit_order_to_printer(order)
Services->>DB : create PrintJob rows (snapshots)
Services->>Tasks : process_print_job_task(job_id)
Tasks->>Services : process_print_job(job_id)
Services->>Epson : create_job(...)
Epson->>API : POST /printing/jobs
API-->>Epson : {jobId, uploadUri}
Services->>Epson : upload_file(uploadUri, content)
Epson->>API : POST {uploadUri}?File=1.<ext>
Services->>Epson : execute_job(jobId)
Epson->>API : POST /printing/jobs/{jobId}/print
Services->>Tasks : poll_print_job_task(job_id)
Tasks->>Services : poll_print_job(job_id)
Services->>Epson : get_job_status(jobId)
Epson->>API : GET /printing/jobs/{jobId}
API-->>Epson : status
Epson-->>Services : EpsonJobStatus
Services->>DB : update PrintJob + aggregate order status
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-1530](file://backend/apps/printing/services.py#L404-L1530)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)
- [epson.py:408-589](file://backend/apps/printing/epson.py#L408-L589)
- [openapi.spec:1365-2080](file://openapi.spec#L1365-L2080)

## Detailed Component Analysis

### EpsonClient: Authentication, Upload, Execution, Status
- Token management:
  - Device token via authorization-code flow and refresh-token redemption.
  - Application token via client-credentials grant for non-device APIs.
  - Tokens cached with early expiry; concurrent refresh serialized via cache locks.
  - On 401 mid-flight, force-refresh once and retry.
- Endpoints:
  - Device info, capabilities per print mode, default settings.
  - Create job, upload file to uploadUri, execute job, cancel job, get job status.
- File handling:
  - Sniffs magic bytes to determine format; supports PDF, JPG/JPEG, PNG.
  - Transcodes unsupported images (e.g., WebP/GIF) to JPEG before upload.
  - Enforces Epson’s accepted Content-Type and exact File query parameter.
- Mock mode:
  - Shared cache-backed simulator advancing through created/pending/processing/completed.
  - Useful for full lifecycle tests without real credentials.

```mermaid
classDiagram
class EpsonClient {
+redirect_uri() str
+get_authorization_url(state) str
+exchange_code(code) dict
+stored_refresh_token() str
+save_refresh_token(refresh_token) void
+get_device_token(force_refresh) str
+get_application_token(force_refresh) str
+get_device_info() dict
+get_capabilities(print_mode) dict
+get_default_settings() dict
+create_job(job_name, print_mode, print_settings) EpsonJobResult
+upload_file(upload_uri, file_name, content) void
+execute_job(job_id) void
+cancel_job(job_id) void
+get_job_status(job_id) EpsonJobStatus
}
class EpsonError {
+status_code int
+code str
}
class EpsonJobResult {
+job_id str
+upload_uri str
}
class EpsonJobStatus {
+status str
+job_name str
+total_pages int
+start_date str
+update_date str
}
EpsonClient --> EpsonError : "raises"
EpsonClient --> EpsonJobResult : "returns"
EpsonClient --> EpsonJobStatus : "returns"
```

**Diagram sources**
- [epson.py:35-589](file://backend/apps/printing/epson.py#L35-L589)

**Section sources**
- [epson.py:210-589](file://backend/apps/printing/epson.py#L210-L589)

### Print Workflow Services: Submission, Segmentation, Retry, Reconciliation
- Submission:
  - Prepares printable artifacts, maps specs to Epson settings, and segments mixed-mode PDFs into contiguous mono/color groups.
  - Creates one PrintJob per segment/copy with snapshots and checksums.
  - Limits total jobs per order to prevent runaway queues.
- Stages:
  - Created → Creating → Uploading → Uploaded → Executing → Executed → Polling → Completed/Canceled/Failed/On Hold.
- Retry and backoff:
  - Exponential base with jitter; bounded by configured ceiling.
  - Transient errors (timeouts, 408/425/429, 5xx) are retried; definitive 4xx rejections fail fast.
  - Max attempts enforced per stage; exhaustion transitions to Failed or On Hold depending on context.
- Leasing and idempotency:
  - Per-job lease prevents duplicate processing across workers.
  - Idempotency key and artifact signature/checksum ensure safe retries and reprint verification.
- Cancellation:
  - Persists intent, escalates to remote cancel where possible, and falls back to reconciliation if response is ambiguous.
- Aggregation:
  - Latest run controls order status; older active jobs delay readiness until they complete.

```mermaid
flowchart TD
Start(["Order approved"]) --> Prepare["Prepare artifacts and map settings"]
Prepare --> Segment{"Mixed color/mono?"}
Segment --> |No| OneJob["Create single PrintJob"]
Segment --> |Yes| Split["Split into contiguous segments"]
Split --> Jobs["Create multiple PrintJobs"]
OneJob --> Queue["Enqueue process_print_job_task"]
Jobs --> Queue
Queue --> Process["process_print_job"]
Process --> Create["Create remote job"]
Create --> Upload["Upload file to uploadUri"]
Upload --> Execute["Execute job"]
Execute --> Poll["Poll job status"]
Poll --> Done{"Completed?"}
Done --> |Yes| Complete["Mark completed and aggregate order"]
Done --> |No| Next["Schedule next poll or retry"]
Next --> Poll
```

**Diagram sources**
- [services.py:404-1530](file://backend/apps/printing/services.py#L404-L1530)

**Section sources**
- [services.py:79-1530](file://backend/apps/printing/services.py#L79-L1530)

### Celery Task Wrappers: Scheduling and Observability
- Each task returns a result dict with optional `retry_at`, `poll_at`, or `process_at`.
- `_schedule_result` persists the next step via Celery ETA; on failure it emits an event and leaves the job recoverable through reconciliation.
- Dedicated tasks exist for processing, polling, cancellation, periodic sync, and global reconciliation.

**Section sources**
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)

### Views: Capabilities, Auth Flow, Connection Test, Job Listing
- CapabilitiesView: Returns printer capabilities per print mode, cached with short TTL.
- DeviceInfoView: Returns connected printer info for admins.
- EpsonAuthUrlView: Pre-flights application token, stores pending state, and returns the authorization URL.
- EpsonExchangeCodeView: Validates state, exchanges code, persists rotated refresh token, and clears pending state.
- EpsonTestConnectionView: Runs a battery of tests (application token, device token, device info, capabilities) and reports overall status.
- PrintJobViewSet: Lists jobs and triggers a status sync scoped to an order.

**Section sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)

### Models: PrintJob Lifecycle and EpsonCredential Storage
- PrintJob: Tracks stage, attempt count, retries, snapshots, lease, and outcome fields. Unique constraint on non-empty epson_job_id.
- EpsonCredential: Singleton storing encrypted refresh token and anti-CSRF pending state for the authorization flow.

**Section sources**
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

## Dependency Analysis
- Views depend on EpsonClient and services for operations.
- Services depend on EpsonClient for provider calls and on models for durable state.
- Tasks wrap services and schedule future steps.
- EpsonClient depends on Django settings for endpoints, credentials, and timeouts; uses cache for tokens and mock state.
- OpenAPI spec documents the actual endpoints and headers used by the client.

```mermaid
graph LR
Views["views.py"] --> Services["services.py"]
Services --> EpsonClient["epson.py"]
Services --> Models["models.py"]
Tasks["tasks.py"] --> Services
EpsonClient --> OpenAPI["openapi.spec"]
Views --> OpenAPI
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [openapi.spec:1365-2080](file://openapi.spec#L1365-L2080)

**Section sources**
- [openapi.spec:1365-2080](file://openapi.spec#L1365-L2080)

## Performance Considerations
- Token caching reduces repeated auth calls; cache entries expire slightly before provider expiry to avoid mid-flight invalidation.
- Capabilities endpoint is cached per print mode and mock/live mode to minimize provider calls.
- File upload timeout is configurable and typically longer than standard requests due to large payloads.
- Polling interval is configurable; aggregation avoids unnecessary order transitions by considering only the latest run while still waiting for older active jobs.
- Segmenting mixed-mode PDFs ensures each Epson job has a stable color mode, avoiding costly rework.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing or incorrect credentials:
  - Ensure EPSON_CLIENT_ID, EPSON_CLIENT_SECRET, and EPSON_API_KEY are set.
  - Use the connection test view to validate application token, device token, device info, and capabilities.
- Redirect URI mismatch:
  - The registered Redirect URI must match exactly; otherwise the authorization page may reject the request and the token exchange may fail.
  - Set EPSON_REDIRECT_URI to the exact registered value when necessary.
- Device not connected:
  - Complete the device authorization flow via the admin endpoints or set EPSON_MOCK_MODE=True for simulation.
- Invalid print data:
  - The uploaded file must be PDF, JPG, or PNG. Unsupported formats are transcoded when possible; otherwise replace the file.
- Rate limiting and transient errors:
  - 408/425/429 and 5xx are treated as transient and retried with exponential backoff and jitter.
  - Definitive 4xx errors fail fast; review settings or file format.
- Printer reported errors:
  - Media empty, jam, marker supply empty, stopped other, or error occurred move the job to On Hold for admin attention.
- Cancellation ambiguity:
  - If a create response was lost, the job remains on hold with a specific code so operators can review the printer queue before resubmitting.
- Environment variables reference:
  - See the setup guide for required values and common pitfalls.

**Section sources**
- [views.py:94-228](file://backend/apps/printing/views.py#L94-L228)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)
- [services.py:79-1530](file://backend/apps/printing/services.py#L79-L1530)
- [SETUP.md:376-411](file://SETUP.md#L376-L411)

## Conclusion
The Epson Connect integration follows a robust, durable pattern:
- Device authorization via the supported authorization-code flow with secure refresh token persistence.
- A staged, leased, and checksummed print workflow that survives worker restarts and network failures.
- Exponential backoff with jitter, clear transient vs. definitive error handling, and safe cancellation.
- Configurable endpoints, timeouts, and polling intervals through environment variables.
- Operational tooling for capabilities, device info, connection testing, and job synchronization.

This design keeps the client experience simple while ensuring reliable, auditable, and recoverable print operations against Epson Connect API v2.

[No sources needed since this section summarizes without analyzing specific files]