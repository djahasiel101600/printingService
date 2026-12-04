# Deployment Architecture

<cite>
**Referenced Files in This Document**
- [docker-compose.yml](file://docker-compose.yml)
- [backend/Dockerfile](file://backend/Dockerfile)
- [frontend/Dockerfile](file://frontend/Dockerfile)
- [frontend/nginx.conf](file://frontend/nginx.conf)
- [backend/entrypoint.sh](file://backend/entrypoint.sh)
- [backend/print_service/settings.py](file://backend/print_service/settings.py)
- [backend/print_service/urls.py](file://backend/print_service/urls.py)
- [DOCKER.md](file://DOCKER.md)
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
This document describes the deployment architecture for printingService. It explains how Docker Compose orchestrates a Django backend, React frontend served by nginx, PostgreSQL database, Redis cache, and Celery workers. It covers containerized topology, networking, volume mounts, environment configuration, security posture, scaling considerations, and production monitoring and logging.

## Project Structure
The repository ships two primary build contexts:
- Backend: Django application with gunicorn, Celery worker, and Celery beat.
- Frontend: Vite-built React SPA served by nginx, which also reverse-proxies API, admin, static, and webhook paths.

```mermaid
graph TB
subgraph "Compose Services"
FE["printservice-frontend<br/>nginx + built SPA"]
BE["printservice-backend<br/>Django + gunicorn"]
DB["printservice-db<br/>PostgreSQL 16"]
REDIS["printservice-redis<br/>Redis 7"]
WORKER["printservice-worker<br/>Celery worker"]
BEAT["printservice-beat<br/>Celery beat"]
end
subgraph "External"
CF["cloudflared tunnel"]
JDP["jdp-network (external)"]
end
CF --> FE
FE --> BE
BE --> DB
BE --> REDIS
WORKER --> REDIS
WORKER --> DB
BEAT --> REDIS
BEAT --> DB
FE --- JDP
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [DOCKER.md:1-18](file://DOCKER.md#L1-L18)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [DOCKER.md:1-35](file://DOCKER.md#L1-L35)

## Core Components
- printservice-frontend: Builds the React app with Vite and serves it via nginx. Nginx proxies `/api`, `/django-admin`, `/static`, and `/webhook` to the backend. The frontend is the single ingress target for the cloudflared tunnel.
- printservice-backend: Runs Django with gunicorn. Exposes health endpoints and metrics. Uses PostgreSQL for persistence and Redis for caching, Celery broker, and result backend.
- printservice-db: PostgreSQL 16 Alpine image with persistent data volume.
- printservice-redis: Redis 7 Alpine image with password authentication, append-only file enabled, and persistent data volume.
- printservice-worker: Celery worker consuming multiple queues with concurrency and task-per-child limits.
- printservice-beat: Celery beat scheduler writing its schedule to a shared volume.

**Section sources**
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)
- [frontend/nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [backend/entrypoint.sh:1-45](file://backend/entrypoint.sh#L1-L45)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Architecture Overview
The public ingress is a shared cloudflared tunnel attached to an external Docker network named `jdp-network`. Requests flow from Cloudflare into the frontend container on port 80; nginx then proxies API calls to the backend. The backend connects to PostgreSQL and Redis over the internal default network. No service ports are published directly; only the frontend is reachable through the tunnel.

```mermaid
sequenceDiagram
participant Client as "Browser"
participant Tunnel as "cloudflared tunnel"
participant FE as "printservice-frontend (nginx)"
participant BE as "printservice-backend (gunicorn)"
participant DB as "printservice-db"
participant REDIS as "printservice-redis"
Client->>Tunnel : HTTPS request
Tunnel->>FE : HTTP / (SPA)
FE-->>Client : Static assets
Client->>FE : GET /api/*
FE->>BE : Reverse proxy to backend
BE->>DB : Query/Write
BE->>REDIS : Cache/Broker/Results
BE-->>FE : JSON response
FE-->>Client : Response
```

**Diagram sources**
- [DOCKER.md:1-18](file://DOCKER.md#L1-L18)
- [frontend/nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Detailed Component Analysis

### Containerized Topology and Networking
- Frontend runs on nginx:80 inside the container and is exposed to the tunnel via the external `jdp-network`.
- Backend listens on 8000 inside the container and is not published externally.
- Database and Redis run on separate containers with persistent volumes.
- Worker and Beat reuse the backend image but run different commands.

```mermaid
graph LR
FE["Frontend<br/>nginx:80"]
BE["Backend<br/>gunicorn:8000"]
DB["PostgreSQL<br/>:5432"]
R["Redis<br/>:6379"]
W["Worker<br/>celery worker"]
B["Beat<br/>celery beat"]
FE --> BE
BE --> DB
BE --> R
W --> R
W --> DB
B --> R
B --> DB
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

**Section sources**
- [docker-compose.yml:233-301](file://docker-compose.yml#L233-L301)

### Environment Configuration Management
Environment variables are defined centrally in the compose file and passed to services. Sensitive values must be provided via `.env` before deployment. Defaults are provided where safe.

Key categories:
- Application mode and secrets: `DJANGO_ENV`, `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`.
- CORS and CSRF origins: `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`.
- Cookie security: `AUTH_COOKIE_SECURE`, `AUTH_COOKIE_SAMESITE`, `GUEST_COOKIE_SECURE`.
- Database: `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.
- Redis: `REDIS_PASSWORD`, `REDIS_URL`, `CACHE_REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`.
- External integrations: Epson Connect and PayMongo keys and modes.
- Email: SMTP backend settings and notification toggles.
- Logging and metrics: `LOG_LEVEL`, `LOG_FORMAT`, `METRICS_ENABLED`, `METRICS_TOKEN`.
- Gunicorn tuning: `GUNICORN_WORKERS`, `GUNICORN_THREADS`, timeouts, keepalive.
- Celery tuning: `CELERY_WORKER_CONCURRENCY`, `CELERY_WORKER_MAX_TASKS_PER_CHILD`.

Configuration loading:
- Django settings load `.env` from the backend directory at startup.
- Production mode changes defaults such as debug, cache backend, and database engine selection.

```mermaid
flowchart TD
Start(["Compose start"]) --> LoadEnv[".env loaded by Compose"]
LoadEnv --> SetVars["Variables injected into services"]
SetVars --> DjangoSettings["Django settings reads .env"]
DjangoSettings --> Runtime["Runtime behavior determined by DJANGO_ENV"]
Runtime --> Health["Health checks validate readiness"]
```

**Diagram sources**
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [backend/print_service/settings.py:1-31](file://backend/print_service/settings.py#L1-L31)

**Section sources**
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [backend/print_service/settings.py:1-31](file://backend/print_service/settings.py#L1-L31)
- [backend/print_service/settings.py:112-154](file://backend/print_service/settings.py#L112-L154)
- [backend/print_service/settings.py:195-216](file://backend/print_service/settings.py#L195-L216)

### Security Considerations
- SSL termination occurs outside the stack via the cloudflared tunnel; no TLS is configured inside containers.
- CORS is controlled by `CORS_ALLOWED_ORIGINS`; set exact production origins.
- CSRF protection uses `CSRF_TRUSTED_ORIGINS`; configure the exact trusted origin.
- Secure cookies: `AUTH_COOKIE_SECURE` and `GUEST_COOKIE_SECURE` default to secure; `AUTH_COOKIE_SAMESITE` defaults to Lax.
- Admin and media access:
  - Nginx proxies `/django-admin` and `/static` to the backend.
  - Uploaded media is private; nginx returns 404 for `/media/` to prevent direct exposure.
- Authentication:
  - JWT access tokens with short lifetimes and refresh token rotation.
  - Refresh cookie path restricted to `/api/auth/cookie/`.
- Throttling:
  - DRF throttles protect auth, checkout, upload, preview, tracking, and estimate endpoints.

```mermaid
flowchart TD
Ingress["Cloudflared tunnel"] --> FE["Nginx SPA"]
FE --> |Proxy /api| BE["Django API"]
FE --> |Proxy /django-admin| BE
FE --> |Proxy /static| BE
FE --> |Return 404| MEDIA["/media/ blocked"]
BE --> DB["PostgreSQL"]
BE --> REDIS["Redis"]
```

**Diagram sources**
- [frontend/nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [backend/print_service/settings.py:125-154](file://backend/print_service/settings.py#L125-L154)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)

**Section sources**
- [frontend/nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [backend/print_service/settings.py:125-154](file://backend/print_service/settings.py#L125-L154)
- [backend/print_service/settings.py:195-216](file://backend/print_service/settings.py#L195-L216)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)

### Scaling Considerations
Horizontal scaling targets:
- Stateless services:
  - Backend: scale gunicorn workers and threads via `GUNICORN_WORKERS` and `GUNICORN_THREADS`.
  - Frontend: scale nginx replicas behind the tunnel or load balancer.
  - Workers: scale Celery workers using `CELERY_WORKER_CONCURRENCY` and `CELERY_WORKER_MAX_TASKS_PER_CHILD`.
- Shared state:
  - Database: use PostgreSQL connection pooling (e.g., PgBouncer) in front of the database when scaling horizontally.
  - Redis: ensure sufficient memory and persistence; consider replication if needed.
- Load balancing:
  - Place a load balancer in front of multiple frontend and backend replicas.
  - Ensure sticky sessions are not required; session state is minimized by JWT and refresh cookies scoped to API paths.

Operational notes:
- Health checks validate readiness for backend, worker, beat, and frontend.
- Media and data directories are persisted via named volumes.

**Section sources**
- [docker-compose.yml:78-90](file://docker-compose.yml#L78-L90)
- [docker-compose.yml:109-162](file://docker-compose.yml#L109-L162)
- [docker-compose.yml:233-301](file://docker-compose.yml#L233-L301)

### Monitoring and Logging
- Logs:
  - Backend and worker logs use json-file driver with size and rotation limits.
  - Log level and format are configurable via `LOG_LEVEL` and `LOG_FORMAT`.
- Metrics:
  - Metrics endpoint exposed under `/api/metrics/`.
  - Enable with `METRICS_ENABLED` and protect with `METRICS_TOKEN`.
- Health:
  - Backend exposes `/api/health/live/` and `/api/health/ready/`.
  - Frontend exposes `/readyz` for nginx health.
- Audit trail:
  - Activity log records admin actions with actor, object, changes, and request ID.

```mermaid
graph TB
BE["Backend"]
LOG["json-file logger"]
MET["/api/metrics/"]
ACT["ActivityLog model"]
BE --> LOG
BE --> MET
BE --> ACT
```

**Diagram sources**
- [docker-compose.yml:119-124](file://docker-compose.yml#L119-L124)
- [backend/print_service/urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [backend/apps/activitylog/models.py:1-36](file://backend/apps/activitylog/models.py#L1-L36)

**Section sources**
- [docker-compose.yml:78-81](file://docker-compose.yml#L78-L81)
- [docker-compose.yml:119-124](file://docker-compose.yml#L119-L124)
- [backend/print_service/urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [backend/apps/activitylog/models.py:1-36](file://backend/apps/activitylog/models.py#L1-L36)

## Dependency Analysis
Service dependencies and ordering:
- Backend depends on healthy database and Redis.
- Worker and Beat depend on healthy database and Redis.
- Frontend depends on healthy backend.
- Backup service depends on healthy database and runs only with the backup profile.

```mermaid
graph TD
DB["printservice-db"]
REDIS["printservice-redis"]
BE["printservice-backend"]
W["printservice-worker"]
B["printservice-beat"]
FE["printservice-frontend"]
BE --> DB
BE --> REDIS
W --> DB
W --> REDIS
B --> DB
B --> REDIS
FE --> BE
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

**Section sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Performance Considerations
- Gunicorn:
  - Tune `GUNICORN_WORKERS`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT`, and `GUNICORN_KEEPALIVE` based on CPU cores and I/O characteristics.
- Celery:
  - Adjust `CELERY_WORKER_CONCURRENCY` and `CELERY_WORKER_MAX_TASKS_PER_CHILD` to balance throughput and memory usage.
- Database:
  - Use connection pooling in front of PostgreSQL when running multiple backend replicas.
- Redis:
  - Ensure adequate memory and enable persistence; monitor latency.
- Frontend:
  - Nginx gzip compression is enabled for common content types.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and checks:
- Startup failures:
  - Verify all required environment variables are present in `.env`.
  - Check that PostgreSQL and Redis are healthy before backend starts.
- Health checks:
  - Backend readiness probes call `/api/health/ready/`.
  - Frontend readiness probes call `/readyz`.
- Logs:
  - Inspect container logs with `docker compose logs -f <service>`.
  - Backend and worker logs are rotated with json-file driver.
- CORS and CSRF:
  - Ensure `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` match the public frontend URL.
- Media access:
  - Direct `/media/` requests return 404; use API endpoints for private files.
- Webhooks:
  - Ensure `/webhook` is proxied to the backend; canonical path is `/api/payments/webhook/`.

**Section sources**
- [docker-compose.yml:109-162](file://docker-compose.yml#L109-L162)
- [frontend/nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [backend/print_service/urls.py:1-36](file://backend/print_service/urls.py#L1-L36)

## Conclusion
printingService deploys a clean separation of concerns across containers: nginx serving a built React SPA, a Django API with gunicorn, PostgreSQL for persistence, Redis for caching and async tasks, and Celery workers and beat for background processing. Security is enforced through strict CORS/CSRF origins, secure cookies, and private media handling. Scaling is achieved by horizontally scaling stateless services while protecting shared state with connection pooling and Redis best practices. Observability is provided through structured logging, health endpoints, metrics, and audit trails.