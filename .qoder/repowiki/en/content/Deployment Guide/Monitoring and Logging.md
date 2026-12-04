# Monitoring and Logging

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [logging.py](file://backend/print_service/logging.py)
- [middleware.py](file://backend/print_service/middleware.py)
- [urls.py](file://backend/print_service/urls.py)
- [docker-compose.yml](file://docker-compose.yml)
- [requirements.txt](file://backend/requirements.txt)
- [services.py](file://backend/apps/activitylog/services.py)
- [models.py](file://backend/apps/activitylog/models.py)
- [views.py](file://backend/apps/activitylog/views.py)
- [nginx.conf](file://frontend/nginx.conf)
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
This document describes production monitoring and logging for the printing service. It covers structured JSON logging with automatic redaction, request correlation, health checks, Prometheus metrics exposure, log rotation and retention, audit logging, alerting hooks, integration points for external observability tools, and operational dashboards. The guidance is grounded in the repository’s configuration, middleware, logging implementation, Docker Compose stack, and activity-log app.

## Project Structure
The monitoring and logging surface spans several layers:
- Application settings configure log levels, formats, metrics toggles, and Django logging handlers.
- A custom logging module provides structured JSON output and sensitive-data redaction.
- Request middleware injects a stable request ID, logs completion events, and sanitizes exceptions.
- Health and metrics endpoints are registered at well-known paths.
- Docker Compose defines container-level JSON file logging with rotation limits.
- An activity-log app records admin actions as append-only rows and emits observability events.

```mermaid
graph TB
Client["Client / Load Balancer"] --> Nginx["Nginx Proxy<br/>X-Request-ID passthrough"]
Nginx --> Django["Django Application"]
Django --> Health["Health Endpoints<br/>/api/health/live/, /api/health/ready/"]
Django --> Metrics["Prometheus Metrics<br/>/api/metrics/"]
Django --> Apps["Business Apps"]
Apps --> ActivityLog["Activity Log App"]
Django --> Celery["Celery Worker"]
Celery --> Redis["Redis Broker"]
Django --> Postgres["PostgreSQL"]
```

**Diagram sources**
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [nginx.conf:40-48](file://frontend/nginx.conf#L40-L48)
- [docker-compose.yml:119-123](file://docker-compose.yml#L119-L123)

**Section sources**
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [docker-compose.yml:119-123](file://docker-compose.yml#L119-L123)

## Core Components
- Structured JSON logger with redaction and exception serialization.
- Request correlation middleware that attaches a stable request ID and logs HTTP lifecycle events.
- Health check endpoints for liveness and readiness probes.
- Prometheus metrics endpoint gated by an optional token.
- Containerized log rotation via Docker JSON-file driver.
- Append-only audit trail with best-effort persistence and event emission.

Key responsibilities:
- Redact sensitive values from all log outputs.
- Correlate requests across services using X-Request-ID.
- Expose machine-readable metrics for scraping.
- Provide reliable health signals for orchestrators.
- Record administrative actions with context and outcomes.

**Section sources**
- [logging.py:51-124](file://backend/print_service/logging.py#L51-L124)
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)
- [docker-compose.yml:119-123](file://docker-compose.yml#L119-L123)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)

## Architecture Overview
The runtime flow for observability includes:
- Nginx forwards X-Request-ID to Django.
- Django middleware sets a context-local request ID and logs completion events.
- All application logs pass through a redacting filter and JSON formatter.
- Health endpoints return process and dependency status.
- Metrics endpoint exposes Prometheus counters/gauges when enabled.
- Container runtime rotates logs into bounded JSON files.
- Audit events are written to the database and emitted as observability events.

```mermaid
sequenceDiagram
participant LB as "Load Balancer"
participant N as "Nginx"
participant D as "Django"
participant M as "RequestIdMiddleware"
participant L as "Logging Layer"
participant H as "Health/Metrics"
participant A as "Activity Log"
LB->>N : "HTTP request"
N->>D : "Forward with X-Request-ID"
D->>M : "Process request"
M->>M : "Set request_id context"
M->>H : "Route to handler"
H-->>M : "Response"
M->>L : "Log request_completed (duration_ms, status_code)"
L-->>LB : "JSON log line"
Note over L : "Redaction applied automatically"
D->>A : "Write audit row + emit_event()"
```

**Diagram sources**
- [nginx.conf:40-48](file://frontend/nginx.conf#L40-L48)
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)
- [logging.py:87-124](file://backend/print_service/logging.py#L87-L124)
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)

## Detailed Component Analysis

### Structured Logging and Redaction
The logging subsystem provides:
- A redacting filter that normalizes dict/list payloads and masks sensitive keys and patterns such as tokens, emails, phone numbers, and tracking IDs.
- A JSON formatter that emits ISO timestamps, level, logger name, event name, message, request ID, and any extra fields. Exceptions are serialized into a structured object.
- A standard text formatter used in non-JSON modes.

Operational implications:
- Logs are safe for centralized aggregation even when they contain user data or secrets.
- Request correlation is automatic because every record carries the current request ID.
- Exception traces are included without leaking sensitive content.

Configuration highlights:
- LOG_LEVEL controls verbosity.
- LOG_FORMAT selects JSON or standard output.
- Root and framework loggers are wired to the console handler with the redacting filter.

**Section sources**
- [logging.py:51-124](file://backend/print_service/logging.py#L51-L124)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

### Request Correlation Middleware
The middleware:
- Accepts X-Request-ID if present and valid; otherwise generates one.
- Stores it in both the request and response headers.
- Binds it to a context variable so all log calls within the request scope include it.
- Emits a structured request_completed event with method, path, status code, duration_ms, and authenticated user PK.
- Sanitizes unhandled exceptions and returns a generic error payload for API/webhook routes while still logging full details.

Integration notes:
- Nginx passes X-Request-ID through, enabling end-to-end tracing across the proxy and application.
- Health and metrics paths are excluded from per-request logging to avoid noise.

**Section sources**
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [nginx.conf:40-48](file://frontend/nginx.conf#L40-L48)

### Health Check Endpoints
Endpoints:
- /api/health/ and /api/health/live/ report liveness.
- /api/health/ready/ reports readiness.
- These are exempt from HTTPS redirection so orchestration probes can run before TLS redirects apply.

Container health:
- The backend service uses a healthcheck that calls the readiness endpoint.
- The frontend service has its own readiness probe.

Operational use:
- Use liveness for restart decisions.
- Use readiness for load balancer drain and scaling decisions.

**Section sources**
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [settings.py:370-373](file://backend/print_service/settings.py#L370-L373)
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)
- [docker-compose.yml:251-256](file://docker-compose.yml#L251-L256)

### Prometheus Metrics Endpoint
- The metrics endpoint is mounted under /api/metrics/.
- METRICS_ENABLED toggles collection behavior.
- METRICS_TOKEN should be set to a long random value for authentication.
- The endpoint is also exempt from HTTPS redirection so scrapers can reach it reliably.

Scraping guidance:
- Configure your Prometheus server to scrape the backend host with the token header.
- Ensure the metrics path is not rate-limited or proxied incorrectly.

**Section sources**
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [settings.py:381-385](file://backend/print_service/settings.py#L381-L385)
- [settings.py:370-373](file://backend/print_service/settings.py#L370-L373)
- [requirements.txt:16](file://backend/requirements.txt#L16)

### Log Rotation and Retention Policies
Container-level rotation:
- Backend, worker, beat, DB, and Redis containers use the json-file logging driver.
- Rotation is configured with max-size and max-file options.

Retention strategy:
- Keep only recent rotated files locally.
- Forward stdout/stderr to a central aggregator (for example, Fluent Bit/Filebeat) for long-term retention and search.

Recommendations:
- Centralize logs rather than relying on local disk retention.
- Tag logs with service, environment, and instance identifiers for filtering.

**Section sources**
- [docker-compose.yml:119-123](file://docker-compose.yml#L119-L123)
- [docker-compose.yml:257-261](file://docker-compose.yml#L257-L261)

### Audit Logging
The activity-log app provides:
- An append-only model capturing actor, action, object metadata, changes snapshot, outcome, and request ID.
- A best-effort writer that never fails the caller; failures are logged and surfaced as observability events.
- An admin-only paginated view for querying audit entries with filters.

Operational usage:
- Include request_id in audit writes to correlate with request logs.
- Monitor audit.write_failed events to detect storage issues.

**Section sources**
- [models.py:5-36](file://backend/apps/activitylog/models.py#L5-L36)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)
- [views.py:14-41](file://backend/apps/activitylog/views.py#L14-L41)

### Alerting Configuration
Alerting is implemented through event emission and webhook hooks:
- Audit failures emit an observability event with a warning level.
- Backup jobs accept an alert webhook URL for failure notifications.

Guidance:
- Route observability events to your alerting pipeline (for example, a webhook consumer that posts to PagerDuty, Opsgenie, or Slack).
- Use the backup alert webhook for offsite backup job failures.

**Section sources**
- [services.py:57-76](file://backend/apps/activitylog/services.py#L57-L76)
- [docker-compose.yml:216](file://docker-compose.yml#L216)

### Integration with External Monitoring Tools
- Prometheus: Scrape /api/metrics/ with METRICS_TOKEN.
- Log aggregation: Collect JSON logs from container stdout and parse fields like timestamp, level, logger, event, request_id, and message.
- Tracing: Propagate X-Request-ID through Nginx and Django to correlate logs across components.
- Dashboards: Build panels for request latency, error rates, audit events, and Prometheus metrics.

**Section sources**
- [nginx.conf:40-48](file://frontend/nginx.conf#L40-L48)
- [logging.py:101-124](file://backend/print_service/logging.py#L101-L124)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)

### Debugging Techniques for Distributed Systems
- Always include X-Request-ID in client requests to enable cross-service correlation.
- Search logs by request_id to reconstruct the full lifecycle of a single operation.
- Inspect request_completed events for duration_ms and status_code anomalies.
- Use the audit feed to trace administrative actions and their outcomes.
- For worker tasks, inspect Celery logs alongside Redis broker state.

**Section sources**
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)
- [views.py:22-41](file://backend/apps/activitylog/views.py#L22-L41)

## Dependency Analysis
Observability dependencies:
- Django logging framework with custom filter and formatters.
- prometheus-client package for metrics exposition.
- Docker logging driver for rotation.
- Nginx for header propagation.
- Activity-log app for audit persistence and event emission.

```mermaid
graph LR
Settings["settings.py"] --> Logger["logging.py"]
Settings --> Middleware["middleware.py"]
Middleware --> Logger
URLs["urls.py"] --> Health["Health/Metrics"]
Compose["docker-compose.yml"] --> Rotation["Log Rotation"]
Req["requirements.txt"] --> Prometheus["prometheus-client"]
Activity["activitylog/services.py"] --> Events["emit_event()"]
```

**Diagram sources**
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [docker-compose.yml:119-123](file://docker-compose.yml#L119-L123)
- [requirements.txt:16](file://backend/requirements.txt#L16)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)

**Section sources**
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [docker-compose.yml:119-123](file://docker-compose.yml#L119-L123)
- [requirements.txt:16](file://backend/requirements.txt#L16)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)

## Performance Considerations
- Prefer JSON logs in production for efficient parsing and reduced overhead compared to verbose text formatting.
- Avoid SQL query logging in production; use explicit events instead.
- Keep LOG_LEVEL at INFO or WARNING depending on environment.
- Limit per-request logging for high-volume endpoints; health and metrics are already quieted.
- Use Prometheus metrics for performance profiling rather than heavy instrumentation in hot paths.
- Tune Celery concurrency and task time limits according to workload characteristics.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common scenarios:
- Missing request correlation: Ensure X-Request-ID is passed by the proxy and present in logs.
- No metrics: Verify METRICS_ENABLED and METRICS_TOKEN are set and the endpoint is reachable.
- Log bloat: Confirm Docker log rotation settings and forward logs to a central system.
- Audit gaps: Watch for audit.write_failed events indicating write problems.
- Health probe failures: Check readiness endpoint responses and dependency connectivity.

Actionable steps:
- Validate Nginx forwarding of X-Request-ID.
- Inspect request_completed events for latency spikes and error codes.
- Query the audit feed for failed outcomes and correlate with request_id.
- Review container logs for redacted messages and exception stacks.

**Section sources**
- [nginx.conf:40-48](file://frontend/nginx.conf#L40-L48)
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)
- [services.py:57-76](file://backend/apps/activitylog/services.py#L57-L76)

## Conclusion
The printing service implements robust, production-ready monitoring and logging:
- Structured JSON logs with automatic redaction ensure safety and parseability.
- Request correlation via X-Request-ID enables end-to-end tracing.
- Health and metrics endpoints support orchestration and scraping.
- Container log rotation bounds local storage while centralization handles retention.
- Audit logging captures administrative actions with resilience and observability events.
These capabilities provide a strong foundation for operational dashboards, alerting, and incident response.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Operational Checklist
- Set METRICS_TOKEN and enable METRICS_ENABLED.
- Configure LOG_LEVEL and LOG_FORMAT appropriately per environment.
- Ensure Nginx forwards X-Request-ID.
- Forward container logs to a central aggregator.
- Create Prometheus scrape targets with token auth.
- Wire audit and backup alert webhooks to your alerting system.
- Build dashboards for latency, errors, audit events, and Prometheus metrics.

[No sources needed since this section provides general guidance]