# Technology Stack

<cite>
**Referenced Files in This Document**
- [requirements.txt](file://backend/requirements.txt)
- [settings.py](file://backend/print_service/settings.py)
- [docker-compose.yml](file://docker-compose.yml)
- [package.json](file://frontend/package.json)
- [vite.config.ts](file://frontend/vite.config.ts)
- [DOCKER.md](file://DOCKER.md)
- [SETUP.md](file://SETUP.md)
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
This document describes the technology stack powering printingService. It covers backend and frontend frameworks, databases, caching, asynchronous processing, external integrations, containerization, version compatibility, dependency management, and development tools. The goal is to help developers understand what technologies are used, why they are chosen, and how they fit together during development and production.

## Project Structure
The repository contains a Django-based backend under `backend/`, a React + TypeScript frontend under `frontend/`, Docker Compose orchestration at the root, and documentation for deployment and setup.

```mermaid
graph TB
subgraph "Frontend"
FE["React 18<br/>TypeScript<br/>Vite<br/>Tailwind CSS<br/>Radix UI<br/>TanStack Query"]
end
subgraph "Backend"
DJ["Django 5.2<br/>Django REST Framework"]
DRF["JWT Authentication<br/>CORS<br/>Throttling"]
DB[("PostgreSQL 16<br/>or SQLite")]
REDIS[("Redis 7")]
CELERY["Celery Workers<br/>Beat Scheduler"]
end
subgraph "External Services"
EPSON["Epson Connect API v2"]
PAYMONGO["PayMongo QR Ph"]
SMTP["SMTP Email Server"]
end
FE --> DJ
DJ --> DB
DJ --> REDIS
DJ --> CELERY
CELERY --> REDIS
DJ --> EPSON
DJ --> PAYMONGO
DJ --> SMTP
```

**Diagram sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)
- [settings.py:297-347](file://backend/print_service/settings.py#L297-L347)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [package.json:14-53](file://frontend/package.json#L14-L53)

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)

## Core Components
- Backend framework: Django 5.2 with Django REST Framework for APIs.
- Database: PostgreSQL in production; SQLite available for development.
- Caching and task queue: Redis for cache, Celery broker, and result backend.
- Asynchronous processing: Celery workers and beat scheduler.
- Frontend: React 18 with TypeScript, Vite build tooling, Tailwind CSS, Radix UI components, and TanStack Query for data fetching.
- External integrations: Epson Connect API v2 for printer communication, PayMongo for QR Ph payments, and SMTP for email delivery.
- Containerization: Docker Compose orchestrates backend, worker, beat, frontend, database, and Redis.

Key configuration surfaces:
- Python dependencies and versions are declared in `backend/requirements.txt`.
- Runtime behavior, database selection, Redis URLs, Celery settings, Epson/PayMongo/Email options, and security flags live in `backend/print_service/settings.py`.
- Service topology, environment variables, health checks, volumes, and networks are defined in `docker-compose.yml`.
- Frontend dependencies, scripts, and test configuration are declared in `frontend/package.json` and `frontend/vite.config.ts`.

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)
- [settings.py:297-347](file://backend/print_service/settings.py#L297-L347)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [vite.config.ts:1-25](file://frontend/vite.config.ts#L1-L25)

## Architecture Overview
The application runs as multiple containers orchestrated by Docker Compose. Nginx serves the built React SPA and proxies `/api` to the Django backend. The backend exposes REST endpoints, persists data in PostgreSQL, uses Redis for caching and Celery messaging, and integrates with Epson Connect and PayMongo. Celery workers process print jobs, reconcile statuses, and send emails.

```mermaid
sequenceDiagram
participant Browser as "Browser"
participant Nginx as "Nginx (SPA)"
participant Django as "Django REST API"
participant DB as "PostgreSQL"
participant Cache as "Redis"
participant Worker as "Celery Worker"
participant Epson as "Epson Connect API v2"
participant Pay as "PayMongo"
participant Mail as "SMTP Server"
Browser->>Nginx : GET / (SPA)
Nginx-->>Browser : Static assets
Browser->>Django : POST /api/orders/
Django->>DB : Persist order
Django->>Cache : Store session/cache
Django->>Worker : Enqueue print job
Worker->>Epson : Upload and submit print job
Worker-->>Django : Update job status
Browser->>Django : POST /api/payments/checkout/
Django->>Pay : Create payment intent
Pay-->>Django : Webhook confirmation
Worker->>Mail : Send notification email
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)
- [settings.py:297-347](file://backend/print_service/settings.py#L297-L347)

## Detailed Component Analysis

### Backend Technologies
- Django 5.2 provides the web framework, ORM, admin interface, and middleware stack.
- Django REST Framework defines API serializers, parsers, pagination, throttling, and exception handling.
- JWT authentication is provided by `djangorestframework-simplejwt`.
- CORS headers are enabled via `django-cors-headers`.
- Image and PDF utilities include Pillow, pypdf, and pypdfium2.
- HTTP client usage relies on `requests`.
- Environment loading uses `python-dotenv`.
- Production WSGI server is Gunicorn.
- Database driver is `psycopg[binary]` for PostgreSQL.
- Asynchronous tasks use Celery with Redis as broker and result backend.
- Security and cryptography rely on `cryptography`.
- File type detection uses `filetype`.
- Metrics exposure uses `prometheus-client`.

Version constraints ensure compatibility across the stack. For example, Django is pinned to `>=5.2,<5.3`, DRF to `>=3.16,<4`, Celery to `>=5.4,<6`, and Redis to `>=5.0,<7`.

Rationale:
- Django and DRF provide a mature, secure, and extensible foundation for business logic and APIs.
- PostgreSQL offers robust transactional guarantees and performance for production workloads.
- Redis enables low-latency caching and reliable message passing for Celery.
- Celery decouples long-running or I/O-bound operations such as file processing and printer communication.
- Gunicorn scales request handling independently from background workers.

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [settings.py:34-68](file://backend/print_service/settings.py#L34-L68)
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)

### Frontend Technologies
- React 18 powers the user interface.
- TypeScript adds static typing for safer development.
- Vite provides fast development server and optimized builds.
- Tailwind CSS handles utility-first styling.
- Radix UI supplies accessible primitives such as dialogs, select, tabs, and progress.
- TanStack Query manages server state, caching, and data synchronization.
- Axios handles HTTP requests.
- Testing uses Vitest with jsdom and React Testing Library.

Build and script configuration lives in `frontend/package.json` and `frontend/vite.config.ts`. The Vite config sets up the React plugin, path aliasing, dev server host/port, and test globals/environment.

Rationale:
- React and TypeScript improve maintainability and developer experience.
- Vite accelerates iteration and produces efficient production bundles.
- Tailwind and Radix enable rapid, consistent, and accessible UI development.
- TanStack Query centralizes data fetching and caching strategies.

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [vite.config.ts:1-25](file://frontend/vite.config.ts#L1-L25)

### Database Storage
- Production uses PostgreSQL 16 via the `postgres` engine.
- Development can fall back to SQLite when `DB_ENGINE` is not set to `postgres`.
- Connection parameters such as name, user, password, host, port, timeouts, and max connections are read from environment variables.

Rationale:
- PostgreSQL supports concurrent access, complex queries, and reliability required for orders, payments, and audit logs.
- SQLite simplifies local development without additional services.

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)

### Caching and Task Queue
- Redis is used for:
  - Application cache (`CACHE_REDIS_URL`).
  - Celery broker (`CELERY_Broker_URL`).
  - Celery result backend (`CELERY_RESULT_BACKEND`).
- Celery workers run durable tasks with late acknowledgment and rejection on worker loss to avoid losing print jobs.
- Celery beat schedules periodic reconciliation and cleanup tasks.

Rationale:
- Redis provides high-throughput caching and reliable task distribution.
- Celery isolates heavy or network-bound work from request threads.
- Scheduled tasks keep print job states, orphaned files, and payment reconciliations consistent.

**Section sources**
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)
- [docker-compose.yml:282-301](file://docker-compose.yml#L282-L301)

### Asynchronous Processing
- Celery workers consume queues named `default`, `printing`, `notifications`, and `maintenance`.
- Concurrency and per-child task limits are configurable through environment variables.
- Beat schedule includes tasks for stalled file processing, orphan cleanup, expired file purging, Epson job reconciliation, email outbox retry, and payment webhook/refund reconciliation.

Rationale:
- Dedicated queues isolate critical paths like printing and notifications.
- Scheduling ensures resilience against transient failures and keeps system state synchronized.

**Section sources**
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-L195)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)

### External Integrations

#### Epson Connect API v2
- Base endpoints for API, upload, and auth are configured via environment variables.
- Device authorization uses an authorization-code flow; refresh tokens are persisted and renewed automatically.
- Mock mode allows development without a real printer.
- OpenAPI specification documents supported endpoints and examples.

Rationale:
- Epson Connect API v2 standardizes device discovery, capability checks, and print job submission.
- Refresh-token persistence avoids manual credential rotation and survives rebuilds.

**Section sources**
- [settings.py:297-318](file://backend/print_service/settings.py#L297-L318)
- [docker-compose.yml:45-59](file://docker-compose.yml#L45-L59)
- [openapi.spec:540-3050](file://openapi.spec#L540-L3050)
- [SETUP.md:376-493](file://SETUP.md#L376-L493)
- [DOCKER.md:392-438](file://DOCKER.md#L392-L438)

#### PayMongo QR Ph Payments
- Mock mode simulates checkout flows without real charges.
- Secret key and webhook secret are required for live operation.
- Frontend URL is used for redirect after payment.

Rationale:
- PayMongo provides QR Ph payment support suitable for Philippine customers.
- Mock mode enables full integration testing without financial transactions.

**Section sources**
- [settings.py:320-325](file://backend/print_service/settings.py#L320-L325)
- [docker-compose.yml:60-64](file://docker-compose.yml#L60-L64)
- [SETUP.md:495-565](file://SETUP.md#L495-L565)

#### SMTP Email Delivery
- Default backend switches between console logging in debug and SMTP in production.
- Host, port, TLS, timeout, and master switch control email behavior.
- Notifications are sent on order placement and status transitions.

Rationale:
- Console backend keeps initial setup simple; SMTP delivers real customer notifications.
- Timeout and master switch prevent mail failures from blocking order workflows.

**Section sources**
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)
- [docker-compose.yml:66-76](file://docker-compose.yml#L66-L76)
- [SETUP.md:567-615](file://SETUP.md#L567-L615)

### Version Compatibility Requirements
- Python packages are constrained to compatible ranges in `requirements.txt`.
- Node packages are declared in `frontend/package.json` with caret ranges.
- Docker images pin major versions for PostgreSQL and Redis.

Examples:
- Django `>=5.2,<5.3`.
- DRF `>=3.16,<4`.
- Celery `>=5.4,<6`.
- Redis `>=5.0,<7`.
- PostgreSQL image `postgres:16-alpine`.
- Redis image `redis:7-alpine`.

Rationale:
- Pinning ranges prevents unexpected breaking changes while allowing patch updates.
- Major-version pins for infrastructure images ensure predictable behavior.

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [package.json:14-53](file://frontend/package.json#L14-L53)
- [docker-compose.yml:263-301](file://docker-compose.yml#L263-L301)

### Dependency Management Strategies
- Backend dependencies are managed with pip and `requirements.txt`.
- Frontend dependencies are managed with npm and `package.json`.
- Environment variables drive runtime configuration for both backend and frontend.
- Docker Compose injects secrets and service URLs into containers.

Best practices:
- Keep `.env` files out of version control.
- Use separate development and production environment templates.
- Validate required variables at startup where possible.

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [SETUP.md:158-221](file://SETUP.md#L158-L221)

### Rationale for Technology Choices
- Django and DRF offer a cohesive ecosystem for models, serialization, permissions, and admin.
- PostgreSQL provides strong consistency and scalability for financial and operational data.
- Redis enables fast caching and reliable task queuing.
- Celery separates request-time work from background processing.
- React, TypeScript, Vite, Tailwind, and Radix deliver a modern, accessible, and maintainable frontend.
- Epson Connect API v2 standardizes printer communication.
- PayMongo supports localized QR Ph payments.
- SMTP integrates with existing email providers for notifications.

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)
- [settings.py:297-347](file://backend/print_service/settings.py#L297-L347)
- [package.json:14-53](file://frontend/package.json#L14-L53)

### Development Tools
- Docker Compose orchestrates all services, including backend, worker, beat, frontend, database, and Redis.
- Git is used for version control (repository structure implies standard Git workflow).
- Backend tests run via Django’s test runner.
- Frontend tests run via Vitest with jsdom and React Testing Library.

Operational notes:
- Health checks validate backend readiness, frontend availability, database connectivity, and Redis ping.
- Logging is structured and configurable for production.

**Section sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [package.json:6-12](file://frontend/package.json#L6-L12)
- [package.json:38-53](file://frontend/package.json#L38-L53)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

## Dependency Analysis
The following diagram shows how core modules depend on each other and on external services.

```mermaid
graph LR
DJ["Django App"] --> DRF["DRF"]
DJ --> JWT["simplejwt"]
DJ --> CORS["corsheaders"]
DJ --> DBP["PostgreSQL Driver"]
DJ --> REDIS["Redis Client"]
DJ --> CEL["Celery"]
DJ --> EPSON["Epson Connect API"]
DJ --> PAY["PayMongo API"]
DJ --> SMTP["SMTP Backend"]
CEL --> REDIS
REDIS --> CACHE["Cache Backend"]
```

**Diagram sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)
- [settings.py:297-347](file://backend/print_service/settings.py#L297-L347)

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)
- [settings.py:297-347](file://backend/print_service/settings.py#L297-L347)

## Performance Considerations
- Use PostgreSQL for production to benefit from connection pooling, indexing, and concurrency.
- Enable Redis cache for frequently accessed data and reduce database load.
- Tune Celery concurrency and task time limits based on Epson upload timeouts and worker capacity.
- Configure Gunicorn workers and threads according to CPU cores and expected traffic.
- Use structured JSON logging and metrics endpoints for observability.
- Limit upload sizes and enforce retention policies to manage storage growth.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- CORS errors: Ensure `CORS_ALLOWED_ORIGINS` includes the frontend origin.
- Authentication failures: Verify JWT configuration and cookie settings.
- Epson connection failures: Confirm app credentials, redirect URI, and device authorization flow.
- PayMongo checkout failures: Check mock mode, secret keys, webhook events, and error responses.
- Email not sending: Validate SMTP settings and master switch.
- Database connectivity: Confirm `DB_ENGINE`, credentials, host, and port.
- Redis connectivity: Verify `REDIS_URL`, `CACHE_REDIS_URL`, and broker/result URLs.

Operational checks:
- Backend health endpoint.
- Frontend readiness probe.
- Database readiness with `pg_isready`.
- Redis ping via CLI.

**Section sources**
- [SETUP.md:690-727](file://SETUP.md#L690-L727)
- [DOCKER.md:378-388](file://DOCKER.md#L378-L388)
- [settings.py:180-194](file://backend/print_service/settings.py#L180-L194)
- [settings.py:297-347](file://backend/print_service/settings.py#L297-L347)

## Conclusion
printingService combines a robust Django backend with a modern React frontend, backed by PostgreSQL and Redis, and powered by Celery for asynchronous work. External integrations with Epson Connect API v2, PayMongo, and SMTP complete the workflow. Docker Compose standardizes deployment, while environment-driven configuration and clear version constraints support safe upgrades. Following the documented best practices will help teams develop, deploy, and operate the system reliably.

[No sources needed since this section summarizes without analyzing specific files]