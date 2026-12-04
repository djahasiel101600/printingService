# Printing API Endpoints

<cite>
**Referenced Files in This Document**
- [urls.py](file://backend/apps/printing/urls.py)
- [views.py](file://backend/apps/printing/views.py)
- [models.py](file://backend/apps/printing/models.py)
- [serializers.py](file://backend/apps/printing/serializers.py)
- [services.py](file://backend/apps/printing/services.py)
- [epson.py](file://backend/apps/printing/epson.py)
- [openapi.spec](file://openapi.spec)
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
This document describes the printing-related HTTP endpoints exposed by the backend, how they integrate with Epson Connect API v2, and how clients should authenticate, register devices, submit print jobs, and query job status. It also documents validation rules, error codes, retry behavior, and client integration patterns.

The backend exposes:
- Public capability discovery for guided order forms.
- Admin-only device registration and connection testing.
- Admin/staff job listing and manual sync.
- Internal services that create, upload, execute, poll, and cancel Epson print jobs.

Epson Connect API v2 is documented in `openapi.spec`. The backend’s `EpsonClient` implements those calls, including device/application token handling, capabilities, job creation, file upload to `uploadUri`, execution, cancellation, and status polling.

## Project Structure
The printing feature lives under `backend/apps/printing`:
- `urls.py` registers REST endpoints.
- `views.py` implements request handlers and permission checks.
- `models.py` defines persistent job state and credential storage.
- `serializers.py` define response payloads for job listings.
- `services.py` implement the end-to-end print lifecycle (segmentation, submission, retries, cancellation, reconciliation).
- `epson.py` wraps Epson Connect API v2 and provides a mock mode for development/testing.

```mermaid
graph TB
Client["Client / Admin UI"] --> URLS["Django URLs<br/>printing/* and admin/*"]
URLS --> VIEWS["Views<br/>Capabilities, Device Info,<br/>Auth Flow, Test, Job List/Sync"]
VIEWS --> SERVICES["Services<br/>submit_order_to_printer,<br/>resubmit_print_jobs,<br/>sync_print_jobs"]
SERVICES --> MODELS["Models<br/>PrintJob, EpsonCredential"]
VIEWS --> MODELS
SERVICES --> EPSON["EpsonClient<br/>tokens, capabilities,<br/>jobs, upload, status"]
EPSON --> OPENAPI["Epson Connect API v2<br/>openapi.spec"]
```

**Diagram sources**
- [urls.py:1-21](file://backend/apps/printing/urls.py#L1-L21)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [openapi.spec:1-472](file://openapi.spec#L1-L472)

**Section sources**
- [urls.py:1-21](file://backend/apps/printing/urls.py#L1-L21)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [serializers.py:1-43](file://backend/apps/printing/serializers.py#L1-L43)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [openapi.spec:1-472](file://openapi.spec#L1-L472)

## Core Components
- Capabilities endpoint returns supported paper sizes, types, qualities, color modes, and duplex options per print mode.
- Device info endpoint returns printer product name, serial number, and panel display support.
- Epson authorization flow endpoints generate an OAuth authorization URL and exchange the returned code for a refresh token stored securely.
- Connection test endpoint validates application token, device token, device info, and capabilities.
- Print job list endpoint paginates jobs and supports filtering by order; POST triggers a status sync.
- Services handle segmentation, artifact checksums, retries, leases, cancellation, and aggregation into order status.

**Section sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)

## Architecture Overview
The system integrates three layers:
- API layer: Django views expose REST endpoints with permissions.
- Service layer: Business logic segments files, prepares artifacts, submits to Epson, polls status, handles retries and cancellations.
- Provider layer: Epson Connect API v2 via `EpsonClient`, with caching, locking, and mock mode.

```mermaid
sequenceDiagram
participant Admin as "Admin Client"
participant API as "Django Views"
participant Svc as "Printing Services"
participant DB as "Database"
participant EP as "EpsonClient"
participant EAPI as "Epson Connect API v2"
Admin->>API : GET /api/printing/capabilities/?print_mode=document
API->>EP : get_capabilities("document")
EP->>EAPI : GET /printing/capability/document
EAPI-->>EP : capabilities payload
EP-->>API : capabilities
API-->>Admin : {printMode, ...}
Admin->>API : GET /api/admin/epson/auth-url/
API->>EP : get_authorization_url(state)
EP-->>API : authorization_url, redirect_uri, state
API-->>Admin : {authorization_url, redirect_uri, state}
Admin->>API : POST /api/admin/epson/exchange-code/ {code, state}
API->>EP : exchange_code(code)
EP->>EAPI : POST /auth/token (grant_type=authorization_code)
EAPI-->>EP : access_token, refresh_token
EP->>DB : save_refresh_token(refresh_token)
API-->>Admin : success
Admin->>API : POST /api/admin/print-jobs/?order=<id>
API->>Svc : sync_print_jobs(order)
Svc->>EP : get_job_status(job_id) x N
EP->>EAPI : GET /printing/jobs/{jobId}
EAPI-->>EP : status
EP-->>Svc : status
Svc->>DB : update PrintJob rows
API-->>Admin : {detail : "Print job statuses synced."}
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [epson.py:224-378](file://backend/apps/printing/epson.py#L224-L378)
- [epson.py:408-589](file://backend/apps/printing/epson.py#L408-L589)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [openapi.spec:473-767](file://openapi.spec#L473-L767)

## Detailed Component Analysis

### Capabilities Endpoint
- Method: GET
- Path: `/api/printing/capabilities/`
- Query parameters:
  - `print_mode`: `document` or `photo`; defaults to `document` if invalid.
- Authentication: None required.
- Response schema:
  - `printMode`: string (`document` | `photo`)
  - Capability object from Epson: includes `colorModes`, `paperSizes`, `resolutions`, etc.
- Error responses:
  - `503` with `{ detail, code: "printer_unavailable" }` when Epson is unreachable.

Validation and behavior:
- Invalid `print_mode` is normalized to `document`.
- Results are cached per environment (mock/live) and print mode. Cache failures do not break the endpoint.

Example response shape:
```json
{
  "printMode": "document",
  "colorModes": ["color", "mono"],
  "paperSizes": [
    {
      "paperSize": "ps_a4",
      "paperTypes": [
        {
          "paperType": "pt_plainpaper",
          "borderless": false,
          "paperSources": ["auto", "front1", "front2"],
          "printQualities": ["draft", "normal", "high"],
          "doubleSided": true
        }
      ]
    }
  ],
  "resolutions": [300, 600]
}
```

**Section sources**
- [views.py:21-59](file://backend/apps/printing/views.py#L21-L59)
- [epson.py:418-422](file://backend/apps/printing/epson.py#L418-L422)
- [openapi.spec:97-170](file://openapi.spec#L97-L170)

### Device Information Endpoint
- Method: GET
- Path: `/api/admin/printer/`
- Authentication: Required. Must be authenticated and have shop admin role.
- Response schema:
  - `productName`: string
  - `serialNumber`: string
  - `multiByteDisplay`: boolean
- Error responses:
  - `503` with `{ detail, code: "printer_unavailable" }` on failure.

**Section sources**
- [views.py:62-74](file://backend/apps/printing/views.py#L62-L74)
- [epson.py:408-416](file://backend/apps/printing/epson.py#L408-L416)
- [openapi.spec:767-800](file://openapi.spec#L767-L800)

### Epson Authorization Flow Endpoints

#### Get Authorization URL
- Method: GET
- Path: `/api/admin/epson/auth-url/`
- Authentication: Required. Shop admin.
- Behavior:
  - Validates `EPSON_CLIENT_ID` and `EPSON_CLIENT_SECRET`.
  - Preflights application token against Epson auth server.
  - Stores a CSRF-safe `state` in credentials and returns the authorization URL, redirect URI, and state.
- Responses:
  - `200` with `{ authorization_url, redirect_uri, state }`.
  - `400` with `{ detail, code: "epson_credentials_rejected" }` if Epson rejects app credentials.
  - `400` with `{ detail }` if client ID/secret missing.

Example response:
```json
{
  "authorization_url": "https://auth.epsonconnect.com/auth/authorize?response_type=code&client_id=...&redirect_uri=...&scope=device&state=...",
  "redirect_uri": "https://your.frontend.example/epson/callback",
  "state": "urlsafe-state-token"
}
```

**Section sources**
- [views.py:94-132](file://backend/apps/printing/views.py#L94-L132)
- [epson.py:224-241](file://backend/apps/printing/epson.py#L224-L241)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

#### Exchange Authorization Code
- Method: POST
- Path: `/api/admin/epson/exchange-code/`
- Authentication: Required. Shop admin.
- Request body:
  - `code`: string (required)
  - `state`: string (must match pending state)
- Behavior:
  - Validates `state` against stored pending state.
  - Exchanges code for tokens; persists rotating refresh token.
- Responses:
  - `200` with `{ detail }` on success.
  - `400` with `{ detail }` if code/state invalid or refresh token missing.
  - `400` with `{ detail, code: "epson_authorization_failed" }` if Epson fails.

Example request:
```json
{
  "code": "authorization-code-from-epson",
  "state": "urlsafe-state-token"
}
```

**Section sources**
- [views.py:135-169](file://backend/apps/printing/views.py#L135-L169)
- [epson.py:243-263](file://backend/apps/printing/epson.py#L243-L263)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)

### Epson Connection Test Endpoint
- Method: POST
- Path: `/api/admin/epson/test-connection/`
- Authentication: Required. Shop admin.
- Request body (optional):
  - `mock_mode`: boolean; disallowed in production.
- Behavior:
  - Tests application token, device token, device info, and capabilities.
  - Returns per-test results and overall status.
- Responses:
  - `200` with `{ mock_mode, tests: {...}, overall: "success"|"failed" }`.
  - `403` with `{ detail, code: "mock_unavailable" }` in production when `mock_mode=true`.

Example response:
```json
{
  "mock_mode": false,
  "tests": {
    "application_token": {"status": "success"},
    "device_token": {"status": "success"},
    "device_info": {"status": "success", "data": {...}},
    "capabilities": {"status": "success", "color_modes": [...], "paper_sizes": [...]}
  },
  "overall": "success"
}
```

**Section sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [epson.py:316-378](file://backend/apps/printing/epson.py#L316-L378)

### Print Jobs Listing and Sync
- Methods:
  - GET `/api/admin/print-jobs/`
  - POST `/api/admin/print-jobs/`
- Authentication: Required. Authenticated user with shop staff role.
- GET parameters:
  - `order`: integer (optional); filters jobs by order ID.
- GET response:
  - Paginated list using shared pagination helper. Each item uses `PrintJobListSerializer`.
- POST behavior:
  - Optionally scoped by `?order=<id>`; returns `404` if order not found.
  - Triggers status sync across current run jobs.
- Responses:
  - `200` paginated list on GET.
  - `200` with `{ detail: "Print job statuses synced." }` on POST.
  - `400` with `{ detail: "Order must be a numeric ID." }` if `order` is not numeric.
  - `404` with `{ detail: "Order not found" }` on POST when order does not exist.

Example GET response (excerpt):
```json
{
  "count": 12,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "order": 42,
      "order_file": 7,
      "file_name": "report.pdf",
      "epson_job_id": "a1b2c3d4e5f6",
      "printer_name": "Epson Printer",
      "print_mode": "document",
      "status": "completed",
      "status_display": "Completed",
      "epson_status": "completed",
      "pages_printed": 5,
      "pages_snapshot": [1, 2, 3, 4, 5],
      "pages_label": "1-5",
      "print_settings_snapshot": {
        "paperSize": "ps_a4",
        "paperType": "pt_plainpaper",
        "borderless": false,
        "printQuality": "normal",
        "paperSource": "auto",
        "colorMode": "mono",
        "doubleSided": "none",
        "reverseOrder": false,
        "copies": 1,
        "collate": true
      },
      "run_id": "uuid-run-id",
      "segment_index": 1,
      "copy_index": 1,
      "segment_count": 1,
      "is_reprint": false,
      "is_printer_cancelled": false,
      "error_message": "",
      "last_error_code": "",
      "stage": "completed",
      "attempt_count": 0,
      "next_retry_at": null,
      "cancel_requested": false,
      "remote_status_at": "2024-01-01T12:00:00Z",
      "submitted_at": "2024-01-01T11:55:00Z",
      "completed_at": "2024-01-01T12:00:00Z",
      "created_at": "2024-01-01T11:50:00Z"
    }
  ]
}
```

**Section sources**
- [urls.py:13-21](file://backend/apps/printing/urls.py#L13-L21)
- [views.py:231-267](file://backend/apps/printing/views.py#L231-L267)
- [serializers.py:6-43](file://backend/apps/printing/serializers.py#L6-L43)

### Job Submission and Status Lifecycle
Job submission is not directly exposed as a public endpoint; it is triggered internally by order processing and can be manually re-triggered through admin flows. Key behaviors:
- Segmentation: Mixed Auto-mode PDFs are split into contiguous mono/color segments respecting duplex sheets.
- Artifact integrity: Before any remote call, the service verifies the artifact signature and checksum.
- Submission limits: Up to 24 Epson jobs per order; exceeding this marks the segment failed with `job_limit_exceeded`.
- Retries: Exponential backoff with jitter; transient errors are retried up to `EPSON_MAX_STAGE_ATTEMPTS`.
- Leases: Jobs are leased to workers; lease expiration prevents concurrent work.
- Cancellation: Orders canceled or rejected set `cancel_requested`; active jobs stop before release/upload.
- Aggregation: Order status reflects latest run; older active jobs delay readiness even after newer runs complete.

Common error codes surfaced to clients:
- `printer_unavailable`: Network or provider timeout/connection error.
- `printer_forbidden`: Epson rejected due to authentication/permissions.
- `printer_job_not_found`: Remote job not found.
- `printer_rate_limited`: Epson rate limit (HTTP 429).
- `stale_artifact` / `artifact_missing`: Print artifact changed or unavailable.
- `invalid_print_data` / `print_preparation_failed`: File format or preparation issue.
- `create_outcome_unknown`: Uncertain whether job was created; review queue before resubmitting.
- `printing_unavailable`: Queue temporarily unavailable; job remains queued.
- `job_limit_exceeded`: Too many jobs for the order.

Retry policy:
- Base delay from `EPSON_RETRY_BASE_SECONDS`, capped by `EPSON_RETRY_MAX_SECONDS`.
- Jitter added to avoid thundering herds.
- Transient errors include timeouts, connection errors, and specific Epson codes/statuses.

Cancellation flow:
- If order is canceled/rejected, active jobs set `cancel_requested`.
- Before release/upload, the service raises a cancellation exception and transitions the job accordingly.

**Section sources**
- [services.py:38-134](file://backend/apps/printing/services.py#L38-L134)
- [services.py:136-317](file://backend/apps/printing/services.py#L136-L317)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [services.py:505-555](file://backend/apps/printing/services.py#L505-L555)
- [services.py:579-657](file://backend/apps/printing/services.py#L579-L657)
- [services.py:659-794](file://backend/apps/printing/services.py#L659-L794)

### Epson Connect API v2 Integration
`EpsonClient` implements:
- Application token via client-credentials grant.
- Device token via refresh token or authorization code flow.
- Device info, capabilities, default settings.
- Job creation returning `jobId` and `uploadUri`.
- Binary upload to `uploadUri` with `File=1.<ext>` and explicit Content-Type.
- Execute job (`POST /printing/jobs/{jobId}/print`).
- Cancel job (`POST /printing/jobs/{jobId}/cancel`).
- Poll job status (`GET /printing/jobs/{jobId}`).

Upload constraints:
- Accepted extensions: `pdf`, `jpg`, `jpeg`, `png`.
- WebP/GIF may be transcoded to JPEG where possible; otherwise rejected with `invalid_print_data`.
- Content-Type must be one of the accepted types; requests without Content-Type receive a bodyless `400 Bad Request`.

Authentication:
- Every call uses Bearer device token plus optional `x-api-key`.
- Tokens are cached and rotated; 401 triggers a single forced refresh and retry.

Mock mode:
- When enabled, all calls use in-memory cache-backed simulation for full lifecycle testing without real credentials.

**Section sources**
- [epson.py:35-58](file://backend/apps/printing/epson.py#L35-L58)
- [epson.py:188-378](file://backend/apps/printing/epson.py#L188-L378)
- [epson.py:380-589](file://backend/apps/printing/epson.py#L380-L589)
- [openapi.spec:23-472](file://openapi.spec#L23-L472)

## Dependency Analysis
```mermaid
classDiagram
class CapabilitiesView {
+get(request) Response
}
class DeviceInfoView {
+get(request) Response
}
class EpsonStatusView {
+get(request) Response
}
class EpsonAuthUrlView {
+get(request) Response
}
class EpsonExchangeCodeView {
+post(request) Response
}
class EpsonTestConnectionView {
+post(request) Response
}
class PrintJobViewSet {
+get(request) Response
+post(request) Response
}
class EpsonClient {
+get_application_token(force_refresh) str
+get_device_token(force_refresh) str
+get_device_info() dict
+get_capabilities(print_mode) dict
+create_job(job_name, print_mode, print_settings) EpsonJobResult
+upload_file(upload_uri, file_name, content) void
+execute_job(job_id) void
+cancel_job(job_id) void
+get_job_status(job_id) EpsonJobStatus
}
class PrintJob {
+status
+stage
+epson_job_id
+run_id
+segment_index
+copy_index
+segment_count
+pages_snapshot
+output_pages_snapshot
+print_settings_snapshot
+artifact_signature
+artifact_checksum
}
class EpsonCredential {
+refresh_token
+pending_state
}
CapabilitiesView --> EpsonClient : "uses"
DeviceInfoView --> EpsonClient : "uses"
EpsonStatusView --> EpsonClient : "uses"
EpsonAuthUrlView --> EpsonClient : "uses"
EpsonExchangeCodeView --> EpsonClient : "uses"
EpsonTestConnectionView --> EpsonClient : "uses"
PrintJobViewSet --> PrintJob : "lists/syncs"
PrintJobViewSet --> EpsonClient : "indirect via services"
EpsonClient --> EpsonCredential : "reads/writes"
```

**Diagram sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

**Section sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)

## Performance Considerations
- Capabilities are cached per environment and print mode; cache read/write failures degrade gracefully.
- Epson tokens are cached with safe expiry margins; refresh locks prevent concurrent redemption storms.
- Uploads use explicit Content-Type and validated extensions to avoid provider rejections.
- Retry delays use exponential backoff with jitter; transient errors are retried up to configured attempts.
- Lease-based job claiming avoids duplicate work across workers.
- Order status aggregation waits for older active jobs to finish before marking orders ready.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Credentials rejected: Ensure `EPSON_CLIENT_ID`, `EPSON_CLIENT_SECRET`, and `EPSON_API_KEY` are correct in the Epson developer portal and backend configuration. Use the connection test endpoint to validate.
- Device not connected: Complete the authorization flow via the auth URL endpoint and exchange code endpoint; verify `state` matches.
- Printer unavailable: Network or provider outage; retries will occur automatically. Check logs for `printer_unavailable`.
- Rate limited: Epson returns 429; the service maps this to `printer_rate_limited` and schedules retries.
- Invalid print data: File format unsupported or mismatched extension; ensure PDF/JPG/PNG and let the client transcode if necessary.
- Stale artifact: The print file changed after job creation; reprint the order to regenerate artifacts.
- Job limit exceeded: Reduce copies or split the order to stay within 24 jobs per order.
- Mock mode unavailable: Production forbids forcing mock mode; remove `mock_mode=true` from the test connection request.

Error codes mapped by the service:
- `printer_unavailable`, `printer_forbidden`, `printer_job_not_found`, `printer_rate_limited`, `stale_artifact`, `artifact_missing`, `invalid_print_data`, `print_preparation_failed`, `create_outcome_unknown`, `printing_unavailable`, `job_limit_exceeded`.

**Section sources**
- [views.py:94-228](file://backend/apps/printing/views.py#L94-L228)
- [services.py:79-134](file://backend/apps/printing/services.py#L79-L134)
- [services.py:746-794](file://backend/apps/printing/services.py#L746-L794)
- [epson.py:172-185](file://backend/apps/printing/epson.py#L172-L185)

## Conclusion
The printing API provides robust device registration, capability discovery, and job lifecycle management integrated with Epson Connect API v2. Clients should:
- Use the capabilities endpoint to drive guided forms.
- Complete the Epson authorization flow using the provided endpoints.
- Trigger job submission through order processing or admin flows.
- Poll job status via the admin job list and manual sync endpoint.
- Handle error codes and retries according to the documented policies.

[No sources needed since this section summarizes without analyzing specific files]