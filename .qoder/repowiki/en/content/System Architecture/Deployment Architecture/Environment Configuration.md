# Environment Configuration

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [docker-compose.yml](file://docker-compose.yml)
- [Dockerfile (backend)](file://backend/Dockerfile)
- [entrypoint.sh](file://backend/entrypoint.sh)
- [production_checks.py](file://backend/print_service/production_checks.py)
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
This document explains how environment configuration is managed for the printingService backend. It covers:
- The .env file structure and required variables for development, staging, and production.
- Centralized settings management using Django’s settings.py.
- How environment variables are injected into containers via Docker Compose and the entrypoint.
- Security-sensitive configurations such as database credentials, API keys, encryption keys, and secret management.
- Environment-specific overrides, configuration validation, and best practices for production.
- Common configuration scenarios and troubleshooting tips.

## Project Structure
Configuration is centralized in a single Django settings module that reads from environment variables. A .env file located in the backend directory is automatically loaded at startup. Production deployments use Docker Compose to inject secrets and service URLs into containers.

```mermaid
graph TB
A["Environment Variables<br/>.env + Compose"] --> B["Django Settings<br/>print_service/settings.py"]
B --> C["Database<br/>PostgreSQL or SQLite"]
B --> D["Cache / Broker / Results<br/>Redis"]
B --> E["Epson Connect API"]
B --> F["PayMongo Payments"]
B --> G["Email SMTP"]
B --> H["Celery Worker & Beat"]
I["Container Runtime<br/>Dockerfile + entrypoint.sh"] --> B
J["Compose Stack<br/>docker-compose.yml"] --> I
```

**Diagram sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [Dockerfile (backend):1-56](file://backend/Dockerfile#L1-L56)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [Dockerfile (backend):1-56](file://backend/Dockerfile#L1-L56)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

## Core Components
- Centralized settings: All runtime configuration is defined in one place and sourced from environment variables.
- Environment loader: A dotenv loader reads a .env file from the backend directory before settings are evaluated.
- Container injection: Docker Compose defines environment blocks for each service; the backend image exposes an entrypoint that validates and starts services.
- Validation: A dedicated production checks module enforces secure defaults and fails fast on misconfiguration.

Key responsibilities:
- Database selection and connection parameters.
- Redis-backed cache, Celery broker, and result backend.
- Epson Connect integration keys and endpoints.
- PayMongo payment keys and webhook secrets.
- Email delivery configuration.
- Security headers, cookies, CORS, CSRF, and HTTPS behavior.
- Logging levels and formats.

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [production_checks.py:1-126](file://backend/print_service/production_checks.py#L1-L126)

## Architecture Overview
The application uses a layered configuration model:
- Environment layer: .env file and container environment variables.
- Settings layer: Django settings.py reads and normalizes values.
- Runtime layer: Entry script waits for dependencies, applies migrations, and starts the web server and workers.
- External services: PostgreSQL, Redis, Epson Connect, PayMongo, and SMTP.

```mermaid
sequenceDiagram
participant Env as "Environment (.env + Compose)"
participant App as "Django Settings"
participant Entrypoint as "Entrypoint Script"
participant DB as "PostgreSQL"
participant Cache as "Redis"
participant Web as "Gunicorn"
participant Workers as "Celery Worker"
Env->>App : Load .env and env vars
App-->>Env : Normalize booleans, lists, paths
Entrypoint->>DB : Wait for Postgres
Entrypoint->>App : Validate production settings
Entrypoint->>App : Apply migrations and collect static
Entrypoint->>Web : Start gunicorn
Entrypoint->>Workers : Start celery worker/beat
Web->>Cache : Use Redis cache/broker/results
Workers->>Cache : Consume tasks and store results
```

**Diagram sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

## Detailed Component Analysis

### Environment Loader and Centralized Settings
- The settings module loads a .env file from the backend directory and then reads all configuration from environment variables.
- Helper functions normalize boolean and list values.
- Defaults change based on whether the app runs in production mode.

Important behaviors:
- Boolean flags accept common truthy strings.
- List settings split comma-separated values and strip whitespace.
- Production mode enables stricter defaults for security, logging, and external integrations.

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)

### Database Configuration
- Default engine depends on environment: PostgreSQL in production, SQLite locally unless overridden.
- PostgreSQL requires host, port, name, user, password, and optional connection timeouts.
- SQLite path and timeout can be tuned via environment variables.

Operational notes:
- In production, always set DB_ENGINE=postgres.
- Ensure DB_PASSWORD is strong and not a default value.
- Persistent volumes should back the data directory when using SQLite.

**Section sources**
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [docker-compose.yml:23-30](file://docker-compose.yml#L23-L30)

### Redis, Cache, and Celery
- Redis URL is used for cache, Celery broker, and result backend. Separate databases can be configured per role.
- Cache backend switches between Redis and local memory depending on environment.
- Celery task limits and retry behavior are clamped to protect long-running Epson uploads.

Best practices:
- Provide non-default REDIS_PASSWORD.
- Keep CELERY_TASK_TIME_LIMIT above Epson upload timeout plus margin.
- Use separate Redis databases for cache, broker, and results.

**Section sources**
- [settings.py:199-250](file://backend/print_service/settings.py#L199-L250)
- [docker-compose.yml:31-40](file://docker-compose.yml#L31-L40)

### Epson Connect Integration
- Base URLs for API, upload, and auth are configurable.
- Credentials include API key, client ID, and client secret.
- Device flow supports refresh tokens or authorization code exchange.
- Mock mode is enabled by default in development and disabled in production.

Security guidance:
- Never commit EPSON_API_KEY, EPSON_CLIENT_ID, or EPSON_CLIENT_SECRET.
- Redirect URI must match the Epson app configuration.
- Use non-mock mode in production.

**Section sources**
- [settings.py:297-319](file://backend/print_service/settings.py#L297-L319)
- [docker-compose.yml:45-58](file://docker-compose.yml#L45-L58)

### PayMongo Payment Integration
- Mock and simulation modes are available for development.
- Live secret key and webhook secret are required in production.
- Frontend URL must be set for redirects and callbacks.

Security guidance:
- Use live PayMongo secret key prefixed appropriately.
- Ensure webhook secret length meets minimum requirements.
- Disable mock and simulation modes in production.

**Section sources**
- [settings.py:320-326](file://backend/print_service/settings.py#L320-L326)
- [docker-compose.yml:60-64](file://docker-compose.yml#L60-L64)

### Email Delivery
- Console backend is used in debug mode; SMTP backend is default in production.
- Host, port, TLS, timeout, and credentials are configurable.
- Master switch allows pausing customer emails without redeploying.

Recommendations:
- Configure EMAIL_HOST and credentials for production.
- Set DEFAULT_FROM_EMAIL to a real shop address.
- Tune EMAIL_TIMEOUT for worker reliability.

**Section sources**
- [settings.py:327-348](file://backend/print_service/settings.py#L327-L348)
- [docker-compose.yml:66-77](file://docker-compose.yml#L66-L77)

### Security-Sensitive Configurations
- SECRET_KEY must be unique and sufficiently complex in production.
- FIELD_ENCRYPTION_KEY must be a valid Fernet key for field-level encryption.
- Cookie security flags and HSTS are enforced in production.
- CORS and CSRF origins must be explicit and HTTPS in production.

Secret management:
- Store secrets in .env and pass them through Compose environment blocks.
- Avoid committing .env to version control.
- Rotate keys regularly and validate with production checks.

**Section sources**
- [settings.py:29-31](file://backend/print_service/settings.py#L29-L31)
- [settings.py:207-221](file://backend/print_service/settings.py#L207-L221)
- [settings.py:358-379](file://backend/print_service/settings.py#L358-L379)
- [production_checks.py:22-126](file://backend/print_service/production_checks.py#L22-L126)

### Environment-Specific Overrides
- Development: SQLite, console email, local Redis, Epson and PayMongo mocks enabled.
- Production: PostgreSQL, Redis-backed cache and Celery, SMTP email, strict security headers, HTTPS enforcement.
- Staging: Can mirror production with test credentials and reduced scale.

How overrides work:
- DJANGO_ENV controls PRODUCTION_MODE.
- Many settings derive defaults from PRODUCTION_MODE.
- Compose sets DJANGO_ENV=production and provides required secrets.

**Section sources**
- [settings.py:17-31](file://backend/print_service/settings.py#L17-L31)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)

### Configuration Validation
- Production checks run at startup when DJANGO_ENV=production.
- Validates secrets, database engine, Redis passwords, third-party keys, metrics token, email settings, CORS/CSRF origins, and HTTPS-related flags.
- Errors are returned without exposing secret values.

Validation flow:

```mermaid
flowchart TD
Start(["Startup"]) --> CheckMode{"DJANGO_ENV == production?"}
CheckMode --> |No| Skip["Skip validation"]
CheckMode --> |Yes| RunChecks["Run production checks"]
RunChecks --> Secret["Validate SECRET_KEY"]
Secret --> Debug["Ensure DEBUG=False"]
Debug --> Engine["Require PostgreSQL"]
Engine --> DBPass["Check DB_PASSWORD"]
DBPass --> Mocks["Disable Epson/PayMongo mocks"]
Mocks --> Keys["Validate PayMongo and Epson keys"]
Keys --> Redis["Validate Redis URLs and passwords"]
Redis --> Celery["Ensure Celery broker and backend"]
Celery --> Enc["Validate FIELD_ENCRYPTION_KEY"]
Enc --> Metrics["Validate METRICS_TOKEN"]
Metrics --> Email["Validate SMTP and FROM address"]
Email --> Origins["Validate ALLOWED_HOSTS, CORS, CSRF"]
Origins --> HTTPS["Enforce HTTPS redirect, HSTS, secure cookies"]
HTTPS --> End(["Exit with errors if any"])
```

**Diagram sources**
- [production_checks.py:22-126](file://backend/print_service/production_checks.py#L22-L126)
- [entrypoint.sh:9-12](file://backend/entrypoint.sh#L9-L12)

**Section sources**
- [production_checks.py:1-126](file://backend/print_service/production_checks.py#L1-L126)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

### Container Injection and Entrypoint
- Dockerfile installs dependencies, creates persistent directories, and installs the entrypoint script.
- Compose defines environment blocks for backend, worker, beat, database, and Redis.
- Entrypoint validates production settings, waits for Postgres, applies migrations, collects static assets, and starts gunicorn.

Injection points:
- Compose environment variables override defaults in settings.py.
- Healthchecks ensure readiness before traffic.
- Volumes persist database and media.

**Section sources**
- [Dockerfile (backend):1-56](file://backend/Dockerfile#L1-L56)
- [docker-compose.yml:91-195](file://docker-compose.yml#L91-L195)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

## Dependency Analysis
Configuration dependencies form a clear chain:
- Environment variables feed settings.py.
- Settings determine database, cache, broker, and external service connections.
- Entrypoint ensures dependencies are ready and validates configuration.
- Compose orchestrates services and injects secrets.

```mermaid
graph LR
Env[".env + Compose"] --> Settings["settings.py"]
Settings --> DB["PostgreSQL"]
Settings --> Cache["Redis"]
Settings --> Epson["Epson Connect"]
Settings --> PayMongo["PayMongo"]
Settings --> Email["SMTP"]
Entrypoint["entrypoint.sh"] --> Settings
Entrypoint --> DB
Entrypoint --> Cache
Compose["docker-compose.yml"] --> Entrypoint
```

**Diagram sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [entrypoint.sh:1-71](file://backend/entrypoint.sh#L1-L71)

## Performance Considerations
- Use PostgreSQL and Redis in production for scalability and reliability.
- Tune Celery concurrency and time limits to match Epson upload durations.
- Enable JSON logging in production for structured logs.
- Restrict allowed hosts and CORS origins to reduce attack surface.
- Use secure cookies and HSTS to protect sessions and tokens.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing or invalid SECRET_KEY: Generate a strong key and ensure it is set in .env and passed to the container.
- DEBUG=True in production: Set DEBUG=False and re-run validation.
- SQLite in production: Set DB_ENGINE=postgres and configure DB_* variables.
- Default Redis password: Set a strong REDIS_PASSWORD and update all Redis URLs.
- Epson or PayMongo mock mode enabled: Disable mocks in production.
- Invalid FIELD_ENCRYPTION_KEY: Provide a valid Fernet key.
- Missing METRICS_TOKEN: Set a unique token of sufficient length.
- CORS or CSRF origin mismatch: Set exact HTTPS origins for both settings.
- Email delivery failures: Configure EMAIL_HOST and credentials; verify TLS and timeout.

Validation output will indicate which checks failed without exposing secrets.

**Section sources**
- [production_checks.py:22-126](file://backend/print_service/production_checks.py#L22-L126)
- [settings.py:358-379](file://backend/print_service/settings.py#L358-L379)

## Conclusion
Environment configuration for printingService is centralized, validated, and container-friendly. By using a .env file, Django settings, and Docker Compose, teams can manage secrets securely across environments. Production mode enforces strong defaults and performs fail-fast checks to prevent insecure deployments. Follow the recommended patterns for database, Redis, external APIs, email, and security headers to maintain a robust and secure operation.

[No sources needed since this section summarizes without analyzing specific files]