# Device Management

<cite>
**Referenced Files in This Document**
- [openapi.spec](file://openapi.spec)
- [urls.py](file://backend/apps/printing/urls.py)
- [views.py](file://backend/apps/printing/views.py)
- [epson.py](file://backend/apps/printing/epson.py)
- [models.py](file://backend/apps/printing/models.py)
- [services.py](file://backend/apps/printing/services.py)
- [EpsonCallbackPage.tsx](file://frontend/src/pages/EpsonCallbackPage.tsx)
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
This document provides comprehensive API documentation for Epson printer device management endpoints exposed by the printing service. It covers:

- Device registration and authorization flow with Epson Connect API v2
- Device capability discovery
- Connection testing
- Request/response schemas for device setup, authentication URL generation, code exchange, and status monitoring
- A complete device onboarding workflow from initial registration to operational status
- Error handling for failed authorizations, network issues, and device compatibility problems

The implementation is a Django application that wraps Epson Connect API v2, manages OAuth device tokens, and exposes admin endpoints for connecting printers, discovering capabilities, and validating connectivity.

## Project Structure
The relevant backend module is `apps.printing`. It contains:

- Views exposing REST endpoints for device management
- An Epson client wrapper implementing Epson Connect API v2 calls
- Models storing credentials and print jobs
- Services orchestrating job submission and lifecycle
- Frontend callback page completing the OAuth flow

```mermaid
graph TB
subgraph "Frontend"
CB["EpsonCallbackPage.tsx"]
end
subgraph "Django Backend"
VIEWS["views.py<br/>REST endpoints"]
EPSON["epson.py<br/>EpsonClient"]
MODELS["models.py<br/>EpsonCredential / PrintJob"]
SERVICES["services.py<br/>job orchestration"]
URLS["urls.py<br/>route definitions"]
end
subgraph "External"
AUTH["Epson Auth Server<br/>/auth/token"]
API["Epson API v2<br/>/printing/*"]
end
CB --> |POST /admin/epson/exchange-code/| VIEWS
VIEWS --> |OAuth + token ops| EPSON
EPSON --> |GET/POST| API
EPSON --> |POST| AUTH
VIEWS --> MODELS
SERVICES --> EPSON
URLS --> VIEWS
```

**Diagram sources**
- [urls.py:1-21](file://backend/apps/printing/urls.py#L1-L21)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [epson.py:188-633](file://backend/apps/printing/epson.py#L188-L633)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [EpsonCallbackPage.tsx:1-130](file://frontend/src/pages/EpsonCallbackPage.tsx#L1-L130)

**Section sources**
- [urls.py:1-21](file://backend/apps/printing/urls.py#L1-L21)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [epson.py:188-633](file://backend/apps/printing/epson.py#L188-L633)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)
- [EpsonCallbackPage.tsx:1-130](file://frontend/src/pages/EpsonCallbackPage.tsx#L1-L130)

## Core Components
- EpsonClient: HTTP wrapper around Epson Connect API v2, handles OAuth device/application tokens, device info, capabilities, job creation/upload/execution/status/cancel.
- EpsonCredential: Singleton model holding the rotating refresh token and pending authorization state.
- Admin views: Endpoints for capabilities, device info, status, auth URL generation, code exchange, connection test, and print job listing/sync.
- Services: Orchestrate order-to-printer submission, segmentation, retries, and status aggregation.

Key responsibilities:
- Authorization flow: generate authorization URL, exchange code, persist refresh token.
- Capability discovery: GET capabilities per print mode; cached for performance.
- Connection testing: validate application token, device token, device info, and capabilities.
- Job lifecycle: create job, upload file, execute, poll status, cancel.

**Section sources**
- [epson.py:188-633](file://backend/apps/printing/epson.py#L188-L633)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)

## Architecture Overview
The device management architecture integrates three layers:

- Frontend: Admin UI initiates the Epson authorization flow and completes it via a callback page.
- Backend: Django REST endpoints coordinate the flow, call Epson APIs through EpsonClient, and persist credentials/jobs.
- External: Epson Connect API v2 and its OAuth server provide device tokens, device metadata, capabilities, and job operations.

```mermaid
sequenceDiagram
participant Admin as "Admin Browser"
participant FE as "EpsonCallbackPage.tsx"
participant BE as "views.py"
participant EC as "epson.py (EpsonClient)"
participant EA as "Epson Auth (/auth/token)"
participant EAPI as "Epson API v2 (/printing/*)"
Admin->>BE : GET /admin/epson/auth-url/
BE->>EC : get_authorization_url(state)
EC-->>BE : {authorization_url, redirect_uri, state}
BE-->>Admin : authorization_url
Admin->>EA : Open authorization_url (sign-in)
EA-->>FE : Redirect ?code=...&state=...
FE->>BE : POST /admin/epson/exchange-code/ {code, state}
BE->>EC : exchange_code(code)
EC->>EA : POST /auth/token (grant_type=authorization_code)
EA-->>EC : {access_token, refresh_token, expires_in}
EC-->>BE : tokens
BE->>EC : save_refresh_token(refresh_token)
BE-->>FE : success detail
Admin->>BE : POST /admin/epson/test-connection/
BE->>EC : get_application_token()
EC->>EA : POST /auth/token (client_credentials)
EA-->>EC : app token
BE->>EC : get_device_token()
EC->>EA : POST /auth/token (refresh_token or authorization_code)
EA-->>EC : device token
BE->>EC : get_device_info()
EC->>EAPI : GET /printing/devices/info
EAPI-->>EC : device info
BE->>EC : get_capabilities("document")
EC->>EAPI : GET /printing/capability/document
EAPI-->>EC : capabilities
BE-->>Admin : overall success/failure
```

**Diagram sources**
- [views.py:94-228](file://backend/apps/printing/views.py#L94-L228)
- [epson.py:224-378](file://backend/apps/printing/epson.py#L224-L378)
- [EpsonCallbackPage.tsx:21-42](file://frontend/src/pages/EpsonCallbackPage.tsx#L21-L42)

## Detailed Component Analysis

### Device Registration and Authorization Flow
Endpoints:
- GET /admin/epson/auth-url/
- POST /admin/epson/exchange-code/
- GET /admin/epson/status/

Behavior:
- Generate an authorization URL using Epson’s OAuth authorize endpoint with scope=device.
- Store a CSRF-like pending state to validate the callback.
- Exchange the returned code for access and refresh tokens; persist the refresh token.
- Status endpoint reports mock_mode, client configuration, redirect URI, device_connected, and refresh_token_source.

Request/response schemas:
- GET /admin/epson/auth-url/
  - Response: { authorization_url: string, redirect_uri: string, state: string }
  - Errors: 400 if EPSON_CLIENT_ID/EPSON_CLIENT_SECRET not configured; 400 with code epson_credentials_rejected if application-token preflight fails.
- POST /admin/epson/exchange-code/
  - Request: { code: string, state: string }
  - Response: { detail: string }
  - Errors: 400 if code missing; 400 if state mismatch; 400 with code epson_authorization_failed if exchange fails; 400 if no refresh_token returned.
- GET /admin/epson/status/
  - Response: { mock_mode: boolean, client_configured: boolean, redirect_uri: string, device_connected: boolean, refresh_token_source: string }

```mermaid
flowchart TD
Start(["Start"]) --> CheckConfig{"EPSON_CLIENT_ID/SECRET set?"}
CheckConfig --> |No| ErrConfig["400: credentials not configured"]
CheckConfig --> |Yes| Preflight["Preflight: get_application_token(force_refresh=True)"]
Preflight --> PreflightOK{"Success?"}
PreflightOK --> |No| ErrCreds["400: epson_credentials_rejected"]
PreflightOK --> |Yes| GenState["Generate state, store pending_state"]
GenState --> ReturnURL["Return authorization_url, redirect_uri, state"]
ReturnURL --> UserAuth["User signs in at Epson"]
UserAuth --> Callback["Redirect to /epson/callback?code&state"]
Callback --> Exchange["POST /admin/epson/exchange-code/"]
Exchange --> ExchangeOK{"Exchange success?"}
ExchangeOK --> |No| ErrAuth["400: epson_authorization_failed"]
ExchangeOK --> |Yes| SaveToken["save_refresh_token(refresh_token)"]
SaveToken --> Done(["Device connected"])
```

**Diagram sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:224-263](file://backend/apps/printing/epson.py#L224-L263)

**Section sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:224-263](file://backend/apps/printing/epson.py#L224-L263)
- [models.py:106-133](file://backend/apps/printing/models.py#L106-L133)
- [EpsonCallbackPage.tsx:14-42](file://frontend/src/pages/EpsonCallbackPage.tsx#L14-L42)
- [SETUP.md:381-411](file://SETUP.md#L381-L411)

### Device Capability Discovery
Endpoint:
- GET /printing/capabilities/?print_mode={document|photo}

Behavior:
- Returns capabilities for the requested print mode.
- Uses EpsonClient.get_capabilities(print_mode).
- Caches results keyed by mock/live and print mode.

Request/response schema:
- Query parameter: print_mode (default "document")
- Response: { printMode: string, colorModes: string[], resolutions: number[], paperSizes: [{ paperSize: string, paperTypes: [...] }] }
- Errors: 503 with code printer_unavailable if Epson lookup fails.

```mermaid
flowchart TD
Req(["GET /printing/capabilities/?print_mode=..."]) --> CacheCheck["Read cache key"]
CacheCheck --> Hit{"Cache hit?"}
Hit --> |Yes| ReturnCached["Return cached payload"]
Hit --> |No| CallEpson["EpsonClient.get_capabilities(print_mode)"]
CallEpson --> Ok{"Success?"}
Ok --> |No| Err503["503: printer_unavailable"]
Ok --> |Yes| SetCache["Set cache with TTL"]
SetCache --> ReturnFresh["Return fresh payload"]
```

**Diagram sources**
- [views.py:21-60](file://backend/apps/printing/views.py#L21-L60)
- [epson.py:418-422](file://backend/apps/printing/epson.py#L418-L422)

**Section sources**
- [views.py:21-60](file://backend/apps/printing/views.py#L21-L60)
- [epson.py:418-422](file://backend/apps/printing/epson.py#L418-L422)

### Connection Testing
Endpoint:
- POST /admin/epson/test-connection/

Behavior:
- Validates application token, device token, device info, and capabilities.
- Supports optional mock_mode toggle (blocked in production).
- Aggregates results into tests.{application_token, device_token, device_info, capabilities} and overall success/failure.

Request/response schema:
- Request body: { mock_mode?: boolean }
- Response: { mock_mode: boolean, tests: { application_token: {status}, device_token: {status}, device_info: {status, data?}, capabilities: {status, color_modes?, paper_sizes?} }, overall: "success"|"failed" }
- Errors: 403 with code mock_unavailable when requesting mock_mode in production.

```mermaid
sequenceDiagram
participant Admin as "Admin"
participant View as "EpsonTestConnectionView"
participant Client as "EpsonClient"
participant Auth as "Epson Auth"
participant API as "Epson API v2"
Admin->>View : POST /admin/epson/test-connection/ {mock_mode?}
View->>Client : get_application_token(force_refresh=True)
Client->>Auth : POST /auth/token (client_credentials)
Auth-->>Client : app token
View->>Client : get_device_token()
Client->>Auth : POST /auth/token (refresh_token or authorization_code)
Auth-->>Client : device token
View->>Client : get_device_info()
Client->>API : GET /printing/devices/info
API-->>Client : device info
View->>Client : get_capabilities("document")
Client->>API : GET /printing/capability/document
API-->>Client : capabilities
View-->>Admin : aggregated result
```

**Diagram sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [epson.py:355-422](file://backend/apps/printing/epson.py#L355-L422)

**Section sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [epson.py:355-422](file://backend/apps/printing/epson.py#L355-L422)

### Device Information
Endpoint:
- GET /admin/printer/

Behavior:
- Returns device information via EpsonClient.get_device_info().
- Errors are surfaced as 503 with code printer_unavailable.

Request/response schema:
- Response: { productName: string, serialNumber: string, multiByteDisplay: boolean, connected?: boolean }
- Errors: 503 with code printer_unavailable.

**Section sources**
- [views.py:62-75](file://backend/apps/printing/views.py#L62-L75)
- [epson.py:408-416](file://backend/apps/printing/epson.py#L408-L416)

### Print Jobs Listing and Sync
Endpoints:
- GET /admin/print-jobs/
- POST /admin/print-jobs/

Behavior:
- Lists print jobs with pagination; supports filtering by order ID.
- Triggers a status sync across jobs (optionally scoped to an order).

Request/response schema:
- GET /admin/print-jobs/?order=<id>
  - Response: paginated list of print jobs
- POST /admin/print-jobs/?order=<id>
  - Response: { detail: "Print job statuses synced." }
  - Errors: 400 if order is not numeric; 404 if order not found.

**Section sources**
- [views.py:231-267](file://backend/apps/printing/views.py#L231-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)

## Dependency Analysis
The following diagram shows how components depend on each other during device management:

```mermaid
classDiagram
class EpsonClient {
+get_authorization_url(state)
+exchange_code(code)
+get_device_token(force_refresh)
+get_application_token(force_refresh)
+get_device_info()
+get_capabilities(print_mode)
+upload_file(upload_uri, file_name, content)
+execute_job(job_id)
+cancel_job(job_id)
+get_job_status(job_id)
}
class EpsonCredential {
+refresh_token
+pending_state
+updated_at
+load()
}
class PrintJob {
+order
+epson_job_id
+stage
+status
+error_message
}
class Views {
+CapabilitiesView
+DeviceInfoView
+EpsonStatusView
+EpsonAuthUrlView
+EpsonExchangeCodeView
+EpsonTestConnectionView
+PrintJobViewSet
}
class Services {
+submit_order_to_printer()
+resubmit_print_jobs()
+sync_print_jobs()
}
Views --> EpsonClient : "uses"
EpsonClient --> EpsonCredential : "reads/writes"
Services --> EpsonClient : "uses"
PrintJob --> EpsonClient : "lifecycle via services"
```

**Diagram sources**
- [epson.py:188-633](file://backend/apps/printing/epson.py#L188-L633)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)

**Section sources**
- [epson.py:188-633](file://backend/apps/printing/epson.py#L188-L633)
- [models.py:10-133](file://backend/apps/printing/models.py#L10-L133)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-503](file://backend/apps/printing/services.py#L404-L503)

## Performance Considerations
- Capabilities caching: The capabilities endpoint caches responses keyed by mock/live and print mode, with a configurable TTL. Cache read/write failures are logged but do not break the public endpoint.
- Token caching: Device and application tokens are cached with short timeouts and serialized refreshes using distributed locks to avoid concurrent redemption storms.
- Upload timeout: File uploads use a longer timeout to accommodate large payloads.
- Retry strategy: Services implement exponential backoff with jitter for transient printer errors.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:

- Credentials rejected during authorization URL generation:
  - Symptom: 400 with code epson_credentials_rejected.
  - Cause: Invalid or rotated EPSON_CLIENT_ID/EPSON_CLIENT_SECRET or EPSON_API_KEY.
  - Resolution: Verify credentials in the Epson developer portal and update backend configuration.

- Authorization code exchange failure:
  - Symptom: 400 with code epson_authorization_failed or no refresh_token returned.
  - Cause: Code expired, invalid, or mismatched state; Epson account has no registered printer.
  - Resolution: Restart the flow; ensure the printer is registered in Epson Connect.

- Mock mode unavailable in production:
  - Symptom: 403 with code mock_unavailable.
  - Cause: Requested mock_mode in production.
  - Resolution: Remove mock_mode or run in non-production environment.

- Printer temporarily unreachable:
  - Symptom: 503 with code printer_unavailable or transient error codes.
  - Cause: Network issues or Epson API downtime.
  - Resolution: Retry after delay; check network connectivity and Epson service status.

- Device not connected:
  - Symptom: EpsonError indicating no device refresh token.
  - Cause: Authorization flow not completed.
  - Resolution: Complete the device authorization flow in Admin -> API Settings.

- File format incompatibility:
  - Symptom: invalid_print_data or invalid_print_settings.
  - Cause: Unsupported file type or settings not supported by the device.
  - Resolution: Convert to PDF/JPG/PNG and adjust print settings according to capabilities.

**Section sources**
- [views.py:94-228](file://backend/apps/printing/views.py#L94-L228)
- [epson.py:172-185](file://backend/apps/printing/epson.py#L172-L185)
- [epson.py:316-378](file://backend/apps/printing/epson.py#L316-L378)
- [epson.py:490-540](file://backend/apps/printing/epson.py#L490-L540)
- [services.py:79-127](file://backend/apps/printing/services.py#L79-L127)

## Conclusion
The device management subsystem provides a robust, secure, and user-friendly way to connect Epson printers via Epson Connect API v2. It implements the full OAuth device authorization flow, capability discovery, connection validation, and resilient job lifecycle management. With clear error codes, caching, and retry strategies, it ensures reliable operation in both development and production environments.

[No sources needed since this section summarizes without analyzing specific files]