# Django Configuration

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [urls.py](file://backend/print_service/urls.py)
- [middleware.py](file://backend/print_service/middleware.py)
- [logging.py](file://backend/print_service/logging.py)
- [celery.py](file://backend/print_service/celery.py)
- [production_checks.py](file://backend/print_service/production_checks.py)
- [entrypoint.sh](file://backend/entrypoint.sh)
- [Dockerfile](file://backend/Dockerfile)
- [docker-compose.yml](file://docker-compose.yml)
- [manage.py](file://backend/manage.py)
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
This document explains the Django configuration for the printing service backend. It covers centralized settings, database selection, middleware stack, security posture, logging and observability, environment variable management, URL routing, app registration, Celery integration, Docker entrypoint behavior, containerized deployment considerations, and development versus production differences. Practical examples and troubleshooting tips are included to help you configure and operate the service reliably.

## Project Structure
The backend is a standard Django project under `backend/`. The central configuration lives in `print_service/settings.py`, with supporting modules for URLs, middleware, logging, Celery, and production checks. Containerization uses a Python slim image, an entrypoint script, and a Compose stack that provisions Postgres and Redis alongside the application.

```mermaid
graph TB
subgraph "Backend"
A["print_service/settings.py"]
B["print_service/urls.py"]
C["print_service/middleware.py"]
D["print_service/logging.py"]
E["print_service/celery.py"]
F["print_service/production_checks.py"]
G["manage.py"]
end
subgraph "Container"
H["Dockerfile"]
I["entrypoint.sh"]
end
subgraph "Orchestration"
J["docker-compose.yml"]
end
H --> I
I --> A
A --> B
A --> C
A --> D
A --> E
A --> F
G --> A
J --> H
```

**Diagram sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [urls.py:1-37](file://backend/print_service/urls.py#L1-L37)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)
- [production_checks.py:1-126](file://backend/print_service/production_checks.py#L1-L126)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [manage.py:1-23](file://backend/manage.py#L1-L23)

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [urls.py:1-37](file://backend/print_service/urls.py#L1-L37)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [manage.py:1-23](file://backend/manage.py#L1-L23)

## Core Components
- Centralized settings: Environment-driven configuration for databases, apps, middleware, security, caching, Celery, Epson, PayMongo, email, logging, and metrics.
- URL routing: Health endpoints, admin, webhook alias, promotion landing, and per-app API namespaces.
- Middleware: Request ID correlation, CORS, security headers, sessions, CSRF, auth, messages, clickjacking protection.
- Logging: Structured JSON or text output with automatic redaction of sensitive data and request correlation.
- Celery: Task routing by queue, durable execution, scheduled tasks via Beat.
- Production checks: Fail-fast validation for secrets, database engine, Redis passwords, HTTPS/HSTS, cookies, CORS, CSRF, and more.
- Entrypoint: Dependency readiness, migrations, static collection, optional demo seeding, and Gunicorn launch.
- Docker: Image build, healthcheck, unprivileged user, persistent volumes, and Compose services for backend, worker, beat, frontend, Postgres, and Redis.

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [urls.py:1-37](file://backend/print_service/urls.py#L1-L37)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)
- [production_checks.py:1-126](file://backend/print_service/production_checks.py#L1-L126)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)

## Architecture Overview
The backend runs as a Django + DRF application served by Gunicorn inside a container. Requests flow through middleware, reach URL routes, and dispatch to app views. Background work is handled by Celery workers and Beat using Redis as broker and result backend. Postgres stores application data; Redis provides caching and task coordination. Static assets are collected and served by Django during development or by a reverse proxy in production.

```mermaid
graph TB
Client["Client / Browser"] --> Proxy["Reverse Proxy / Tunnel"]
Proxy --> Backend["Gunicorn (Django)"]
Backend --> DB["PostgreSQL"]
Backend --> Cache["Redis (Cache)"]
Backend --> Broker["Redis (Celery Broker)"]
Worker["Celery Worker"] --> Broker
Worker --> DB
Beat["Celery Beat"] --> Broker
Beat --> DB
```

**Diagram sources**
- [docker-compose.yml:91-318](file://docker-compose.yml#L91-L318)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:199-282](file://backend/print_service/settings.py#L199-L282)
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)

## Detailed Component Analysis

### Settings and Environment Management
- Environment loading: `.env` from the backend directory is loaded at import time.
- Mode detection: `DJANGO_ENV` controls `PRODUCTION_MODE`, which switches defaults for debug, cache backend, media root, and security flags.
- Helpers: `env_bool` and `env_list` normalize boolean and comma-separated lists.
- Database: Switches between PostgreSQL and SQLite based on `DB_ENGINE`; defaults to PostgreSQL in production.
- Apps and middleware: Standard Django contrib apps plus DRF, JWT blacklist, CORS, and custom request ID middleware.
- Security: Secure headers, cookie flags, proxy header handling, CSRF trusted origins, and upload size limits derived from business settings.
- Caching and Celery: Redis-backed cache and task broker/result backend; durable task execution; scheduled jobs via Beat.
- Epson and PayMongo: Mock modes for development; live credentials required in production.
- Email: Console backend in debug, SMTP otherwise; master switch for notifications.
- Logging: Configurable level and format; structured JSON in production; redaction filter applied globally.

```mermaid
flowchart TD
Start(["Settings Import"]) --> LoadEnv["Load .env"]
LoadEnv --> DetectMode{"DJANGO_ENV == 'production'?"}
DetectMode --> |Yes| ProdDefaults["Enable secure defaults<br/>PostgreSQL, Redis cache, HSTS, secure cookies"]
DetectMode --> |No| DevDefaults["SQLite, LocMem cache, relaxed security"]
ProdDefaults --> BuildConfig["Build DATABASES, CACHES, CELERY,<br/>SECURE_*, EMAIL, LOGGING"]
DevDefaults --> BuildConfig
BuildConfig --> End(["Settings Ready"])
```

**Diagram sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)

### URL Routing and App Registration
- Root URLs include health, metrics, admin, and per-app API namespaces under `/api/`.
- Webhook alias supports legacy dashboards while canonical endpoint remains under payments.
- Promotion landing route serves marketing pages.
- Static files are served for admin during development.

```mermaid
flowchart LR
Root["/"] --> Health["/api/health*"]
Root --> Metrics["/api/metrics/"]
Root --> Admin["/django-admin/"]
Root --> Accounts["/api/accounts/*"]
Root --> Catalogue["/api/catalogue/*"]
Root --> Promotions["/api/promotions/*"]
Root --> Pricing["/api/pricing/*"]
Root --> Orders["/api/orders/*"]
Root --> Payments["/api/payments/*"]
Root --> Printing["/api/printing/*"]
Root --> Activity["/api/activitylog/*"]
Root --> Webhook["/webhook"]
Root --> Landing["/offers/<slug>/"]
```

**Diagram sources**
- [urls.py:1-37](file://backend/print_service/urls.py#L1-L37)

**Section sources**
- [urls.py:1-37](file://backend/print_service/urls.py#L1-L37)

### Middleware Stack and Request Correlation
- Custom `RequestIdMiddleware` injects a stable request ID, attaches it to responses, logs completion events, and sanitizes paths.
- Exception handling returns a uniform JSON error for API and webhook paths.
- Standard middleware handles CORS, security headers, sessions, CSRF, authentication, messages, and clickjacking.

```mermaid
sequenceDiagram
participant C as "Client"
participant M as "RequestIdMiddleware"
participant R as "Router"
participant V as "View"
C->>M : HTTP Request
M->>M : Generate/validate X-Request-ID
M->>R : Forward request
R->>V : Dispatch to view
V-->>R : Response
R-->>M : Response
M->>M : Attach X-Request-ID, log event
M-->>C : HTTP Response
```

**Diagram sources**
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)

**Section sources**
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)

### Logging and Observability
- RedactingFilter strips sensitive values from messages and arguments.
- JsonFormatter emits structured JSON including timestamp, level, logger, event, message, and request_id.
- StandardFormatter produces human-readable logs with redaction.
- Loggers are configured for Django internals, application code, Celery, and request-specific channels.

```mermaid
classDiagram
class RedactingFilter {
+filter(record) bool
}
class JsonFormatter {
+format(record) string
}
class StandardFormatter {
+format(record) string
}
RedactingFilter <.. JsonFormatter : "uses redacted context"
RedactingFilter <.. StandardFormatter : "uses redacted context"
```

**Diagram sources**
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)

**Section sources**
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)

### Celery Integration and Scheduling
- Celery app reads Django settings with a `CELERY` namespace.
- Task routing assigns queues: default, printing, notifications, maintenance.
- Global annotations ensure late acks and rejection on worker loss for durability.
- Beat schedules periodic reconciliation, cleanup, and retry tasks.

```mermaid
flowchart TD
A["Celery App"] --> B["Task Routes"]
B --> Q1["default"]
B --> Q2["printing"]
B --> Q3["notifications"]
B --> Q4["maintenance"]
C["Beat Scheduler"] --> B
D["Workers"] --> Q1
D --> Q2
D --> Q3
D --> Q4
```

**Diagram sources**
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)

**Section sources**
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)

### Production Checks
- Validates secret strength, DEBUG flag, database engine, Redis passwords, mock modes, encryption key, metrics token, SMTP host, allowed hosts, CORS/CSRF origins, HTTPS usage, and secure cookie/HSTS settings.
- Designed to fail fast before serving traffic in production.

```mermaid
flowchart TD
Start(["validate_production_settings"]) --> CheckSecret["Check SECRET_KEY length and randomness"]
CheckSecret --> CheckDebug["Ensure DEBUG=False"]
CheckDebug --> CheckDB["Require PostgreSQL"]
CheckDB --> CheckRedis["Validate Redis URLs and passwords"]
CheckRedis --> CheckMocks["Disable mock modes"]
CheckMocks --> CheckEmail["Configure SMTP and sender"]
CheckEmail --> CheckSecurity["HSTS, secure cookies, redirects"]
CheckSecurity --> Errors{"Any errors?"}
Errors --> |Yes| Report["Return actionable errors"]
Errors --> |No| Pass["Proceed"]
```

**Diagram sources**
- [production_checks.py:1-126](file://backend/print_service/production_checks.py#L1-L126)

**Section sources**
- [production_checks.py:1-126](file://backend/print_service/production_checks.py#L1-L126)

### Docker Entrypoint and Container Lifecycle
- Validates production configuration when running in production mode.
- Waits for Postgres if using PostgreSQL.
- Skips web-only steps for worker/beat containers when explicit commands are provided.
- Applies migrations and collects static assets unless disabled.
- Optionally seeds demo data.
- Launches Gunicorn with configurable workers, threads, timeouts, and keep-alive.

```mermaid
flowchart TD
Entry(["Container Start"]) --> EnvCheck{"DJANGO_ENV == 'production'?"}
EnvCheck --> |Yes| Validate["Run validate_production"]
EnvCheck --> |No| SkipValidate["Skip validation"]
Validate --> WaitDB{"DB_ENGINE == 'postgres'?"}
SkipValidate --> WaitDB
WaitDB --> |Yes| PingDB["Wait for postgres socket"]
WaitDB --> |No| Next["Continue"]
PingDB --> Next
Next --> CmdCheck{"Explicit command given?"}
CmdCheck --> |Yes| ExecCmd["exec $*"]
CmdCheck --> |No| Migrate{"RUN_MIGRATIONS?"}
Migrate --> |Yes| Apply["migrate + collectstatic"]
Migrate --> |No| SeedCheck{"RUN_SEED_DEMO?"}
Apply --> SeedCheck
SeedCheck --> |Yes| Seed["seed_demo"]
SeedCheck --> |No| Gunicorn["Start gunicorn"]
Seed --> Gunicorn
```

**Diagram sources**
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

**Section sources**
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

### Dockerfile and Image Hardening
- Uses a minimal Python base image and installs PostgreSQL client tools for backups.
- Installs dependencies first to optimize layer caching.
- Creates persistent directories and an unprivileged user.
- Normalizes line endings and installs the entrypoint script.
- Exposes port 8000 and defines a healthcheck against the readiness endpoint.

**Section sources**
- [Dockerfile:1-56](file://backend/Dockerfile#L1-L56)

### Compose Services and Deployment Considerations
- Backend service depends on healthy Postgres and Redis, mounts persistent volumes for data and media, and logs to json-file with rotation.
- Worker and beat services reuse the same image, disable migrations, and run Celery components with appropriate concurrency and scheduling.
- Frontend service builds with API URL injection and exposes a readiness probe.
- Postgres and Redis use dedicated volumes and healthchecks.
- Backup profile runs a backup tool with encrypted outputs and offsite destinations.

```mermaid
graph TB
Backend["printservice-backend"] --> DB["printservice-db"]
Backend --> Redis["printservice-redis"]
Worker["printservice-worker"] --> DB
Worker --> Redis
Beat["printservice-beat"] --> DB
Beat --> Redis
Frontend["printservice-frontend"] --> Backend
```

**Diagram sources**
- [docker-compose.yml:91-318](file://docker-compose.yml#L91-L318)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)

### Development vs Production Differences
- Debugging: `DEBUG` defaults to True in development and False in production.
- Database: SQLite by default in development; PostgreSQL required in production.
- Cache: LocMem in development; Redis in production.
- Media: Private media root in production; local media in development.
- Security: HSTS, secure cookies, SSL redirect, and strict CORS/CSRF enforced in production.
- Email: Console backend in debug; SMTP in production.
- Logging: Text format in development; JSON with redaction in production.
- Mocks: Epson and PayMongo mocks enabled in development; disabled in production.

**Section sources**
- [settings.py:17-31](file://backend/print_service/settings.py#L17-L31)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:168-176](file://backend/print_service/settings.py#L168-L176)
- [settings.py:209-221](file://backend/print_service/settings.py#L209-L221)
- [settings.py:297-325](file://backend/print_service/settings.py#L297-L325)
- [settings.py:327-348](file://backend/print_service/settings.py#L327-L348)
- [settings.py:358-379](file://backend/print_service/settings.py#L358-L379)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

## Dependency Analysis
- Settings depend on environment variables and load dotenv early.
- URLs include app namespaces and rely on app-level URL modules.
- Middleware integrates with logging for request correlation and exception handling.
- Celery reads Django settings via namespace and discovers tasks automatically.
- Entrypoint orchestrates dependency readiness and lifecycle steps.
- Compose wires services together with healthchecks and volumes.

```mermaid
graph LR
Settings["settings.py"] --> URLs["urls.py"]
Settings --> Middleware["middleware.py"]
Settings --> Logging["logging.py"]
Settings --> Celery["celery.py"]
Entrypoint["entrypoint.sh"] --> Settings
Entrypoint --> Manage["manage.py"]
Compose["docker-compose.yml"] --> Entrypoint
Compose --> Dockerfile["Dockerfile"]
```

**Diagram sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [urls.py:1-37](file://backend/print_service/urls.py#L1-L37)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [manage.py:1-23](file://backend/manage.py#L1-L23)

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [urls.py:1-37](file://backend/print_service/urls.py#L1-L37)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [celery.py:1-28](file://backend/print_service/celery.py#L1-L28)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [manage.py:1-23](file://backend/manage.py#L1-L23)

## Performance Considerations
- Use PostgreSQL and Redis in production for scalability and reliability.
- Tune Gunicorn workers and threads based on CPU cores and workload characteristics.
- Configure Celery concurrency and max tasks per child to balance throughput and memory.
- Enable durable task execution and reject-on-worker-lost to prevent job loss.
- Set appropriate cache timeouts and consider separate Redis databases for cache and broker.
- Restrict upload sizes and order file counts to protect resources.
- Use structured JSON logging in production for efficient parsing and aggregation.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Startup fails due to missing secrets: Ensure `SECRET_KEY`, `DB_PASSWORD`, `REDIS_PASSWORD`, `FIELD_ENCRYPTION_KEY`, and provider keys are set. Run `validate_production` in production mode to surface issues.
- Database not reachable: Verify `DB_HOST`, `DB_PORT`, and network connectivity; the entrypoint waits for Postgres before proceeding.
- CORS or CSRF failures: Confirm `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` include exact HTTPS origins used by the frontend.
- Admin login redirects loop behind a proxy: Ensure `SECURE_PROXY_SSL_HEADER` matches the forwarded protocol and `CSRF_TRUSTED_ORIGINS` includes the proxy domain.
- Emails not delivered: In production, set `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, and credentials; verify `EMAIL_NOTIFICATIONS_ENABLED`.
- Celery tasks not executing: Check broker and result backend URLs, queue names, and worker logs; confirm Beat schedule exists and is persisted.
- Healthcheck failing: Confirm the readiness endpoint responds and that `X-Forwarded-Proto` is set by the proxy.

**Section sources**
- [production_checks.py:1-126](file://backend/print_service/production_checks.py#L1-L126)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [settings.py:327-348](file://backend/print_service/settings.py#L327-L348)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)
- [Dockerfile:51-56](file://backend/Dockerfile#L51-L56)

## Conclusion
The printing service backend uses a centralized, environment-driven Django configuration that scales from local development to hardened production deployments. Settings control database selection, middleware, security, caching, background jobs, integrations, and logging. The entrypoint and Dockerfile provide robust container lifecycle management, while Compose orchestrates all services with healthchecks and persistent storage. Following the configuration patterns and troubleshooting guidance here will help you deploy and operate the service reliably across environments.

[No sources needed since this section summarizes without analyzing specific files]