# Container Orchestration

<cite>
**Referenced Files in This Document**
- [docker-compose.yml](file://docker-compose.yml)
- [backend/Dockerfile](file://backend/Dockerfile)
- [frontend/Dockerfile](file://frontend/Dockerfile)
- [backend/entrypoint.sh](file://backend/entrypoint.sh)
- [DOCKER.md](file://DOCKER.md)
- [backend/print_service/settings.py](file://backend/print_service/settings.py)
- [backend/print_service/urls.py](file://backend/print_service/urls.py)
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
This document explains the container orchestration for printingService using Docker Compose. It covers service roles, startup order, health checks, volume mounts, networking, multi-stage builds, scaling strategies, and lifecycle operations. The stack includes a Django backend served by gunicorn, a React frontend built with Vite and served by nginx, PostgreSQL for persistent data, Redis as cache and Celery broker, and Celery workers plus a scheduler.

## Project Structure
The production stack is defined in `docker-compose.yml`. Two application images are built from separate directories:

- Backend image: `backend/Dockerfile`
- Frontend image: `frontend/Dockerfile`

Services communicate over the default Docker network. The frontend also joins an external network named `jdp-network`, which is used by the cloudflared tunnel to reach the nginx ingress.

```mermaid
graph TB
Cloudflare["Cloudflare Tunnel"] --> Frontend["printservice-frontend<br/>nginx + SPA"]
Frontend --> Backend["printservice-backend<br/>Django + gunicorn"]
Backend --> DB["printservice-db<br/>PostgreSQL 16"]
Backend --> Redis["printservice-redis<br/>Redis 7"]
Worker["printservice-worker<br/>Celery worker"] --> Redis
Worker --> DB
Beat["printservice-beat<br/>Celery beat"] --> Redis
Backup["printservice-backup<br/>backup profile"] --> DB
Backup --> Media["printservice-media"]
Data["printservice-data"] --> Backend
Data --> Worker
Data --> Beat
PostgresVol["printservice-postgres"] --> DB
RedisVol["printservice-redis"] --> Redis
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [DOCKER.md:1-80](file://DOCKER.md#L1-L80)

## Core Components
- printservice-frontend: Builds a React SPA with Vite and serves it via nginx. Nginx also proxies `/api`, `/static`, and `/media` to the backend.
- printservice-backend: Runs Django with gunicorn. Applies migrations, collects static files, and exposes the API on port 8000.
- printservice-worker: Celery worker consuming multiple queues.
- printservice-beat: Celery scheduler writing its schedule to a persistent file.
- printservice-db: PostgreSQL 16 with a persistent volume.
- printservice-redis: Redis 7 with append-only persistence and password protection.
- printservice-backup: Optional backup service that runs only under the `backup` profile.

Key runtime configuration is centralized through environment variables shared via the `x-backend-environment` anchor.

**Section sources**
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Architecture Overview
The frontend is the single ingress target for the cloudflared tunnel. Requests arrive at the frontend’s nginx, which serves the SPA and proxies API/static/media requests to the backend. The backend depends on PostgreSQL and Redis. Celery workers and beat share the same backend image but run different commands.

```mermaid
sequenceDiagram
participant Client as "Browser"
participant Cloudflare as "cloudflared tunnel"
participant Frontend as "printservice-frontend (nginx)"
participant Backend as "printservice-backend (gunicorn)"
participant DB as "printservice-db (PostgreSQL)"
participant Cache as "printservice-redis"
Client->>Cloudflare : HTTPS request
Cloudflare->>Frontend : http : //printservice-frontend : 80
Frontend->>Frontend : Serve SPA or proxy /api,/static,/media
Frontend->>Backend : HTTP /api/*
Backend->>DB : Read/Write
Backend->>Cache : Cache/Broker/Results
Backend-->>Frontend : JSON response
Frontend-->>Client : HTML/JSON
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [backend/print_service/urls.py:11-30](file://backend/print_service/urls.py#L11-L30)
- [backend/print_service/settings.py:93-115](file://backend/print_service/settings.py#L93-L115)
- [backend/print_service/settings.py:199-216](file://backend/print_service/settings.py#L199-L216)

## Detailed Component Analysis

### Service Dependencies, Health Checks, and Startup Order
- Startup order:
  - `printservice-db` and `printservice-redis` start first.
  - `printservice-backend` starts after both dependencies are healthy.
  - `printservice-worker` and `printservice-beat` start after both dependencies are healthy.
  - `printservice-frontend` starts after `printservice-backend` is healthy.
- Health checks:
  - Backend: HTTP probe against `/api/health/ready/`.
  - Frontend: HTTP probe against `/readyz`.
  - Database: `pg_isready`.
  - Redis: `redis-cli ping` with password.
  - Worker: `celery inspect ping`.
  - Beat: existence of the schedule file.

```mermaid
flowchart TD
Start(["Compose up"]) --> DB["Start printservice-db"]
Start --> Redis["Start printservice-redis"]
DB --> BackendWait{"Backend depends_on healthy?"}
Redis --> BackendWait
BackendWait --> |Yes| Backend["Start printservice-backend"]
Backend --> FrontendWait{"Frontend depends_on healthy?"}
Backend --> WorkerWait{"Worker depends_on healthy?"}
Backend --> BeatWait{"Beat depends_on healthy?"}
FrontendWait --> |Yes| Frontend["Start printservice-frontend"]
WorkerWait --> |Yes| Worker["Start printservice-worker"]
BeatWait --> |Yes| Beat["Start printservice-beat"]
```

**Diagram sources**
- [docker-compose.yml:99-103](file://docker-compose.yml#L99-L103)
- [docker-compose.yml:144-148](file://docker-compose.yml#L144-L148)
- [docker-compose.yml:180-184](file://docker-compose.yml#L180-L184)
- [docker-compose.yml:241-243](file://docker-compose.yml#L241-L243)
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)
- [docker-compose.yml:154-161](file://docker-compose.yml#L154-L161)
- [docker-compose.yml:189-194](file://docker-compose.yml#L189-L194)
- [docker-compose.yml:251-256](file://docker-compose.yml#L251-L256)
- [docker-compose.yml:275-280](file://docker-compose.yml#L275-L280)
- [docker-compose.yml:296-300](file://docker-compose.yml#L296-L300)

**Section sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

### Multi-Stage Build Process and Optimizations

#### Backend Image
- Base image: Python 3.12 slim.
- Installs PostgreSQL client tools for backups.
- Installs Python dependencies before copying source code to leverage layer caching.
- Creates persistent directories and an unprivileged user.
- Normalizes line endings and installs the entrypoint script.
- Exposes port 8000 and defines a healthcheck.

Optimization strategies:
- Dependency-first copy for better cache reuse.
- No-cache pip installs.
- Unbuffered Python output for logs.
- Minimal base image and removal of apt lists.

Security considerations:
- Non-root user for runtime.
- Explicit directory ownership.
- Production validation in the entrypoint when `DJANGO_ENV=production`.

**Section sources**
- [backend/Dockerfile:1-56](file://backend/Dockerfile#L1-L56)
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

#### Frontend Image
- Build stage: Node 22 Alpine with npm ci and Vite build.
- Runtime stage: nginx serving the built SPA.
- API URL is injected at build time via `VITE_API_URL`.
- Nginx reverse-proxies API/static/media paths to the backend.

Optimization strategies:
- Separate build and runtime stages.
- Dependency install before copying source.
- Static assets baked into the image.

Security considerations:
- Small Alpine-based runtime.
- No build-time secrets; only build args for API URL.

**Section sources**
- [frontend/Dockerfile:1-36](file://frontend/Dockerfile#L1-L36)

### Volume Mounts and Persistent Data
- `printservice-data`: Shared by backend, worker, and beat for app data and Celery beat schedule.
- `printservice-media`: Mounted read-only by the backup service; writable by backend and worker.
- `printservice-postgres`: PostgreSQL data directory.
- `printservice-redis`: Redis AOF data directory.
- `printservice-backups` and `printservice-backups-offsite`: Local and offsite backup storage.
- `printservice-restore-media`: Isolated staging media for restore drills.

These volumes ensure state survives container restarts and enables horizontal scaling without losing data.

**Section sources**
- [docker-compose.yml:104-107](file://docker-compose.yml#L104-L107)
- [docker-compose.yml:149-151](file://docker-compose.yml#L149-L151)
- [docker-compose.yml:185-186](file://docker-compose.yml#L185-L186)
- [docker-compose.yml:224-228](file://docker-compose.yml#L224-L228)
- [docker-compose.yml:271-272](file://docker-compose.yml#L271-L272)
- [docker-compose.yml:292-293](file://docker-compose.yml#L292-L293)
- [docker-compose.yml:303-310](file://docker-compose.yml#L303-L310)

### Network Configuration and Inter-Service Communication
- Default network: All services communicate internally by service name.
- External network: `jdp-network` is attached to the frontend so the cloudflared tunnel can route traffic to it.
- No ports are published by default; the frontend is reached via the tunnel.

Inter-service communication:
- Frontend proxies `/api`, `/django-admin`, `/static`, and `/media` to the backend.
- Backend connects to PostgreSQL and Redis using service names and environment variables.
- Celery uses Redis as broker and result backend.

**Section sources**
- [docker-compose.yml:107-108](file://docker-compose.yml#L107-L108)
- [docker-compose.yml:152-153](file://docker-compose.yml#L152-L153)
- [docker-compose.yml:244-246](file://docker-compose.yml#L244-L246)
- [docker-compose.yml:273-274](file://docker-compose.yml#L273-L274)
- [docker-compose.yml:294-295](file://docker-compose.yml#L294-L295)
- [docker-compose.yml:312-317](file://docker-compose.yml#L312-L317)
- [backend/print_service/settings.py:93-115](file://backend/print_service/settings.py#L93-L115)
- [backend/print_service/settings.py:199-216](file://backend/print_service/settings.py#L199-L216)

### Scaling Individual Services Horizontally
- Backend: Scale gunicorn workers and threads via environment variables.
- Celery workers: Scale replicas and concurrency per worker.
- Celery beat: Keep one instance unless you implement distributed scheduling externally.
- Frontend: Multiple replicas behind a load balancer or the tunnel.

Examples:
- Increase backend concurrency:
  - Set `GUNICORN_WORKERS` and `GUNICORN_THREADS` in `.env`, then restart the backend.
- Add more Celery workers:
  - Run additional instances of `printservice-worker` with the same queue set and Redis credentials.
- Scale frontend:
  - Run multiple `printservice-frontend` containers and place them behind the tunnel’s ingress rule.

Note: Ensure shared volumes (`printservice-data`, `printservice-media`) are accessible to all scaled instances. For database-backed features like Celery beat schedule, use a single beat or a coordinated scheduler.

**Section sources**
- [docker-compose.yml:86-89](file://docker-compose.yml#L86-L89)
- [docker-compose.yml:135-143](file://docker-compose.yml#L135-L143)
- [docker-compose.yml:164-195](file://docker-compose.yml#L164-L195)
- [backend/entrypoint.sh:62-71](file://backend/entrypoint.sh#L62-L71)

### Lifecycle Operations
Common operations:
- Start the stack:
  - `docker compose up -d --build`
- Rebuild and restart a specific service:
  - `docker compose up -d --force-recreate printservice-backend`
- View logs:
  - `docker compose logs -f printservice-backend`
  - `docker compose logs -f printservice-frontend`
- Execute commands inside a container:
  - `docker compose exec printservice-backend python manage.py migrate`
  - `docker compose exec printservice-backend python manage.py collectstatic --noinput`
- Stop and remove:
  - `docker compose down`
  - `docker compose down -v` removes volumes (use with caution).

Backup profile:
- Run backups with `--profile backup`.
- Use host wrapper scripts to quiesce writers and ensure consistent snapshots.

**Section sources**
- [DOCKER.md:75-126](file://DOCKER.md#L75-L126)
- [DOCKER.md:170-374](file://DOCKER.md#L170-L374)
- [docker-compose.yml:200-231](file://docker-compose.yml#L200-L231)

## Dependency Analysis
The following diagram shows how services depend on each other and on shared resources.

```mermaid
graph LR
Frontend["printservice-frontend"] --> Backend["printservice-backend"]
Backend --> DB["printservice-db"]
Backend --> Redis["printservice-redis"]
Worker["printservice-worker"] --> Redis
Worker --> DB
Beat["printservice-beat"] --> Redis
Backup["printservice-backup"] --> DB
Backend --> Data["printservice-data"]
Worker --> Data
Beat --> Data
Backend --> Media["printservice-media"]
Worker --> Media
DB --> PostgresVol["printservice-postgres"]
Redis --> RedisVol["printservice-redis"]
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

**Section sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Performance Considerations
- Gunicorn tuning:
  - Adjust `GUNICORN_WORKERS`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT`, and `GUNICORN_KEEPALIVE` based on CPU cores and workload.
- Celery tuning:
  - Tune `CELERY_WORKER_CONCURRENCY` and `CELERY_WORKER_MAX_TASKS_PER_CHILD` to balance throughput and memory usage.
- Database:
  - Use connection pooling and tune PostgreSQL parameters outside Compose if needed.
- Caching:
  - Use Redis for cache and Celery broker/result backend.
- Logging:
  - JSON logging with rotation limits prevents disk exhaustion.
- Frontend:
  - Static assets are prebuilt; nginx serves them efficiently.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Health check failures:
  - Verify backend readiness endpoint `/api/health/ready/`.
  - Verify frontend readiness endpoint `/readyz`.
  - Check database connectivity with `pg_isready`.
  - Check Redis connectivity with `redis-cli ping`.
  - Inspect Celery worker liveness with `celery inspect ping`.
- Environment variables:
  - Ensure required variables like `SECRET_KEY`, `DB_PASSWORD`, `REDIS_PASSWORD`, and `METRICS_TOKEN` are set.
- Logs:
  - Tail logs for backend and frontend to diagnose startup issues.
- Migrations and static files:
  - Confirm migrations ran and static files were collected by the backend entrypoint.
- Backups:
  - Use the documented verification and restore procedures to validate bundles and staging restores.

**Section sources**
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)
- [docker-compose.yml:154-161](file://docker-compose.yml#L154-L161)
- [docker-compose.yml:189-194](file://docker-compose.yml#L189-L194)
- [docker-compose.yml:251-256](file://docker-compose.yml#L251-L256)
- [docker-compose.yml:275-280](file://docker-compose.yml#L275-L280)
- [docker-compose.yml:296-300](file://docker-compose.yml#L296-L300)
- [backend/entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)
- [DOCKER.md:378-388](file://DOCKER.md#L378-L388)

## Conclusion
The printingService stack uses Docker Compose to orchestrate a production-ready system with clear separation of concerns: nginx serves the SPA and proxies API calls, Django handles business logic, PostgreSQL persists data, Redis provides caching and task messaging, and Celery processes background jobs. Health checks, persistent volumes, and explicit dependency ordering ensure reliable startup and operation. Scaling is achieved by adjusting process counts and adding replicas while sharing persistent volumes. Operational tasks such as backups, restores, and log inspection are supported by documented procedures.