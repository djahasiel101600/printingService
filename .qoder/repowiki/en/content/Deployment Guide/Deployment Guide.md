# Deployment Guide

<cite>
**Referenced Files in This Document**
- [docker-compose.yml](file://docker-compose.yml)
- [docker-compose.dev.yml](file://docker-compose.dev.yml)
- [backend/Dockerfile](file://backend/Dockerfile)
- [frontend/Dockerfile](file://frontend/Dockerfile)
- [backend/entrypoint.sh](file://backend/entrypoint.sh)
- [backend/manage.py](file://backend/manage.py)
- [backend/requirements.txt](file://backend/requirements.txt)
- [backend/print_service/wsgi.py](file://backend/print_service/wsgi.py)
- [backend/print_service/settings.py](file://backend/print_service/settings.py)
- [backend/print_service/urls.py](file://backend/print_service/urls.py)
- [frontend/nginx.conf](file://frontend/nginx.conf)
- [backend/apps/common/media.py](file://backend/apps/common/media.py)
- [DOCKER.md](file://DOCKER.md)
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
10. [Appendices](#appendices)

## Introduction
This deployment guide explains how to run the printing service in production using Docker and Docker Compose. It covers containerization, environment configuration, PostgreSQL setup, static file handling, migrations, media storage, Celery background processing, security hardening, monitoring, logging, backups, scaling, load balancing, disaster recovery, troubleshooting, and performance tuning. The frontend is built with Vite and served by Nginx, which also proxies API requests to the Django backend.

## Project Structure
The repository contains:
- Backend: a Django application with multiple apps, Gunicorn WSGI server, Celery worker and beat, and an entrypoint that waits for dependencies, applies migrations, collects static files, and starts Gunicorn.
- Frontend: a Vite/React build served by Nginx, which also reverse-proxies API endpoints and admin routes.
- Orchestration: a production Compose stack defining backend, worker, beat, frontend, PostgreSQL, Redis, and backup services. A development override switches to SQLite, mocks, console email, and exposes the frontend on a host port.

```mermaid
graph TB
subgraph "Ingress"
CF["Cloudflare Tunnel"]
end
subgraph "Frontend Container"
NGINX["Nginx<br/>SPA + Reverse Proxy"]
end
subgraph "Backend Stack"
DJANGO["Django + DRF<br/>Gunicorn"]
CELERYW["Celery Worker"]
CELERYB["Celery Beat"]
end
subgraph "Data Stores"
PG["PostgreSQL"]
REDIS["Redis"]
VOLMEDIA["Volume: /app/media"]
VOLDATA["Volume: /app/data"]
end
CF --> NGINX
NGINX --> |"/api", "/django-admin", "/static"| DJANGO
DJANGO --> PG
DJANGO --> REDIS
CELERYW --> REDIS
CELERYB --> REDIS
DJANGO --> VOLMEDIA
DJANGO --> VOLDATA
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [frontend/nginx.conf:1-78](file://frontend/nginx.conf#L1-L78)
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [docker-compose.dev.yml:1-73](file://docker-compose.dev.yml#L1-L73)
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)

## Core Components
- Backend service: Django application served by Gunicorn. Entrypoint validates production settings, waits for PostgreSQL, runs migrations and collectstatic when enabled, then starts Gunicorn.
- Worker and beat services: Celery worker processes tasks from queues; beat schedules periodic jobs. Both reuse the backend image but do not run migrations or collectstatic.
- Frontend service: Nginx serves the SPA and proxies API/admin/static paths to the backend.
- Data stores: PostgreSQL for persistent data; Redis for caching, Celery broker/result backend, and optional cache backend.
- Backup service: Runs only via a profile; dumps PostgreSQL and archives private media into encrypted bundles.

Key runtime directories:
- /app/data: used for SQLite (development) and Celery beat schedule.
- /app/media: uploaded order files and private media.
- /app/staticfiles: collected static assets.

**Section sources**
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Architecture Overview
The system uses a single ingress point through Cloudflare tunnel to the frontend container. Nginx serves the SPA and proxies API calls to the backend. The backend connects to PostgreSQL and Redis. Background jobs are handled by Celery workers and scheduled by Celery beat. Persistent state lives in Docker volumes.

```mermaid
sequenceDiagram
participant Client as "Client Browser"
participant CF as "Cloudflare Tunnel"
participant FE as "Nginx (Frontend)"
participant BE as "Django/Gunicorn (Backend)"
participant DB as "PostgreSQL"
participant R as "Redis"
Client->>CF : HTTPS request
CF->>FE : Forward to frontend : 80
FE->>FE : Serve SPA or proxy /api, /django-admin, /static
FE->>BE : HTTP /api/*
BE->>DB : Query/Write
BE->>R : Cache/Broker/Result
BE-->>FE : JSON response
FE-->>Client : Response
```

**Diagram sources**
- [frontend/nginx.conf:1-78](file://frontend/nginx.conf#L1-L78)
- [backend/print_service/urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [backend/print_service/wsgi.py:1-7](file://backend/print_service/wsgi.py#L1-L7)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Detailed Component Analysis

### Docker Build and Runtime
- Backend image: Python 3.12 slim, installs PostgreSQL client tools, copies requirements, installs dependencies, creates runtime directories, normalizes line endings, sets non-root user, exposes port 8000, defines healthcheck, and runs entrypoint.
- Frontend image: Node build stage compiles React/Vite app; runtime stage uses Nginx to serve dist and proxy API/admin/static.

```mermaid
flowchart TD
Start(["Build Start"]) --> Backend["Backend Image<br/>Install deps, create dirs, set user"]
Start --> Frontend["Frontend Image<br/>npm ci + npm run build"]
Backend --> Entrypoint["Entrypoint<br/>Validate env, wait DB,<br/>migrate, collectstatic, start gunicorn"]
Frontend --> Nginx["Nginx Runtime<br/>Serve SPA + proxy API"]
Entrypoint --> Ready(["Service Ready"])
Nginx --> Ready
```

**Diagram sources**
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

**Section sources**
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)

### Service Initialization and Migrations
- Entrypoint validates production configuration when DJANGO_ENV=production.
- Waits for PostgreSQL connectivity before proceeding.
- Applies migrations and collects static files when RUN_MIGRATIONS=true.
- Optionally seeds demo data when RUN_SEED_DEMO=true.
- Starts Gunicorn with configurable workers, threads, timeouts, and keep-alive.

```mermaid
flowchart TD
EStart(["Container Start"]) --> Validate{"DJANGO_ENV == production?"}
Validate --> |Yes| ProdCheck["validate_production"]
Validate --> |No| SkipProd["Skip validation"]
ProdCheck --> WaitDB["Wait for PostgreSQL"]
SkipProd --> WaitDB
WaitDB --> RunMig{"RUN_MIGRATIONS == true?"}
RunMig --> |Yes| Migrate["migrate + collectstatic"]
RunMig --> |No| SeedCheck{"RUN_SEED_DEMO == true?"}
Migrate --> SeedCheck
SeedCheck --> |Yes| Seed["seed_demo"]
SeedCheck --> |No| StartGunicorn["Start Gunicorn"]
Seed --> StartGunicorn
StartGunicorn --> EEnd(["Running"])
```

**Diagram sources**
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

**Section sources**
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [backend/manage.py:1-23](file://backend/manage.py#L1-L23)

### Database Setup with PostgreSQL
- Production default uses PostgreSQL 16 Alpine image with persistence volume.
- Healthcheck uses pg_isready.
- Backend waits for database reachability during startup.
- Development can use SQLite via docker-compose.dev.yml.

Operational notes:
- Ensure POSTGRES_DB, POSTGRES_USER, and POSTGRES_PASSWORD are set.
- Use dedicated volumes for data persistence.
- For migration from SQLite to PostgreSQL, follow documented dump/load steps.

**Section sources**
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)
- [backend/entrypoint.sh:20-40](file://backend/entrypoint.sh#L20-L40)
- [DOCKER.md:134-166](file://DOCKER.md#L134-L166)

### Static File Serving and Media Handling
- Collected static assets are served by Django’s static handler under /static.
- Nginx proxies /static to backend.
- Uploaded media is private; Nginx returns 404 for /media to prevent public exposure.
- MEDIA_ROOT points to /app/media/private in production.

**Updated** Added secure public catalogue media serving. Catalogue product cover images are now publicly accessible through a dedicated nginx route that serves files from MEDIA_ROOT/catalogue/ while keeping all other media private. The new `public_catalogue_media` function pins the document root to the catalogue subtree, preventing directory traversal attacks and ensuring test compatibility.

```mermaid
flowchart TD
Req["Request /static/*"] --> Nginx["Nginx"]
Nginx --> Proxy["Proxy to Backend /static/*"]
Proxy --> DjangoStatic["Django static_serve"]
DjangoStatic --> Return["Return static asset"]
MediaReq["Request /media/*"] --> Nginx2["Nginx"]
Nginx2 --> Block["Return 404 (private media)"]
CatalogueReq["Request /media/catalogue/*"] --> Nginx3["Nginx"]
Nginx3 --> PublicServe["Serve from MEDIA_ROOT/catalogue/"]
PublicServe --> CatalogueFiles["Public catalogue cover images"]
```

**Diagram sources**
- [frontend/nginx.conf:61-69](file://frontend/nginx.conf#L61-L69)
- [backend/apps/common/media.py:74-82](file://backend/apps/common/media.py#L74-L82)
- [backend/print_service/urls.py:32-36](file://backend/print_service/urls.py#L32-L36)

**Section sources**
- [frontend/nginx.conf:1-78](file://frontend/nginx.conf#L1-L78)
- [backend/apps/common/media.py:1-83](file://backend/apps/common/media.py#L1-L83)
- [backend/print_service/urls.py:1-36](file://backend/print_service/urls.py#L1-L36)

### Environment Configuration for Production
Required environment variables include:
- SECRET_KEY, ALLOWED_HOSTS, CORS_ALLOWED_ORIGINS, CSRF_TRUSTED_ORIGINS
- Database: DB_ENGINE=postgres, DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT
- Redis: REDIS_PASSWORD, REDIS_URL, CACHE_REDIS_URL, CACHE_BACKEND, CELERY_BROKER_URL, CELERY_RESULT_BACKEND
- Security: AUTH_COOKIE_SECURE, GUEST_COOKIE_SECURE
- Email: EMAIL_* variables and DEFAULT_FROM_EMAIL
- Logging: LOG_LEVEL, LOG_FORMAT
- Metrics: METRICS_ENABLED, METRICS_TOKEN
- Gunicorn: GUNICORN_WORKERS, GUNICORN_THREADS, GUNICORN_TIMEOUT, GUNICORN_KEEPALIVE
- Feature flags: RUN_MIGRATIONS, RUN_SEED_DEMO, ASYNC_FILE_PROCESSING_ENABLED

Development overrides:
- Switches to SQLite, enables provider mocks, console email, text logs, DEBUG mode, and exposes frontend on host port.

**Section sources**
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [docker-compose.dev.yml:9-32](file://docker-compose.dev.yml#L9-L32)

### Celery Background Processing
- Worker consumes tasks from queues: default, printing, notifications, maintenance.
- Concurrency and max-tasks-per-child are configurable.
- Beat persists schedule to /app/data/celerybeat-schedule.
- Healthchecks verify worker ping and beat schedule file presence.

```mermaid
classDiagram
class CeleryWorker {
+queues : "default,printing,notifications,maintenance"
+concurrency : int
+max_tasks_per_child : int
}
class CeleryBeat {
+schedule_file : "/app/data/celerybeat-schedule"
}
class RedisBroker {
+broker_url
+result_backend
}
CeleryWorker --> RedisBroker : "consumes/publishes"
CeleryBeat --> RedisBroker : "schedules"
```

**Diagram sources**
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-195)

**Section sources**
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-195)

### Backup and Restore Procedures
- Backup service runs only via the backup profile.
- Creates a bundle containing:
  - PostgreSQL custom-format dump
  - Tar archive of private media tree
  - Authenticated JSON manifest with checksums and metadata
- Supports offsite destination, retention days, minimum keep count, encryption key/file, alert webhook URL, and restore staging directory.

Operational guidance:
- Stop media writers before running backups to ensure consistency.
- Use separate volumes for backups and offsite storage.
- Verify manifests and checksums after backup.

**Section sources**
- [docker-compose.yml:197-231](file://docker-compose.yml#L197-231)
- [DOCKER.md:170-180](file://DOCKER.md#L170-180)

### Monitoring and Logging
- Prometheus metrics endpoint exposed at /api/metrics/.
- JSON log driver configured for backend and frontend containers with rotation limits.
- Nginx access log format includes request_id and omits query strings for privacy.

Configuration tips:
- Enable METRICS_ENABLED and provide METRICS_TOKEN.
- Set LOG_LEVEL and LOG_FORMAT appropriately.
- Collect logs centrally if needed.

**Section sources**
- [docker-compose.yml:78-82](file://docker-compose.yml#L78-L82)
- [docker-compose.yml:119-123](file://docker-compose.yml#L119-L123)
- [frontend/nginx.conf:18-21](file://frontend/nginx.conf#L18-L21)
- [backend/print_service/urls.py:12-15](file://backend/print_service/urls.py#L12-L15)

### Security Hardening
- Production defaults enforce secure cookies and require strong secrets.
- Nginx blocks /media access to keep uploads private.
- Request ID middleware propagates request IDs across services.
- Health checks validate readiness and liveness.

Hardening checklist:
- Rotate SECRET_KEY, DB_PASSWORD, REDIS_PASSWORD, METRICS_TOKEN regularly.
- Restrict ALLOWED_HOSTS and CORS/CSRF origins to exact values.
- Keep DEBUG=False and disable developer-only features.
- Use TLS termination at the edge (Cloudflare tunnel).

**Updated** Added security considerations for public catalogue media. The `public_catalogue_media` function implements secure serving by pinning the document root to MEDIA_ROOT/catalogue/, preventing directory traversal attacks. Only catalogue product cover images are publicly accessible; all other media remains private.

**Section sources**
- [docker-compose.yml:11-21](file://docker-compose.yml#L11-L21)
- [frontend/nginx.conf:65-69](file://frontend/nginx.conf#L65-L69)
- [backend/apps/common/media.py:74-82](file://backend/apps/common/media.py#L74-L82)
- [backend/print_service/settings.py:58-68](file://backend/print_service/settings.py#L58-L68)

### Scaling and Load Balancing
- Scale horizontally by increasing Gunicorn workers and threads.
- Increase Celery worker concurrency and add more worker replicas.
- Use external load balancer or reverse proxy in front of multiple frontend instances.
- Ensure shared volumes or object storage for media and consistent Redis/PostgreSQL configurations.

Tuning parameters:
- GUNICORN_WORKERS, GUNICORN_THREADS, GUNICORN_TIMEOUT, GUNICORN_KEEPALIVE
- CELERY_WORKER_CONCURRENCY, CELERY_WORKER_MAX_TASKS_PER_CHILD

**Section sources**
- [docker-compose.yml:86-90](file://docker-compose.yml#L86-L90)
- [docker-compose.yml:136-143](file://docker-compose.yml#L136-L143)

### Disaster Recovery Planning
- Maintain regular encrypted backups with retention policies.
- Store backups offsite and verify integrity via manifest checksums.
- Test restore procedures periodically using the backup service’s restore capabilities.
- Plan rollback strategy for migrations and frontend builds.

**Section sources**
- [docker-compose.yml:197-231](file://docker-compose.yml#L197-231)
- [DOCKER.md:170-180](file://DOCKER.md#L170-180)

## Dependency Analysis
The backend depends on PostgreSQL and Redis. The frontend depends on the backend for API and static resources. Celery worker and beat depend on Redis. The backup service depends on PostgreSQL and reads media volumes.

```mermaid
graph LR
FE["Frontend (Nginx)"] --> BE["Backend (Django/Gunicorn)"]
BE --> PG["PostgreSQL"]
BE --> R["Redis"]
W["Celery Worker"] --> R
B["Celery Beat"] --> R
BK["Backup Service"] --> PG
BK --> M["Media Volume"]
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

**Section sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Performance Considerations
- Tune Gunicorn workers and threads based on CPU cores and workload.
- Adjust Celery concurrency and task limits to match queue depth and resource capacity.
- Enable gzip compression in Nginx for text-based responses.
- Use Redis for caching and background processing to reduce database load.
- Monitor metrics and logs to identify bottlenecks.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Backend fails to start due to missing environment variables: ensure all required variables are set in .env and passed to the compose stack.
- Database connection failures: verify PostgreSQL is healthy and reachable; check DB_HOST, DB_PORT, credentials.
- Migration errors: confirm RUN_MIGRATIONS is enabled for the backend service and that the database schema is compatible.
- Static files not loading: ensure collectstatic ran and /static is proxied correctly by Nginx.
- Media access blocked: /media returns 404 intentionally; use authenticated API endpoints to access private files.
- Catalogue cover images not displaying: ensure nginx is configured to serve /media/catalogue/ paths and that files exist in MEDIA_ROOT/catalogue/.
- Celery tasks not executing: verify Redis connectivity, queue names, and worker healthcheck.
- Metrics endpoint unavailable: ensure METRICS_ENABLED is True and token is provided.

Diagnostic commands:
- Check container logs for backend, worker, beat, and frontend.
- Use health endpoints: /api/health/live/, /api/health/ready/, and /readyz.
- Inspect volumes for media and data persistence.

**Section sources**
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [frontend/nginx.conf:1-78](file://frontend/nginx.conf#L1-L78)
- [backend/apps/common/media.py:74-82](file://backend/apps/common/media.py#L74-L82)
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)
- [docker-compose.yml:251-256](file://docker-compose.yml#L251-L256)

## Conclusion
This guide provides a complete production deployment workflow for the printing service using Docker and Docker Compose. By following the environment configuration, database setup, static and media handling, migrations, background processing, security hardening, monitoring, logging, backup, scaling, and disaster recovery recommendations, operators can deploy a resilient and maintainable system.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Quick Start Commands
- Build and start production stack:
  - docker compose up --build
- Start with development overrides:
  - docker compose --env-file .env.dev.example -f docker-compose.yml -f docker-compose.dev.yml up --build
- Run backups:
  - docker compose --profile backup up

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [docker-compose.dev.yml:1-73](file://docker-compose.dev.yml#L1-L73)