# Epson Connect API Integration

<cite>
**Referenced Files in This Document**
- [openapi.spec](file://openapi.spec)
- [settings.py](file://backend/print_service/settings.py)
- [epson.py](file://backend/apps/printing/epson.py)
- [services.py](file://backend/apps/printing/services.py)
- [views.py](file://backend/apps/printing/views.py)
- [models.py](file://backend/apps/printing/models.py)
- [SETUP.md](file://SETUP.md)
- [DOCKER.md](file://DOCKER.md)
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
This document explains the Epson Connect API v2 integration used by the printing service. It covers device authorization (OAuth2), token management, print job submission, file handling, printer capability discovery, job status tracking, client implementation details, configuration requirements, mock-mode testing, and troubleshooting for authentication, network, and printer communication issues.

## Project Structure
The Epson Connect integration lives under the printing application and is wired into the Django project through settings, views, services, models, and a dedicated HTTP client. The OpenAPI specification defines the remote endpoints, security schemes, request/response shapes, and error semantics.

```mermaid
graph TB
subgraph "Django Backend"
A["apps.printing.views<br/>Admin & public endpoints"]
B["apps.printing.services<br/>Job lifecycle, retries, segmentation"]
C["apps.printing.epson<br/>EpsonClient HTTP wrapper"]
D["apps.printing.models<br/>PrintJob, EpsonCredential"]
E["print_service.settings<br/>Env-driven config"]
end
subgraph "External Services"
F["Epson Auth Server<br/>/auth/token, /auth/authorize"]
G["Epson Connect API v2<br/>/printing/*"]
H["Epson Upload Service<br/>uploadUri"]
end
A --> B
B --> C
C --> F
C --> G
C --> H
B --> D
A --> E
B --> E
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [settings.py:297-319](file://backend/print_service/settings.py#L297-L319)

**Section sources**
- [openapi.spec:1-120](file://openapi.spec#L1-L120)
- [settings.py:297-319](file://backend/print_service/settings.py#L297-L319)

## Core Components
- EpsonClient: HTTP wrapper implementing OAuth2 flows, device/application tokens, device info, capabilities, job creation, file upload, job execution/cancel, and status polling. Includes robust retry, lock coordination, and mock mode.
- Printing services: Order-to-print orchestration, segment generation for mixed color PDFs, durable stage machine with leases, exponential backoff retries, cancellation support, and aggregation of job outcomes to order status.
- Views: Admin endpoints for capability discovery, device info, connection test, and the full device authorization-code flow (get URL, exchange code).
- Models: PrintJob tracks per-segment lifecycle, snapshots, retries, leases, and outcomes; EpsonCredential stores the rotating refresh token securely.
- Settings: All Epson-related configuration is environment-driven, including base URLs, credentials, redirect URI, grant type, timeouts, retry/backoff parameters, and mock mode.

**Section sources**
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [settings.py:297-319](file://backend/print_service/settings.py#L297-L319)

## Architecture Overview
The system uses two OAuth2 flows defined in the OpenAPI spec:
- Device token via authorization-code flow (device-scoped access token).
- Application token via client-credentials flow (non-device APIs).

Device tokens are cached and refreshed automatically; refresh tokens rotate on every redemption and are persisted encrypted. Print jobs follow a staged pipeline with durable state, lease-based concurrency control, and exponential backoff retries.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant View as "EpsonAuthUrlView"
participant Client as "EpsonClient"
participant Auth as "Epson Auth Server"
participant API as "Epson Connect API v2"
participant Upload as "Epson Upload Service"
Admin->>View : GET /admin/api/epson/auth-url
View->>Client : get_authorization_url(state)
Client-->>View : authorization_url
View-->>Admin : {authorization_url, redirect_uri, state}
Admin->>Auth : Open authorization_url (sign-in)
Auth-->>Admin : Redirect to callback with code
Admin->>View : POST /admin/api/epson/exchange-code(code,state)
View->>Client : exchange_code(code)
Client->>Auth : POST /auth/token (grant_type=authorization_code)
Auth-->>Client : {access_token, refresh_token}
Client-->>View : tokens
View->>Client : save_refresh_token(refresh_token)
View-->>Admin : Connected
Note over Admin,Upload : Later, submit_order_to_printer() creates jobs,<br/>uploads files to uploadUri, executes, then polls status.
```

**Diagram sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:224-263](file://backend/apps/printing/epson.py#L224-L263)
- [epson.py:316-378](file://backend/apps/printing/epson.py#L316-L378)
- [openapi.spec:22-44](file://openapi.spec#L22-L44)

## Detailed Component Analysis

### Device Authorization Flow (OAuth2)
- Authorization URL: Built with response_type=code, client_id, registered redirect_uri, and scope=device.
- Exchange code: POST to /auth/token with grant_type=authorization_code, code, redirect_uri, and client credentials. Returns access_token and refresh_token.
- Token storage: Refresh token is persisted in EpsonCredential; access tokens are cached with TTL.
- Pre-flight check: Application token is validated before issuing the authorization URL to avoid dead links when credentials are wrong or rotated.

```mermaid
flowchart TD
Start(["Start"]) --> BuildURL["Build authorization URL<br/>response_type=code, scope=device"]
BuildURL --> UserLogin["User signs in at Epson"]
UserLogin --> Callback["Redirect to callback with code"]
Callback --> Exchange["POST /auth/token<br/>grant_type=authorization_code"]
Exchange --> Tokens{"Tokens received?"}
Tokens --> |Yes| Persist["Persist refresh_token<br/>Cache access_token"]
Tokens --> |No| Error["Return authorization_failed"]
Persist --> Done(["Connected"])
Error --> Done
```

**Diagram sources**
- [epson.py:224-263](file://backend/apps/printing/epson.py#L224-L263)
- [epson.py:316-378](file://backend/apps/printing/epson.py#L316-L378)
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)

**Section sources**
- [epson.py:224-263](file://backend/apps/printing/epson.py#L224-L263)
- [epson.py:316-378](file://backend/apps/printing/epson.py#L316-L378)
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [openapi.spec:22-44](file://openapi.spec#L22-L44)

### Token Management
- Device token: Obtained via refresh_token grant using the stored refresh token; also supports one-off authorization_code from env. Access tokens are cached with a safety margin before expiry.
- Application token: Obtained via client_credentials grant; cached similarly.
- Locking: Distributed cache locks serialize concurrent token refreshes to avoid race conditions and repeated rotations.
- Rotation: Refresh tokens rotate on every use; the new value is persisted immediately.

```mermaid
classDiagram
class EpsonClient {
+redirect_uri() str
+get_authorization_url(state) str
+exchange_code(code) dict
+stored_refresh_token() str
+save_refresh_token(token) void
+get_device_token(force_refresh) str
+get_application_token(force_refresh) str
}
class EpsonCredential {
+refresh_token EncryptedTextField
+pending_state str
+load() EpsonCredential
}
EpsonClient --> EpsonCredential : "reads/writes refresh token"
```

**Diagram sources**
- [epson.py:265-378](file://backend/apps/printing/epson.py#L265-L378)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

**Section sources**
- [epson.py:265-378](file://backend/apps/printing/epson.py#L265-L378)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

### Printer Capability Discovery
- Endpoint: GET /printing/capability/{printMode} where printMode is document or photo.
- Behavior: Cached per print mode; returns supported color modes, paper sizes/types, qualities, duplex, and sources.
- Public endpoint: CapabilitiesView serves this data to clients, falling back gracefully if the provider is unavailable.

```mermaid
flowchart TD
Req(["GET /printing/capabilities?print_mode=document"]) --> CacheCheck{"Cache hit?"}
CacheCheck --> |Yes| ReturnCached["Return cached capabilities"]
CacheCheck --> |No| CallAPI["GET /printing/capability/document"]
CallAPI --> Store["Store in cache with TTL"]
Store --> ReturnFresh["Return fresh capabilities"]
```

**Diagram sources**
- [views.py:21-59](file://backend/apps/printing/views.py#L21-L59)
- [epson.py:418-431](file://backend/apps/printing/epson.py#L418-L431)
- [openapi.spec:1180-1230](file://openapi.spec#L1180-L1230)

**Section sources**
- [views.py:21-59](file://backend/apps/printing/views.py#L21-L59)
- [epson.py:418-431](file://backend/apps/printing/epson.py#L418-L431)
- [openapi.spec:1180-1230](file://openapi.spec#L1180-L1230)

### Print Job Submission Process
- Create job: POST /printing/jobs with jobName, printMode, and printSettings. Returns jobId and uploadUri.
- File upload: POST binary to uploadUri with query parameter File=1.<extension>. Content-Type must be one of the accepted types. WebP/GIF are transcoded to JPEG when possible.
- Execute job: POST /printing/jobs/{jobId}/print to release the job.
- Status tracking: GET /printing/jobs/{jobId} returns status, totalPages, dates.

```mermaid
sequenceDiagram
participant Svc as "Printing Services"
participant Cli as "EpsonClient"
participant API as "Epson Connect API v2"
participant Up as "Epson Upload Service"
Svc->>Cli : create_job(jobName, printMode, printSettings)
Cli->>API : POST /printing/jobs
API-->>Cli : {jobId, uploadUri}
Svc->>Cli : upload_file(uploadUri, fileName, content)
Cli->>Up : POST uploadUri?File=1.ext
Up-->>Cli : 2xx
Svc->>Cli : execute_job(jobId)
Cli->>API : POST /printing/jobs/{jobId}/print
API-->>Cli : 2xx
Svc->>Cli : get_job_status(jobId)
Cli->>API : GET /printing/jobs/{jobId}
API-->>Cli : {status, totalPages, ...}
```

**Diagram sources**
- [epson.py:433-588](file://backend/apps/printing/epson.py#L433-L588)
- [openapi.spec:1395-1427](file://openapi.spec#L1395-L1427)
- [openapi.spec:1787-1820](file://openapi.spec#L1787-L1820)
- [openapi.spec:2044-2080](file://openapi.spec#L2044-L2080)

**Section sources**
- [epson.py:433-588](file://backend/apps/printing/epson.py#L433-L588)
- [openapi.spec:1395-1427](file://openapi.spec#L1395-L1427)
- [openapi.spec:1787-1820](file://openapi.spec#L1787-L1820)
- [openapi.spec:2044-2080](file://openapi.spec#L2044-L2080)

### File Format Handling and Transcoding
- Accepted formats: PDF, JPG/JPEG, PNG.
- Sniffing: Magic bytes determine actual format regardless of filename.
- Transcoding: Unsupported images (e.g., WebP, GIF) are converted to JPEG with alpha flattened to white.
- Upload constraints: Must include explicit Content-Type; query parameter File must be exactly 1.<extension>.

```mermaid
flowchart TD
Input(["Input bytes"]) --> Sniff{"Magic sniff"}
Sniff --> |PDF| AcceptPDF["Use as PDF"]
Sniff --> |JPG| AcceptJPG["Use as JPG"]
Sniff --> |PNG| AcceptPNG["Use as PNG"]
Sniff --> |Other image| TryTranscode["Try transcode to JPEG"]
TryTranscode --> Success{"Transcoded?"}
Success --> |Yes| UseJPEG["Use as JPG"]
Success --> |No| Reject["Reject: not printable"]
Sniff --> |None| FallbackExt["Fallback to extension"]
FallbackExt --> CheckAccept{"Accepted?"}
CheckAccept --> |Yes| UseExt["Use as-is"]
CheckAccept --> |No| TryTranscode
```

**Diagram sources**
- [epson.py:443-513](file://backend/apps/printing/epson.py#L443-L513)

**Section sources**
- [epson.py:443-513](file://backend/apps/printing/epson.py#L443-L513)

### Client Implementation Details
- Endpoints: Uses EPSON_API_BASE for API calls and EPSON_UPLOAD_BASE for uploads.
- Headers: Authorization: Bearer <token> and optional x-api-key.
- Retry behavior: On 401, force-refresh device token once and retry. Network errors and server errors are classified as transient and retried with exponential backoff.
- Mock mode: When enabled, all external calls are simulated; capabilities return realistic defaults; jobs progress through a documented lifecycle.

```mermaid
classDiagram
class EpsonClient {
-session requests.Session
+_headers(token, content_type) dict
+_request(method, path, json_body) dict
+get_device_info() dict
+get_capabilities(print_mode) dict
+create_job(job_name, print_mode, print_settings) EpsonJobResult
+upload_file(upload_uri, file_name, content) None
+execute_job(job_id) None
+cancel_job(job_id) None
+get_job_status(job_id) EpsonJobStatus
}
```

**Diagram sources**
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)

**Section sources**
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)

### Configuration Requirements
Environment variables drive all Epson behavior:
- EPSON_MOCK_MODE: Enable/disable simulation.
- EPSON_API_BASE, EPSON_UPLOAD_BASE, EPSON_AUTH_BASE: Base URLs.
- EPSON_API_KEY, EPSON_CLIENT_ID, EPSON_CLIENT_SECRET: Credentials.
- EPSON_REDIRECT_URI: Exact callback URL matching the Epson app registration.
- EPSON_DEVICE_GRANT: refresh_token (default), authorization_code, or password (not supported by v2).
- Timeouts and retries: EPSON_UPLOAD_TIMEOUT_SECONDS, EPSON_RETRY_BASE_SECONDS, EPSON_RETRY_MAX_SECONDS, EPSON_POLL_INTERVAL_SECONDS, EPSON_STATUS_STALE_SECONDS, EPSON_CAPABILITIES_CACHE_SECONDS.
- Frontend URL: FRONTEND_URL used to derive default redirect_uri when EPSON_REDIRECT_URI is empty.

**Section sources**
- [settings.py:297-319](file://backend/print_service/settings.py#L297-L319)
- [SETUP.md:376-493](file://SETUP.md#L376-L493)

### Testing Approaches with Mock Modes
- Mock mode simulates printing, capabilities, and job lifecycle without real credentials.
- Connection tests exercise application token, device token, device info, and capabilities.
- Demo server: Point EPSON_API_BASE at the dummy API to validate credentials without a real printer.

**Section sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [SETUP.md:479-493](file://SETUP.md#L479-L493)
- [DOCKER.md:394-436](file://DOCKER.md#L394-L436)

## Dependency Analysis
- Views depend on EpsonClient and services for admin operations and capability discovery.
- Services depend on EpsonClient for remote calls and on models for durable state.
- EpsonClient depends on settings for configuration and on cache for token/job coordination.
- External dependencies: Epson auth server, Epson Connect API v2, and upload service.

```mermaid
graph LR
Views["views.py"] --> Services["services.py"]
Services --> Client["epson.py"]
Services --> Models["models.py"]
Client --> Settings["settings.py"]
Client --> OpenAPI["openapi.spec"]
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [settings.py:297-319](file://backend/print_service/settings.py#L297-L319)
- [openapi.spec:1-120](file://openapi.spec#L1-L120)

**Section sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [settings.py:297-319](file://backend/print_service/settings.py#L297-L319)
- [openapi.spec:1-120](file://openapi.spec#L1-L120)

## Performance Considerations
- Token caching reduces auth overhead; distributed locks prevent stampedes during rotation.
- Capabilities are cached per print mode with configurable TTL.
- Upload timeout and Celery task limits are clamped to ensure durable recovery for long uploads.
- Exponential backoff with jitter avoids thundering herds and respects rate limits.
- Lease-based job claiming prevents duplicate work across workers.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Authentication Issues
- invalid_client: Ensure EPSON_CLIENT_ID, EPSON_CLIENT_SECRET, and EPSON_API_KEY match the Epson developer portal. Verify EPSON_REDIRECT_URI byte-for-byte matches the registered Redirect URI.
- unsupported_grant_type: EPSON_DEVICE_GRANT=password is not supported by API v2; use refresh_token or authorization_code.
- Missing refresh token: Complete the device authorization flow in Admin → API Settings or set EPSON_MOCK_MODE=True for development.

**Section sources**
- [epson.py:284-314](file://backend/apps/printing/epson.py#L284-L314)
- [SETUP.md:396-416](file://SETUP.md#L396-L416)
- [SETUP.md:440-468](file://SETUP.md#L440-L468)

### Network Connectivity Problems
- Timeouts: Increase EPSON_UPLOAD_TIMEOUT_SECONDS and CELERY_TASK_TIME_LIMIT if uploads are large or slow.
- DNS/proxy: Ensure EPSON_API_BASE, EPSON_UPLOAD_BASE, and EPSON_AUTH_BASE point to reachable hosts.
- Rate limiting: 429 responses trigger retries with backoff; reduce burst submissions.

**Section sources**
- [settings.py:232-246](file://backend/print_service/settings.py#L232-L246)
- [services.py:129-134](file://backend/apps/printing/services.py#L129-L134)

### Printer Communication Failures
- invalid_print_data: The uploaded file was rejected. Verify format (PDF, JPG, PNG) and that magic bytes match the extension. Re-upload a compatible file.
- Device not found / job not found: Confirm the device is registered and the job ID exists. Use Test Epson Connection to validate connectivity.
- Stale artifacts: If the print artifact changed after staging, the job fails validation; reprint the order.

**Section sources**
- [epson.py:490-513](file://backend/apps/printing/epson.py#L490-L513)
- [epson.py:541-559](file://backend/apps/printing/epson.py#L541-L559)
- [services.py:207-226](file://backend/apps/printing/services.py#L207-L226)
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)

## Conclusion
The Epson Connect integration implements a secure, resilient, and observable workflow: OAuth2 device authorization with rotating refresh tokens, capability-driven forms, staged job processing with durable state and leases, robust retry logic, and comprehensive admin tooling for connection testing and status reconciliation. Configuration is fully environment-driven, and mock mode enables complete local testing without real printers.