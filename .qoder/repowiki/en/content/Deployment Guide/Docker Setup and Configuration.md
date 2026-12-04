# Docker Setup and Configuration

<cite>
**Referenced Files in This Document**
- [docker-compose.yml](file://docker-compose.yml)
- [docker-compose.dev.yml](file://docker-compose.dev.yml)
- [backend/Dockerfile](file://backend/Dockerfile)
- [frontend/Dockerfile](file://frontend/Dockerfile)
- [backend/entrypoint.sh](file://backend/entrypoint.sh)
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
This document explains how to build, configure, and run the printing service with Docker and Docker Compose. It covers the multi-container stack including the backend API, frontend SPA, PostgreSQL database, Redis cache and Celery broker, Celery worker, and Celery beat scheduler. It also documents environment variables, persistent volumes, networking, health checks, image building, orchestration, dependencies, troubleshooting, performance tuning, and production security considerations.

## Project Structure
The repository ships two container images and a Compose stack:

- Backend image: Python 3.12 + Django + DRF + Gunicorn.
- Frontend image: Node-based Vite build served by Nginx.
- Compose stack: orchestrates backend, frontend, PostgreSQL, Redis, Celery worker, Celery beat, and optional backup service.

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
CLOUDFLARE["cloudflared tunnel"]
JDP["jdp-network (external)"]
end
CLOUDFLARE --> FE
FE --> BE
BE --> DB
BE --> REDIS
WORKER --> REDIS
BEAT --> REDIS
FE --- JDP
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)

## Core Components
- Backend service: runs migrations, collects static files, and serves the API via Gunicorn.
- Frontend service: builds the React app at image build time and serves it through Nginx, proxying `/api`, `/django-admin`, `/static`, and `/media` to the backend.
- Database: PostgreSQL 16 with persistent volume.
- Cache and broker: Redis 7 with persistence enabled and password authentication.
- Worker: Celery worker consuming multiple queues.
- Beat: Celery beat scheduling periodic tasks.
- Backup: optional profile for encrypted backups and offsite uploads.

Key runtime directories:
- `/app/data`: shared data directory used by worker and beat (e.g., Celery beat schedule).
- `/app/media`: uploaded order media.
- `/app/staticfiles`: collected static assets.

**Section sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [backend/Dockerfile:40-56](file://backend/Dockerfile#L40-L56)
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

## Architecture Overview
The public ingress is the cloudflared tunnel attached to the external `jdp-network`. The frontend container is the single ingress target on port 80. Nginx serves the SPA and proxies API and media paths to the backend. The backend depends on PostgreSQL and Redis. Celery worker and beat consume from Redis.

```mermaid
sequenceDiagram
participant Client as "Browser"
participant Cloudflare as "cloudflared tunnel"
participant FE as "printservice-frontend"
participant BE as "printservice-backend"
participant DB as "printservice-db"
participant REDIS as "printservice-redis"
Client->>Cloudflare : HTTP request
Cloudflare->>FE : Forward to printservice-frontend : 80
FE->>BE : Proxy /api, /django-admin, /static, /media
BE->>DB : Read/write orders, users, pricing
BE->>REDIS : Cache, Celery broker, results
BE-->>FE : JSON response
FE-->>Client : HTML/JS/CSS or proxied content
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)
- [backend/print_service/urls.py:1-36](file://backend/print_service/urls.py#L1-L36)

## Detailed Component Analysis

### Backend Service
- Image: Python 3.12 slim, installs PostgreSQL client tools for backups, copies requirements and source, creates persistent directories, normalizes entrypoint line endings, and exposes port 8000.
- Entrypoint: validates production configuration, waits for PostgreSQL when using Postgres, optionally applies migrations and collects static files, seeds demo data if enabled, then starts Gunicorn with configurable workers, threads, timeout, and keep-alive.
- Health check: polls `/api/health/ready/` with an HTTPS forwarded proto header.

```mermaid
flowchart TD
Start(["Container start"]) --> Validate["Validate production config"]
Validate --> WaitDB{"DB_ENGINE=postgres?"}
WaitDB --> |Yes| ConnectDB["Wait for postgres socket"]
WaitDB --> |No| SkipDB["Skip DB wait"]
ConnectDB --> RunCmd{"Explicit command provided?"}
SkipDB --> RunCmd
RunCmd --> |Yes| ExecCmd["exec $*"]
RunCmd --> |No| Migrate{"RUN_MIGRATIONS=true?"}
Migrate --> |Yes| ApplyMigrations["migrate + collectstatic"]
Migrate --> |No| SeedCheck{"RUN_SEED_DEMO=true?"}
ApplyMigrations --> SeedCheck
SeedCheck --> |Yes| SeedDemo["seed_demo"]
SeedCheck --> |No| StartGunicorn["Start gunicorn"]
SeedDemo --> StartGunicorn
StartGunicorn --> End(["API ready"])
```

**Diagram sources**
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)

**Section sources**
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [backend/print_service/urls.py:1-36](file://backend/print_service/urls.py#L1-L36)

### Frontend Service
- Build stage: Node 22 Alpine, installs npm dependencies, copies source, sets `VITE_API_URL` argument, and builds the SPA.
- Runtime stage: Nginx 1.27 Alpine, serves built SPA, includes reverse proxy configuration, exposes port 80, and defines a healthcheck against `/readyz`.
- Compose injects `VITE_API_URL` at build time; default `/api` keeps requests same-origin so Nginx can proxy them without CORS.

```mermaid
flowchart TD
BuildStart(["Build stage"]) --> Install["npm ci"]
Install --> Copy["Copy source"]
Copy --> SetEnv["Set ARG VITE_API_URL"]
SetEnv --> BuildApp["npm run build"]
BuildApp --> RuntimeStage(["Runtime stage"])
RuntimeStage --> NginxConf["Install nginx.conf"]
NginxConf --> Serve["Serve dist at /usr/share/nginx/html"]
Serve --> Health["HEALTHCHECK /readyz"]
```

**Diagram sources**
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)
- [docker-compose.yml:233-261](file://docker-compose.yml#L233-L261)

**Section sources**
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)
- [docker-compose.yml:233-261](file://docker-compose.yml#L233-L261)

### Database Service
- Image: `postgres:16-alpine`.
- Environment: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`.
- Volume: `printservice-postgres` mounted at `/var/lib/postgresql/data`.
- Health check: uses `pg_isready` with user and database name.

**Section sources**
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)

### Redis Service
- Image: `redis:7-alpine`.
- Command: starts Redis with append-only file persistence (`appendonly yes`, `appendfsync everysec`) and requires a password.
- Volume: `printservice-redis` mounted at `/data`.
- Health check: authenticates via `REDISCLI_AUTH` and pings.

**Section sources**
- [docker-compose.yml:282-301](file://docker-compose.yml#L282-L301)

### Celery Worker
- Image: same backend image, command starts Celery worker with multiple queues and concurrency settings.
- Dependencies: must start after healthy database and Redis.
- Health check: inspects Celery ping.

**Section sources**
- [docker-compose.yml:125-162](file://docker-compose.yml#L125-L162)

### Celery Beat
- Image: same backend image, command starts Celery beat with a persisted schedule path under `/app/data/celerybeat-schedule`.
- Dependencies: must start after healthy database and Redis.
- Health check: verifies the schedule file exists and is non-empty.

**Section sources**
- [docker-compose.yml:164-195](file://docker-compose.yml#L164-L195)

### Backup Service
- Profile: `backup`.
- Purpose: create encrypted backups of database and media, upload to offsite destination, enforce retention, and alert via webhook.
- Volumes: read-only media, backups, offsite, and restore staging.

**Section sources**
- [docker-compose.yml:197-231](file://docker-compose.yml#L197-L231)

## Dependency Analysis
Service startup order and health conditions:

- `printservice-backend` depends on healthy `printservice-db` and `printservice-redis`.
- `printservice-worker` and `printservice-beat` depend on healthy `printservice-db` and `printservice-redis`.
- `printservice-frontend` depends on healthy `printservice-backend`.
- `printservice-backup` depends on healthy `printservice-db`.

```mermaid
graph LR
DB["printservice-db"] --> BE["printservice-backend"]
REDIS["printservice-redis"] --> BE
BE --> FE["printservice-frontend"]
DB --> WORKER["printservice-worker"]
REDIS --> WORKER
DB --> BEAT["printservice-beat"]
REDIS --> BEAT
DB --> BACKUP["printservice-backup"]
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

**Section sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Performance Considerations
- Gunicorn: tune `GUNICORN_WORKERS`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT`, and `GUNICORN_KEEPALIVE` via environment variables.
- Celery: tune `CELERY_WORKER_CONCURRENCY` and `CELERY_WORKER_MAX_TASKS_PER_CHILD`.
- Logging: JSON-file logging driver with rotation limits is configured for backend and worker services.
- Frontend: Nginx serves static assets efficiently; ensure `VITE_API_URL` remains `/api` for same-origin behavior.
- Database: PostgreSQL 16 with persistent volume; consider connection pooling at the application layer if needed.
- Redis: append-only file with `everysec` fsync balances durability and performance.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

Common issues and resolutions:

- Missing required environment variables:
  - The compose file enforces required values such as `SECRET_KEY`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `DB_PASSWORD`, `REDIS_PASSWORD`, `FIELD_ENCRYPTION_KEY`, `PAYMONGO_SECRET_KEY`, `PAYMONGO_WEBHOOK_SECRET`, `FRONTEND_URL`, `DEFAULT_FROM_EMAIL`, and `METRICS_TOKEN`. Ensure these are set in `.env`.
  - Reference: [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)

- Database connectivity:
  - Backend entrypoint waits for PostgreSQL socket before proceeding. If the database is not reachable within the timeout, startup fails. Verify `DB_HOST`, `DB_PORT`, and that `printservice-db` is healthy.
  - Reference: [backend/entrypoint.sh:20-40](file://backend/entrypoint.sh#L20-L40), [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)

- Redis connectivity:
  - Worker and beat require Redis. Health checks use Celery inspect ping and Redis CLI ping. Confirm `REDIS_PASSWORD` and that `printservice-redis` is healthy.
  - Reference: [docker-compose.yml:125-195](file://docker-compose.yml#L125-L195), [docker-compose.yml:282-301](file://docker-compose.yml#L282-L301)

- Frontend health:
  - Frontend healthcheck probes `/readyz`. Ensure Nginx is running and the SPA was built successfully.
  - Reference: [frontend/Dockerfile:34-36](file://frontend/Dockerfile#L34-L36), [docker-compose.yml:233-261](file://docker-compose.yml#L233-L261)

- Backend health:
  - Backend healthcheck calls `/api/health/ready/`. If failing, verify migrations ran and the API is listening on port 8000.
  - Reference: [backend/Dockerfile:53-55](file://backend/Dockerfile#L53-L55), [backend/print_service/urls.py:11-15](file://backend/print_service/urls.py#L11-L15)

- Development vs production:
  - Use `docker-compose.dev.yml` for SQLite, provider mocks, console email, and local ports. Production defaults reject SQLite and mocks.
  - Reference: [docker-compose.dev.yml:1-73](file://docker-compose.dev.yml#L1-L73), [DOCKER.md:128-167](file://DOCKER.md#L128-L167)

- Logs and metrics:
  - Backend and worker logs are rotated via json-file driver. Metrics endpoint is exposed at `/api/metrics/` when enabled.
  - Reference: [docker-compose.yml:119-124](file://docker-compose.yml#L119-L124), [backend/print_service/urls.py:11-15](file://backend/print_service/urls.py#L11-L15)

**Section sources**
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [backend/entrypoint.sh:20-40](file://backend/entrypoint.sh#L20-L40)
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-L195)
- [docker-compose.yml:233-261](file://docker-compose.yml#L233-L261)
- [docker-compose.yml:263-301](file://docker-compose.yml#L263-L301)
- [backend/Dockerfile:53-55](file://backend/Dockerfile#L53-L55)
- [backend/print_service/urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [docker-compose.dev.yml:1-73](file://docker-compose.dev.yml#L1-L73)
- [DOCKER.md:128-167](file://DOCKER.md#L128-L167)

## Conclusion
The printing service is deployed as a multi-container stack orchestrated by Docker Compose. The frontend serves the SPA and proxies API requests to the backend, which depends on PostgreSQL and Redis. Celery worker and beat handle asynchronous tasks and scheduled jobs. Persistent volumes protect database and media data, while health checks ensure reliable startup ordering. Environment variables control security, integrations, and performance. For production, enforce required secrets, disable development features, and follow the security checklist.

[No sources needed since this section summarizes without analyzing specific files]