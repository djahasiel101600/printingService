# Epson Connect API Client

<cite>
**Referenced Files in This Document**
- [epson.py](file://backend/apps/printing/epson.py)
- [models.py](file://backend/apps/printing/models.py)
- [services.py](file://backend/apps/printing/services.py)
- [views.py](file://backend/apps/printing/views.py)
- [tasks.py](file://backend/apps/printing/tasks.py)
- [serializers.py](file://backend/apps/printing/serializers.py)
- [settings.py](file://backend/print_service/settings.py)
- [openapi.spec](file://openapi.spec)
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
This document explains the Epson Connect API v2 client implementation used by the printing service. It covers HTTP client configuration, authentication flows, device registration, token management, endpoint interactions for device discovery, job submission, file upload, job execution, cancellation, and status polling. It also documents error handling, retry logic, rate limiting behavior, connection timeouts, mock mode, and how the client integrates with Django models and Celery tasks in the broader printing pipeline.

## Project Structure
The Epson integration lives under the `printing` Django app:
- `epson.py` implements the HTTP client, authentication, token caching, endpoints, and a mock simulator.
- `models.py` defines `PrintJob` and `EpsonCredential`, including encrypted refresh-token storage.
- `services.py` orchestrates segmentation, durable job lifecycle, retries, leases, and aggregation.
- `tasks.py` wraps services as Celery tasks and schedules retries through ETAs.
- `views.py` exposes admin and public endpoints for capabilities, device info, authorization flow, connection testing, and job listing/sync.
- `serializers.py` serializes print jobs for API responses.
- `settings.py` configures base URLs and environment variables.
- `openapi.spec` documents the Epson Connect API v2 contract referenced by the client.
- `SETUP.md` documents developer portal setup and redirect URI requirements.

```mermaid
graph TB
subgraph "Django App"
VIEWS["views.py<br/>API endpoints"]
SERVICES["services.py<br/>Job orchestration"]
TASKS["tasks.py<br/>Celery wrappers"]
MODELS["models.py<br/>PrintJob, EpsonCredential"]
EPSON["epson.py<br/>HTTP client + mock"]
SERIALIZERS["serializers.py<br/>Response schemas"]
end
subgraph "External"
AUTH["Epson Auth Server"]
API["Epson Connect API v2"]
UPLOAD["Epson Upload Service"]
end
VIEWS --> SERVICES
VIEWS --> EPSON
TASKS --> SERVICES
SERVICES --> MODELS
SERVICES --> EPSON
EPSON --> AUTH
EPSON --> API
EPSON --> UPLOAD
VIEWS --> SERIALIZERS
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [serializers.py:6-43](file://backend/apps/printing/serializers.py#L6-L43)

**Section sources**
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [models.py:1-133](file://backend/apps/printing/models.py#L1-L133)
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [serializers.py:1-43](file://backend/apps/printing/serializers.py#L1-L43)
- [settings.py:299-301](file://backend/print_service/settings.py#L299-L301)
- [openapi.spec:846-878](file://openapi.spec#L846-L878)
- [SETUP.md:381-411](file://SETUP.md#L381-L411)

## Core Components
- EpsonClient: A thin HTTP wrapper around Epson Connect API v2. It manages device tokens, application tokens, headers, request/response handling, and endpoint methods for device info, capabilities, job creation, file upload, job execution, cancellation, and status polling. It supports a mock mode backed by Django cache to simulate the full lifecycle without real credentials.
- PrintJob: Represents one Epson job (or segment/copy), tracking stages, attempts, retries, snapshots, lease state, and remote identifiers.
- EpsonCredential: Stores the rotating device refresh token securely and participates in the authorization-code flow.
- Services: Orchestrate segmentation, durable job processing, retries, leasing, cancellation, polling, and order status aggregation.
- Tasks: Wrap services as Celery tasks and schedule next steps via ETAs.
- Views: Expose endpoints for capabilities, device info, authorization URL generation, code exchange, connection testing, and job listing/sync.
- Serializers: Define response shapes for print jobs.

**Section sources**
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [serializers.py:6-43](file://backend/apps/printing/serializers.py#L6-L43)

## Architecture Overview
The client is layered:
- Views accept requests and delegate to services or directly to the client for simple queries.
- Services implement durable workflows using database state, Celery tasks, and the client.
- The client performs authenticated HTTP calls to Epson’s auth server and API, with token caching and retry-on-401.
- Mock mode replaces network calls with cache-backed simulation for development and tests.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant View as "views.py"
participant Service as "services.py"
participant Task as "tasks.py"
participant Client as "epson.py"
participant Auth as "Epson Auth"
participant API as "Epson API v2"
Admin->>View : GET /capabilities?print_mode=document
View->>Client : get_capabilities("document")
Client->>Auth : get_application_token()
Auth-->>Client : access_token
Client->>API : GET /printing/capability/document
API-->>Client : capability payload
Client-->>View : capability payload
View-->>Admin : JSON response
Admin->>View : POST submit order
View->>Service : submit_order_to_printer(order)
Service->>Task : process_print_job_task(job_id)
Task->>Service : process_print_job(job_id)
Service->>Client : create_job(...)
Client->>API : POST /printing/jobs
API-->>Client : {jobId, uploadUri}
Service->>Client : upload_file(uploadUri, file, content)
Client->>API : POST uploadUri?File=1.ext
API-->>Client : 2xx
Service->>Client : execute_job(jobId)
Client->>API : POST /printing/jobs/{id}/print
API-->>Client : 2xx
Service->>Task : poll_print_job_task(job_id)
Task->>Service : poll_print_job(job_id)
Service->>Client : get_job_status(jobId)
Client->>API : GET /printing/jobs/{id}
API-->>Client : status
Client-->>Service : EpsonJobStatus
Service->>Service : aggregate order status
Service-->>Task : result with next ETA
Task-->>Service : schedule next task
```

**Diagram sources**
- [views.py:21-60](file://backend/apps/printing/views.py#L21-L60)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [epson.py:408-589](file://backend/apps/printing/epson.py#L408-L589)

## Detailed Component Analysis

### EpsonClient
Responsibilities:
- Build OAuth authorization URLs and exchange codes for device tokens.
- Manage device and application tokens with cache-backed TTLs and distributed locks.
- Attach Authorization and optional x-api-key headers.
- Implement endpoints: device info, capabilities, default settings, create job, upload file, execute job, cancel job, get job status.
- Validate and transcode uploaded files to supported formats.
- Provide mock mode that simulates the full lifecycle using Django cache.

Key behaviors:
- Token caching uses keys for device and application tokens, with lock keys to serialize refreshes across workers.
- On 401, the client forces a token refresh once and retries the original request.
- File upload enforces Content-Type from an accepted set and derives extension from magic bytes when possible.
- Error mapping keeps provider details bounded and converts specific errors into user-friendly messages.

```mermaid
classDiagram
class EpsonClient {
+bool mock_mode
+str api_base
+str upload_base
+str auth_base
+redirect_uri() str
+get_authorization_url(state) str
+exchange_code(code) dict
+stored_refresh_token() str
+save_refresh_token(refresh_token) void
+get_device_token(force_refresh) str
+get_application_token(force_refresh) str
+_headers(token, content_type) dict
+_request(method, path, json_body) dict
+get_device_info() dict
+get_capabilities(print_mode) dict
+get_default_settings() dict
+create_job(job_name, print_mode, print_settings) EpsonJobResult
+upload_file(upload_uri, file_name, content) void
+execute_job(job_id) void
+cancel_job(job_id) void
+get_job_status(job_id) EpsonJobStatus
}
class EpsonJobResult {
+str job_id
+str upload_uri
}
class EpsonJobStatus {
+str status
+str job_name
+int total_pages
+str start_date
+str update_date
}
EpsonClient --> EpsonJobResult : "creates"
EpsonClient --> EpsonJobStatus : "returns"
```

**Diagram sources**
- [epson.py:44-57](file://backend/apps/printing/epson.py#L44-L57)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)

**Section sources**
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)

### Authentication and Device Registration
- Authorization URL: Built with client ID, redirect URI, scope, and optional state. The redirect URI defaults to a frontend callback but can be overridden.
- Code exchange: Posts grant type authorization_code with client credentials and optional x-api-key; returns access and refresh tokens.
- Device token: Uses stored refresh token or env-provided value; rotates refresh tokens on every redemption and persists them encrypted.
- Application token: Uses client_credentials grant for non-device APIs.
- Pre-flight validation: Admin endpoints test application credentials before starting the authorization flow.

```mermaid
flowchart TD
Start(["Start"]) --> CheckConfig{"EPSON_CLIENT_ID/SECRET configured?"}
CheckConfig --> |No| ReturnError["Return 400 with credential guidance"]
CheckConfig --> |Yes| GetAppToken["GET application token (client_credentials)"]
GetAppToken --> AppOk{"Application token OK?"}
AppOk --> |No| CredentialError["Return 400 with epson_credentials_rejected"]
AppOk --> |Yes| BuildUrl["Build authorization URL with state"]
BuildUrl --> StoreState["Store pending_state in EpsonCredential"]
StoreState --> ReturnUrl["Return authorization_url, redirect_uri, state"]
```

**Diagram sources**
- [views.py:94-132](file://backend/apps/printing/views.py#L94-L132)
- [epson.py:224-263](file://backend/apps/printing/epson.py#L224-L263)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

**Section sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:211-378](file://backend/apps/printing/epson.py#L211-L378)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)
- [SETUP.md:381-411](file://SETUP.md#L381-L411)

### Job Submission and Status Polling
- Create job: POST /printing/jobs with job name, print mode, and print settings; returns jobId and uploadUri.
- Upload file: POST to uploadUri with query parameter File=1.<ext> and explicit Content-Type; validates and optionally transcends unsupported images.
- Execute job: POST /printing/jobs/{id}/print; maps invalid_print_data to a clearer message.
- Cancel job: POST /printing/jobs/{id}/cancel.
- Get job status: GET /printing/jobs/{id}; returns status, job name, page counts, and timestamps.

```mermaid
sequenceDiagram
participant Service as "services.py"
participant Client as "epson.py"
participant API as "Epson API v2"
Service->>Client : create_job(job_name, print_mode, print_settings)
Client->>API : POST /printing/jobs
API-->>Client : {jobId, uploadUri}
Service->>Client : upload_file(uploadUri, file_name, content)
Client->>API : POST uploadUri?File=1.ext
API-->>Client : 2xx
Service->>Client : execute_job(jobId)
Client->>API : POST /printing/jobs/{jobId}/print
API-->>Client : 2xx
Service->>Client : get_job_status(jobId)
Client->>API : GET /printing/jobs/{jobId}
API-->>Client : status payload
Client-->>Service : EpsonJobStatus
```

**Diagram sources**
- [epson.py:433-589](file://backend/apps/printing/epson.py#L433-L589)

**Section sources**
- [epson.py:433-589](file://backend/apps/printing/epson.py#L433-L589)

### Error Handling and Retry Logic
- EpsonError: Bounded exception carrying status code and sanitized error code.
- Response mapping: Extracts error/errorCode from JSON and sanitizes it; raises EpsonError with fallback text.
- Transient detection: Network timeouts, connection errors, and specific HTTP codes are treated as transient.
- Retry strategy: Exponential backoff with jitter, capped by settings; attempts tracked per stage; max attempts enforced.
- Rate limiting: HTTP 429 mapped to printer_rate_limited; service marks job for retry.
- Connection timeout: Requests use 60-second timeout; uploads use configurable timeout.
- Lease safety: Jobs are leased at DB level; concurrent workers avoid duplicate work.

```mermaid
flowchart TD
Call(["Provider call"]) --> Resp{"HTTP status"}
Resp --> |2xx| Success["Parse JSON and return"]
Resp --> |401| Refresh["Force refresh device token and retry once"]
Refresh --> RetryResp{"Retry status"}
RetryResp --> |2xx| Success
RetryResp --> |>=400| MapErr["Map to EpsonError"]
Resp --> |>=400| MapErr
MapErr --> Transient{"Transient?"}
Transient --> |Yes| ScheduleRetry["Compute delay and schedule next attempt"]
Transient --> |No| FailJob["Fail job with safe message"]
```

**Diagram sources**
- [epson.py:172-185](file://backend/apps/printing/epson.py#L172-L185)
- [epson.py:389-405](file://backend/apps/printing/epson.py#L389-L405)
- [services.py:79-134](file://backend/apps/printing/services.py#L79-L134)
- [services.py:767-794](file://backend/apps/printing/services.py#L767-L794)

**Section sources**
- [epson.py:172-185](file://backend/apps/printing/epson.py#L172-L185)
- [epson.py:389-405](file://backend/apps/printing/epson.py#L389-L405)
- [services.py:79-134](file://backend/apps/printing/services.py#L79-L134)
- [services.py:767-794](file://backend/apps/printing/services.py#L767-L794)

### Mock Mode
Mock mode replaces all network calls with cache-backed simulation:
- Device info returns a synthetic product name and connected flag.
- Capabilities return plausible paper sizes, types, and qualities.
- Job lifecycle advances through created → pending → processing → completed.
- Cancellation sets status to canceled.
- Indexing and locking are simulated using Django cache.

```mermaid
stateDiagram-v2
[*] --> Created
Created --> Pending : "advance()"
Pending --> Processing : "advance()"
Processing --> Completed : "advance()"
Created --> Canceled : "cancel()"
Pending --> Canceled : "cancel()"
Processing --> Canceled : "cancel()"
```

**Diagram sources**
- [epson.py:91-137](file://backend/apps/printing/epson.py#L91-L137)
- [epson.py:571-589](file://backend/apps/printing/epson.py#L571-L589)

**Section sources**
- [epson.py:59-137](file://backend/apps/printing/epson.py#L59-L137)
- [epson.py:571-589](file://backend/apps/printing/epson.py#L571-L589)

### Integration with Django Models and Pipeline
- PrintJob tracks stages, attempts, retries, snapshots, lease state, and remote identifiers.
- EpsonCredential stores the rotating refresh token securely and participates in the authorization flow.
- Services create PrintJob rows, enqueue Celery tasks, manage leases, and aggregate order status based on latest run jobs.
- Tasks wrap services and schedule next steps via ETAs; reconciliation reclaims unscheduled work.
- Serializers expose job fields and computed labels for admin UI.

```mermaid
erDiagram
PRINTJOB {
int id PK
int order_id FK
string epson_job_id UK
string stage
int attempt_count
datetime next_retry_at
string artifact_signature
string artifact_checksum
json output_pages_snapshot
boolean cancel_requested
datetime lease_expires_at
uuid lease_token
string printer_name
string print_mode
json print_settings_snapshot
json pages_snapshot
uuid run_id
int segment_index
int copy_index
int segment_count
boolean is_reprint
string status
string epson_status
int pages_printed
text error_message
datetime submitted_at
datetime completed_at
datetime created_at
datetime updated_at
}
EPSONCREDENTIAL {
int pk PK
text refresh_token
string pending_state
datetime updated_at
}
ORDER ||--o{ PRINTJOB : "has many"
EPSONCREDENTIAL ||--|| EPSONCREDENTIAL : "singleton row"
```

**Diagram sources**
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

**Section sources**
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [serializers.py:6-43](file://backend/apps/printing/serializers.py#L6-L43)

## Dependency Analysis
- Views depend on services and the client for operations like capabilities, device info, authorization, and job sync.
- Services depend on models for durable state and on the client for provider calls.
- Tasks wrap services and rely on Celery scheduling.
- Settings define base URLs for API, upload, and auth servers.
- OpenAPI spec documents endpoints and security schemes referenced by the client.

```mermaid
graph LR
SETTINGS["settings.py"] --> CLIENT["epson.py"]
OPENAPI["openapi.spec"] --> CLIENT
VIEWS["views.py"] --> SERVICES["services.py"]
VIEWS --> CLIENT
TASKS["tasks.py"] --> SERVICES
SERVICES --> MODELS["models.py"]
SERVICES --> CLIENT
CLIENT --> AUTH["Epson Auth"]
CLIENT --> API["Epson API v2"]
CLIENT --> UPLOAD["Epson Upload"]
```

**Diagram sources**
- [settings.py:299-301](file://backend/print_service/settings.py#L299-L301)
- [openapi.spec:846-878](file://openapi.spec#L846-L878)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)

**Section sources**
- [settings.py:299-301](file://backend/print_service/settings.py#L299-L301)
- [openapi.spec:846-878](file://openapi.spec#L846-L878)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [tasks.py:46-84](file://backend/apps/printing/tasks.py#L46-L84)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)

## Performance Considerations
- Token caching reduces repeated auth calls; TTLs include a safety margin before expiration.
- Distributed locks serialize token refreshes across workers; local fallback ensures thread safety in development.
- Request timeouts prevent long-hanging connections; uploads have a separate configurable timeout.
- File transcoding avoids unnecessary network failures by converting unsupported images to JPEG before upload.
- Leases ensure only one worker processes a job at a time, preventing duplicate provider calls.
- Aggregation waits for older active jobs before marking orders ready, avoiding premature readiness.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing or incorrect application credentials: Use the connection test endpoint to validate application token, device token, device info, and capabilities. If application token fails, verify Client ID, Client Secret, and API Key in the Epson developer portal.
- Redirect URI mismatch: Ensure EPSON_REDIRECT_URI matches the exact registered URI; otherwise, authorization may fail with invalid_request or invalid_client.
- No device refresh token: Complete the device authorization flow in Admin -> API Settings (Epson device authorization -> Get authorization URL -> sign in to Epson), or enable mock mode for simulation.
- Invalid print data: The printer rejects unsupported or malformed files. Ensure PDF, JPG, or PNG; the client will attempt transcoding for images, but source format must be printable.
- Rate limiting: HTTP 429 results in printer_rate_limited; jobs are retried with exponential backoff.
- Transient network errors: Timeouts and connection errors are retried automatically; persistent failures mark jobs failed after max attempts.

**Section sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [epson.py:224-263](file://backend/apps/printing/epson.py#L224-L263)
- [epson.py:316-353](file://backend/apps/printing/epson.py#L316-L353)
- [epson.py:541-559](file://backend/apps/printing/epson.py#L541-L559)
- [services.py:79-134](file://backend/apps/printing/services.py#L79-L134)
- [SETUP.md:381-411](file://SETUP.md#L381-L411)

## Conclusion
The Epson Connect API v2 client provides a robust, secure, and resilient integration for device discovery, job submission, file upload, execution, cancellation, and status polling. It handles authentication via the authorization-code flow, caches and rotates tokens safely, validates and prepares payloads, and integrates deeply with Django models and Celery tasks for durable, retryable workflows. Mock mode enables full lifecycle testing without real credentials, while comprehensive error mapping and retry strategies improve reliability under transient conditions.

[No sources needed since this section summarizes without analyzing specific files]