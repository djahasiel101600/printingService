# Status Monitoring

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/printing/views.py)
- [urls.py](file://backend/apps/printing/urls.py)
- [models.py](file://backend/apps/printing/models.py)
- [serializers.py](file://backend/apps/printing/serializers.py)
- [services.py](file://backend/apps/printing/services.py)
- [tasks.py](file://backend/apps/printing/tasks.py)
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
This document provides comprehensive API documentation for print job and device status monitoring endpoints. It covers real-time status polling, job progress tracking, device health checks, response schemas, error codes, diagnostic information, webhook integration patterns, rate limiting considerations, and efficient polling strategies for production environments.

The backend exposes:
- Device capability and health endpoints
- Epson authentication and connection testing endpoints
- A paginated list endpoint to query print jobs and trigger status synchronization
- Background task orchestration for durable job lifecycle management and reconciliation

## Project Structure
The printing module is organized by responsibility:
- Views expose REST endpoints for capabilities, device info, Epson auth flow, connection tests, and print job listing/sync
- Models define the durable state machine for print jobs and credentials
- Serializers shape list responses
- Services implement the job lifecycle, retry logic, cancellation, aggregation, and polling
- Tasks wrap service calls as Celery tasks with scheduling hooks
- OpenAPI spec documents the external Epson Connect API contract used internally

```mermaid
graph TB
subgraph "HTTP Endpoints"
V1["CapabilitiesView"]
V2["DeviceInfoView"]
V3["EpsonStatusView"]
V4["EpsonAuthUrlView"]
V5["EpsonExchangeCodeView"]
V6["EpsonTestConnectionView"]
V7["PrintJobViewSet"]
end
subgraph "Services"
S1["submit_order_to_printer"]
S2["process_print_job"]
S3["poll_print_job"]
S4["cancel_print_job"]
S5["sync_print_jobs"]
S6["reconcile_print_jobs"]
end
subgraph "Tasks"
T1["process_print_job_task"]
T2["poll_print_job_task"]
T3["cancel_print_job_task"]
T4["sync_print_jobs_task"]
T5["reconcile_print_jobs_task"]
end
subgraph "External"
E1["Epson Connect API"]
end
V1 --> E1
V2 --> E1
V3 --> E1
V4 --> E1
V5 --> E1
V6 --> E1
V7 --> S5
S5 --> T1
S5 --> T2
S5 --> T3
S5 --> T4
S5 --> T5
T1 --> S2
T2 --> S3
T3 --> S4
S2 --> E1
S3 --> E1
S4 --> E1
```

**Diagram sources**
- [urls.py:13-21](file://backend/apps/printing/urls.py#L13-L21)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [services.py:404-1530](file://backend/apps/printing/services.py#L404-L1530)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)

**Section sources**
- [urls.py:1-22](file://backend/apps/printing/urls.py#L1-L22)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)

## Core Components
- CapabilitiesView: Returns printer capabilities per print mode, cached for performance.
- DeviceInfoView: Returns device information; returns a structured error when unavailable.
- EpsonStatusView: Reports mock mode, client configuration, redirect URI, and whether a device token exists.
- EpsonAuthUrlView: Starts the authorization-code flow and validates application credentials preflight.
- EpsonExchangeCodeView: Exchanges the authorization code and persists the refresh token.
- EpsonTestConnectionView: Runs a battery of connection tests (application token, device token, device info, capabilities).
- PrintJobViewSet: Lists print jobs with pagination and triggers a status sync scoped optionally by order.

Key behaviors:
- Robust error handling returns consistent JSON with detail and code fields.
- Caching reduces load on Epson APIs for capabilities.
- Admin-only endpoints protect sensitive operations.
- Job listing supports filtering by order ID.

**Section sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [urls.py:13-21](file://backend/apps/printing/urls.py#L13-L21)

## Architecture Overview
The system uses a durable state machine for print jobs. Jobs transition through stages such as created, creating, uploading, uploaded, executing, executed, polling, canceling, reconciling, completed, failed, and canceled. The backend orchestrates these transitions via background tasks that call the Epson Connect API and persist intermediate states. Aggregation maps job outcomes back to order statuses.

```mermaid
sequenceDiagram
participant Client as "Admin Client"
participant API as "PrintJobViewSet"
participant Service as "sync_print_jobs"
participant Task as "Celery Tasks"
participant Epson as "Epson Connect API"
Client->>API : GET /admin/print-jobs/?order=<id>
API-->>Client : Paginated job list
Client->>API : POST /admin/print-jobs/?order=<id>
API->>Service : sync_print_jobs(order)
Service->>Task : Enqueue process/poll/cancel tasks
Task->>Epson : Create/Upload/Execute/Status
Epson-->>Task : Job status updates
Task->>Service : Update job stage/status
Service-->>Task : Schedule next poll/process
Task-->>Client : Eventually reflected in GET list
```

**Diagram sources**
- [views.py:231-267](file://backend/apps/printing/views.py#L231-L267)
- [services.py:1411-1419](file://backend/apps/printing/services.py#L1411-L1419)
- [tasks.py:46-85](file://backend/apps/printing/tasks.py#L46-L85)

## Detailed Component Analysis

### Endpoint: GET /printing/capabilities/
Purpose:
- Return supported sizes, types, qualities per print mode.
- Cache results to reduce Epson API calls.

Request:
- Query parameter: `print_mode` (document | photo; defaults to document if invalid).

Response schema:
- `printMode`: string
- Additional capability fields returned from Epson client

Error behavior:
- If Epson lookup fails, return HTTP 503 with `{ "detail": "...", "code": "printer_unavailable" }`.

Rate limiting and caching:
- Results are cached using a key derived from mock/live mode and print mode.
- Cache timeout is configurable.

Best practices:
- Use this endpoint to drive UI options dynamically.
- Respect cache TTL; do not bypass cache unless necessary.

**Section sources**
- [views.py:21-60](file://backend/apps/printing/views.py#L21-L60)

### Endpoint: GET /admin/printer/
Purpose:
- Retrieve device information for the connected Epson printer.

Permissions:
- Requires authenticated admin user.

Response:
- Device info object from Epson client.

Error behavior:
- On failure, return HTTP 503 with `{ "detail": "...", "code": "printer_unavailable" }`.

**Section sources**
- [views.py:62-75](file://backend/apps/printing/views.py#L62-L75)

### Endpoint: GET /admin/epson/status/
Purpose:
- Report whether a real Epson device token is configured and whether a device is connected.

Response fields:
- `mock_mode`: boolean
- `client_configured`: boolean
- `redirect_uri`: string
- `device_connected`: boolean
- `refresh_token_source`: string ("database" | "environment" | "none")

Use cases:
- Drive UI toggles for setup flows.
- Validate environment configuration before starting the auth flow.

**Section sources**
- [views.py:77-92](file://backend/apps/printing/views.py#L77-L92)

### Endpoint: GET /admin/epson/auth-url/
Purpose:
- Start the OAuth authorization-code flow for device authorization.

Preconditions:
- Application credentials must be configured.

Behavior:
- Preflight validates application credentials against Epson.
- Stores a pending state for CSRF protection.
- Returns an authorization URL, redirect URI, and state.

Error behavior:
- If credentials are rejected, return HTTP 400 with `{ "detail": "...", "code": "epson_credentials_rejected" }`.

**Section sources**
- [views.py:94-133](file://backend/apps/printing/views.py#L94-L133)

### Endpoint: POST /admin/epson/exchange-code/
Purpose:
- Exchange the authorization code for a refresh token and persist it.

Request body:
- `code`: string (required)
- `state`: string (CSRF validation)

Behavior:
- Validates state against pending state.
- Exchanges code and saves refresh token.
- Clears pending state.

Error behavior:
- Missing code returns HTTP 400.
- State mismatch returns HTTP 400.
- Exchange failure returns HTTP 400 with `{ "detail": "...", "code": "epson_authorization_failed" }`.

**Section sources**
- [views.py:135-170](file://backend/apps/printing/views.py#L135-L170)

### Endpoint: POST /admin/epson/test-connection/
Purpose:
- Test Epson API connectivity and credential validity.

Request body:
- `mock_mode`: optional boolean

Behavior:
- Tests application token, device token, device info, and capabilities.
- Returns overall result and per-test status.

Error behavior:
- In production, requesting mock mode returns HTTP 403 with `{ "detail": "...", "code": "mock_unavailable" }`.
- Individual test failures include a `code` field.

**Section sources**
- [views.py:172-229](file://backend/apps/printing/views.py#L172-L229)

### Endpoint: GET /admin/print-jobs/
Purpose:
- List print jobs with pagination. Optionally filter by order ID.

Query parameters:
- `order`: numeric order ID (optional)

Response:
- Paginated list of print jobs serialized by `PrintJobListSerializer`.

Fields include:
- `id`, `order`, `order_file`, `file_name`, `epson_job_id`, `printer_name`, `print_mode`, `status`, `status_display`, `epson_status`, `pages_printed`, `pages_snapshot`, `pages_label`, `print_settings_snapshot`, `run_id`, `segment_index`, `copy_index`, `segment_count`, `is_reprint`, `is_printer_cancelled`, `error_message`, `last_error_code`, `stage`, `attempt_count`, `next_retry_at`, `cancel_requested`, `remote_status_at`, `submitted_at`, `completed_at`, `created_at`.

Validation:
- Non-numeric order ID returns HTTP 400.

**Section sources**
- [views.py:231-254](file://backend/apps/printing/views.py#L231-L254)
- [serializers.py:1-43](file://backend/apps/printing/serializers.py#L1-L43)

### Endpoint: POST /admin/print-jobs/
Purpose:
- Trigger a status sync for all or a specific order’s print jobs.

Query parameters:
- `order`: numeric order ID (optional)

Behavior:
- Validates order existence if provided.
- Calls `sync_print_jobs(order)` to enqueue reconciliation and polling.

Response:
- `{ "detail": "Print job statuses synced." }`

Error behavior:
- Order not found returns HTTP 404.

**Section sources**
- [views.py:255-267](file://backend/apps/printing/views.py#L255-L267)

### Print Job Model and Status Lifecycle
The `PrintJob` model defines:
- Statuses: created, submitted, executed, printing, completed, on_hold, canceled, failed
- Stages: created, creating, uploading, uploaded, executing, executed, polling, canceling, reconciling, completed, failed, canceled
- Tracking fields: attempt count, next retry time, remote status timestamp, pages printed, run id, segment/copy indices, snapshots for artifacts and settings

Aggregation:
- Order status is derived from the latest submission run’s jobs.
- Active vs terminal statuses determine readiness and hold conditions.

Retry and leasing:
- Jobs use leases to avoid concurrent processing.
- Exponential backoff with jitter schedules retries.
- Transient errors are retried; definitive errors fail fast.

Cancellation:
- Cancellation intent is persisted and queued.
- Remote cancellation is attempted; if unknown, reconciliation determines outcome.

**Section sources**
- [models.py:10-104](file://backend/apps/printing/models.py#L10-L104)
- [services.py:579-657](file://backend/apps/printing/services.py#L579-L657)
- [services.py:659-795](file://backend/apps/printing/services.py#L659-L795)
- [services.py:1075-1125](file://backend/apps/printing/services.py#L1075-L1125)

### Background Task Orchestration
Celery tasks wrap service functions:
- `process_print_job_task`: advances jobs through create/upload/execute or reconciliation
- `poll_print_job_task`: polls remote status and updates local state
- `cancel_print_job_task`: requests cancellation and reconciles outcome
- `sync_print_jobs_task`: runs synchronous sync helper
- `reconcile_print_jobs_task`: recovers abandoned leases and stale statuses

Scheduling:
- Tasks schedule their next execution based on returned `retry_at`, `poll_at`, or `process_at`.
- Failed scheduling increments metrics and emits events.

**Section sources**
- [tasks.py:26-85](file://backend/apps/printing/tasks.py#L26-L85)
- [services.py:1328-1373](file://backend/apps/printing/services.py#L1328-L1373)

### Webhook Integration Patterns
The Epson Connect API supports notification callbacks for job status changes. The backend integrates with this pattern by:
- Using the Epson notification endpoint to enable callbacks and set a callback URI
- Receiving status updates at the configured URI
- Mapping incoming notifications to internal job state transitions

OpenAPI specification includes:
- Notification settings endpoint
- Callback payload structure including job type, job ID, job status, and update date/time

Implementation notes:
- Ensure your callback endpoint is secure and idempotent.
- Validate payloads and map Epson statuses to internal statuses.
- Acknowledge receipts promptly to avoid retries.

**Section sources**
- [openapi.spec:588-660](file://openapi.spec#L588-L660)
- [openapi.spec:1957-2003](file://openapi.spec#L1957-L2003)

### Response Schemas and Error Codes
Common response patterns:
- Success responses include data objects or simple messages.
- Error responses include `detail` and `code` fields where applicable.

Representative error codes:
- `printer_unavailable`: Printer temporarily unreachable
- `epson_credentials_rejected`: Application credentials invalid
- `epson_authorization_failed`: Authorization code exchange failed
- `mock_unavailable`: Mock mode not allowed in production
- `printer_rate_limited`: Rate-limited by provider
- `printer_forbidden`: Forbidden by provider
- `printer_job_not_found`: Job not found by provider
- `create_outcome_unknown`: Ambiguous create outcome
- `printing_unavailable`: Queue unavailable

Status mapping:
- Epson statuses like `pending`, `processing`, `preparing`, `reserved` map to internal `printing`.
- Terminal statuses like `completed`, `canceled`, `expired` map to internal terminal states.
- Hardware errors like `media_empty`, `media_jam`, `marker_supply_empty`, `stopped_other`, `error_occurred` map to `on_hold`.

**Section sources**
- [views.py:47-51](file://backend/apps/printing/views.py#L47-L51)
- [views.py:115-122](file://backend/apps/printing/views.py#L115-L122)
- [views.py:155-158](file://backend/apps/printing/views.py#L155-L158)
- [views.py:179-182](file://backend/apps/printing/views.py#L179-L182)
- [services.py:79-127](file://backend/apps/printing/services.py#L79-L127)
- [services.py:1043-1072](file://backend/apps/printing/services.py#L1043-L1072)

### Real-Time Status Polling and Progress Tracking
Polling strategy:
- Jobs enter a polling stage after execution.
- Poll interval is configurable and applied consistently across transitions.
- Pages printed and remote status timestamps are updated on each poll.

Progress tracking:
- `stage` reflects internal workflow phase.
- `status` reflects business-level outcome.
- `epson_status` mirrors raw provider status.
- `pages_printed` tracks completion progress.

Reconciliation:
- Periodic reconciliation reclaims abandoned leases and stale statuses.
- Ensures no job remains stuck due to worker restarts or broker issues.

**Section sources**
- [services.py:959-1072](file://backend/apps/printing/services.py#L959-L1072)
- [services.py:1471-1530](file://backend/apps/printing/services.py#L1471-L1530)

### Device Health Monitoring
Endpoints:
- `/admin/printer/` returns device info.
- `/admin/epson/status/` reports configuration and connection state.
- `/admin/epson/test-connection/` performs a battery of tests.

Health signals:
- `client_configured` indicates application credentials presence.
- `device_connected` indicates refresh token availability.
- Test results indicate which subsystems are healthy.

Operational guidance:
- Monitor test results over time to detect degradation.
- Alert on repeated `printer_unavailable` or credential rejection.

**Section sources**
- [views.py:62-75](file://backend/apps/printing/views.py#L62-L75)
- [views.py:77-92](file://backend/apps/printing/views.py#L77-L92)
- [views.py:172-229](file://backend/apps/printing/views.py#L172-L229)

## Dependency Analysis
Coupling and cohesion:
- Views depend on services for business logic and on Epson client for external calls.
- Services encapsulate complex workflows, retries, and aggregation.
- Tasks provide durable orchestration and scheduling.

Direct dependencies:
- Views import serializers and models for request/response shaping.
- Services import Epson client, models, and observability utilities.
- Tasks import services and emit metrics/events.

Potential circular dependencies:
- None observed; imports are layered from views to services to tasks.

External dependencies:
- Epson Connect API for capabilities, device info, job creation, upload, execute, and status.
- Celery for background task execution and scheduling.

```mermaid
graph LR
V["Views"] --> S["Services"]
S --> M["Models"]
S --> E["EpsonClient"]
T["Tasks"] --> S
T --> O["Observability/Metrics"]
V --> U["URLs"]
```

**Diagram sources**
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)

**Section sources**
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [services.py:1-1530](file://backend/apps/printing/services.py#L1-L1530)
- [tasks.py:1-85](file://backend/apps/printing/tasks.py#L1-L85)

## Performance Considerations
- Capabilities caching: Reduce Epson API calls by leveraging cached capability payloads.
- Poll intervals: Configure `EPSON_POLL_INTERVAL_SECONDS` to balance responsiveness and load.
- Retry backoff: Exponential backoff with jitter prevents thundering herds.
- Lease-based concurrency: Prevents duplicate processing and ensures safe recovery.
- Pagination: Always paginate job lists to avoid large payloads.
- Metrics and events: Increment counters and emit events for observability.

Production best practices:
- Use Celery workers with appropriate concurrency limits.
- Monitor queue depths and task latency.
- Tune lease durations relative to task time limits.
- Avoid tight polling loops; rely on scheduled tasks and reconciliation.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Printer unavailable: Check network connectivity and Epson credentials; use test-connection endpoint.
- Credentials rejected: Verify API Key, Client ID, and Client Secret in the Epson developer portal.
- Authorization failed: Restart the authorization flow and ensure state matches.
- Rate limited: Back off and retry; consider reducing poll frequency.
- Job stuck in ambiguous state: Rely on reconciliation to recover; check logs for lease expiration.

Diagnostic steps:
- Use `/admin/epson/test-connection/` to isolate failures.
- Review job `stage`, `status`, `last_error_code`, and `next_retry_at`.
- Inspect metrics and emitted events for failure patterns.

**Section sources**
- [views.py:47-51](file://backend/apps/printing/views.py#L47-L51)
- [views.py:115-122](file://backend/apps/printing/views.py#L115-L122)
- [views.py:155-158](file://backend/apps/printing/views.py#L155-L158)
- [services.py:79-127](file://backend/apps/printing/services.py#L79-L127)

## Conclusion
The status monitoring system provides robust endpoints for device health, job listing, and synchronization. It leverages durable state machines, background tasks, and reconciliation to ensure reliable progress tracking and error recovery. By following the recommended polling strategies, respecting rate limits, and using webhooks where appropriate, operators can achieve responsive and efficient monitoring in production environments.

[No sources needed since this section summarizes without analyzing specific files]