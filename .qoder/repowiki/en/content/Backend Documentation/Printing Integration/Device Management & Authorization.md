# Device Management & Authorization

<cite>
**Referenced Files in This Document**
- [epson.py](file://backend/apps/printing/epson.py)
- [models.py](file://backend/apps/printing/models.py)
- [services.py](file://backend/apps/printing/services.py)
- [views.py](file://backend/apps/printing/views.py)
- [tasks.py](file://backend/apps/printing/tasks.py)
- [urls.py](file://backend/apps/printing/urls.py)
- [serializers.py](file://backend/apps/printing/serializers.py)
- [encryption.py](file://backend/apps/common/encryption.py)
- [SETUP.md](file://SETUP.md)
- [tests.py](file://backend/apps/printing/tests.py)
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
This document explains how the printing service manages Epson printer devices and authorizes print jobs through Epson Connect API v2. It covers device registration, credential storage, authorization token lifecycle, device model structure, state management, validation rules, setup procedures, credential rotation, and security considerations. The implementation uses an OAuth device authorization-code flow, encrypted refresh-token persistence, distributed locking for token redemption, Celery-backed job stages, and a durable stage machine with retries and reconciliation.

## Project Structure
The printer integration lives under `backend/apps/printing`. Key responsibilities:
- HTTP endpoints for admin device setup and testing are defined by views and URL routes.
- The Epson client performs authentication, capability queries, job creation, file upload, execution, cancellation, and status polling.
- Models persist print jobs and the single Epson credential row containing the rotating refresh token.
- Services implement order segmentation, artifact snapshots, retry logic, leases, and aggregation.
- Celery tasks schedule durable work and reschedule failed or pending stages.
- Encryption utilities protect stored credentials at rest.

```mermaid
graph TB
Admin["Admin UI"] --> Views["Django REST Views<br/>admin/epson/*, admin/printer/*"]
Views --> Client["EpsonClient<br/>authentication + API calls"]
Client --> Cache["Django cache<br/>token + capabilities + mock state"]
Client --> DB["PostgreSQL<br/>PrintJob, EpsonCredential"]
Views --> Services["Printing services<br/>segmentation, retries, leases"]
Services --> Tasks["Celery tasks<br/>process, poll, cancel, sync"]
Tasks --> Client
Services --> DB
Tasks --> DB
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [services.py:404-800](file://backend/apps/printing/services.py#L404-L800)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)

**Section sources**
- [urls.py:1-22](file://backend/apps/printing/urls.py#L1-L22)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [models.py:1-133](file://backend/apps/printing/models.py#L1-L133)
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)

## Core Components
- EpsonClient: HTTP wrapper for Epson Connect API v2. Handles application tokens, device tokens, capabilities, job lifecycle, file upload, and error normalization. Implements token caching, distributed locks, and automatic 401 retry with forced refresh.
- EpsonCredential: Singleton database row storing the rotating refresh token using field-level encryption. Also holds the anti-CSRF state for the in-flight authorization flow.
- PrintJob: Durable record of each Epson job with stage, attempt counts, retry scheduling, lease ownership, artifact snapshots, and page metadata.
- Printing services: Order-to-printer pipeline that segments mixed-color PDFs, validates artifacts, creates jobs, enqueues Celery tasks, handles retries, cancellations, and aggregates order readiness.
- Celery tasks: Schedule process, poll, cancel, and sync operations; reschedule based on returned ETA fields.
- Encryption utility: Fernet-based field encryption for sensitive text fields, with migration-friendly read behavior.

**Section sources**
- [epson.py:35-588](file://backend/apps/printing/epson.py#L35-L588)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [services.py:404-800](file://backend/apps/printing/services.py#L404-L800)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [encryption.py:1-50](file://backend/apps/common/encryption.py#L1-L50)

## Architecture Overview
The authorization and printing architecture follows these flows:
- Device authorization: Admin obtains an authorization URL, signs into Epson, receives a code, exchanges it for access and refresh tokens, and persists the refresh token.
- Token lifecycle: Application tokens (client_credentials) and device tokens (refresh_token) are cached with short TTLs and protected by distributed locks. A 401 triggers one forced refresh and retry.
- Job lifecycle: Orders are segmented into one or more Epson jobs per color mode and copy. Each job progresses through create/upload/execute/poll/cancel stages with retries and leases.
- Validation: Artifacts are snapshotted and checksummed before remote calls; unsupported formats are transcoded or rejected; Epson’s accepted content types are enforced.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant View as "EpsonAuthUrlView / EpsonExchangeCodeView"
participant Client as "EpsonClient"
participant Epson as "Epson Auth Server"
participant Store as "EpsonCredential (DB)"
participant Cache as "Django Cache"
Admin->>View : GET /admin/epson/auth-url/
View->>Client : get_application_token(force_refresh=True)
Client->>Epson : POST /auth/token (client_credentials)
Epson-->>Client : app token
View->>Client : get_authorization_url(state)
Client-->>View : authorization_url
View-->>Admin : {authorization_url, redirect_uri, state}
Admin->>Epson : Open authorization_url and sign in
Epson-->>Admin : Redirect with code to EPSON_REDIRECT_URI
Admin->>View : POST /admin/epson/exchange-code/{code,state}
View->>Client : exchange_code(code)
Client->>Epson : POST /auth/token (authorization_code)
Epson-->>Client : {access_token, refresh_token}
Client->>Store : save_refresh_token(refresh_token)
Store-->>Client : persisted encrypted refresh token
Client->>Cache : set device token with TTL
View-->>Admin : success
```

**Diagram sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:224-353](file://backend/apps/printing/epson.py#L224-L353)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

## Detailed Component Analysis

### EpsonClient: Authentication, Tokens, and API Calls
EpsonClient centralizes all Epson Connect interactions:
- Authorization URL generation uses the configured redirect URI and scope.
- Code exchange posts the authorization code and returns access and refresh tokens.
- Device token retrieval caches the access token and rotates the refresh token when provided by Epson.
- Application token retrieval supports non-device APIs via client_credentials.
- Request helper adds Bearer headers, retries once on 401 with forced refresh, and normalizes errors.
- Job endpoints include create, upload, execute, cancel, and status polling. File upload validates content type and transcodes unsupported images.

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
- [epson.py:35-588](file://backend/apps/printing/epson.py#L35-L588)

Key behaviors:
- Token payload selection prefers stored refresh token over environment values; explicit authorization_code grant is supported for one-off env-based flows.
- Distributed lock keys prevent concurrent workers from redeeming the same rotating refresh token simultaneously.
- Error responses are sanitized to avoid leaking provider details or tokens.

**Section sources**
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)
- [epson.py:389-588](file://backend/apps/printing/epson.py#L389-L588)

### EpsonCredential: Encrypted Refresh Token Storage
EpsonCredential is a singleton row holding:
- Encrypted refresh token, rotated automatically after each successful redemption.
- Pending state used as CSRF protection during the in-flight authorization-code flow.
- Updated timestamp for visibility.

Encryption uses Fernet with MultiFernet support and gracefully reads legacy plaintext rows until they are rewritten.

```mermaid
flowchart TD
Start(["Save refresh token"]) --> Load["Load singleton EpsonCredential"]
Load --> Encrypt["Encrypt refresh token"]
Encrypt --> Persist["Persist refresh_token and updated_at"]
Persist --> End(["Done"])
```

**Diagram sources**
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)
- [encryption.py:22-50](file://backend/apps/common/encryption.py#L22-L50)

Security notes:
- Never mirror refresh tokens into plaintext caches.
- Use strong FIELD_ENCRYPTION_KEY configuration.
- Rotate keys only if necessary; MultiFernet supports key rotation while keeping old rows readable.

**Section sources**
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)
- [encryption.py:1-50](file://backend/apps/common/encryption.py#L1-L50)

### PrintJob: Model, State Machine, and Validation
PrintJob tracks every Epson job with:
- Stage transitions: created → creating → uploading → uploaded → executing → executed → polling → reconciling → completed/failed/canceled.
- Attempt count, next_retry_at, idempotency key, lease token, and lease expiration for safe multi-worker processing.
- Artifact signature and checksum to detect stale or changed files before remote calls.
- Page snapshots, segment/copy indices, run ID grouping, and reprint flags.

Validation rules:
- Artifact must be available and unchanged; otherwise fail with clear codes.
- Unsupported file types are either transcoded to JPEG or rejected with actionable messages.
- Epson’s accepted content types are enforced; missing Content-Type leads to 400.

```mermaid
stateDiagram-v2
[*] --> Created
Created --> Creating : "enqueue process"
Creating --> Uploading : "create job"
Uploading --> Uploaded : "upload file"
Uploaded --> Executing : "execute job"
Executing --> Polling : "poll status"
Polling --> Reconciling : "reconcile"
Reconciling --> Completed : "all done"
Reconciling --> Failed : "error exhausted"
Reconciling --> Canceled : "cancel requested"
Created --> Failed : "preparation error"
Created --> Canceled : "cancel requested"
```

**Diagram sources**
- [models.py:10-89](file://backend/apps/printing/models.py#L10-L89)
- [services.py:746-800](file://backend/apps/printing/services.py#L746-L800)

**Section sources**
- [models.py:10-89](file://backend/apps/printing/models.py#L10-L89)
- [services.py:207-227](file://backend/apps/printing/services.py#L207-L227)
- [services.py:746-800](file://backend/apps/printing/services.py#L746-L800)

### Printing Services: Segmentation, Retries, Leases, Aggregation
Services implement:
- Mixed-color PDF segmentation into contiguous mono/color groups respecting duplex sheets.
- Copy ordering for collated vs uncollated output.
- Snapshotting of print settings and pages before submission.
- Retry delays with exponential backoff and jitter.
- Lease-based ownership to avoid duplicate work across workers.
- Aggregation of latest run status to derive order readiness.

```mermaid
flowchart TD
Start(["submit_order_to_printer"]) --> Prepare["prepare_order_for_print"]
Prepare --> Segment["_file_segments"]
Segment --> CreateJobs["Create PrintJob rows"]
CreateJobs --> Dispatch{"CELERY_TASK_ALWAYS_EAGER?"}
Dispatch --> |Yes| Inline["process inline"]
Dispatch --> |No| Enqueue["enqueue Celery tasks"]
Enqueue --> Process["process_print_job_task"]
Process --> Upload["upload_file"]
Upload --> Execute["execute_job"]
Execute --> Poll["poll_print_job_task"]
Poll --> Aggregate["_aggregate_order_status"]
Aggregate --> End(["Order ready or on hold"])
```

**Diagram sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:599-657](file://backend/apps/printing/services.py#L599-L657)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)

**Section sources**
- [services.py:41-62](file://backend/apps/printing/services.py#L41-L62)
- [services.py:136-173](file://backend/apps/printing/services.py#L136-L173)
- [services.py:243-317](file://backend/apps/printing/services.py#L243-L317)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:599-657](file://backend/apps/printing/services.py#L599-L657)

### Views and URLs: Admin Workflows
Endpoints exposed:
- Capabilities: public endpoint returning printer capabilities per print mode, cached.
- Device info: authenticated shop admin endpoint to query connected printer.
- Epson status: reports mock mode, client configuration, redirect URI, and device connection source.
- Epson auth URL: starts the device authorization flow with preflight check of application credentials.
- Epson exchange code: exchanges the authorization code and persists the refresh token.
- Epson test connection: runs application token, device token, device info, and capabilities tests.
- Print jobs: lists and optionally syncs print job statuses.

URLs map these views to paths under `/printing/` and `/admin/`.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant View as "EpsonTestConnectionView"
participant Client as "EpsonClient"
Admin->>View : POST /admin/epson/test-connection/?mock_mode=...
View->>Client : get_application_token(force_refresh=True)
Client-->>View : app token or error
View->>Client : get_device_token()
Client-->>View : device token or error
View->>Client : get_device_info()
Client-->>View : device info or error
View->>Client : get_capabilities("document")
Client-->>View : capabilities or error
View-->>Admin : {overall, tests}
```

**Diagram sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [epson.py:355-431](file://backend/apps/printing/epson.py#L355-L431)

**Section sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [urls.py:1-22](file://backend/apps/printing/urls.py#L1-L22)

## Dependency Analysis
- Views depend on EpsonClient and models for credential loading and status reporting.
- EpsonClient depends on Django settings, cache, requests, and PIL for image handling.
- Services depend on EpsonClient, models, orders services, and Celery tasks.
- Tasks wrap service functions and reschedule based on returned ETAs.
- Encryption utility provides field-level encryption for sensitive data.

```mermaid
graph LR
Views["Views"] --> Client["EpsonClient"]
Views --> Models["Models"]
Services["Services"] --> Client
Services --> Models
Tasks["Tasks"] --> Services
Client --> Cache["Cache"]
Client --> DB["Database"]
Models --> Encryption["EncryptedTextField"]
```

**Diagram sources**
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [models.py:1-133](file://backend/apps/printing/models.py#L1-L133)
- [encryption.py:1-50](file://backend/apps/common/encryption.py#L1-L50)

**Section sources**
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [models.py:1-133](file://backend/apps/printing/models.py#L1-L133)
- [encryption.py:1-50](file://backend/apps/common/encryption.py#L1-L50)

## Performance Considerations
- Token caching reduces network calls; TTLs are computed from provider expires_in with a safety margin.
- Distributed locks serialize token redemption across workers; fallback to local locks for development environments.
- Capability results are cached per print mode and environment to avoid repeated provider calls.
- File upload timeout is configurable; large uploads should use appropriate limits.
- Retry delays use exponential backoff with jitter to reduce thundering herds.
- Lease tokens prevent duplicate work and allow safe cancellation mid-flight.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid redirect URI: Ensure EPSON_REDIRECT_URI matches the exact value registered in the Epson developer portal. Mismatches cause invalid_request or invalid_client errors.
- Missing refresh token: Complete the device authorization flow in Admin -> API Settings. If EPSON_DEVICE_EMAIL/EPSON_DEVICE_PASSWORD are set, they cannot produce a password grant; use the authorization-code flow instead.
- Credentials rejected: Verify API Key, Client ID, and Client Secret in the Epson developer portal and update backend configuration.
- File upload failures: Confirm the file format is PDF, JPG, or PNG. WebP and GIF may be transcoded; if transcoding fails, replace the file with a supported format.
- Printer unavailable or rate limited: Transient errors trigger retries with backoff; check printer connectivity and Epson rate limits.
- Stale artifact: The print file changed after snapshotting; review and reprint.
- Not registered: The Epson account has no registered printer; register the device first.

Operational checks:
- Use the test connection endpoint to validate application token, device token, device info, and capabilities.
- Inspect Epson status endpoint to confirm mock mode, client configuration, redirect URI, and device connection source.
- Review print job list and sync statuses to reconcile remote states.

**Section sources**
- [SETUP.md:381-411](file://SETUP.md#L381-L411)
- [views.py:77-228](file://backend/apps/printing/views.py#L77-L228)
- [epson.py:284-353](file://backend/apps/printing/epson.py#L284-L353)
- [epson.py:490-559](file://backend/apps/printing/epson.py#L490-L559)
- [tests.py:32-58](file://backend/apps/printing/tests.py#L32-L58)

## Conclusion
The printing service implements a secure, resilient Epson Connect integration. Device authorization uses the supported OAuth device flow, refresh tokens are encrypted and rotated, and tokens are cached with distributed coordination. Print jobs follow a durable stage machine with retries, leases, and reconciliation. Validation ensures artifacts and formats are acceptable, and admin endpoints provide diagnostics and control. Proper configuration of redirect URIs and credentials is essential for reliable operation.

[No sources needed since this section summarizes without analyzing specific files]