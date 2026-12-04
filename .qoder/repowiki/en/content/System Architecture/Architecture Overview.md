# Architecture Overview

<cite>
**Referenced Files in This Document**
- [Print_Service_PRD.md](file://Print_Service_PRD.md)
- [SETUP.md](file://SETUP.md)
- [settings.py](file://backend/print_service/settings.py)
- [celery.py](file://backend/print_service/celery.py)
- [orders/views.py](file://backend/apps/orders/views.py)
- [orders/services/notifications.py](file://backend/apps/orders/services/notifications.py)
- [pricing/models.py](file://backend/apps/pricing/models.py)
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
This document explains the architecture of the printing service as a modular monolith. Django is the central application that owns business logic, data persistence, and API exposure through Django REST Framework. The React frontend communicates with the backend over HTTP. Business domains are separated into dedicated Django apps: accounts, orders, payments, pricing, printing, activitylog, catalogue, promotions, and notifications. Services encapsulate business rules so views remain thin. Asynchronous processing uses Celery for background work such as file processing, email notifications, printer integration reconciliation, and payment webhook reconciliation.

## Project Structure
The repository contains a backend (Django + DRF), a frontend (React + Vite), and shared documentation and configuration files. The backend organizes domain logic under `apps/`, while project-level configuration lives under `print_service/`.

```mermaid
graph TB
subgraph "Frontend"
FE["React + Vite<br/>User interface"]
end
subgraph "Backend (Django)"
API["DRF API Layer<br/>views / serializers / urls"]
SVC["Service Layer<br/>business logic per app"]
APPS["Domain Apps<br/>accounts, orders, payments,<br/>pricing, printing, activitylog,<br/>catalogue, promotions, notifications"]
DB["Database<br/>SQLite (dev) / PostgreSQL (prod)"]
end
subgraph "External Systems"
EPSON["Epson Connect API v2"]
PAYMONGO["PayMongo QR Ph"]
end
subgraph "Async Infrastructure"
REDIS["Redis broker/cache"]
CELERY["Celery workers"]
end
FE --> API
API --> SVC
SVC --> APPS
APPS --> DB
SVC --> EPSON
SVC --> PAYMONGO
SVC --> CELERY
CELERY --> REDIS
```

**Diagram sources**
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:199-206](file://backend/print_service/settings.py#L199-L206)
- [celery.py:14-26](file://backend/print_service/celery.py#L14-L26)

**Section sources**
- [SETUP.md:29-62](file://SETUP.md#L29-L62)
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)

## Core Components
- Presentation layer: React SPA served by Vite; communicates with the backend via HTTP to the `/api` namespace.
- API layer: Django REST Framework exposes endpoints for authentication, orders, payments, catalogue, tracking, and admin operations.
- Service layer: Each domain app provides services that implement business rules, orchestrate external integrations, and persist state through models.
- Data persistence: Django models define entities such as users, orders, files, specifications, payments, print jobs, price rules, and catalogue products.
- Async processing: Celery tasks handle long-running or decoupled work like file processing, email delivery, Epson job reconciliation, and payment webhook reconciliation.

Key responsibilities by domain:
- Accounts: user registration, login, JWT handling, guest access controls.
- Orders: order lifecycle, file management, editing metadata, status transitions, tracking, and review workflow.
- Payments: PayMongo checkout, webhooks, refunds, and balance tracking.
- Pricing: quotation engine, price rules, duplex discount, minimum partial payment settings.
- Printing: Epson Connect API integration, capabilities lookup, job submission, polling, and error handling.
- Activity log: audit trail for important actions.
- Catalogue: fixed-price products, cover images, snapshots, and catalogue-specific ordering rules.
- Promotions: promotional features (present but not required for core flow).
- Notifications: email templates, recipient resolution, and outbox reconciliation.

**Section sources**
- [Print_Service_PRD.md:10-28](file://Print_Service_PRD.md#L10-L28)
- [Print_Service_PRD.md:114-177](file://Print_Service_PRD.md#L114-L177)
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)

## Architecture Overview
The system follows a modular monolith pattern. Django hosts all domains in one process, while clear boundaries separate concerns:
- React renders pages and collects inputs.
- DRF routes requests to view functions/classes that delegate to services.
- Services enforce business rules, call external APIs, and update models.
- Models persist state; Celery performs background work using Redis as broker and result backend.

```mermaid
graph TB
Client["Customer / Admin Browser"]
React["React Frontend"]
DRF["Django REST Framework"]
OrderSvc["Order Services"]
PaymentSvc["Payment Services"]
PriceSvc["Pricing Services"]
PrintSvc["Printing Services"]
NotifSvc["Notification Services"]
Models["Django Models"]
Redis["Redis"]
Celery["Celery Workers"]
Epson["Epson Connect API"]
PayMongo["PayMongo API"]
DB["PostgreSQL / SQLite"]
Client --> React
React --> DRF
DRF --> OrderSvc
DRF --> PaymentSvc
DRF --> PriceSvc
DRF --> PrintSvc
DRF --> NotifSvc
OrderSvc --> Models
PaymentSvc --> Models
PriceSvc --> Models
PrintSvc --> Models
NotifSvc --> Models
OrderSvc --> Celery
PaymentSvc --> Celery
PrintSvc --> Celery
Celery --> Redis
Celery --> Epson
Celery --> PayMongo
Models --> DB
```

**Diagram sources**
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)
- [settings.py:199-206](file://backend/print_service/settings.py#L199-L206)
- [celery.py:14-26](file://backend/print_service/celery.py#L14-L26)

## Detailed Component Analysis

### Modular Monolith Design Pattern
- Single Django project coordinates multiple domain apps.
- Each app owns its models, serializers, views, services, URLs, and tests.
- Cross-app dependencies are minimized; services expose stable interfaces.
- Shared configuration (CORS, auth, caching, Celery, logging) is centralized in project settings.

Benefits:
- Clear separation of concerns without microservice overhead.
- Easier transactions across related entities within the same database.
- Centralized observability and deployment.

**Section sources**
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)
- [settings.py:125-142](file://backend/print_service/settings.py#L125-L142)

### High-Level System Boundaries and HTTP Communication
- The React frontend calls DRF endpoints under `/api`.
- Authentication uses JWT; some endpoints are public (tracking, catalogue listing), others require roles.
- CORS is configured to allow the frontend origin(s).
- Throttling protects sensitive endpoints such as checkout, upload, and estimate.

```mermaid
sequenceDiagram
participant C as "Client Browser"
participant R as "React Frontend"
participant A as "DRF API"
participant OS as "Order Service"
participant PS as "Payment Service"
participant ES as "Epson Service"
participant CS as "Celery Scheduler"
C->>R : "Submit order with files and specs"
R->>A : "POST /api/orders/"
A->>OS : "Create order, validate, persist"
OS-->>A : "Order created with tracking ID"
A-->>R : "201 Created"
R->>A : "POST /api/payments/checkout/"
A->>PS : "Create PayMongo intent / select pay-upon-pickup"
PS-->>A : "Checkout result"
A-->>R : "QR code or confirmation"
Note over CS : "Background tasks scheduled via Beat"
CS->>ES : "Reconcile print jobs periodically"
CS->>PS : "Reconcile webhooks periodically"
```

**Diagram sources**
- [settings.py:180-188](file://backend/print_service/settings.py#L180-L188)
- [settings.py:138-142](file://backend/print_service/settings.py#L138-L142)
- [settings.py:251-282](file://backend/print_service/settings.py#L251-L282)

**Section sources**
- [SETUP.md:764-800](file://SETUP.md#L764-L800)
- [settings.py:180-188](file://backend/print_service/settings.py#L180-L188)

### Service Layer Architecture
- Views perform request/response handling, validation, and permission checks.
- Services contain business logic: quoting, payment orchestration, printer job creation, notification dispatch, and audit logging.
- Services interact with models and external systems through well-defined methods.
- Background tasks are invoked from services or scheduled via Celery Beat.

Example responsibilities:
- Quotation: compute subtotal based on page count, copies, paper size/type, color mode, quality, and duplex factor.
- Payments: create intents, attach payment methods, handle webhooks, track amounts paid and balances due.
- Printing: fetch capabilities, create jobs, upload files, poll status, reconcile errors.
- Notifications: resolve recipients, render messages, enqueue emails, avoid duplicates.

**Section sources**
- [orders/views.py:765-796](file://backend/apps/orders/views.py#L765-L796)
- [orders/services/notifications.py:38-76](file://backend/apps/orders/services/notifications.py#L38-L76)
- [pricing/models.py:39-60](file://backend/apps/pricing/models.py#L39-L60)

### Separation of Concerns: Presentation, API, Business Logic, Persistence
- Presentation: React UI components and pages render forms, previews, and status screens.
- API: DRF endpoints accept JSON/multipart, authenticate, authorize, and serialize responses.
- Business logic: Services implement rules such as quote computation, payment lifecycle, printer mapping, and notification policies.
- Persistence: Django models store entities like User, Order, OrderFile, PrintSpecification, Payment, PrintJob, PriceRule, and CatalogueProduct.

```mermaid
flowchart TD
P["Presentation (React)"] --> AP["API (DRF)"]
AP --> BL["Business Logic (Services)"]
BL --> DS["Data Persistence (Models)"]
BL --> EXT["External Integrations"]
EXT --> EP["Epson Connect API"]
EXT --> PM["PayMongo API"]
```

[No sources needed since this diagram shows conceptual workflow, not actual code structure]

### Asynchronous Processing Model with Celery
- Celery is configured with Redis as broker and result backend.
- Task routing assigns queues: default, printing, notifications, maintenance.
- Scheduled tasks (Beat) reconcile print jobs, payment webhooks/refunds, purge expired files, and retry pending notifications.
- Printer tasks are durable and idempotent at the database lease boundary; time limits protect long uploads.

```mermaid
flowchart TD
Start(["Request or Event"]) --> Enqueue["Enqueue Task"]
Enqueue --> Broker["Redis Broker"]
Broker --> Worker["Celery Worker"]
Worker --> Process["Process Task"]
Process --> Result["Update Database / External API"]
Result --> End(["Done"])
```

**Diagram sources**
- [settings.py:199-206](file://backend/print_service/settings.py#L199-L206)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)
- [celery.py:14-26](file://backend/print_service/celery.py#L14-L26)

**Section sources**
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)
- [celery.py:14-26](file://backend/print_service/celery.py#L14-L26)

### End-to-End Data Flow: From Order Creation to Print Job Execution
This sequence captures the primary customer journey and backend orchestration.

```mermaid
sequenceDiagram
participant U as "User"
participant FE as "React Frontend"
participant ORD as "Orders API"
participant PR as "Pricing Service"
participant PAY as "Payments Service"
participant ADM as "Admin Review"
participant PRI as "Printing Service"
participant EP as "Epson Connect API"
participant CEL as "Celery Tasks"
U->>FE : "Upload files and set print specs"
FE->>ORD : "POST /api/orders/"
ORD->>PR : "Compute quote"
PR-->>ORD : "Subtotal and lines"
ORD-->>FE : "Order created with tracking ID"
FE->>PAY : "POST /api/payments/checkout/"
PAY-->>FE : "QR Ph or pay-upon-pickup result"
Note over ADM : "Paid orders enter review queue"
ADM->>PRI : "Approve and submit to printer"
PRI->>EP : "Create job, upload file, execute"
PRI->>CEL : "Schedule reconciliation and status polling"
CEL-->>PRI : "Update job status"
PRI-->>ADM : "Status reflected in order"
```

**Diagram sources**
- [Print_Service_PRD.md:81-110](file://Print_Service_PRD.md#L81-L110)
- [Print_Service_PRD.md:149-177](file://Print_Service_PRD.md#L149-L177)
- [settings.py:251-282](file://backend/print_service/settings.py#L251-L282)

## Dependency Analysis
- Domain apps depend on shared infrastructure: DRF, JWT, CORS, caching, Celery, and logging.
- Services depend on models and external APIs; they do not embed presentation logic.
- Celery tasks depend on Redis and may call Epson/PayMongo asynchronously.
- Settings centralize cross-cutting concerns, reducing duplication and ensuring consistent behavior.

```mermaid
graph LR
Accounts["accounts"] --> DRF["DRF"]
Orders["orders"] --> DRF
Payments["payments"] --> DRF
Pricing["pricing"] --> DRF
Printing["printing"] --> DRF
ActivityLog["activitylog"] --> DRF
Catalogue["catalogue"] --> DRF
Promotions["promotions"] --> DRF
Notifications["notifications"] --> DRF
DRF --> Settings["Project Settings"]
Orders --> Celery["Celery"]
Payments --> Celery
Printing --> Celery
Notifications --> Celery
Celery --> Redis["Redis"]
```

**Diagram sources**
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)
- [celery.py:14-26](file://backend/print_service/celery.py#L14-L26)

**Section sources**
- [settings.py:34-56](file://backend/print_service/settings.py#L34-L56)
- [celery.py:14-26](file://backend/print_service/celery.py#L14-L26)

## Performance Considerations
- Use Redis cache in production for short-lived lookups and rate limiting.
- Keep Celery task time limits aligned with Epson upload timeouts to avoid worker termination during long transfers.
- Apply throttling to sensitive endpoints (checkout, upload, estimate, auth).
- Prefer asynchronous processing for heavy work: file processing, email sending, printer reconciliation, and webhook retries.
- Configure appropriate prefetch and worker limits to match workload characteristics.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Verify CORS origins when the frontend cannot reach the backend.
- Check JWT expiration and refresh token rotation if authentication fails.
- Inspect Celery logs and queues when tasks appear stuck.
- Confirm Epson mock mode and credentials when printer integration behaves unexpectedly.
- Validate PayMongo webhook secret and events when payment status does not update.
- Ensure media directories exist and are writable for file uploads.

**Section sources**
- [SETUP.md:690-727](file://SETUP.md#L690-L727)
- [settings.py:180-188](file://backend/print_service/settings.py#L180-L188)
- [settings.py:297-325](file://backend/print_service/settings.py#L297-L325)

## Conclusion
The printing service is a modular monolith where Django orchestrates clearly separated business domains. React serves as the presentation layer, DRF exposes a clean API surface, services encapsulate business logic, and models provide persistence. Celery enables reliable asynchronous processing for file handling, notifications, printer integration, and payment reconciliation. This design keeps concerns isolated, supports extensibility, and scales operational complexity through queues and scheduled tasks rather than distributed services.