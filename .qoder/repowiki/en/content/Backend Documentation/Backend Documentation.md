# Backend Documentation

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [urls.py](file://backend/print_service/urls.py)
- [middleware.py](file://backend/print_service/middleware.py)
- [celery.py](file://backend/print_service/celery.py)
- [requirements.txt](file://backend/requirements.txt)
- [accounts/models.py](file://backend/apps/accounts/models.py)
- [accounts/views.py](file://backend/apps/accounts/views.py)
- [accounts/serializers.py](file://backend/apps/accounts/serializers.py)
- [accounts/services.py](file://backend/apps/accounts/services.py)
- [accounts/token_views.py](file://backend/apps/accounts/token_views.py)
- [orders/models.py](file://backend/apps/orders/models.py)
- [orders/views.py](file://backend/apps/orders/views.py)
- [orders/serializers.py](file://backend/apps/orders/serializers.py)
- [orders/tasks.py](file://backend/apps/orders/tasks.py)
- [pricing/models.py](file://backend/apps/pricing/models.py)
- [pricing/quotation.py](file://backend/apps/pricing/quotation.py)
- [pricing/views.py](file://backend/apps/pricing/views.py)
- [payments/models.py](file://backend/apps/payments/models.py)
- [payments/views.py](file://backend/apps/payments/views.py)
- [payments/webhook.py](file://backend/apps/payments/webhook.py)
- [payments/paymongo.py](file://backend/apps/payments/paymongo.py)
- [printing/models.py](file://backend/apps/printing/models.py)
- [printing/epson.py](file://backend/apps/printing/epson.py)
- [printing/tasks.py](file://backend/apps/printing/tasks.py)
- [activitylog/models.py](file://backend/apps/activitylog/models.py)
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
This document provides comprehensive backend documentation for the Django-based printing service. It explains the modular app structure, Django configuration, settings management, middleware stack, and each business domain: accounts, orders, pricing, payments, printing, and activity logging. It also documents the service layer pattern, database models, API views, serializers, background task processing with Celery, authentication flows, permission systems, file upload handling, and external API clients.

## Project Structure
The backend is a standard Django project under `backend/`. The application package `print_service` holds global configuration, URL routing, middleware, and Celery setup. Business logic is organized into feature apps under `apps/`:

- `apps.accounts`: User management, authentication, tokens, and staff operations.
- `apps.orders`: Order lifecycle, file uploads, print preparation, and async processing.
- `apps.pricing`: Pricing rules, quotation calculation, and estimate endpoints.
- `apps.payments`: Checkout, payment lifecycle, webhooks, refunds, and PayMongo integration.
- `apps.printing`: Epson printer integration, job staging, reconciliation, and polling.
- `apps.activitylog`: Audit trail and activity recording.
- `apps.catalogue`, `apps.promotions`, `apps.notifications`, `apps.common`: Shared utilities, catalogue data, promotions landing pages, notification outbox, and cross-cutting concerns.

```mermaid
graph TB
subgraph "Django Application"
A["print_service<br/>settings / urls / middleware"]
B["apps.accounts"]
C["apps.orders"]
D["apps.pricing"]
E["apps.payments"]
F["apps.printing"]
G["apps.activitylog"]
H["apps.catalogue"]
I["apps.promotions"]
J["apps.notifications"]
K["apps.common"]
end
A --> B
A --> C
A --> D
A --> E
A --> F
A --> G
A --> H
A --> I
A --> J
A --> K
```

**Diagram sources**
- [urls.py:11-30](file://backend/print_service/urls.py#L11-L30)
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)

**Section sources**
- [urls.py:1-37](file://backend/print_service/urls.py#L1-L37)
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)

## Core Components
- Settings and environment: Centralized via `print_service/settings.py`, reading `.env` values, toggling production behavior, configuring databases (SQLite or PostgreSQL), Redis cache, Celery broker/backend, CORS, security headers, media/static paths, email backends, and observability.
- Middleware: Request ID injection, correlation context, request completion logging, and standardized exception responses for API and webhook routes.
- Routing: Root URLs include per-app namespaces under `/api/`, plus health, metrics, admin, static files, promotion landing, and webhook alias.
- Background tasks: Celery app configured with queue routing, durable tasks, scheduled reconciliations, and retention jobs.

Key configuration highlights:
- Authentication: JWT via `rest_framework_simplejwt`, refresh cookie support, token rotation, blacklist.
- Permissions: Default allow-any for public APIs; app-level permissions enforced by view classes and services.
- File handling: Configurable memory/file upload limits, private media root, retention policies, staging directory.
- External integrations: Epson Connect API, PayMongo payment gateway, SMTP/console email backends.

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [urls.py:1-37](file://backend/print_service/urls.py#L1-L37)
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)

## Architecture Overview
The system follows a layered architecture:

- HTTP layer: DRF views and routers expose REST endpoints.
- Service layer: Domain-specific services encapsulate business logic, orchestrate models, external clients, and Celery tasks.
- Data layer: Django ORM models represent entities such as users, orders, quotations, payments, print jobs, and audit logs.
- Integration layer: Epson Connect client and PayMongo client communicate with external services.
- Background processing: Celery workers execute long-running or periodic tasks on dedicated queues.

```mermaid
graph TB
Client["Client App"] --> Router["Django URL Router"]
Router --> Views["DRF Views"]
Views --> Services["Service Layer"]
Services --> Models["Django Models"]
Services --> Epson["Epson Client"]
Services --> PayMongo["PayMongo Client"]
Services --> Celery["Celery Tasks"]
Celery --> Queue["Redis Broker"]
Models --> DB["PostgreSQL / SQLite"]
Services --> Cache["Redis Cache"]
```

**Diagram sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:209-221](file://backend/print_service/settings.py#L209-L221)
- [celery.py:14-27](file://backend/print_service/celery.py#L14-L27)

## Detailed Component Analysis

### Accounts Module
Responsibilities:
- User model extension and profile management.
- Authentication flows: JWT access/refresh, cookie-based refresh for browsers, token blacklisting.
- Staff management and role-based access control.
- Token exchange endpoints and helper utilities.

Key elements:
- Models: Custom user model referenced by `AUTH_USER_MODEL`.
- Serializers: Input validation and output serialization for auth and profile endpoints.
- Views: Registration, login, logout, refresh, token exchange, and staff operations.
- Services: Encapsulate password hashing, token issuance, session handling, and permission checks.

Authentication flow (browser):
- Client obtains refresh token via secure httpOnly cookie.
- Access token is short-lived; refresh endpoint rotates tokens and updates blacklist.

```mermaid
sequenceDiagram
participant Browser as "Browser"
participant AuthView as "Accounts Auth View"
participant Service as "Accounts Service"
participant JWT as "SimpleJWT"
participant Cache as "Token Blacklist"
Browser->>AuthView : POST /api/auth/login
AuthView->>Service : authenticate(credentials)
Service->>JWT : create_access_token()
JWT-->>Service : access_token
Service->>Cache : store_refresh_token(refresh_token)
Service-->>AuthView : {access_token, refresh_token}
AuthView-->>Browser : Set-Cookie refresh_token
```

**Diagram sources**
- [settings.py:116-159](file://backend/print_service/settings.py#L116-L159)
- [accounts/views.py](file://backend/apps/accounts/views.py)
- [accounts/services.py](file://backend/apps/accounts/services.py)
- [accounts/token_views.py](file://backend/apps/accounts/token_views.py)

**Section sources**
- [accounts/models.py](file://backend/apps/accounts/models.py)
- [accounts/views.py](file://backend/apps/accounts/views.py)
- [accounts/serializers.py](file://backend/apps/accounts/serializers.py)
- [accounts/services.py](file://backend/apps/accounts/services.py)
- [accounts/token_views.py](file://backend/apps/accounts/token_views.py)

### Orders Module
Responsibilities:
- Order creation, revision, and lifecycle state transitions.
- File upload handling, validation, and storage under private media.
- Print preparation, color analysis, and staging for Epson jobs.
- Async processing with Celery tasks and scheduled maintenance.

Key elements:
- Models: Order, order items, uploaded files, print artifacts.
- Serializers: Validate inputs, handle multipart uploads, and normalize outputs.
- Views: CRUD and status endpoints, file upload, preview, tracking.
- Services: Orchestrate pricing estimates, file processing, and print prep.
- Tasks: Requeue stalled processing, cleanup orphans, purge expired files.

Order lifecycle flow:
```mermaid
flowchart TD
Start(["Create Order"]) --> Upload["Upload Files"]
Upload --> Validate{"Files Valid?"}
Validate --> |No| Error["Return Validation Errors"]
Validate --> |Yes| Estimate["Compute Estimate"]
Estimate --> CreateOrder["Persist Order"]
CreateOrder --> Prepare["Prepare Print Artifacts"]
Prepare --> Stage["Stage for Printer"]
Stage --> Submit["Submit to Epson"]
Submit --> Track["Track Status"]
Track --> Complete{"Completed?"}
Complete --> |Yes| Archive["Archive / Retention"]
Complete --> |No| Retry["Retry / Requeue"]
```

**Diagram sources**
- [orders/models.py](file://backend/apps/orders/models.py)
- [orders/views.py](file://backend/apps/orders/views.py)
- [orders/serializers.py](file://backend/apps/orders/serializers.py)
- [orders/tasks.py](file://backend/apps/orders/tasks.py)

**Section sources**
- [orders/models.py](file://backend/apps/orders/models.py)
- [orders/views.py](file://backend/apps/orders/views.py)
- [orders/serializers.py](file://backend/apps/orders/serializers.py)
- [orders/tasks.py](file://backend/apps/orders/tasks.py)

### Pricing Module
Responsibilities:
- Pricing rules and quotation engine.
- Estimate calculations based on product attributes, quantities, and discounts.
- Public and authenticated estimate endpoints.

Key elements:
- Models: Product variants, pricing rules, discounts.
- Quotation engine: Computes totals, applies factors (e.g., duplex discount).
- Views: Estimate and quotation endpoints.

Quotation algorithm overview:
```mermaid
flowchart TD
Inputs["Product + Quantity + Options"] --> Base["Base Price Lookup"]
Base --> Adjust["Apply Factors<br/>Duplex, Volume, Promotions"]
Adjust --> Total["Final Quote"]
Total --> Output["Serialize Estimate"]
```

**Diagram sources**
- [pricing/models.py](file://backend/apps/pricing/models.py)
- [pricing/quotation.py](file://backend/apps/pricing/quotation.py)
- [pricing/views.py](file://backend/apps/pricing/views.py)

**Section sources**
- [pricing/models.py](file://backend/apps/pricing/models.py)
- [pricing/quotation.py](file://backend/apps/pricing/quotation.py)
- [pricing/views.py](file://backend/apps/pricing/views.py)

### Payments Module
Responsibilities:
- Checkout initiation, payment lifecycle, and refund handling.
- PayMongo integration for payment creation and webhook verification.
- Scheduled reconciliation of webhooks and refunds.

Key elements:
- Models: Payment intent, transaction records, refund entries.
- Views: Checkout endpoints and webhook receiver.
- Clients: PayMongo API client for creating charges and verifying signatures.
- Tasks: Reconcile webhooks and process refunds.

Checkout sequence:
```mermaid
sequenceDiagram
participant Client as "Client App"
participant CheckoutView as "Payments Checkout View"
participant Service as "Payments Service"
participant PayMongo as "PayMongo Client"
participant Webhook as "Webhook Receiver"
Client->>CheckoutView : POST /api/payments/checkout
CheckoutView->>Service : create_checkout(order)
Service->>PayMongo : create_payment_intent()
PayMongo-->>Service : {payment_url, id}
Service-->>CheckoutView : {payment_url}
CheckoutView-->>Client : redirect_url
PayMongo-->>Webhook : POST /webhook (event)
Webhook->>Service : verify_and_process(event)
Service-->>Webhook : acknowledged
```

**Diagram sources**
- [payments/models.py](file://backend/apps/payments/models.py)
- [payments/views.py](file://backend/apps/payments/views.py)
- [payments/webhook.py](file://backend/apps/payments/webhook.py)
- [payments/paymongo.py](file://backend/apps/payments/paymongo.py)

**Section sources**
- [payments/models.py](file://backend/apps/payments/models.py)
- [payments/views.py](file://backend/apps/payments/views.py)
- [payments/webhook.py](file://backend/apps/payments/webhook.py)
- [payments/paymongo.py](file://backend/apps/payments/paymongo.py)

### Printing Module
Responsibilities:
- Epson Connect integration for device authentication, capability retrieval, and job submission.
- Job staging, lease management, retry/backoff, and reconciliation.
- Polling for status updates and stale detection.

Key elements:
- Models: Print job, device credentials, stage artifacts.
- Epson client: Handles OAuth/device flow, upload, and status queries.
- Tasks: Reconcile print jobs, poll statuses, manage leases.

Epson job flow:
```mermaid
flowchart TD
Prep["Prepare Print Artifacts"] --> Lease["Acquire Lease"]
Lease --> Auth["Authenticate Device"]
Auth --> Upload["Upload to Epson"]
Upload --> Submit["Submit Job"]
Submit --> Poll["Poll Status"]
Poll --> Done{"Status Complete?"}
Done --> |Yes| Release["Release Lease"]
Done --> |No| Retry["Retry with Backoff"]
```

**Diagram sources**
- [printing/models.py](file://backend/apps/printing/models.py)
- [printing/epson.py](file://backend/apps/printing/epson.py)
- [printing/tasks.py](file://backend/apps/printing/tasks.py)

**Section sources**
- [printing/models.py](file://backend/apps/printing/models.py)
- [printing/epson.py](file://backend/apps/printing/epson.py)
- [printing/tasks.py](file://backend/apps/printing/tasks.py)

### Activity Log Module
Responsibilities:
- Record audit events across the system.
- Provide queryable history for compliance and debugging.

Key elements:
- Models: Event entries with contextual metadata.
- Services: Emit events from critical operations.
- Views: Admin and internal querying endpoints.

**Section sources**
- [activitylog/models.py](file://backend/apps/activitylog/models.py)

## Dependency Analysis
External dependencies are declared in `requirements.txt` and consumed throughout the codebase:

- Django and DRF for core framework and REST API.
- SimpleJWT for token-based authentication.
- Pillow, pypdf, pypdfium2 for image/PDF processing.
- requests for HTTP clients (Epson, PayMongo).
- python-dotenv for environment loading.
- gunicorn for WSGI server.
- psycopg[binary] for PostgreSQL driver.
- celery[redis], redis for background tasks and broker/cache.
- cryptography for encryption utilities.
- filetype for MIME detection during uploads.
- prometheus-client for metrics exposure.

```mermaid
graph LR
Django["Django"] --> DRF["DRF"]
DRF --> JWT["SimpleJWT"]
DRF --> Cors["CORS Headers"]
Django --> Pillow["Pillow"]
Django --> PDF["pypdf / pypdfium2"]
Services["Services"] --> Requests["requests"]
Services --> Crypto["cryptography"]
Workers["Celery Workers"] --> Redis["Redis"]
Workers --> Celery["Celery"]
Observability["Prometheus Client"] --> Metrics["Metrics Endpoint"]
```

**Diagram sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [settings.py:125-142](file://backend/print_service/settings.py#L125-L142)
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [settings.py:125-142](file://backend/print_service/settings.py#L125-L142)
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)

## Performance Considerations
- Database selection: Use PostgreSQL in production; SQLite for local development. Connection pooling and timeouts are configurable.
- Caching: Redis-backed cache with key prefix and timeout; locmem fallback in development.
- Task durability: Acknowledge late and reject on worker lost to prevent message loss.
- Time limits: Enforce hard and soft time limits aligned with Epson upload timeouts to avoid killing durable tasks mid-flight.
- Throttling: Per-endpoint rate limits for checkout, tracking, upload, preview, auth, and estimate.
- Upload limits: Memory and total upload sizes constrained by environment variables.
- Retention: Automated cleanup of orphaned and expired files via scheduled tasks.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and diagnostics:
- Missing or invalid request IDs: Ensure clients send valid `X-Request-ID`; middleware generates UUID if absent.
- Health and readiness probes: Use `/api/health/` and `/api/health/live/` for liveness; `/api/health/ready/` for readiness.
- Webhook failures: Verify signature and secret; use `/webhook` alias or canonical `/api/payments/webhook/`.
- Celery connectivity: Check Redis broker URL and result backend; ensure workers consume correct queues.
- Epson integration: Validate client credentials, redirect URI, and mock mode toggles; check capabilities cache TTL and lease seconds.
- Email delivery: Switch from console to SMTP backend; verify host, port, TLS, and timeout.

Operational tips:
- Inspect JSON logs with redaction filter enabled.
- Use Prometheus metrics endpoint for monitoring.
- Review scheduled tasks in Celery Beat schedule for reconciliation and cleanup.

**Section sources**
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)
- [urls.py:11-30](file://backend/print_service/urls.py#L11-L30)
- [settings.py:251-282](file://backend/print_service/settings.py#L251-L282)
- [settings.py:387-426](file://backend/print_service/settings.py#L387-L426)

## Conclusion
The printing service backend is a modular, well-configured Django application that separates concerns across feature apps, enforces robust authentication and permissions, handles file uploads securely, integrates with Epson and PayMongo, and processes work asynchronously with Celery. Centralized settings and middleware provide consistent behavior, observability, and resilience. Following the documented patterns ensures maintainability, scalability, and reliability across environments.

[No sources needed since this section summarizes without analyzing specific files]