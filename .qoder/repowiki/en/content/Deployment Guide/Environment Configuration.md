# Environment Configuration

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [docker-compose.yml](file://docker-compose.yml)
- [docker-compose.dev.yml](file://docker-compose.dev.yml)
- [SETUP.md](file://SETUP.md)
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

## Introduction
This document provides comprehensive environment configuration guidance for production deployment of the printing service. It covers required and optional environment variables, database configuration (PostgreSQL), Redis setup, email service configuration, Epson printer integration, PayMongo payment processing, security parameters, environment variable precedence, secret management best practices, configuration validation, example deployment scenarios, and troubleshooting steps.

## Project Structure
The application is a Django backend with optional Celery workers and Beat, served through an Nginx frontend container. Production uses PostgreSQL and Redis; development can use SQLite and console email. The Docker Compose stack defines services, volumes, networks, and health checks.

```mermaid
graph TB
subgraph "Production Stack"
FE["Frontend (nginx + SPA)"]
BE["Backend (Django + Gunicorn)"]
DB["PostgreSQL"]
RD["Redis"]
EP["Epson Connect API"]
PM["PayMongo API"]
SM["SMTP Server"]
end
FE --> BE
BE --> DB
BE --> RD
BE --> EP
BE --> PM
BE --> SM
```

**Diagram sources**
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)
- [settings.py:89-221](file://backend/print_service/settings.py#L89-L221)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)

## Core Components
- Application runtime mode: `DJANGO_ENV` controls production behavior and defaults.
- Database: PostgreSQL via `DB_ENGINE=postgres`, or SQLite for development.
- Caching and task queue: Redis URLs for cache, broker, and result backend.
- Authentication and cookies: JWT settings, cookie flags, and setup token.
- CORS and CSRF: Allowed origins and trusted origins for cross-origin requests.
- File storage: Media root and retention policies.
- Epson integration: Mock mode, endpoints, credentials, redirect URI, device grant flow.
- PayMongo integration: Mock/simulation modes, secret key, webhook secret, frontend URL.
- Email: Backend selection, SMTP settings, timeouts, master switch.
- Security: HSTS, redirects, secure cookies, upload limits.
- Observability: Log level/format, metrics toggle and token.

**Section sources**
- [settings.py:17-31](file://backend/print_service/settings.py#L17-L31)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [settings.py:168-177](file://backend/print_service/settings.py#L168-L177)
- [settings.py:297-319](file://backend/print_service/settings.py#L297-L319)
- [settings.py:320-326](file://backend/print_service/settings.py#L320-L326)
- [settings.py:327-348](file://backend/print_service/settings.py#L327-L348)
- [settings.py:358-374](file://backend/print_service/settings.py#L358-L374)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

## Architecture Overview
Environment variables are loaded from `.env` at startup and then composed into Django settings. Production Compose enforces required secrets and sets safe defaults. Development overrides relax security and swap SQLite for PostgreSQL.

```mermaid
flowchart TD
A[".env file"] --> B["Django settings.py<br/>load_dotenv()"]
B --> C["Runtime configuration"]
C --> D["Database (PostgreSQL/SQLite)"]
C --> E["Redis (cache/broker/backend)"]
C --> F["Email (console/SMTP)"]
C --> G["Epson Connect"]
C --> H["PayMongo"]
C --> I["Security & Cookies"]
C --> J["Logging & Metrics"]
```

**Diagram sources**
- [settings.py:14-15](file://backend/print_service/settings.py#L14-L15)
- [settings.py:89-221](file://backend/print_service/settings.py#L89-L221)
- [settings.py:297-348](file://backend/print_service/settings.py#L297-L348)
- [settings.py:358-426](file://backend/print_service/settings.py#L358-L426)

## Detailed Component Analysis

### Environment Variable Precedence and Loading
- Settings load `.env` from the backend directory at import time.
- `DJANGO_ENV` selects production behavior and many defaults.
- Compose files inject environment variables into containers; missing required values fail fast in production.
- Development override sets explicit development-friendly defaults and excludes PostgreSQL by profile.

```mermaid
sequenceDiagram
participant Env as ".env / Compose"
participant Py as "settings.py"
participant App as "Django app"
Env->>Py : load_dotenv(BASE_DIR/.env)
Py->>Py : read DJANGO_ENV and other vars
Py-->>App : exposed settings
App->>Env : reads additional env at runtime
```

**Diagram sources**
- [settings.py:14-18](file://backend/print_service/settings.py#L14-L18)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [docker-compose.dev.yml:9-31](file://docker-compose.dev.yml#L9-L31)

**Section sources**
- [settings.py:14-18](file://backend/print_service/settings.py#L14-L18)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [docker-compose.dev.yml:1-73](file://docker-compose.dev.yml#L1-L73)

### Database Configuration (PostgreSQL)
- Production default engine is PostgreSQL; connection details come from environment variables.
- Connection pool max age and connect timeout are configurable.
- SQLite is available for development only; path and timeout are configurable.

| Variable | Default | Description |
|---|---|---|
| `DB_ENGINE` | `postgres` in production, `sqlite` otherwise | Selects database engine |
| `DB_NAME` | `printservice` | Database name |
| `DB_USER` | `printservice` | Database user |
| `DB_PASSWORD` | empty | Database password |
| `DB_HOST` | `printservice-db` | Database host |
| `DB_PORT` | `5432` | Database port |
| `DB_CONN_MAX_AGE` | `60` | Max connection lifetime |
| `DB_CONNECT_TIMEOUT` | `5` | Connection timeout seconds |
| `SQLITE_PATH` | `db.sqlite3` under base dir | SQLite file path |
| `SQLITE_TIMEOUT` | `20` | SQLite busy timeout seconds |

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [docker-compose.yml:23-28](file://docker-compose.yml#L23-L28)

### Redis Setup
- Separate Redis databases are used for cache, broker, and results.
- Password is required in production; URLs are constructed from `REDIS_PASSWORD`.
- Cache backend switches to Redis in production and locmem in development.

| Variable | Default | Description |
|---|---|---|
| `REDIS_URL` | `redis://:${REDIS_PASSWORD}@printservice-redis:6379/0` | Broker/result default |
| `CACHE_REDIS_URL` | `redis://:${REDIS_PASSWORD}@printservice-redis:1` | Cache location |
| `CELERY_BROKER_URL` | `redis://:${REDIS_PASSWORD}@printservice-redis:2` | Task broker |
| `CELERY_RESULT_BACKEND` | `redis://:${REDIS_PASSWORD}@printservice-redis:3` | Result backend |
| `CACHE_BACKEND` | `django.core.cache.backends.redis.RedisCache` (prod) | Cache backend |
| `REDIS_PASSWORD` | required in prod | Redis auth password |

**Section sources**
- [settings.py:200-221](file://backend/print_service/settings.py#L200-L221)
- [docker-compose.yml:31-37](file://docker-compose.yml#L31-L37)
- [docker-compose.yml:282-301](file://docker-compose.yml#L282-L301)

### Email Service Configuration
- Console backend is used when debug is true; SMTP backend is default in production.
- A master switch allows pausing customer emails without redeploying.
- Timeout bounds SMTP calls made by notification workers.

| Variable | Default | Description |
|---|---|---|
| `EMAIL_BACKEND` | console if DEBUG else smtp | Mail backend |
| `EMAIL_HOST` | `localhost` | SMTP host |
| `EMAIL_PORT` | `587` | SMTP port |
| `EMAIL_HOST_USER` | empty | SMTP username |
| `EMAIL_HOST_PASSWORD` | empty | SMTP password |
| `EMAIL_USE_TLS` | `True` | Use TLS |
| `EMAIL_TIMEOUT` | `10` | SMTP call timeout |
| `EMAIL_NOTIFICATIONS_ENABLED` | `True` | Master switch for notifications |
| `DEFAULT_FROM_EMAIL` | `printshop@example.com` | Sender address |

**Section sources**
- [settings.py:327-348](file://backend/print_service/settings.py#L327-L348)
- [SETUP.md:567-615](file://SETUP.md#L567-L615)
- [docker-compose.yml:66-76](file://docker-compose.yml#L66-L76)

### Epson Printer Integration
- Mock mode simulates capabilities and jobs when enabled.
- Base URLs point to Epson Connect APIs.
- Credentials include API key, client ID/secret, and redirect URI that must match the registered value exactly.
- Device grant supports refresh token and one-time authorization code; password grant is not supported.

| Variable | Default | Description |
|---|---|---|
| `EPSON_MOCK_MODE` | `False` in prod, `True` otherwise | Enable mock printing |
| `EPSON_API_BASE` | Epson public v2 base | API base URL |
| `EPSON_UPLOAD_BASE` | Epson upload base | Upload base URL |
| `EPSON_AUTH_BASE` | Epson auth base | Auth base URL |
| `EPSON_API_KEY` | empty | Epson API key |
| `EPSON_CLIENT_ID` | empty | Client ID |
| `EPSON_CLIENT_SECRET` | empty | Client secret |
| `EPSON_REDIRECT_URI` | empty | Must match registered Redirect URI |
| `EPSON_DEVICE_GRANT` | `refresh_token` | Grant type |
| `EPSON_DEVICE_EMAIL` | empty | Informational only |
| `EPSON_DEVICE_PASSWORD` | empty | Informational only |
| `EPSON_DEVICE_REFRESH_TOKEN` | empty | Optional fallback token |
| `EPSON_AUTH_CODE` | empty | One-off authorization code |
| `EPSON_PRINTER_NAME` | `Shop Printer` | Display name |

**Section sources**
- [settings.py:297-319](file://backend/print_service/settings.py#L297-L319)
- [SETUP.md:376-493](file://SETUP.md#L376-L493)
- [DOCKER.md:392-437](file://DOCKER.md#L392-L437)

### PayMongo Payment Processing
- Mock mode simulates QR codes and payments; simulation flag enables simulator flows.
- Secret key and webhook secret are required for live operations.
- Frontend URL is used for post-payment redirects.

| Variable | Default | Description |
|---|---|---|
| `PAYMONGO_MOCK_MODE` | `False` in prod, `True` otherwise | Enable mock payments |
| `PAYMONGO_SIMULATION_ENABLED` | `False` | Enable simulator |
| `PAYMONGO_SECRET_KEY` | empty | Live or test secret key |
| `PAYMONGO_WEBHOOK_SECRET` | empty | Webhook verification secret |
| `FRONTEND_URL` | `http://localhost:5173` | Public frontend URL |

**Section sources**
- [settings.py:320-326](file://backend/print_service/settings.py#L320-L326)
- [SETUP.md:495-565](file://SETUP.md#L495-L565)
- [docker-compose.yml:60-64](file://docker-compose.yml#L60-L64)

### Security Parameters
- HSTS, SSL redirect, and secure cookies are enforced in production.
- CSRF and CORS are configured for cross-origin browser access behind proxies.
- Upload size limits are derived from environment variables.
- Metrics endpoint and health endpoint are exempted from HTTPS redirect.

| Variable | Default | Description |
|---|---|---|
| `SECURE_SSL_REDIRECT` | production-only | Redirect to HTTPS |
| `SECURE_HSTS_SECONDS` | production-only | HSTS duration |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS` | production-only | Include subdomains |
| `SECURE_HSTS_PRELOAD` | production-only | HSTS preload |
| `SESSION_COOKIE_SECURE` | production-only | Secure session cookie |
| `CSRF_COOKIE_SECURE` | production-only | Secure CSRF cookie |
| `CSRF_COOKIE_SAMESITE` | `Lax` | SameSite policy |
| `CORS_ALLOWED_ORIGINS` | dev origins | Allowed origins list |
| `CSRF_TRUSTED_ORIGINS` | empty | Trusted origins for CSRF |
| `MAX_UPLOAD_MB` | `20` | Per-file upload limit MB |
| `MAX_ORDER_FILES` | `10` | Max files per order |
| `MAX_ORDER_UPLOAD_MB` | `100` | Total order upload limit MB |
| `METRICS_TOKEN` | empty | Metrics access token |

**Section sources**
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [settings.py:358-374](file://backend/print_service/settings.py#L358-L374)
- [settings.py:381-386](file://backend/print_service/settings.py#L381-L386)

### Celery and Background Tasks
- Broker and result backend use Redis.
- Task serialization and retry behavior are tuned for durable print jobs.
- Time limits clamp to ensure uploads complete safely.
- Scheduled tasks handle reconciliation, cleanup, and retries.

| Variable | Default | Description |
|---|---|---|
| `CELERY_TASK_SERIALIZER` | `json` | Task payload format |
| `CELERY_RESULT_SERIALIZER` | `json` | Result payload format |
| `CELERY_ACCEPT_CONTENT` | `json` | Accepted content types |
| `CELERY_TASK_ACKS_LATE` | `True` | Acknowledge after completion |
| `CELERY_TASK_REJECT_ON_WORKER_LOST` | `True` | Requeue on worker loss |
| `CELERY_TASK_ALWAYS_EAGER` | `False` | Run tasks synchronously |
| `CELERY_TASK_TIME_LIMIT` | computed | Hard time limit |
| `CELERY_TASK_SOFT_TIME_LIMIT` | computed | Soft time limit |
| `CELERY_WORKER_MAX_TASKS_PER_CHILD` | `100` | Worker child limit |
| `CELERY_WORKER_PREFETCH_MULTIPLIER` | `1` | Prefetch multiplier |
| `CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP` | `True` | Retry on startup |
| `CELERY_RESULT_EXPIRES` | `86400` | Result TTL seconds |

**Section sources**
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-L195)

### Logging and Observability
- JSON logging is default in production; text logging in development.
- Root logger routes to console with redaction filter.
- Metrics toggle and token control internal metrics exposure.

| Variable | Default | Description |
|---|---|---|
| `LOG_LEVEL` | `INFO` | Root log level |
| `LOG_FORMAT` | `json` in prod, `text` otherwise | Log formatter |
| `METRICS_ENABLED` | production-only | Enable metrics |
| `METRICS_TOKEN` | empty | Metrics bearer token |

**Section sources**
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

### Deployment Scenarios

#### Development
- Uses SQLite, console email, provider mocks, and relaxed cookie/security settings.
- Redis remains enabled for async workflows.
- PostgreSQL is excluded by profile.

Key development variables:
- `DJANGO_ENV=development`
- `DEBUG=True`
- `DB_ENGINE=sqlite`
- `EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend`
- `EPSON_MOCK_MODE=True`
- `PAYMONGO_MOCK_MODE=True`
- `AUTH_COOKIE_SECURE=False`
- `GUEST_COOKIE_SECURE=False`
- `LOG_FORMAT=text`
- `LOG_LEVEL=DEBUG`
- `METRICS_ENABLED=False`

**Section sources**
- [docker-compose.dev.yml:1-73](file://docker-compose.dev.yml#L1-L73)

#### Staging
- Similar to production but may enable simulation and lower concurrency.
- Ensure all required secrets are present and non-mock integrations are disabled unless testing.

Recommended staging variables:
- `DJANGO_ENV=production`
- `DEBUG=False`
- `DB_ENGINE=postgres`
- `REDIS_PASSWORD=<strong>`
- `FIELD_ENCRYPTION_KEY=<vault>`
- `PAYMONGO_MOCK_MODE=False`
- `PAYMONGO_SIMULATION_ENABLED=True` (optional)
- `EPSON_MOCK_MODE=False` (or True for isolated tests)
- `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`
- `LOG_LEVEL=INFO`
- `LOG_FORMAT=json`

**Section sources**
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [settings.py:17-18](file://backend/print_service/settings.py#L17-L18)

#### Production
- Enforces PostgreSQL, Redis with passwords, real SMTP, strict security headers, and JSON logs.
- Requires secrets like `SECRET_KEY`, `DB_PASSWORD`, `REDIS_PASSWORD`, `FIELD_ENCRYPTION_KEY`, `PAYMONGO_*`, `EPSON_*`, `DEFAULT_FROM_EMAIL`, and `METRICS_TOKEN`.

Required production variables:
- `DJANGO_ENV=production`
- `SECRET_KEY=<unique>`
- `DEBUG=False`
- `ALLOWED_HOSTS=<your domain>`
- `CORS_ALLOWED_ORIGINS=<frontend origin>`
- `CSRF_TRUSTED_ORIGINS=<frontend origin>`
- `DB_ENGINE=postgres`
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`
- `REDIS_PASSWORD`
- `CACHE_REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`
- `FIELD_ENCRYPTION_KEY`
- `EPSON_MOCK_MODE=False`, `EPSON_API_KEY`, `EPSON_CLIENT_ID`, `EPSON_CLIENT_SECRET`, `EPSON_REDIRECT_URI`
- `PAYMONGO_MOCK_MODE=False`, `PAYMONGO_SECRET_KEY`, `PAYMONGO_WEBHOOK_SECRET`, `FRONTEND_URL`
- `EMAIL_BACKEND=smtp`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`
- `LOG_LEVEL=INFO`, `LOG_FORMAT=json`, `METRICS_ENABLED=True`, `METRICS_TOKEN`

**Section sources**
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:297-348](file://backend/print_service/settings.py#L297-L348)
- [settings.py:358-426](file://backend/print_service/settings.py#L358-L426)

### Secret Management Best Practices
- Store sensitive values in a vault and inject them into `.env` or Compose at runtime.
- Never commit secrets; Compose requires critical variables and fails fast if missing.
- Keep `FIELD_ENCRYPTION_KEY` separate from backup encryption keys.
- Rotate keys and tokens regularly; update both environment and any persisted encrypted data accordingly.
- For backups, provide `BACKUP_ENCRYPTION_KEY` or `BACKUP_ENCRYPTION_KEY_FILE` independently.

**Section sources**
- [docker-compose.yml:12-17](file://docker-compose.yml#L12-L17)
- [docker-compose.yml:23-40](file://docker-compose.yml#L23-L40)
- [docker-compose.yml:60-81](file://docker-compose.yml#L60-L81)
- [DOCKER.md:192-211](file://DOCKER.md#L192-L211)

### Configuration Validation
- Production Compose enforces required variables using `${VAR:?message}` syntax.
- Health endpoints verify readiness for backend and frontend.
- Redis health check ensures broker/cache availability.
- Database health check confirms PostgreSQL readiness.

Validation points:
- Missing required variables cause startup failure.
- Health probes:
  - Backend: `/api/health/ready/`
  - Frontend: `/readyz`
  - Database: `pg_isready`
  - Redis: `redis-cli ping`

**Section sources**
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)
- [docker-compose.yml:154-161](file://docker-compose.yml#L154-L161)
- [docker-compose.yml:189-194](file://docker-compose.yml#L189-L194)
- [docker-compose.yml:275-280](file://docker-compose.yml#L275-L280)
- [docker-compose.yml:296-301](file://docker-compose.yml#L296-L301)

## Dependency Analysis
Environment variables influence multiple subsystems. Misconfiguration in one area can cascade to others.

```mermaid
graph LR
ENV["Environment Variables"] --> CFG["Django Settings"]
CFG --> DB["PostgreSQL"]
CFG --> RD["Redis"]
CFG --> EM["Email"]
CFG --> EP["Epson"]
CFG --> PM["PayMongo"]
CFG --> SEC["Security/Cookies"]
CFG --> LOG["Logging/Metrics"]
```

**Diagram sources**
- [settings.py:89-221](file://backend/print_service/settings.py#L89-L221)
- [settings.py:297-348](file://backend/print_service/settings.py#L297-L348)
- [settings.py:358-426](file://backend/print_service/settings.py#L358-L426)

**Section sources**
- [settings.py:89-221](file://backend/print_service/settings.py#L89-L221)
- [settings.py:297-348](file://backend/print_service/settings.py#L297-L348)
- [settings.py:358-426](file://backend/print_service/settings.py#L358-L426)

## Performance Considerations
- Tune Celery concurrency and worker limits based on workload.
- Adjust cache timeout and Redis memory limits for your dataset.
- Set appropriate upload and order size limits to protect resources.
- Use JSON logs in production for efficient parsing and aggregation.
- Keep HSTS and secure cookies enabled to avoid extra redirects and improve performance.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- CORS errors: Ensure `CORS_ALLOWED_ORIGINS` includes the exact frontend origin.
- DisallowedHost: Add the public hostname to `ALLOWED_HOSTS`; Cloudflare forwards the original Host header.
- CSRF failures: Set `CSRF_TRUSTED_ORIGINS` to the frontend origin.
- Email not sending: Verify SMTP settings or confirm `EMAIL_NOTIFICATIONS_ENABLED=True`.
- Epson callback failures: Confirm `EPSON_REDIRECT_URI` matches the registered Redirect URI byte-for-byte.
- PayMongo checkout failures: Check status codes and logs; ensure `PAYMONGO_SECRET_KEY` and `PAYMONGO_WEBHOOK_SECRET` are correct.
- Health checks failing: Inspect container logs and verify dependencies are healthy.

**Section sources**
- [SETUP.md:690-727](file://SETUP.md#L690-L727)
- [DOCKER.md:53-56](file://DOCKER.md#L53-L56)
- [SETUP.md:495-565](file://SETUP.md#L495-L565)
- [SETUP.md:376-493](file://SETUP.md#L376-L493)

## Conclusion
Proper environment configuration is essential for reliable, secure, and performant operation. Use the provided tables and examples to configure PostgreSQL, Redis, email, Epson, PayMongo, and security parameters. Follow secret management best practices, validate configuration at startup, and use the troubleshooting guide to resolve common issues quickly.

[No sources needed since this section summarizes without analyzing specific files]