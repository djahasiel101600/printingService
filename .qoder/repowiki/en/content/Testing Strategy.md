# Testing Strategy

<cite>
**Referenced Files in This Document**
- [openapi.spec](file://openapi.spec)
- [docker-compose.yml](file://docker-compose.yml)
- [views.py](file://backend/apps/printing/views.py)
- [services.py](file://backend/apps/printing/services.py)
- [epson.py](file://backend/apps/printing/epson.py)
- [tests.py](file://backend/apps/printing/tests.py)
- [test_concurrency.py](file://backend/apps/printing/test_concurrency.py)
- [test_resilience.py](file://backend/apps/printing/test_resilience.py)
- [test_segmentation.py](file://backend/apps/printing/test_segmentation.py)
- [vite.config.ts](file://frontend/vite.config.ts)
- [setup.ts](file://frontend/src/test/setup.ts)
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
This document describes the testing strategy for the printing service, covering unit tests for business logic, integration tests for API endpoints and Epson workflows, end-to-end scenarios for critical user flows, test data management, mocking strategies for external services (Epson Connect and PayMongo), test database setup, frontend testing with React Testing Library, continuous integration guidance, coverage expectations, debugging techniques, and performance and load testing approaches. The goal is to make the testing approach explicit, reproducible, and safe for both development and production-like environments.

## Project Structure
The printing service has a layered backend built on Django and DRF, with Celery workers for asynchronous processing, Redis for caching and task queues, and PostgreSQL as the primary database. The frontend is a Vite + React application. Tests exist at multiple levels:

- Backend unit and integration tests live under `backend/apps/printing/`.
- Frontend tests are configured through Vite and Vitest.
- External integrations (Epson Connect) are isolated behind a client that supports a mock mode.
- Docker Compose defines the runtime stack used by integration and end-to-end tests.

```mermaid
graph TB
subgraph "Frontend"
FE["Vite + React<br/>Vitest + jsdom"]
end
subgraph "Backend"
API["Django + DRF Views"]
SVC["Business Services"]
EPSON["EpsonClient"]
DB[("PostgreSQL")]
REDIS[("Redis")]
CELERY["Celery Worker"]
end
subgraph "External"
EPSON_API["Epson Connect API"]
PAYMONGO["PayMongo"]
end
FE --> API
API --> SVC
SVC --> EPSON
SVC --> DB
SVC --> REDIS
CELERY --> SVC
EPSON --> EPSON_API
API --> PAYMONGO
```

**Diagram sources**
- [docker-compose.yml:91-195](file://docker-compose.yml#L91-L195)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [vite.config.ts:1-23](file://frontend/vite.config.ts#L1-L23)

## Core Components
The following components are central to testing the printing service:

- EpsonConnect client and mock state: isolates network calls and simulates job lifecycle.
- Business services: segment PDFs, create print jobs, enqueue work, reconcile status, handle cancellation and resubmission.
- API views: expose admin endpoints for Epson device authorization, capability queries, and print job listing/sync.
- Test suites: unit tests for upload behavior and token payloads, resilience tests for durable workflows, concurrency tests for leases, segmentation tests for mixed color modes.

Key responsibilities verified by tests:
- Epson upload payload correctness per OpenAPI specification.
- Token payload selection and rotation safety.
- Durable stage transitions, retries, and reconciliation.
- Lease-based worker coordination and duplicate prevention.
- Mixed-page segmentation into mono/color segments respecting duplex and collate rules.
- Order status aggregation across segments and runs.

**Section sources**
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [tests.py:1-309](file://backend/apps/printing/tests.py#L1-L309)
- [test_resilience.py:1-500](file://backend/apps/printing/test_resilience.py#L1-L500)
- [test_concurrency.py:1-88](file://backend/apps/printing/test_concurrency.py#L1-L88)
- [test_segmentation.py:1-343](file://backend/apps/printing/test_segmentation.py#L1-L343)

## Architecture Overview
The printing workflow spans several stages: order approval triggers print preparation, which creates one or more PrintJob records; each job is claimed by a worker, uploaded to Epson, executed, and polled until completion. Cancellation can be requested at any point before execution completes. Status synchronization aggregates results back to the order.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant API as "DRF Views"
participant Service as "Printing Services"
participant Epson as "EpsonClient"
participant Queue as "Celery/Redis"
participant Worker as "Celery Worker"
participant DB as "PostgreSQL"
Admin->>API : Approve order / submit to printer
API->>Service : submit_order_to_printer(order)
Service->>DB : Create PrintJob(s)
Service->>Queue : Enqueue process_print_job_task
Note over Queue,DB : Eager mode runs inline during tests
Worker->>Service : process_print_job(job_id)
Service->>Epson : create_job()
Epson-->>Service : {jobId, uploadUri}
Service->>Epson : upload_file(uploadUri, content)
Service->>Epson : execute_job(jobId)
Service->>Epson : get_job_status(jobId)
Epson-->>Service : status
Service->>DB : Update PrintJob & aggregate order status
```

**Diagram sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [epson.py:433-589](file://backend/apps/printing/epson.py#L433-L589)
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-L195)

## Detailed Component Analysis

### Epson Client and Mock Mode
The Epson client abstracts authentication, capabilities, job creation, file upload, execution, cancellation, and polling. In mock mode, it returns deterministic responses and maintains shared job state via cache-backed structures. This enables full lifecycle tests without real credentials.

```mermaid
classDiagram
class EpsonClient {
+mock_mode
+get_authorization_url(state)
+exchange_code(code)
+stored_refresh_token()
+save_refresh_token(token)
+get_device_token(force_refresh)
+get_application_token(force_refresh)
+get_device_info()
+get_capabilities(print_mode)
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
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)

Testing highlights:
- Upload endpoint compliance with OpenAPI spec parameters and content types.
- WebP transcoding to JPEG when unsupported.
- Error mapping and safe error messages.
- Mock state sharing across client instances.
- Forced refresh single-flight behavior for rotating tokens.

**Section sources**
- [openapi.spec:234-314](file://openapi.spec#L234-L314)
- [tests.py:68-201](file://backend/apps/printing/tests.py#L68-L201)
- [test_resilience.py:355-499](file://backend/apps/printing/test_resilience.py#L355-L499)

### Business Services: Segmentation, Submission, Reconciliation
Services implement the core business logic: preparing files, splitting mixed-mode PDFs into contiguous mono/color segments, creating durable PrintJob rows, enqueuing work, handling transient errors with exponential backoff, reconciling ambiguous states, and aggregating order status from the latest run.

```mermaid
flowchart TD
Start(["submit_order_to_printer"]) --> Prepare["prepare_order_for_print"]
Prepare --> Segment["_file_segments"]
Segment --> |Auto mode| Split["Split into mono/color segments"]
Segment --> |Explicit mode| Whole["One whole-file job"]
Split --> Persist["Create PrintJob rows"]
Whole --> Persist
Persist --> Dispatch{"CELERY_TASK_ALWAYS_EAGER?"}
Dispatch --> |Yes| Inline["process_print_job inline"]
Dispatch --> |No| Enqueue["Enqueue Celery task"]
Inline --> End(["Return jobs"])
Enqueue --> End
```

**Diagram sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:243-317](file://backend/apps/printing/services.py#L243-L317)

Testing highlights:
- Mixed auto-color segmentation produces correct segment indices, copy indices, and page snapshots.
- Duplex grouping never splits a physical sheet.
- Collate vs uncollate ordering is preserved.
- Job limit enforcement prevents repricing and records failure.
- Latest-run aggregation controls order readiness even with older active jobs.

**Section sources**
- [test_segmentation.py:48-234](file://backend/apps/printing/test_segmentation.py#L48-L234)
- [test_segmentation.py:236-343](file://backend/apps/printing/test_segmentation.py#L236-L343)
- [services.py:599-657](file://backend/apps/printing/services.py#L599-L657)

### Resilient Workflow: Retries, Leases, Cancellation, Resubmission
Resilience tests cover durable state transitions, retry scheduling, lease-based worker coordination, cancellation mid-flight, broker enqueue failures, and exact resubmission semantics.

```mermaid
stateDiagram-v2
[*] --> CREATED
CREATED --> SUBMITTED : create_job
SUBMITTED --> UPLOADING : upload_file
UPLOADING --> EXECUTED : execute_job
EXECUTED --> POLLING : get_job_status
POLLING --> COMPLETED : completed
POLLING --> PRINTING : processing
SUBMITTED --> RECONCILING : timeout/no response
RECONCILING --> UPLOADING : created
RECONCILING --> EXECUTED : pending
CREATED --> FAILED : permanent rejection
SUBMITTED --> CANCELED : cancel_requested
EXECUTED --> CANCELED : cancel_requested
POLLING --> CANCELED : cancel_requested
CANCELED --> [*]
COMPLETED --> [*]
```

**Diagram sources**
- [test_resilience.py:74-244](file://backend/apps/printing/test_resilience.py#L74-L244)
- [services.py:659-794](file://backend/apps/printing/services.py#L659-L794)

Testing highlights:
- Remote IDs survive upload failures and worker restarts.
- Execute timeouts route to reconciliation without duplicate executes.
- Ambiguous create failures do not issue duplicate creates.
- Broker enqueue failure leaves jobs retryable.
- Cancellation invalidates inflight leases and prevents execute.
- Exact resubmission clones only selected failed segments.

**Section sources**
- [test_resilience.py:1-500](file://backend/apps/printing/test_resilience.py#L1-L500)

### Concurrency: Lease-Based Claiming and Duplicate Prevention
PostgreSQL-only tests verify that only one worker claims a job and that concurrent workers cannot create or execute duplicate remote jobs.

```mermaid
sequenceDiagram
participant W1 as "Worker A"
participant W2 as "Worker B"
participant DB as "PostgreSQL"
W1->>DB : SELECT FOR UPDATE claim(job)
W2->>DB : SELECT FOR UPDATE claim(job)
DB-->>W1 : lease granted
DB-->>W2 : no lease
W1->>DB : update stage/status
W2->>DB : save fails due to lost lease
```

**Diagram sources**
- [test_concurrency.py:59-88](file://backend/apps/printing/test_concurrency.py#L59-L88)
- [services.py:675-706](file://backend/apps/printing/services.py#L675-L706)

**Section sources**
- [test_concurrency.py:1-88](file://backend/apps/printing/test_concurrency.py#L1-L88)

### API Views: Epson Device Authorization and Capabilities
Views expose admin endpoints for Epson device authorization flow, capability retrieval, connection testing, and print job listing/sync. Tests assert permission checks, credential validation, redirect URI precedence, state persistence, and safe error reporting.

```mermaid
sequenceDiagram
participant Admin as "Admin Client"
participant View as "EpsonAuthUrlView"
participant Client as "EpsonClient"
participant Cred as "EpsonCredential"
Admin->>View : GET /api/admin/epson/auth-url/
View->>Client : get_application_token(force_refresh=True)
Client-->>View : token or error
View->>Cred : store pending_state
View-->>Admin : {authorization_url, redirect_uri, state}
```

**Diagram sources**
- [views.py:94-132](file://backend/apps/printing/views.py#L94-L132)
- [tests.py:203-309](file://backend/apps/printing/tests.py#L203-L309)

**Section sources**
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [tests.py:16-67](file://backend/apps/printing/tests.py#L16-L67)
- [tests.py:203-309](file://backend/apps/printing/tests.py#L203-L309)

### Test Data Management
- Orders and print jobs are created via shared helpers (`create_order`, `create_print_job`) to keep tests focused on behavior rather than fixtures.
- For segmentation tests, small PDFs are generated programmatically using PIL and PyPDF to match expected page modes.
- Epson mock state is stored in cache/Redis with a namespace prefix, ensuring isolation between test runs.
- Credentials are encrypted at rest; tests assert that secrets never leak through API responses.

Practical guidance:
- Use `override_settings` to control Epson configuration per test.
- Clear cache before shared-state tests to avoid cross-test contamination.
- Prefer scripted Epson clients for deterministic call sequences.

**Section sources**
- [test_segmentation.py:23-45](file://backend/apps/printing/test_segmentation.py#L23-L45)
- [test_resilience.py:355-400](file://backend/apps/printing/test_resilience.py#L355-L400)
- [tests.py:16-67](file://backend/apps/printing/tests.py#L16-L67)

### Mocking Strategies for External Services
- Epson Connect:
  - Mock mode bypasses HTTP calls and uses shared cache-backed job state.
  - Scripted Epson clients allow precise sequencing of responses for complex workflows.
  - Token refresh is single-flight; tests verify no redundant network calls.
- PayMongo:
  - Configuration flags enable mock and simulation modes; tests should set these flags to avoid real payments.
  - Webhook verification should be mocked or stubbed to validate signature handling without live keys.

Operational notes:
- Never pass empty overrides for required settings; tests must explicitly configure what they need.
- Keep mock TTLs short to prevent stale state leaking between tests.

**Section sources**
- [epson.py:59-141](file://backend/apps/printing/epson.py#L59-L141)
- [epson.py:316-378](file://backend/apps/printing/epson.py#L316-L378)
- [test_resilience.py:402-489](file://backend/apps/printing/test_resilience.py#L402-L489)
- [docker-compose.yml:45-63](file://docker-compose.yml#L45-L63)

### Test Database Setup
- Production compose uses PostgreSQL; tests requiring row locking use `TransactionTestCase` and skip on non-PostgreSQL databases.
- Cache backend defaults to local memory in simple tests; Redis-backed locks are used in production and advanced tests.
- Healthchecks ensure dependencies are ready before running integration tests.

Recommended setup:
- Run migrations before integration tests.
- Use separate Postgres schemas or databases for CI to isolate runs.
- Seed minimal demo data only when necessary; prefer programmatic creation.

**Section sources**
- [test_concurrency.py:16-24](file://backend/apps/printing/test_concurrency.py#L16-L24)
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)

### Frontend Testing with React Testing Library
- Vitest is configured with jsdom environment, global test APIs, and a setup file for DOM extensions and cleanup.
- ResizeObserver is mocked to prevent layout-related flakiness.
- Component tests should isolate rendering and interactions, mocking API calls where needed.

Guidance:
- Use `@testing-library/react` queries and assertions for behavior-driven tests.
- Mock fetch/XHR or use MSW if integrating with backend routes in component tests.
- Keep testTimeout reasonable; current config sets 15 seconds globally.

**Section sources**
- [vite.config.ts:17-23](file://frontend/vite.config.ts#L17-L23)
- [setup.ts:1-8](file://frontend/src/test/setup.ts#L1-L8)

### Continuous Integration Setup
Suggested pipeline steps:
- Install backend dependencies and run migrations.
- Start PostgreSQL and Redis containers.
- Run unit tests first (fast, no network).
- Run integration tests with Epson mock mode enabled.
- Run frontend tests with jsdom and mocked APIs.
- Collect coverage reports and enforce thresholds.
- Lint and type-check both frontend and backend code.

Coverage requirements:
- Aim for high branch coverage on Epson client and services due to complex error paths.
- Enforce minimum line coverage thresholds per module.
- Track regression-prone areas: uploads, token refresh, segmentation, reconciliation.

Debugging failing tests:
- Enable verbose logging and capture request traces for Epson client tests.
- Inspect cache contents for mock state issues.
- Use `pytest`/`django.test` markers to isolate slow or flaky tests.
- For frontend, inspect jsdom console output and network mocks.

[No sources needed since this section provides general guidance]

### Performance Testing and Load Scenarios
- Use Celery worker concurrency settings to simulate realistic throughput.
- Simulate bursty submission loads by queuing many orders and measuring queue depth and latency.
- Stress test Epson mock mode to validate retry/backoff behavior under contention.
- Monitor Redis and PostgreSQL metrics during load tests; tune timeouts and limits accordingly.

Scenarios:
- High-volume mixed-mode PDF submissions.
- Concurrent workers claiming jobs simultaneously.
- Intermittent Epson API failures with exponential backoff.
- Long-running polls with cancellation requests.

[No sources needed since this section provides general guidance]

## Dependency Analysis
The printing service depends on:
- Django and DRF for API layer.
- Celery and Redis for async processing and caching.
- PostgreSQL for durable state.
- Epson Connect API for device operations.
- PayMongo for payment processing.

```mermaid
graph LR
Views["DRF Views"] --> Services["Printing Services"]
Services --> EpsonClient["EpsonClient"]
Services --> DB["PostgreSQL"]
Services --> Redis["Redis"]
Workers["Celery Workers"] --> Services
EpsonClient --> EpsonAPI["Epson Connect API"]
Views --> PayMongo["PayMongo"]
```

**Diagram sources**
- [docker-compose.yml:91-195](file://docker-compose.yml#L91-L195)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)

## Performance Considerations
- Epson upload timeouts are bounded; ensure Celery time limits exceed upload durations.
- Exponential backoff prevents thundering herds during transient failures.
- Lease-based claiming avoids duplicate work under concurrency.
- Aggregation waits for all segments in the latest run before marking orders ready.

Recommendations:
- Tune `EPSON_RETRY_BASE_SECONDS` and `EPSON_RETRY_MAX_SECONDS` based on observed latency.
- Monitor retry counts and failure codes to detect persistent issues.
- Profile PDF segmentation for large documents; consider streaming or chunking where appropriate.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Epson upload rejects with invalid data: verify Content-Type and File query parameter format; ensure payload matches accepted types.
- Token refresh storms: confirm single-flight lock behavior and cache key usage.
- Jobs stuck in uploading: check reconciliation path and next_retry_at scheduling.
- Cancellation not taking effect: verify lease invalidation and cancel_requested flag propagation.
- Frontend tests timing out: increase testTimeout or mock long-running effects.

Diagnostic steps:
- Inspect Epson mock state and cache keys.
- Review logs for EpsonError codes and safe messages.
- Validate OpenAPI compliance for upload endpoints.
- Use scripted Epson clients to replay exact call sequences.

**Section sources**
- [tests.py:68-201](file://backend/apps/printing/tests.py#L68-L201)
- [test_resilience.py:74-244](file://backend/apps/printing/test_resilience.py#L74-L244)
- [epson.py:490-540](file://backend/apps/printing/epson.py#L490-L540)

## Conclusion
The printing service’s testing strategy centers on strong isolation of external dependencies, durable state verification, and comprehensive coverage of edge cases such as mixed-mode segmentation, concurrency, and cancellation. By leveraging Epson mock mode, scripted clients, and robust helper utilities, tests remain fast, deterministic, and aligned with production behavior. Extending coverage to frontend components and integrating performance tests ensures confidence across the entire user journey.

[No sources needed since this section summarizes without analyzing specific files]