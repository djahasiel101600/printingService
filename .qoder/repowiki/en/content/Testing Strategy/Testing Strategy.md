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
- [test_url_contract.py](file://backend/apps/common/test_url_contract.py)
- [urls.py](file://backend/print_service/urls.py)
- [accounts_urls.py](file://backend/apps/accounts/urls.py)
- [catalogue_urls.py](file://backend/apps/catalogue/urls.py)
- [promotions_urls.py](file://backend/apps/promotions/urls.py)
- [orders_urls.py](file://backend/apps/orders/urls.py)
- [payments_urls.py](file://backend/apps/payments/urls.py)
- [printing_urls.py](file://backend/apps/printing/urls.py)
- [activitylog_urls.py](file://backend/apps/activitylog/urls.py)
- [notifications_urls.py](file://backend/apps/notifications/urls.py)
- [vite.config.ts](file://frontend/vite.config.ts)
- [setup.ts](file://frontend/src/test/setup.ts)
- [PromotionCountdown.tsx](file://frontend/src/components/PromotionCountdown.tsx)
- [promotion-countdown.test.tsx](file://frontend/src/test/promotion-countdown.test.tsx)
</cite>

## Update Summary
**Changes Made**
- Added URL contract testing as a dedicated integration-level guard that validates every Django URL capture against the keyword arguments accepted by DRF view handlers.
- Expanded test data management and continuous integration sections to include running URL contract tests alongside unit, integration, and frontend suites.
- Updated troubleshooting guidance to cover `TypeError` mismatches between route captures and handler signatures.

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

A new layer of protection has been added: URL contract tests walk the active Django URL configuration and assert that every named capture can be passed into the corresponding HTTP handler without raising a `TypeError`. This converts silent runtime 500 errors caused by mismatched route parameters into fast, named failures during test runs.

## Project Structure
The printing service has a layered backend built on Django and DRF, with Celery workers for asynchronous processing, Redis for caching and task queues, and PostgreSQL as the primary database. The frontend is a Vite + React application. Tests exist at multiple levels:

- Backend unit and integration tests live under `backend/apps/printing/`, `backend/apps/common/`, and per-app test modules.
- Frontend tests are configured through Vite and Vitest.
- External integrations (Epson Connect) are isolated behind a client that supports a mock mode.
- Docker Compose defines the runtime stack used by integration and end-to-end tests.
- URL contract tests validate the entire resolved URL tree before any request reaches a view.

```mermaid
graph TB
subgraph "Frontend"
FE["Vite + React<br/>Vitest + jsdom"]
COMP["PromotionCountdown"]
TESTS["Component Tests"]
end
subgraph "Backend"
URLCONF["Django URL Configuration"]
CONTRACT["URL Contract Tests"]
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
CONTRACT --> URLCONF
URLCONF --> API
API --> SVC
SVC --> EPSON
SVC --> DB
SVC --> REDIS
CELERY --> SVC
EPSON --> EPSON_API
API --> PAYMONGO
COMP --> TESTS
```

**Diagram sources**
- [docker-compose.yml:91-195](file://docker-compose.yml#L91-L195)
- [test_url_contract.py:1-56](file://backend/apps/common/test_url_contract.py#L1-L56)
- [urls.py:1-43](file://backend/print_service/urls.py#L1-L43)
- [epson.py:188-589](file://backend/apps/printing/epson.py#L188-L589)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [views.py:21-267](file://backend/apps/printing/views.py#L21-L267)
- [PromotionCountdown.tsx:108-280](file://frontend/src/components/PromotionCountdown.tsx#L108-L280)
- [promotion-countdown.test.tsx:30-184](file://frontend/src/test/promotion-countdown.test.tsx#L30-L184)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [vite.config.ts:1-23](file://frontend/vite.config.ts#L1-L23)

## Core Components
The following components are central to testing the printing service:

- EpsonConnect client and mock state: isolates network calls and simulates job lifecycle.
- Business services: segment PDFs, create print jobs, enqueue work, reconcile status, handle cancellation and resubmission.
- API views: expose admin endpoints for Epson device authorization, capability queries, and print job listing/sync.
- Promotion countdown component: renders live-expiry and pre-launch-start timers with second-by-second ticking, urgency thresholds, accessibility roles, and single-fire callbacks.
- URL contract test suite: walks every leaf URL pattern, extracts named captures, inspects DRF view handlers, and fails early when a handler cannot accept all captured keyword arguments.
- Test suites: unit tests for upload behavior and token payloads, resilience tests for durable workflows, concurrency tests for leases, segmentation tests for mixed color modes, and component tests for time-driven UI behavior.

Key responsibilities verified by tests:
- Epson upload endpoint compliance with OpenAPI specification.
- Token payload selection and rotation safety.
- Durable stage transitions, retries, and reconciliation.
- Lease-based worker coordination and duplicate prevention.
- Mixed-page segmentation into mono/color segments respecting duplex and collate rules.
- Order status aggregation across segments and runs.
- Live-expiry countdown, pre-launch countdown, compact abbreviation, full unit names for accessibility, ending-soon urgency, unparseable timestamp robustness, missing schedule handling, and interval cleanup on unmount.
- Every DRF view handler accepts the keyword arguments produced by its URL pattern, so parameter mismatches fail during test execution rather than as generic 500 responses.

**Section sources**
- [epson.py:1-633](file://backend/apps/printing/epson.py#L1-L633)
- [services.py:1-800](file://backend/apps/printing/services.py#L1-L800)
- [views.py:1-267](file://backend/apps/printing/views.py#L1-L267)
- [tests.py:1-309](file://backend/apps/printing/tests.py#L1-L309)
- [test_resilience.py:1-500](file://backend/apps/printing/test_resilience.py#L1-L500)
- [test_concurrency.py:1-88](file://backend/apps/printing/test_concurrency.py#L1-L88)
- [test_segmentation.py:1-343](file://backend/apps/printing/test_segmentation.py#L1-L343)
- [test_url_contract.py:1-56](file://backend/apps/common/test_url_contract.py#L1-L56)
- [PromotionCountdown.tsx:1-283](file://frontend/src/components/PromotionCountdown.tsx#L1-L283)
- [promotion-countdown.test.tsx:1-185](file://frontend/src/test/promotion-countdown.test.tsx#L1-L185)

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
Service->>Epson : execute_job(job_id)
Service->>Epson : get_job_status(job_id)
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

### URL Contract Testing: Route Capture Validation
URL contract tests provide an integration-level guarantee that every DRF view handler can receive the keyword arguments produced by its URL pattern. Django passes named captures such as `<int:pk>` or `<str:slug>` directly into the view method as keyword arguments. If a route declares a capture but the handler does not declare a matching parameter, DRF dispatch raises a `TypeError` after normal exception handling has already converted most problems into a generic 500 response. The contract test resolves the active URL configuration, iterates every leaf `URLPattern`, collects its regex group names, locates the associated view class, and checks each supported HTTP handler signature.

```mermaid
flowchart TD
Resolver["Django URL Resolver"] --> Patterns["Leaf URLPattern entries"]
Patterns --> Captures["Extract named captures"]
Captures --> ViewClass["Resolve DRF view class"]
ViewClass --> Handlers["Inspect get/post/put/patch/delete/head/options/trace"]
Handlers --> Signature["inspect.signature(handler)"]
Signature --> Accepts{"Handler accepts<br/>all captures?"}
Accepts --> |Yes| Pass["Route validated"]
Accepts --> |No| Fail["Named failure listing path,<br/>handler, and missing parameters"]
```

**Diagram sources**
- [test_url_contract.py:21-56](file://backend/apps/common/test_url_contract.py#L21-L56)
- [urls.py:1-43](file://backend/print_service/urls.py#L1-L43)

The utility skips patterns without captures and function-based views that accept arbitrary keyword arguments, since those intentionally forward unknown parameters. It then reports every unexpected capture as a test failure containing the full path, view class name, handler name, and the list of missing parameters. This makes fixes actionable instead of surfacing a confusing server error.

Current URL surfaces covered by this validation include:

- Root routes such as health, metrics, admin, static media, promotion landing pages, and webhook aliases.
- Account authentication, verification, token, cookie, password, profile, and staff endpoints.
- Catalogue product listings, slug-based detail routes, and admin viewsets.
- Promotion lists, events, details, codes, criteria, redemptions, and admin code/detail routes.
- Order creation, quotes, estimates, tracking, file edits, previews, reuploads, resubmissions, and admin operations.
- Payment checkout, settings, webhook, sales dashboard, and simulated webhook endpoints.
- Printing capabilities, Epson device authorization, connection testing, and print job viewsets.
- Activity log and notification feeds.

Practical guidance:
- Treat a failing URL contract test as a routing fix rather than a request-handling bug.
- Rename the URL capture or the handler parameter so they match exactly.
- Keep function-based views that deliberately accept extra context as `**kwargs`; the contract test recognizes them and skips signature inspection.
- Add new app URLs through the root `print_service.urls` configuration so the resolver discovers them automatically.
- Run these tests whenever routes, view classes, or handler signatures change.

**Section sources**
- [test_url_contract.py:1-56](file://backend/apps/common/test_url_contract.py#L1-L56)
- [urls.py:1-43](file://backend/print_service/urls.py#L1-L43)
- [accounts_urls.py:25-44](file://backend/apps/accounts/urls.py#L25-L44)
- [catalogue_urls.py:6-13](file://backend/apps/catalogue/urls.py#L6-L13)
- [promotions_urls.py:15-29](file://backend/apps/promotions/urls.py#L15-L29)
- [orders_urls.py:30-67](file://backend/apps/orders/urls.py#L30-L67)
- [payments_urls.py:14-29](file://backend/apps/payments/urls.py#L14-L29)
- [printing_urls.py:13-21](file://backend/apps/printing/urls.py#L13-L21)
- [activitylog_urls.py:5-9](file://backend/apps/activitylog/urls.py#L5-L9)
- [notifications_urls.py:5-10](file://backend/apps/notifications/urls.py#L5-L10)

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

### Promotion Countdown Component Testing
The promotion countdown component drives wall-clock behavior for live-expiry and pre-launch-start scenarios. Its tests pin system time, advance timers deterministically, and assert roles, labels, urgency wording, accessibility output, and cleanup.

```mermaid
flowchart TD
Props["is_live, starts_at, ends_at, variant"] --> Resolve["resolveTarget(now)"]
Resolve --> |Live with ends_at| Ends["Mode ends"]
Resolve --> |Not live with future starts_at| Starts["Mode starts"]
Resolve --> |No valid target| None["Render nothing"]
Ends --> Breakdown["breakdown(ms)"]
Starts --> Breakdown
Breakdown --> Units["Days, Hours, Minutes, Seconds"]
Units --> Urgency["Total < 1 hour?"]
Urgency --> |Yes| Soon["Ending soon heading"]
Urgency --> |No| Normal["Offer ends in / Offer starts in"]
Ends --> Expired["Total <= 0"]
Expired --> ExpireCallback["Single-fire onExpire"]
Starts --> Started["Total <= 0"]
Started --> StartCallback["Single-fire onStart"]
```

**Diagram sources**
- [PromotionCountdown.tsx:52-78](file://frontend/src/components/PromotionCountdown.tsx#L52-78)
- [PromotionCountdown.tsx:108-180](file://frontend/src/components/PromotionCountdown.tsx#L108-L180)
- [PromotionCountdown.tsx:182-280](file://frontend/src/components/PromotionCountdown.tsx#L182-L280)
- [promotion-countdown.test.tsx:30-184](file://frontend/src/test/promotion-countdown.test.tsx#L30-L184)

Testing highlights:
- Live offers render days, hours, minutes, and seconds until expiry.
- Second-by-second ticking updates digits without waiting for real time.
- The days block disappears once less than a day remains.
- Expired live offers switch to a `role="status"` message and call `onExpire` exactly once.
- Already-passed expiries are treated as expired rather than running timers.
- Offers without an expiry render nothing.
- Compact variants show abbreviated units while keeping full unit names accessible.
- Less than one hour remaining shows an “Ending soon” urgency heading.
- Pre-launch offers count down to start and announce launch with a single `onStart` callback.
- Unavailable past-start promotions remain silent.
- Unparseable timestamps and missing schedules render nothing.
- Ticking stays out of the screen-reader stream while absolute deadlines are announced.
- Intervals are cleaned up on unmount so stale timers do not re-render dead subtrees.

Practical guidance:
- Use `vi.useFakeTimers()` and `vi.setSystemTime()` to freeze the clock.
- Advance time with `act(() => vi.advanceTimersByTime(...))`.
- Assert visible text, roles, and `aria-live` behavior rather than internal state.
- Verify single-fire callbacks by checking call counts after crossing zero.
- Confirm cleanup by comparing `vi.getTimerCount()` before and after unmount.

**Section sources**
- [PromotionCountdown.tsx:1-283](file://frontend/src/components/PromotionCountdown.tsx#L1-L283)
- [promotion-countdown.test.tsx:1-185](file://frontend/src/test/promotion-countdown.test.tsx#L1-L185)

### Test Data Management
- Orders and print jobs are created via shared helpers (`create_order`, `create_print_job`) to keep tests focused on behavior rather than fixtures.
- For segmentation tests, small PDFs are generated programmatically using PIL and PyPDF to match expected page modes.
- Epson mock state is stored in cache/Redis with a namespace prefix, ensuring isolation between test runs.
- Credentials are encrypted at rest; tests assert that secrets never leak through API responses.
- URL contract tests rely on the fully loaded Django URL configuration rather than manual fixture data.

Practical guidance:
- Use `override_settings` to control Epson configuration per test.
- Clear cache before shared-state tests to avoid cross-test contamination.
- Prefer scripted Epson clients for deterministic call sequences.
- Keep URL definitions centralized under the root URL configuration so contract tests discover every endpoint automatically.

**Section sources**
- [test_segmentation.py:23-45](file://backend/apps/printing/test_segmentation.py#L23-L45)
- [test_resilience.py:355-400](file://backend/apps/printing/test_resilience.py#L355-L400)
- [tests.py:16-67](file://backend/apps/printing/tests.py#L16-L67)
- [test_url_contract.py:21-56](file://backend/apps/common/test_url_contract.py#L21-L56)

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
- URL contract tests use `SimpleTestCase` and do not require a database, making them fast and suitable for early pipeline stages.

Recommended setup:
- Run migrations before integration tests.
- Use separate Postgres schemas or databases for CI to isolate runs.
- Seed minimal demo data only when necessary; prefer programmatic creation.
- Run URL contract tests immediately after loading the Django configuration, before expensive integration suites.

**Section sources**
- [test_concurrency.py:16-24](file://backend/apps/printing/test_concurrency.py#L16-L24)
- [test_url_contract.py:14-18](file://backend/apps/common/test_url_contract.py#L14-L18)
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
- For time-driven components such as `PromotionCountdown`, freeze the clock with fake timers, advance time deterministically, and assert roles, labels, urgency headings, and cleanup behavior.
- Treat `role="timer"` as a signal that ticking digits are excluded from the accessibility stream, while spoken sentences carry absolute deadlines.
- Verify single-fire callbacks by asserting call counts after crossing zero rather than relying on timing.

**Section sources**
- [vite.config.ts:17-23](file://frontend/vite.config.ts#L17-L23)
- [setup.ts:1-8](file://frontend/src/test/setup.ts#L1-L8)
- [promotion-countdown.test.tsx:21-28](file://frontend/src/test/promotion-countdown.test.tsx#L21-L28)
- [promotion-countdown.test.tsx:45-62](file://frontend/src/test/promotion-countdown.test.tsx#L45-L62)
- [promotion-countdown.test.tsx:164-183](file://frontend/src/test/promotion-countdown.test.tsx#L164-L183)

### Continuous Integration Setup
Suggested pipeline steps:
- Install backend dependencies and run migrations.
- Start PostgreSQL and Redis containers.
- Load the Django configuration and run URL contract tests first, because they detect route-to-handler mismatches without starting a web server.
- Run unit tests next (fast, no network).
- Run integration tests with Epson mock mode enabled.
- Run frontend tests with jsdom and mocked APIs.
- Include component tests for time-driven UI such as promotion countdowns.
- Collect coverage reports and enforce thresholds.
- Lint and type-check both frontend and backend code.

Coverage requirements:
- Aim for high branch coverage on Epson client and services due to complex error paths.
- Enforce minimum line coverage thresholds per module.
- Track regression-prone areas: uploads, token refresh, segmentation, reconciliation, time-bound UI transitions, and URL capture consistency.

Debugging failing tests:
- Enable verbose logging and capture request traces for Epson client tests.
- Inspect cache contents for mock state issues.
- Use `pytest`/`django.test` markers to isolate slow or flaky tests.
- For frontend, inspect jsdom console output, network mocks, and timer counts.
- When countdown tests fail, check whether fake timers were reset, whether `act` wrapped timer advancement, and whether unmount cleanup removed intervals.
- When URL contract tests fail, read the reported path, view class, handler name, and missing parameters, then align the URL capture with the handler signature.

**Section sources**
- [test_url_contract.py:31-56](file://backend/apps/common/test_url_contract.py#L31-L56)
- [promotion-countdown.test.tsx:175-183](file://frontend/src/test/promotion-countdown.test.tsx#L175-L183)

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
- Countdown timers use one-second intervals and clean up on unmount to avoid unnecessary re-renders.
- URL contract tests resolve the complete URL tree and inspect handler signatures, so they add predictable startup cost but catch routing mistakes before deployment.

Recommendations:
- Tune `EPSON_RETRY_BASE_SECONDS` and `EPSON_RETRY_MAX_SECONDS` based on observed latency.
- Monitor retry counts and failure codes to detect persistent issues.
- Profile PDF segmentation for large documents; consider streaming or chunking where appropriate.
- Avoid long-running effects in component tests; prefer fake timers and explicit advancement.
- Keep URL contracts in the fast test tier so routing regressions surface before integration or frontend suites run.

## Troubleshooting Guide
Common issues and resolutions:
- Epson upload rejects with invalid data: verify Content-Type and File query parameter format; ensure payload matches accepted types.
- Token refresh storms: confirm single-flight lock behavior and cache key usage.
- Jobs stuck in uploading: check reconciliation path and next_retry_at scheduling.
- Cancellation not taking effect: verify lease invalidation and cancel_requested flag propagation.
- Frontend tests timing out: increase testTimeout or mock long-running effects.
- Countdown tests showing stale values: ensure fake timers are active, time is advanced inside `act`, and intervals are cleaned up after unmount.
- Accessibility assertions failing: confirm `role="timer"` excludes ticking digits from the screen-reader stream and that absolute deadline text is present.
- Generic 500 responses when calling admin promotion code or similar endpoints: the URL capture name may not match the handler parameter. Run the URL contract test to identify the exact path, view class, handler, and missing keyword argument.
- URL contract test failures: rename the route capture or the handler parameter so they match exactly. Function-based views that intentionally accept extra context should keep `**kwargs` so the contract test skips signature inspection.

Diagnostic steps:
- Inspect Epson mock state and cache keys.
- Review logs for EpsonError codes and safe messages.
- Validate OpenAPI compliance for upload endpoints.
- Use scripted Epson clients to replay exact call sequences.
- For countdown tests, log `vi.getTimerCount()` before and after unmount and assert single-fire callback call counts.
- For URL contract failures, compare the reported capture names with the handler signature and update either the URL definition or the view method parameter list.

**Section sources**
- [tests.py:68-201](file://backend/apps/printing/tests.py#L68-L201)
- [test_resilience.py:74-244](file://backend/apps/printing/test_resilience.py#L74-L244)
- [epson.py:490-540](file://backend/apps/printing/epson.py#L490-L540)
- [test_url_contract.py:1-56](file://backend/apps/common/test_url_contract.py#L1-L56)
- [promotion-countdown.test.tsx:175-183](file://frontend/src/test/promotion-countdown.test.tsx#L175-L183)

## Conclusion
The printing service’s testing strategy centers on strong isolation of external dependencies, durable state verification, comprehensive coverage of edge cases such as mixed-mode segmentation, concurrency, and cancellation, and now an explicit contract between URL routes and DRF view handlers. The URL contract tests convert silent `TypeError` mismatches into fast, named failures that identify the exact path, view class, handler, and missing parameters. Combined with Epson mock mode, scripted clients, robust helper utilities, deterministic timer testing, and thorough promotion countdown coverage, the suite keeps routing, business, and customer-facing behavior aligned with production expectations. Extending coverage to frontend components and integrating performance tests ensures confidence across the entire user journey.