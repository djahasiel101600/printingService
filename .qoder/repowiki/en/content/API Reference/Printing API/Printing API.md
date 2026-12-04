# Printing API

<cite>
**Referenced Files in This Document**
- [openapi.spec](file://openapi.spec)
- [urls.py](file://backend/apps/printing/urls.py)
- [views.py](file://backend/apps/printing/views.py)
- [models.py](file://backend/apps/printing/models.py)
- [serializers.py](file://backend/apps/printing/serializers.py)
- [services.py](file://backend/apps/printing/services.py)
- [epson.py](file://backend/apps/printing/epson.py)
- [tasks.py](file://backend/apps/printing/tasks.py)
- [settings.py](file://backend/print_service/settings.py)
- [entrypoint.sh](file://backend/entrypoint.sh)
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

The Printing API is a Django-based backend service that submits approved print orders to Epson printers through the **Epson Connect API v2**. It exposes administrative endpoints for printer capability discovery, device authorization, connection testing, and print job monitoring. The actual print lifecycle — job creation, file upload, execution, cancellation, status polling, retry scheduling, and order reconciliation — is implemented as durable Celery tasks backed by a state machine stored in the database.

This document describes:

- Print job submission workflows.
- Device authorization and credential management.
- Print status monitoring and queue reconciliation.
- Epson Connect integration details.
- Request and response schemas used by the administrative endpoints.
- Error handling and retry behavior.
- Operational setup and troubleshooting guidance.

The public-facing Epson Connect specification is defined in `openapi.spec`. The backend implements an internal administrative API that orchestrates that external protocol.

## Project Structure

The printing feature lives under `backend/apps/printing` and integrates with the broader Django project through `print_service.settings`.

```mermaid
graph TB
subgraph "Django Application"
urls["printing/urls.py"]
views["printing/views.py"]
serializers["printing/serializers.py"]
models["printing/models.py"]
services["printing/services.py"]
epson["printing/epson.py"]
tasks["printing/tasks.py"]
end
subgraph "External Services"
epson_api["Epson Connect API v2"]
celery["Celery Worker"]
cache["Django Cache / Redis"]
db["PostgreSQL or SQLite"]
end
urls --> views
views --> serializers
views --> models
views --> services
views --> epson
services --> models
services --> epson
services --> celery
tasks --> services
epson --> epson_api
epson --> cache
models --> db
```

**Diagram sources**
- [urls.py:1-22](file://backend/apps/printing/urls.py#L1-L22)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)

### URL Routing

The printing app registers seven administrative routes:

| Method | Path | View | Purpose |
|---|---|---|---|
| GET | `/printing/capabilities/` | `CapabilitiesView` | Returns supported paper sizes, types, qualities, and color modes per print mode. |
| GET | `/admin/printer/` | `DeviceInfoView` | Returns connected printer information. |
| GET | `/admin/epson/status/` | `EpsonStatusView` | Reports mock mode, client configuration, redirect URI, and device connection state. |
| GET | `/admin/epson/auth-url/` | `EpsonAuthUrlView` | Starts the Epson OAuth device authorization flow. |
| POST | `/admin/epson/exchange-code/` | `EpsonExchangeCodeView` | Exchanges the authorization code and persists the device refresh token. |
| POST | `/admin/epson/test-connection/` | `EpsonTestConnectionView` | Tests application token, device token, device info, and capabilities. |
| GET | `/admin/print-jobs/` | `PrintJobViewSet.get` | Lists print jobs with pagination and optional order filtering. |
| POST | `/admin/print-jobs/` | `PrintJobViewSet.post` | Triggers a print job status sync, optionally scoped to an order. |

**Section sources**
- [urls.py:1-22](file://backend/apps/printing/urls.py#L1-L22)

## Core Components

The printing subsystem is organized around five core components:

| Component | Responsibility | Key Implementation |
|---|---|---|
| Views | HTTP endpoints for capabilities, device info, Epson authorization, connection testing, and print job listing/sync. | `backend/apps/printing/views.py` |
| Models | Persistent print job state, stage machine, snapshots, retries, and Epson credentials. | `backend/apps/printing/models.py` |
| Services | Business logic for segmentation, submission, retry, cancellation, polling, and order aggregation. | `backend/apps/printing/services.py` |
| Epson Client | HTTP wrapper around Epson Connect API v2, including token management, upload preparation, and mock support. | `backend/apps/printing/epson.py` |
| Tasks | Celery task wrappers that schedule durable retries and periodic reconciliation. | `backend/apps/printing/tasks.py` |

### Print Job State Machine

A `PrintJob` tracks both a high-level business status and a low-level processing stage.

```mermaid
stateDiagram-v2
[*] --> Created
Created --> Creating : "Create remote job"
Creating --> Uploading : "Remote job created"
Uploading --> Uploaded : "File uploaded"
Uploaded --> Executing : "Execute remote job"
Executing --> Executed : "Remote job executed"
Executed --> Polling : "Poll remote status"
Polling --> Reconciling : "Reconcile remote status"
Reconciling --> Completed : "All jobs completed"
Reconciling --> OnHold : "Printer issue detected"
Reconciling --> Failed : "Retry exhausted"
Polling --> Canceling : "Cancel requested"
Canceling --> Canceled : "Remote job canceled"
Created --> Failed : "Preparation error"
Executing --> Failed : "Provider failure"
Polling --> Failed : "Provider failure"
Reconciling --> Failed : "Finalization error"
Completed --> [*]
Canceled --> [*]
Failed --> [*]
```

**Diagram sources**
- [models.py:10-88](file://backend/apps/printing/models.py#L10-L88)

**Section sources**
- [models.py:1-133](file://backend/apps/printing/models.py#L1-L133)

### Epson Credential Storage

The singleton `EpsonCredential` model stores the rotating device refresh token encrypted in the database. Epson issues a new refresh token on every redemption, so persistence is required for unattended printing across worker restarts.

| Field | Type | Purpose |
|---|---|---|
| `refresh_token` | Encrypted text | Rotating device refresh token. |
| `pending_state` | Text | Anti-CSRF value for the in-flight authorization-code flow. |
| `updated_at` | Timestamp | Last credential update time. |

**Section sources**
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

## Architecture Overview

The system separates three concerns:

1. **Administrative HTTP API** — thin DRF views that validate input, enforce permissions, and delegate work.
2. **Durable workflow engine** — `services.py` functions that implement the print lifecycle with leases, retries, and snapshots.
3. **External Epson Connect integration** — `epson.py` handles authentication, capability queries, job creation, upload, execution, cancellation, and status polling.

```mermaid
sequenceDiagram
participant Admin as "Admin Client"
participant API as "Printing API"
participant Service as "Print Services"
participant Task as "Celery Task"
participant Epson as "Epson Connect API"
participant DB as "Database"
Admin->>API : "GET /printing/capabilities/"
API->>Epson : "GET /printing/capability/{printMode}"
Epson-->>API : "Supported settings"
API-->>Admin : "Capability payload"
Admin->>API : "GET /admin/epson/auth-url/"
API->>DB : "Store pending authorization state"
API-->>Admin : "Authorization URL"
Admin->>API : "POST /admin/epson/exchange-code/"
API->>Epson : "Exchange authorization code"
Epson-->>API : "Access and refresh tokens"
API->>DB : "Persist refresh token"
API-->>Admin : "Device connected"
Admin->>API : "POST /admin/print-jobs/"
API->>Service : "sync_print_jobs(order)"
Service->>Task : "process_print_job(job_id)"
Task->>Epson : "Create job, upload, execute"
Epson-->>Task : "Job ID and status"
Task->>DB : "Update stage and status"
Task-->>Service : "Schedule next poll or completion"
Service-->>API : "Sync result"
API-->>Admin : "Status synced"
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [epson.py:433-588](file://backend/apps/printing/epson.py#L433-L588)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)

## Detailed Component Analysis

### Capabilities Endpoint

`CapabilitiesView` returns printer capabilities filtered by print mode. Results are cached using a key derived from mock mode and print mode. If the cache fails, the endpoint still serves fresh data; if the Epson lookup fails, it returns a structured 503 error instead of crashing.

| Aspect | Behavior |
|---|---|
| Permission | Public (`AllowAny`). |
| Query parameter | `print_mode` defaults to `document`; invalid values fall back to `document`. |
| Cache key | `epson:capabilities:{mock_or_live}:{print_mode}`. |
| Success response | `{ printMode, ...capability_payload }`. |
| Failure response | `{ detail, code }` with HTTP 503. |

**Section sources**
- [views.py:21-60](file://backend/apps/printing/views.py#L21-L60)

### Device Information Endpoint

`DeviceInfoView` requires authentication and shop admin permission. It delegates to `EpsonClient.get_device_info()` and returns either device metadata or a structured 503 error when the printer is unavailable.

**Section sources**
- [views.py:62-75](file://backend/apps/printing/views.py#L62-L75)

### Epson Status Endpoint

`EpsonStatusView` reports whether the backend is running in mock mode, whether client credentials are configured, the redirect URI, whether a device refresh token exists, and the token source.

| Field | Meaning |
|---|---|
| `mock_mode` | Whether Epson simulation is enabled. |
| `client_configured` | Whether `EPSON_CLIENT_ID` and `EPSON_CLIENT_SECRET` are set. |
| `redirect_uri` | OAuth redirect target. |
| `device_connected` | Whether a refresh token is available from the database or environment. |
| `refresh_token_source` | `database`, `environment`, or `none`. |

**Section sources**
- [views.py:77-92](file://backend/apps/printing/views.py#L77-L92)

### Epson Authorization Flow

The authorization flow follows Epson Connect API v2’s device authorization-code pattern. There is no password grant for device tokens.

```mermaid
flowchart TD
Start(["Admin requests authorization URL"]) --> CheckCredentials{"Client ID and Secret configured?"}
CheckCredentials --> |No| ReturnError["Return 400 with missing credentials"]
CheckCredentials --> |Yes| Preflight["Request application token"]
Preflight --> PreflightOK{"Preflight succeeded?"}
PreflightOK --> |No| CredentialsRejected["Return 400 with credentials rejected"]
PreflightOK --> |Yes| GenerateState["Generate CSRF state"]
GenerateState --> StoreState["Store pending state in EpsonCredential"]
StoreState --> ReturnURL["Return authorization URL, redirect URI, and state"]
ReturnURL --> UserAuth["User signs into Epson account"]
UserAuth --> ExchangeCode["Admin exchanges code"]
ExchangeCode --> ValidateState{"State matches?"}
ValidateState --> |No| StateMismatch["Return 400 with state mismatch"]
ValidateState --> |Yes| ExchangeToken["Exchange authorization code for tokens"]
ExchangeToken --> SaveToken["Persist refresh token"]
SaveToken --> ClearState["Clear pending state"]
ClearState --> Connected["Return device connected"]
```

**Diagram sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:224-283](file://backend/apps/printing/epson.py#L224-L283)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

#### Authorization Request

| Parameter | Required | Description |
|---|---|---|
| `code` | Yes | Authorization code returned by Epson after user sign-in. |
| `state` | Recommended | CSRF state validated against the stored pending state. |

#### Authorization Response

| Field | Type | Description |
|---|---|---|
| `authorization_url` | String | Epson OAuth authorize URL. |
| `redirect_uri` | String | Registered redirect URI. |
| `state` | String | CSRF state for the flow. |

**Section sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)

### Epson Test Connection Endpoint

`EpsonTestConnectionView` runs four tests: application token, device token, device info, and capabilities. Each test reports success or failure with a bounded error code. In production, mock mode cannot be toggled via request.

| Test | Success Indicator | Failure Code |
|---|---|---|
| Application token | `status: success` | `application_token_failed` |
| Device token | `status: success` | `device_token_failed` |
| Device info | `status: success` with data | `device_info_failed` |
| Capabilities | `status: success` with color modes and paper sizes | `capabilities_failed` |

The overall result is `success` only when all tests pass.

**Section sources**
- [views.py:172-229](file://backend/apps/printing/views.py#L172-L229)

### Print Job Listing and Sync Endpoint

`PrintJobViewSet` supports:

- **GET** — paginated list of print jobs, optionally filtered by `order=<id>`.
- **POST** — triggers a status sync, optionally scoped to an order.

| Parameter | Type | Description |
|---|---|---|
| `order` | Integer query parameter | Filter jobs by order ID. Invalid values return HTTP 400. Missing order returns HTTP 404 on sync. |

The serializer includes computed fields such as `status_display`, `is_printer_cancelled`, and `pages_label`.

**Section sources**
- [views.py:231-267](file://backend/apps/printing/views.py#L231-L267)
- [serializers.py:1-43](file://backend/apps/printing/serializers.py#L1-L43)

### Print Job Submission Workflow

Submission begins with `submit_order_to_printer`, which prepares printable files, computes segments, creates `PrintJob` rows, dispatches Celery tasks, and emits audit events. Mixed Auto-mode PDFs are split into contiguous mono/color segments because Epson applies `colorMode` per job.

Key behaviors:

- Maximum of 24 Epson jobs per order.
- Artifacts are snapshotted before remote calls.
- Stale or missing artifacts raise bounded errors.
- Jobs are enqueued after transaction commit unless eager mode is enabled.
- Submissions are logged with outcome, attempt counts, and job IDs.

```mermaid
flowchart TD
Start(["Submit order to printer"]) --> Prepare["Prepare order for print"]
Prepare --> Segment["Compute print segments"]
Segment --> LimitCheck{"Within 24-job limit?"}
LimitCheck --> |No| FailSegment["Mark segment failed with limit error"]
LimitCheck --> |Yes| CreateJobs["Create PrintJob rows"]
CreateJobs --> Dispatch["Dispatch Celery tasks"]
Dispatch --> Log["Log submission outcome"]
Log --> End(["Return job list"])
FailSegment --> Log
```

**Diagram sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)

### Print Job Processing and Retry

`process_print_job` advances a job through its stages: creating the remote job, uploading the file, executing it, polling status, reconciling, and finalizing. Retries use exponential backoff with jitter and respect `EPSON_MAX_STAGE_ATTEMPTS`.

Transient failures include:

- Network timeouts.
- Connection errors.
- Epson rate limits.
- Server errors.
- Known transient codes such as `printer_lock_timeout` and `job_not_found`.

Non-transient failures mark the job as failed without further retry.

**Section sources**
- [services.py:79-134](file://backend/apps/printing/services.py#L79-L134)
- [services.py:767-794](file://backend/apps/printing/services.py#L767-L794)

### Epson Client Integration

`EpsonClient` wraps Epson Connect API v2 endpoints:

| Method | External Endpoint | Purpose |
|---|---|---|
| `get_authorization_url` | `auth/authorize` | Builds the device authorization URL. |
| `exchange_code` | `auth/token` | Exchanges authorization code for access and refresh tokens. |
| `get_device_token` | `auth/token` | Fetches and caches a device token. |
| `get_application_token` | `auth/token` | Fetches an application token via client credentials. |
| `get_device_info` | `/printing/devices/info` | Retrieves printer metadata. |
| `get_capabilities` | `/printing/capability/{printMode}` | Retrieves supported settings. |
| `create_job` | `/printing/jobs` | Creates a print job and returns job ID and upload URI. |
| `upload_file` | Upload URI with `File=1.<ext>` | Uploads binary content. |
| `execute_job` | `/printing/jobs/{jobId}/print` | Releases the job to the printer. |
| `cancel_job` | `/printing/jobs/{jobId}/cancel` | Cancels a remote job. |
| `get_job_status` | `/printing/jobs/{jobId}` | Polls job lifecycle status. |

The client validates upload content by magic bytes, transcodes unsupported images to JPEG, and normalizes extension handling to match Epson Appendix G.

**Section sources**
- [epson.py:188-588](file://backend/apps/printing/epson.py#L188-L588)

### Epson Connect API Schemas

The OpenAPI specification defines shared schemas used across authentication, device, printing, scheduled printing, and scanning operations.

| Schema | Type | Description |
|---|---|---|
| `jobId` | String | Printing job identifier. |
| `scheduleJobId` | String | Scheduled print job identifier. |
| `destinationId` | String | Scan destination identifier. |
| `jobName` | String | Human-readable job name (1–256 characters). |
| `aliasName` | String | Panel display name (1–20 characters). |
| `destination` | String | Destination string (4–544 characters). |
| `notification` | Boolean | Enable or disable print status notifications. |
| `error` | Object | Error object containing an error string. |
| `type` | Enum | Scan destination type: `url` or `mail`. |
| `printDateTime` | String | Scheduled print date and time in UTC. |
| `paperSize` | Enum | Supported paper size. |
| `paperType` | Enum | Supported paper type. |
| `paperSource` | Enum | Paper feed source. |
| `printQuality` | Enum | Print quality level. |
| `doubleSided` | Enum | Duplex setting. |
| `colorMode` | Enum | Color or monochrome mode. |
| `status` | Enum | Job status enum. |
| `printMode` | Enum | `document` or `photo`. |
| `printType` | Enum | `ImmediatePrint` or `SchedulePrint`. |
| `borderless` | Boolean | Edgeless printing flag. |
| `reverseOrder` | Boolean | Reverse page order flag. |
| `copies` | Integer | Number of copies (1–99). |
| `collate` | Boolean | Collated printing flag. |
| `uploadFile` | Object | Binary file upload payload. |

**Section sources**
- [openapi.spec:45-228](file://openapi.spec#L45-L228)

### Authentication Schemes

The specification defines three security schemes:

| Scheme | Type | Usage |
|---|---|---|
| `deviceToken` | OAuth2 authorization code | Device-specific Bearer token. |
| `applicationToken` | OAuth2 client credentials | Non-device API Bearer token. |
| `apiKey` | API key header | `x-api-key` header. |

**Section sources**
- [openapi.spec:22-44](file://openapi.spec#L22-L44)

### Common Error Responses

| Error | Status | Meaning |
|---|---|---|
| `invalid_resource` | 400 | Invalid resource content. |
| `not_supported` | 400 | Printing or scanning not supported. |
| `unauthorized` | 401 | Invalid device or application token. |
| `internal_server_error` | 500 | Unexpected server error. |
| `not_registered` | None | Device not registered with Epson Connect. |
| `device_not_found` | JSON | Specified device not found. |
| `job_not_found` | JSON | Specified print job not found. |
| `job_limit_exceeded` | JSON | Too many waiting print jobs. |
| `invalid_print_data` | JSON | Uploaded file is incorrect. |
| `invalid_print_settings` | JSON | Device does not support requested settings. |
| `duplicate_alias_name` | JSON | Panel display name already in use. |
| `destination_limit_exceeded` | JSON | Too many scan destinations. |

**Section sources**
- [openapi.spec:72-471](file://openapi.spec#L72-L471)

## Dependency Analysis

The printing module depends on several internal and external systems.

```mermaid
graph LR
views["views.py"] --> models["models.py"]
views --> serializers["serializers.py"]
views --> services["services.py"]
views --> epson["epson.py"]
services --> models
services --> epson
services --> tasks["tasks.py"]
tasks --> services
epson --> openapi["openapi.spec"]
settings["settings.py"] --> views
entrypoint["entrypoint.sh"] --> settings
```

**Diagram sources**
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)
- [settings.py:40-70](file://backend/print_service/settings.py#L40-L70)
- [entrypoint.sh:1-45](file://backend/entrypoint.sh#L1-L45)

### Internal Dependencies

| Dependency | Direction | Notes |
|---|---|---|
| `apps.orders.models.Order` | `services.py`, `models.py` | Print jobs belong to orders. |
| `apps.common.pagination.paginate` | `views.py` | Paginates print job lists. |
| `apps.pricing.views.IsShopAdmin`, `IsShopStaff` | `views.py` | Enforces admin and staff permissions. |
| `apps.activitylog.services.log_activity` | `services.py` | Logs print submissions. |
| `apps.common.metrics.increment_counter` | `services.py` | Emits failure metrics. |
| `apps.common.observability.emit_event` | `services.py`, `tasks.py` | Emits printer lifecycle events. |

### External Dependencies

| Dependency | Direction | Notes |
|---|---|---|
| Epson Connect API v2 | `epson.py` | Authentication, capabilities, jobs, upload, status. |
| Celery | `tasks.py`, `services.py` | Durable background processing. |
| Django cache | `epson.py`, `views.py` | Token caching and coordination locks. |
| PostgreSQL or SQLite | `models.py` | Persistent job state and credentials. |

**Section sources**
- [settings.py:40-70](file://backend/print_service/settings.py#L40-L70)

## Performance Considerations

The printing subsystem uses several performance-oriented patterns:

- **Cached capabilities** — printer capabilities are cached per mock mode and print mode.
- **Token caching** — device and application tokens are cached with reduced TTL to avoid last-second expiration.
- **Lease-based concurrency** — jobs claim ownership with a lease token and expiry to prevent duplicate processing.
- **Exponential retry backoff** — transient failures retry with jitter and bounded attempts.
- **Transaction-safe dispatch** — jobs are enqueued after commit unless eager mode is enabled.
- **Bounded error messages** — provider errors are sanitized to avoid leaking sensitive data.
- **Selective polling** — terminal statuses skip polling to reduce network load.

Recommended operational tuning:

| Setting | Effect |
|---|---|
| `EPSON_CAPABILITIES_CACHE_SECONDS` | Controls capability cache lifetime. |
| `EPSON_RETRY_BASE_SECONDS` | Base retry delay. |
| `EPSON_RETRY_MAX_SECONDS` | Maximum retry delay. |
| `EPSON_MAX_STAGE_ATTEMPTS` | Maximum stage retry attempts. |
| `EPSON_JOB_LEASE_SECONDS` | Job lease duration. |
| `EPSON_UPLOAD_TIMEOUT_SECONDS` | Upload timeout. |
| `CELERY_TASK_ALWAYS_EAGER` | Enables inline processing for tests. |

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Epson Authorization Issues

If the authorization URL endpoint returns a credentials rejection error, verify:

- `EPSON_CLIENT_ID`
- `EPSON_CLIENT_SECRET`
- `EPSON_API_KEY`
- Redirect URI registration in the Epson developer portal.

The preflight call intentionally talks to the real auth server even when mock mode is enabled, so credential problems surface early.

**Section sources**
- [views.py:94-123](file://backend/apps/printing/views.py#L94-L123)

### Device Not Connected

When `get_device_token` has no refresh token, it raises a descriptive error instructing the operator to complete the authorization flow or enable mock mode.

**Section sources**
- [epson.py:284-314](file://backend/apps/printing/epson.py#L284-L314)

### File Upload Failures

Upload failures commonly occur when:

- The payload is empty.
- The magic bytes do not match the claimed extension.
- The format is not PDF, JPG, PNG, or a supported transcoded image.
- The `File` query parameter is malformed.

The client sniffs magic bytes, normalizes extensions, and transcodes unsupported images to JPEG when possible.

**Section sources**
- [epson.py:443-540](file://backend/apps/printing/epson.py#L443-L540)

### Print Job Retries

Transient printer errors schedule retries with exponential backoff. Exhausted retries mark the job failed and emit a `printer.job_failed` event.

**Section sources**
- [services.py:79-134](file://backend/apps/printing/services.py#L79-L134)
- [services.py:767-794](file://backend/apps/printing/services.py#L767-L794)

### Health Checks

Use the following commands to verify the backend and frontend:

```bash
curl http://127.0.0.1:8000/api/printing/capabilities/
curl http://localhost:5173
```

**Section sources**
- [SETUP.md:718-726](file://SETUP.md#L718-L726)

### Production Deployment Checklist

Production deployments should configure:

- A strong `SECRET_KEY`.
- `DEBUG=False`.
- Proper `ALLOWED_HOSTS`.
- CORS origins.
- PostgreSQL instead of SQLite.
- Email backend.
- HTTPS.
- Real Epson credentials with `EPSON_MOCK_MODE=False`.
- Secure secret storage for encryption keys.
- Offsite backups with verification.

**Section sources**
- [SETUP.md:617-686](file://SETUP.md#L617-L686)

## Conclusion

The Printing API provides a robust administrative interface for Epson Connect integration. It separates HTTP routing, durable workflow logic, and external API interaction while enforcing secure credential storage, bounded error reporting, and resilient retry behavior. The design supports mixed-color PDFs, copy and duplex handling, staged retries, lease-based concurrency, and comprehensive audit logging.

For reliable operation:

- Complete the Epson device authorization flow before submitting jobs.
- Use the test connection endpoint to validate credentials.
- Monitor print job status through the admin listing and sync endpoints.
- Treat transient printer errors as retriable and terminal errors as actionable.
- Keep retry, lease, and cache settings aligned with deployment capacity.

[No sources needed since this section summarizes without analyzing specific files]