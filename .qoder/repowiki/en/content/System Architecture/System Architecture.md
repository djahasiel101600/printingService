# System Architecture

<cite>
**Referenced Files in This Document**
- [docker-compose.yml](file://docker-compose.yml)
- [requirements.txt](file://backend/requirements.txt)
- [package.json](file://frontend/package.json)
- [settings.py](file://backend/print_service/settings.py)
- [models.py (orders)](file://backend/apps/orders/models.py)
- [models.py (payments)](file://backend/apps/payments/models.py)
- [models.py (printing)](file://backend/apps/printing/models.py)
- [models.py (accounts)](file://backend/apps/accounts/models.py)
- [models.py (activitylog)](file://backend/apps/activitylog/models.py)
- [openapi.spec](file://openapi.spec)
- [views.py (orders)](file://backend/apps/orders/views.py)
- [serializers.py (accounts)](file://backend/apps/accounts/serializers.py)
- [AdminSettingsPage.tsx](file://frontend/src/pages/AdminSettingsPage.tsx)
- [Print_Service_PRD.md](file://Print_Service_PRD.md)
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
This document describes the architecture of the printingService system: a modular monolith built with Django and Django REST Framework on the backend, and a React 18 + TypeScript frontend. The system manages print orders end to end — from order creation and payment through QR Ph via PayMongo, to approval, segmentation, and execution against Epson Connect API v2. It is deployed with Docker Compose and uses PostgreSQL or SQLite for persistence, Redis for caching and Celery messaging, and Prometheus metrics for observability.

The design emphasizes clear service boundaries between domain apps (accounts, orders, payments, pricing, printing, activity logging), durable asynchronous processing, idempotent external integrations, and an append-only audit trail.

## Project Structure
The repository contains three top-level layers:

- Backend: a Django project under `backend/` with domain apps under `backend/apps/`, shared configuration under `backend/print_service/`, and task orchestration via Celery.
- Frontend: a React application under `frontend/` using Vite, TypeScript, Tailwind CSS, Radix UI, and React Query.
- Deployment: Docker Compose defines the production stack including the backend, worker, beat scheduler, database, cache, and frontend container.

```mermaid
graph TB
subgraph "Frontend"
FE["React App<br/>Vite + TypeScript"]
end
subgraph "Backend Monolith"
DJANGO["Django + DRF"]
APPS["Domain Apps<br/>accounts / orders / payments<br/>pricing / printing / activitylog"]
CELERY["Celery Worker + Beat"]
end
subgraph "Data & Messaging"
DB["PostgreSQL / SQLite"]
REDIS["Redis<br/>Cache + Broker + Results"]
end
subgraph "External Services"
EPSON["Epson Connect API v2"]
PAYMONGO["PayMongo (QR Ph)"]
SMTP["SMTP Email"]
end
FE --> DJANGO
DJANGO --> APPS
APPS --> DB
APPS --> REDIS
CELERY --> REDIS
CELERY --> DB
APPS --> EPSON
APPS --> PAYMONGO
APPS --> SMTP
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)
- [settings.py:200-282](file://backend/print_service/settings.py#L200-L282)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [package.json:1-55](file://frontend/package.json#L1-L55)

## Core Components
- Backend framework: Django 5.2 with DRF, JWT authentication, CORS, and a custom exception handler.
- Frontend framework: React 18, TypeScript, Vite, Tailwind, Radix UI, React Query.
- Persistence: PostgreSQL in production; SQLite fallback for development.
- Caching and tasks: Redis-backed cache and Celery broker/result backend.
- External integrations: Epson Connect API v2 for device authorization, job upload, and status polling; PayMongo for QR Ph checkout and webhooks.
- Observability: JSON logs, Prometheus metrics endpoint, structured request IDs.

Key technology references:
- Django, DRF, SimpleJWT, CorsHeaders, Pillow, pypdf, requests, gunicorn, psycopg, celery, redis, cryptography, prometheus-client.
- React, react-router-dom, axios, @tanstack/react-query, tailwindcss, typescript, vite.

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

## Architecture Overview
The system follows a modular monolith pattern: one Django process exposes REST APIs consumed by the React frontend. Domain logic is split into apps that own their models, serializers, views, and tasks. Long-running work (file processing, Epson uploads, webhook reconciliation, email delivery) runs in Celery workers backed by Redis.

```mermaid
graph TB
Client["Browser / Admin UI"]
Nginx["Nginx (static + reverse proxy)"]
Gunicorn["Gunicorn (WSGI)"]
Router["Django URL Router"]
Accounts["Accounts App"]
Orders["Orders App"]
Payments["Payments App"]
Pricing["Pricing App"]
Printing["Printing App"]
Activity["Activity Log App"]
DB[(PostgreSQL / SQLite)]
Cache["Redis"]
Worker["Celery Worker"]
Beat["Celery Beat"]
Epson["Epson Connect API v2"]
PayMongo["PayMongo"]
Mail["SMTP"]
Client --> Nginx --> Gunicorn --> Router
Router --> Accounts
Router --> Orders
Router --> Payments
Router --> Pricing
Router --> Printing
Router --> Activity
Orders --> DB
Payments --> DB
Printing --> DB
Accounts --> DB
Activity --> DB
Orders --> Cache
Printing --> Cache
Worker --> Cache
Worker --> DB
Beat --> Cache
Printing --> Epson
Payments --> PayMongo
Activity --> Mail
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)
- [settings.py:200-282](file://backend/print_service/settings.py#L200-L282)

## Detailed Component Analysis

### Authentication and Security Model
- JWT-based authentication with short-lived access tokens and rotating refresh cookies for browser sessions. Bearer endpoints remain available for non-browser clients.
- Role model supports client, approver, and admin roles. Approver can review orders without shop configuration access.
- CSRF protection, secure cookie flags, HSTS, and proxy-aware HTTPS handling are configured for production.

```mermaid
classDiagram
class User {
+string email
+string role
+bool email_verified
+is_shop_admin() bool
+is_approver() bool
+can_review_orders() bool
}
class TokenSettings {
+access_lifetime_minutes
+refresh_lifetime_days
+rotate_refresh_tokens
+blacklist_after_rotation
}
class CookieSettings {
+name
+path
+secure
+samesite
}
User --> TokenSettings : "uses"
User --> CookieSettings : "browser session"
```

**Diagram sources**
- [models.py (accounts):5-81](file://backend/apps/accounts/models.py#L5-L81)
- [settings.py:125-158](file://backend/print_service/settings.py#L125-L158)

**Section sources**
- [settings.py:125-158](file://backend/print_service/settings.py#L125-L158)
- [settings.py:358-379](file://backend/print_service/settings.py#L358-L379)
- [models.py (accounts):5-81](file://backend/apps/accounts/models.py#L5-L81)

### Order Lifecycle and Data Model
Orders follow a strict lifecycle: draft, awaiting payment, pending review, revision requested, approved/queued, printing, printed ready, cancelled, completed, and printer-cancelled variants. Each transition is audited and persisted through a lifecycle service.

```mermaid
stateDiagram-v2
[*] --> Draft
Draft --> Awaiting_Payment : "submit order"
Awaiting_Payment --> Pending_Review : "payment confirmed"
Pending_Review --> Revision_Requested : "admin comments"
Revision_Requested --> Pending_Review : "client resubmits"
Pending_Review --> Approved_Queued : "approve"
Approved_Queued --> Printing : "jobs executing"
Printing --> Printed_Ready : "all jobs completed"
Printing --> On_Hold : "printer issue"
Approved_Queued --> Print_Cancelled : "printer dropped job"
Pending_Review --> Cancelled : "cancel"
Printed_Ready --> Completed : "close"
```

**Diagram sources**
- [models.py (orders):27-145](file://backend/apps/orders/models.py#L27-L145)

**Section sources**
- [models.py (orders):27-145](file://backend/apps/orders/models.py#L27-L145)
- [models.py (orders):197-211](file://backend/apps/orders/models.py#L197-L211)

### Payment Processing with PayMongo (QR Ph)
The payment flow creates a PayMongo Payment Intent, generates a QR code for the client to scan, and updates order and payment state upon webhook events. Partial payments are supported, and refunds are recorded as append-only ledger entries.

```mermaid
sequenceDiagram
participant Client as "Client Browser"
participant Backend as "Payments API"
participant Gateway as "PayMongo"
participant Ledger as "Sales Ledger"
Client->>Backend : "Create checkout intent"
Backend->>Gateway : "Create Payment Intent (QR Ph)"
Gateway-->>Backend : "Intent + next_action.image_url"
Backend-->>Client : "QR image URL"
Client->>Gateway : "Scan QR to pay"
Gateway-->>Backend : "Webhook payment.paid"
Backend->>Ledger : "Record payment entry"
Backend-->>Client : "Order updated to pending review"
```

**Diagram sources**
- [models.py (payments):8-58](file://backend/apps/payments/models.py#L8-L58)
- [models.py (payments):191-287](file://backend/apps/payments/models.py#L191-L287)
- [Print_Service_PRD.md:218-224](file://Print_Service_PRD.md#L218-L224)

**Section sources**
- [models.py (payments):8-58](file://backend/apps/payments/models.py#L8-L58)
- [models.py (payments):133-167](file://backend/apps/payments/models.py#L133-L167)
- [models.py (payments):191-287](file://backend/apps/payments/models.py#L191-L287)
- [Print_Service_PRD.md:218-224](file://Print_Service_PRD.md#L218-L224)

### Printing Execution with Epson Connect API v2
After approval, the printing app segments files, creates remote Epson jobs, uploads artifacts, executes them, and polls for completion. Jobs are durable, idempotent, and reconciled by scheduled tasks.

```mermaid
flowchart TD
Start(["Approve Order"]) --> Segment["Segment pages per file"]
Segment --> CreateJob["Create Epson job"]
CreateJob --> Upload["Upload artifact"]
Upload --> Execute["Execute job"]
Execute --> Poll["Poll remote status"]
Poll --> AllDone{"All segments done?"}
AllDone --> |No| Poll
AllDone --> |Yes| Ready["Mark order printed-ready"]
Poll --> Error{"Error or limit exceeded?"}
Error --> |Yes| Fail["Mark job failed / on hold"]
Error --> |No| Poll
```

**Diagram sources**
- [models.py (printing):10-89](file://backend/apps/printing/models.py#L10-L89)
- [openapi.spec:1-800](file://openapi.spec#L1-L800)

**Section sources**
- [models.py (printing):10-89](file://backend/apps/printing/models.py#L10-L89)
- [openapi.spec:1-800](file://openapi.spec#L1-L800)

### Activity Logging and Audit Trail
Every administrative action is appended to an immutable log with actor snapshots, object identifiers, change details, and request correlation. Deletions do not remove historical context.

```mermaid
classDiagram
class ActivityLog {
+actor_email
+action
+object_type
+object_id
+object_repr
+changes
+outcome
+request_id
}
class Order {
+tracking_id
+status
}
ActivityLog --> Order : "references by tracking_id"
```

**Diagram sources**
- [models.py (activitylog):5-40](file://backend/apps/activitylog/models.py#L5-L40)
- [models.py (orders):65-145](file://backend/apps/orders/models.py#L65-L145)

**Section sources**
- [models.py (activitylog):5-40](file://backend/apps/activitylog/models.py#L5-L40)

### Configuration and Environment
Environment variables control database selection, Redis URLs, Celery queues, Epson credentials, PayMongo keys, email backends, security headers, and feature toggles. Production defaults enforce secure cookies, HSTS, and JSON logging.

```mermaid
flowchart TD
Env[".env / docker-compose env"] --> Settings["Django settings"]
Settings --> DB["PostgreSQL / SQLite"]
Settings --> Redis["Redis (cache/broker/results)"]
Settings --> Celery["Celery queues"]
Settings --> Epson["Epson Connect config"]
Settings --> PayMongo["PayMongo config"]
Settings --> Email["Email backend"]
Settings --> Metrics["Prometheus metrics"]
```

**Diagram sources**
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [settings.py:195-379](file://backend/print_service/settings.py#L195-L379)

**Section sources**
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [settings.py:195-379](file://backend/print_service/settings.py#L195-L379)

### Frontend Integration Points
The admin settings page allows toggling mock modes for Epson and PayMongo, configuring credentials, and testing connections. The frontend communicates with the backend via Axios and React Query, consuming the same REST API used by other clients.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant FE as "Frontend"
participant BE as "Backend API"
participant Epson as "Epson Connect"
participant PayMongo as "PayMongo"
Admin->>FE : "Open API Settings"
FE->>BE : "GET payment-settings"
BE-->>FE : "Settings payload"
Admin->>FE : "Toggle Epson mock mode"
FE->>BE : "Update settings"
Admin->>FE : "Connect device"
FE->>BE : "Generate authorization URL"
BE->>Epson : "Authorize (device flow)"
Epson-->>BE : "Callback code"
BE-->>FE : "Complete connection"
Admin->>FE : "Test PayMongo"
FE->>BE : "Simulate webhook"
BE->>PayMongo : "Mock/Simulated response"
```

**Diagram sources**
- [AdminSettingsPage.tsx:105-282](file://frontend/src/pages/AdminSettingsPage.tsx#L105-L282)
- [settings.py:297-325](file://backend/print_service/settings.py#L297-L325)

**Section sources**
- [AdminSettingsPage.tsx:105-282](file://frontend/src/pages/AdminSettingsPage.tsx#L105-L282)
- [settings.py:297-325](file://backend/print_service/settings.py#L297-L325)

## Dependency Analysis
The backend depends on DRF, SimpleJWT, CORS, Celery, Redis, and cryptography. The frontend depends on React, TypeScript, Vite, Tailwind, and React Query. Deployment ties these together with Docker Compose services and health checks.

```mermaid
graph LR
Req["requirements.txt"] --> DRF["DRF + SimpleJWT"]
Req --> Celery["Celery + Redis"]
Req --> Crypto["Cryptography"]
Pkg["package.json"] --> React["React + TS + Vite"]
Pkg --> Query["@tanstack/react-query"]
Compose["docker-compose.yml"] --> Backend["printservice-backend"]
Compose --> Worker["printservice-worker"]
Compose --> Beat["printservice-beat"]
Compose --> DB["printservice-db"]
Compose --> Cache["printservice-redis"]
Compose --> Front["printservice-frontend"]
```

**Diagram sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Performance Considerations
- Use PostgreSQL in production for concurrency and reliability; SQLite is suitable only for local development.
- Tune Celery concurrency, max tasks per child, and time limits to match Epson upload timeouts and network latency.
- Enable Redis-backed cache and Celery broker/results to avoid synchronous I/O bottlenecks.
- Configure Gunicorn workers and threads according to CPU cores and expected load.
- Use Prometheus metrics and JSON logs for monitoring throughput and error rates.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- CORS errors: ensure CORS_ALLOWED_ORIGINS includes the frontend origin.
- 401 Unauthorized: verify token validity and refresh cookie path/secure flags.
- Cannot reach print server: confirm backend is running and VITE_API_URL is correct.
- Files not uploading: check MEDIA_ROOT permissions and persistent volumes.
- Email not sending: verify SMTP settings or inspect console output when DEBUG=True.
- Epson authorization failures: validate client credentials and redirect URI; use device authorization flow.
- PayMongo webhook retries: rely on idempotency keys and reconciliation tasks.

Operational references:
- Setup instructions for Epson device authorization and environment configuration.
- Health checks for backend and frontend containers.
- Backup and restore procedures for PostgreSQL with encrypted bundles.

**Section sources**
- [SETUP.md:413-464](file://SETUP.md#L413-L464)
- [SETUP.md:718-753](file://SETUP.md#L718-L753)

## Conclusion
The printingService system is a well-structured modular monolith that cleanly separates concerns across accounts, orders, payments, pricing, printing, and activity logging. It integrates securely with Epson Connect API v2 and PayMongo, processes work asynchronously with Celery and Redis, and persists critical data in PostgreSQL. The deployment topology is straightforward with Docker Compose, and observability is enabled via structured logs and metrics. This architecture balances operational simplicity with robustness, making it suitable for small-to-medium print shops while remaining extensible for future growth.

[No sources needed since this section summarizes without analyzing specific files]