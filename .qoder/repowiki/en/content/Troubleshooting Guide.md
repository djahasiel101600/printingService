# Troubleshooting Guide

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [docker-compose.yml](file://docker-compose.yml)
- [DOCKER.md](file://DOCKER.md)
- [SETUP.md](file://SETUP.md)
- [Dockerfile (backend)](file://backend/Dockerfile)
- [Dockerfile (frontend)](file://frontend/Dockerfile)
- [auth.tsx](file://frontend/src/components/auth.tsx)
- [views.py](file://backend/apps/accounts/views.py)
- [urls.py](file://backend/apps/accounts/urls.py)
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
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
This guide provides actionable troubleshooting procedures for the printing service, focusing on authentication problems, CORS errors, database connectivity issues, file upload failures, and external API integration problems. It also covers debugging techniques for Django, React, Docker containers, and network connectivity, along with diagnostic commands, log analysis guidance, performance profiling approaches, and escalation procedures.

## Project Structure
The system consists of:
- A Django REST backend serving APIs, admin, media storage, and background tasks.
- A React frontend built with Vite and served by nginx, which proxies API calls to the backend.
- PostgreSQL for production data, Redis for caching and Celery broker/backend, and persistent volumes for media and backups.
- Optional integrations with Epson Connect and PayMongo.

```mermaid
graph TB
Client["Browser / API Client"] --> Frontend["Nginx + React SPA"]
Frontend --> Backend["Django + Gunicorn"]
Backend --> DB["PostgreSQL"]
Backend --> Cache["Redis"]
Backend --> Epson["Epson Connect API"]
Backend --> PayMongo["PayMongo API"]
```

**Diagram sources**
- [docker-compose.yml:91-318](file://docker-compose.yml#L91-L318)
- [Dockerfile (frontend):1-36](file://frontend/Dockerfile#L1-L36)
- [Dockerfile (backend):1-56](file://backend/Dockerfile#L1-L56)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [DOCKER.md:1-454](file://DOCKER.md#L1-L454)

## Core Components
- Authentication: JWT-based access tokens with refresh cookies; rate-limited auth endpoints; optional legacy bearer exchange.
- CORS and CSRF: Configured via environment variables; credentials enabled; trusted origins required behind reverse proxy.
- Database: SQLite for development, PostgreSQL for production; connection timeouts and max age configurable.
- File uploads: Size limits enforced; multipart parsing enabled; media persisted under MEDIA_ROOT.
- External APIs: Epson Connect and PayMongo integrations controlled by mock mode flags and secrets.
- Background processing: Celery worker and beat with durable task settings and scheduled reconciliation jobs.

**Section sources**
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)

## Architecture Overview
The frontend container is the single ingress target for the cloudflared tunnel. Nginx serves the SPA and proxies `/api`, `/django-admin`, `/static`, and `/media` to the backend. The backend runs gunicorn, connects to PostgreSQL and Redis, and integrates with Epson Connect and PayMongo. Health checks are defined for each service.

```mermaid
sequenceDiagram
participant Browser as "Browser"
participant Nginx as "Frontend Nginx"
participant Django as "Django API"
participant Postgres as "PostgreSQL"
participant Redis as "Redis"
participant Epson as "Epson Connect"
participant PayMongo as "PayMongo"
Browser->>Nginx : GET / (SPA)
Nginx-->>Browser : HTML + assets
Browser->>Nginx : POST /api/orders/quote/
Nginx->>Django : Proxy request
Django->>Postgres : Read pricing rules
Postgres-->>Django : Rules
Django->>Redis : Cache lookup
Redis-->>Django : Cached or miss
Django-->>Nginx : Quote JSON
Nginx-->>Browser : Quote response
Browser->>Nginx : POST /api/payments/checkout/
Nginx->>Django : Proxy request
Django->>PayMongo : Create intent
PayMongo-->>Django : Intent result
Django-->>Nginx : Checkout payload
Nginx-->>Browser : Checkout response
Browser->>Nginx : POST /api/auth/login/
Nginx->>Django : Proxy request
Django->>Postgres : Validate user
Postgres-->>Django : User record
Django-->>Nginx : Tokens + cookie
Nginx-->>Browser : Auth response
```

**Diagram sources**
- [docker-compose.yml:91-318](file://docker-compose.yml#L91-L318)
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)

## Detailed Component Analysis

### Authentication Troubleshooting
Symptoms:
- 401 Unauthorized on protected endpoints.
- Refresh token not set or expired.
- Legacy bearer exchange failing intermittently.

Diagnosis steps:
- Verify JWT configuration: access token lifetime, refresh token lifetime, rotation, and blacklist behavior.
- Confirm browser cookie settings: secure flag, same-site policy, path, and domain.
- Check rate limiting on auth endpoints.
- Inspect frontend session restoration logic and legacy token exchange flow.

```mermaid
flowchart TD
Start(["Login Attempt"]) --> Validate["Validate Credentials"]
Validate --> Valid{"Valid?"}
Valid --> |No| Deny["Return 401"]
Valid --> |Yes| IssueTokens["Issue Access Token + Refresh Cookie"]
IssueTokens --> SetCookie["Set httpOnly Refresh Cookie"]
SetCookie --> Profile["Fetch /auth/me/"]
Profile --> Success["Authenticated Session"]
Profile --> Fail["Clear Token + Redirect to Login"]
```

**Diagram sources**
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [settings.py:151-160](file://backend/print_service/settings.py#L151-L160)
- [auth.tsx:49-97](file://frontend/src/components/auth.tsx#L49-L97)
- [urls.py:1-24](file://backend/apps/accounts/urls.py#L1-L24)
- [views.py:1-41](file://backend/apps/accounts/views.py#L1-L41)

Practical checks:
- Ensure `CORS_ALLOWED_ORIGINS` includes the frontend origin when using cross-origin requests.
- Confirm `CSRF_TRUSTED_ORIGINS` includes the public hostname behind the tunnel.
- For production, ensure `AUTH_COOKIE_SECURE` and `AUTH_COOKIE_SAMESITE` match your deployment.

**Section sources**
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [settings.py:151-160](file://backend/print_service/settings.py#L151-L160)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [auth.tsx:49-97](file://frontend/src/components/auth.tsx#L49-L97)
- [urls.py:1-24](file://backend/apps/accounts/urls.py#L1-L24)
- [views.py:1-41](file://backend/apps/accounts/views.py#L1-L41)

### CORS Errors
Symptoms:
- Browser blocks requests due to missing or incorrect `Access-Control-Allow-Origin`.
- Preflight requests fail.
- Credentials not sent across origins.

Diagnosis steps:
- Verify `CORS_ALLOWED_ORIGINS` contains the exact frontend URL.
- Ensure `CORS_ALLOW_CREDENTIALS` is enabled when sending cookies.
- Confirm `SECURE_PROXY_SSL_HEADER` and `CSRF_TRUSTED_ORIGINS` are correct behind Cloudflare/nginx.

```mermaid
flowchart TD
Origin["Frontend Origin"] --> CheckOrigins["Check CORS_ALLOWED_ORIGINS"]
CheckOrigins --> Allowed{"Allowed?"}
Allowed --> |No| Block["Block Request"]
Allowed --> |Yes| Credentials{"Credentials Enabled?"}
Credentials --> |Yes| Allow["Allow with Credentials"]
Credentials --> |No| AllowPlain["Allow without Credentials"]
```

**Diagram sources**
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)

**Section sources**
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)

### Database Connection Issues
Symptoms:
- Backend fails to start or throws connection errors.
- Timeouts during queries.
- Migration failures.

Diagnosis steps:
- Confirm `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.
- Check `CONN_MAX_AGE` and `connect_timeout`.
- Validate PostgreSQL health check and container networking.
- For SQLite, verify `SQLITE_PATH` and `SQLITE_TIMEOUT`.

```mermaid
flowchart TD
Start(["Backend Startup"]) --> SelectEngine{"DB_ENGINE == postgres?"}
SelectEngine --> |Yes| PGConfig["Load PostgreSQL Settings"]
SelectEngine --> |No| SQLiteConfig["Load SQLite Settings"]
PGConfig --> ConnectPG["Connect to PostgreSQL"]
SQLiteConfig --> ConnectSQLite["Open SQLite File"]
ConnectPG --> Healthy{"Connection OK?"}
ConnectSQLite --> Healthy
Healthy --> |No| Error["Log Connection Error"]
Healthy --> |Yes| Ready["Service Ready"]
```

**Diagram sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)

### File Upload Failures
Symptoms:
- Requests rejected due to size limits.
- Media files not persisted.
- Multipart parsing errors.

Diagnosis steps:
- Verify `MAX_UPLOAD_MB`, `MAX_ORDER_FILES`, `MAX_ORDER_UPLOAD_MB`.
- Confirm `MEDIA_ROOT` exists and is writable.
- Ensure `DEFAULT_PARSER_CLASSES` include `MultiPartParser` and `FormParser`.
- Check nginx proxy limits if applicable.

```mermaid
flowchart TD
Upload["Client Upload"] --> Parse["Parse Multipart/Form"]
Parse --> SizeCheck{"Within Limits?"}
SizeCheck --> |No| Reject["Return 400"]
SizeCheck --> |Yes| Persist["Write to MEDIA_ROOT"]
Persist --> Success["Return File Metadata"]
```

**Diagram sources**
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)
- [settings.py:125-142](file://backend/print_service/settings.py#L125-L142)

**Section sources**
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)
- [settings.py:125-142](file://backend/print_service/settings.py#L125-L142)

### External API Integration Problems (Epson Connect and PayMongo)
Symptoms:
- Epson device authorization fails with `invalid_client` or `unsupported_grant_type`.
- PayMongo checkout returns 400/503/502.
- Webhooks not reconciled.

Diagnosis steps:
- Epson:
  - Disable mock mode only after credentials are configured.
  - Ensure `EPSON_REDIRECT_URI` matches the registered redirect URI byte-for-byte.
  - Use authorization-code flow; password grant is unsupported.
  - Test connection from Admin → API Settings.
- PayMongo:
  - Verify secret key and webhook secret.
  - Check mock mode behavior; live tests require mock mode off.
  - Review webhook events and reconciliation schedule.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant Backend as "Django"
participant Epson as "Epson Connect"
participant PayMongo as "PayMongo"
Admin->>Backend : Get Authorization URL
Backend->>Epson : Pre-flight authorize endpoint
Epson-->>Backend : invalid_client or success
Backend-->>Admin : Link or error message
Admin->>Backend : Test Epson Connection
Backend->>Epson : Exchange code / refresh token
Epson-->>Backend : application_token, device_info, capabilities
Backend-->>Admin : Success or step-specific failure
Admin->>Backend : Checkout
Backend->>PayMongo : Create intent
PayMongo-->>Backend : Intent result
Backend-->>Admin : Checkout payload or error
```

**Diagram sources**
- [settings.py:297-318](file://backend/print_service/settings.py#L297-L318)
- [settings.py:320-325](file://backend/print_service/settings.py#L320-L325)
- [SETUP.md:376-493](file://SETUP.md#L376-L493)
- [SETUP.md:495-565](file://SETUP.md#L495-L565)

**Section sources**
- [settings.py:297-318](file://backend/print_service/settings.py#L297-L318)
- [settings.py:320-325](file://backend/print_service/settings.py#L320-L325)
- [SETUP.md:376-493](file://SETUP.md#L376-L493)
- [SETUP.md:495-565](file://SETUP.md#L495-L565)

### Debugging Techniques
Django:
- Use management commands to test API health and migrations.
- Enable JSON logging and inspect structured logs.
- Run tests and seed demo data for quick validation.

React:
- Verify `VITE_API_URL` and build-time injection.
- Check session restoration and token refresh logic.
- Use browser devtools to inspect network requests and cookies.

Docker:
- Tail logs for backend, frontend, and database.
- Execute commands inside containers for migrations and checks.
- Validate health checks and service states.

Network:
- Confirm egress to external APIs (Epson, PayMongo, SMTP).
- Validate DNS resolution and firewall rules.
- Ensure Cloudflare tunnel forwards original host headers.

**Section sources**
- [SETUP.md:346-373](file://SETUP.md#L346-L373)
- [SETUP.md:690-727](file://SETUP.md#L690-L727)
- [DOCKER.md:118-130](file://DOCKER.md#L118-L130)
- [docker-compose.yml:109-124](file://docker-compose.yml#L109-L124)
- [docker-compose.yml:233-262](file://docker-compose.yml#L233-L262)
- [docker-compose.yml:263-301](file://docker-compose.yml#L263-L301)

## Dependency Analysis
Key runtime dependencies:
- PostgreSQL for persistence.
- Redis for cache, Celery broker, and result backend.
- External APIs: Epson Connect and PayMongo.
- Email backend (SMTP or console).

```mermaid
graph TB
Backend["Django Backend"] --> Postgres["PostgreSQL"]
Backend --> Redis["Redis"]
Backend --> Epson["Epson Connect"]
Backend --> PayMongo["PayMongo"]
Backend --> SMTP["SMTP Server"]
```

**Diagram sources**
- [docker-compose.yml:91-318](file://docker-compose.yml#L91-L318)
- [settings.py:199-221](file://backend/print_service/settings.py#L199-L221)
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)

**Section sources**
- [docker-compose.yml:91-318](file://docker-compose.yml#L91-L318)
- [settings.py:199-221](file://backend/print_service/settings.py#L199-L221)
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)

## Performance Considerations
- Tune Celery concurrency and task time limits to avoid killing long-running Epson uploads.
- Adjust Gunicorn workers, threads, timeout, and keepalive based on load.
- Monitor Redis memory and disk persistence settings.
- Use scheduled reconciliation tasks to recover stalled jobs and orphaned files.
- Profile slow queries through explicit operational logs rather than raw SQL logging.

**Section sources**
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)
- [docker-compose.yml:86-90](file://docker-compose.yml#L86-L90)
- [docker-compose.yml:125-162](file://docker-compose.yml#L125-L162)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

## Troubleshooting Guide

### Authentication Problems
- Symptoms: 401 Unauthorized, refresh cookie missing, session not restored.
- Actions:
  - Verify JWT lifetimes and rotation settings.
  - Confirm cookie attributes (`secure`, `samesite`, `path`, `domain`).
  - Check rate limits on auth endpoints.
  - Inspect frontend session restoration and legacy bearer exchange.

**Section sources**
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [settings.py:151-160](file://backend/print_service/settings.py#L151-L160)
- [auth.tsx:49-97](file://frontend/src/components/auth.tsx#L49-L97)

### CORS Errors
- Symptoms: Preflight blocked, missing `Access-Control-Allow-Origin`.
- Actions:
  - Add frontend origin to `CORS_ALLOWED_ORIGINS`.
  - Enable credentials when sending cookies.
  - Ensure `CSRF_TRUSTED_ORIGINS` includes public hostname.

**Section sources**
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)

### Database Connection Issues
- Symptoms: Startup failures, timeouts, migration errors.
- Actions:
  - Validate all `DB_*` variables.
  - Check PostgreSQL health and container networking.
  - For SQLite, confirm path and timeout.

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)

### File Upload Failures
- Symptoms: Rejected uploads, missing media files.
- Actions:
  - Check upload size limits and parser classes.
  - Ensure `MEDIA_ROOT` exists and is writable.
  - Verify nginx proxy limits if used.

**Section sources**
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)
- [settings.py:125-142](file://backend/print_service/settings.py#L125-L142)

### External API Integration Problems
- Epson Connect:
  - Ensure redirect URI matches exactly.
  - Use authorization-code flow; password grant unsupported.
  - Test connection from Admin → API Settings.
- PayMongo:
  - Verify secret keys and webhook secret.
  - Understand mock vs live behavior.
  - Review webhook reconciliation schedule.

**Section sources**
- [settings.py:297-318](file://backend/print_service/settings.py#L297-L318)
- [settings.py:320-325](file://backend/print_service/settings.py#L320-L325)
- [SETUP.md:376-493](file://SETUP.md#L376-L493)
- [SETUP.md:495-565](file://SETUP.md#L495-L565)

### Diagnostic Commands
- Backend health:
  - `curl http://127.0.0.1:8000/api/health/ready/`
- Frontend health:
  - `curl http://localhost:5173`
- Container logs:
  - `docker compose logs -f printservice-backend`
  - `docker compose logs -f printservice-frontend`
- Exec into backend:
  - `docker compose exec printservice-backend python manage.py migrate`
  - `docker compose exec printservice-backend python manage.py collectstatic --noinput`
- Database readiness:
  - `pg_isready` inside the database container.

**Section sources**
- [SETUP.md:718-727](file://SETUP.md#L718-L727)
- [DOCKER.md:118-130](file://DOCKER.md#L118-L130)
- [docker-compose.yml:109-124](file://docker-compose.yml#L109-L124)
- [docker-compose.yml:233-262](file://docker-compose.yml#L233-L262)
- [docker-compose.yml:263-280](file://docker-compose.yml#L263-L280)

### Log Analysis Guidance
- Use JSON log format in production for structured parsing.
- Filter by logger names: `print_service`, `apps`, `celery`, `django.request`, `django.security`.
- Correlate requests using `X-Request-ID` exposed in CORS headers.
- Avoid enabling raw SQL logging; use explicit operational events instead.

**Section sources**
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)

### Performance Profiling Approaches
- Celery:
  - Tune `CELERY_WORKER_CONCURRENCY` and `CELERY_TASK_TIME_LIMIT`.
  - Monitor task queues and requeue stalled jobs.
- Gunicorn:
  - Adjust `GUNICORN_WORKERS`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT`, `GUNICORN_KEEPALIVE`.
- Redis:
  - Monitor memory usage and append-only file sync settings.
- Queries:
  - Use explicit operational logs; avoid raw query logging.

**Section sources**
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)
- [docker-compose.yml:86-90](file://docker-compose.yml#L86-L90)
- [docker-compose.yml:125-162](file://docker-compose.yml#L125-L162)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

### Memory Leaks, Slow Queries, Timeouts, Resource Exhaustion
- Memory leaks:
  - Restart Celery workers periodically via `CELERY_WORKER_MAX_TASKS_PER_CHILD`.
  - Monitor Redis memory and eviction policies.
- Slow queries:
  - Use explicit operational logs; profile critical paths in order quoting and payment flows.
- Timeouts:
  - Increase `GUNICORN_TIMEOUT` and `CELERY_TASK_TIME_LIMIT` for Epson uploads.
  - Tune `EMAIL_TIMEOUT` and `DB_CONNECT_TIMEOUT`.
- Resource exhaustion:
  - Limit concurrent uploads and preview requests via throttle rates.
  - Enforce `MAX_UPLOAD_MB`, `MAX_ORDER_FILES`, `MAX_ORDER_UPLOAD_MB`.

**Section sources**
- [settings.py:138-142](file://backend/print_service/settings.py#L138-L142)
- [settings.py:232-249](file://backend/print_service/settings.py#L232-L249)
- [settings.py:342-355](file://backend/print_service/settings.py#L342-L355)
- [docker-compose.yml:86-90](file://docker-compose.yml#L86-L90)

### Escalation Procedures
- When to escalate:
  - Persistent 5xx errors after verifying environment variables and dependencies.
  - External API failures that cannot be resolved by credential checks.
  - Data integrity concerns after failed migrations or backups.
- What to provide:
  - Structured logs around the incident window.
  - Request IDs from `X-Request-ID`.
  - Environment variable names (not values) and version/release ID.
  - Steps already taken and outcomes.

**Section sources**
- [DOCKER.md:170-232](file://DOCKER.md#L170-L232)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

## Conclusion
Use this guide to systematically diagnose authentication, CORS, database, file upload, and external API issues. Combine environment checks, container diagnostics, structured logs, and performance tuning to resolve most incidents quickly. Escalate with clear evidence and context when local remediation is insufficient.

## Appendices

### Quick Reference: Key Environment Variables
- Security and CORS:
  - `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`
- Database:
  - `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_CONN_MAX_AGE`, `DB_CONNECT_TIMEOUT`
- Media and uploads:
  - `MEDIA_ROOT`, `MAX_UPLOAD_MB`, `MAX_ORDER_FILES`, `MAX_ORDER_UPLOAD_MB`
- External APIs:
  - `EPSON_*`, `PAYMONGO_*`, `FRONTEND_URL`
- Email:
  - `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_TIMEOUT`, `EMAIL_NOTIFICATIONS_ENABLED`, `DEFAULT_FROM_EMAIL`
- Observability:
  - `LOG_LEVEL`, `LOG_FORMAT`, `METRICS_ENABLED`, `METRICS_TOKEN`

**Section sources**
- [settings.py:17-31](file://backend/print_service/settings.py#L17-L31)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:168-176](file://backend/print_service/settings.py#L168-L176)
- [settings.py:297-325](file://backend/print_service/settings.py#L297-L325)
- [settings.py:327-355](file://backend/print_service/settings.py#L327-L355)
- [settings.py:381-385](file://backend/print_service/settings.py#L381-L385)