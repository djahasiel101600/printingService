# Monitoring and Logging

<cite>
**Referenced Files in This Document**
- [logging.py](file://backend/print_service/logging.py)
- [settings.py](file://backend/print_service/settings.py)
- [middleware.py](file://backend/print_service/middleware.py)
- [urls.py](file://backend/print_service/urls.py)
- [production_checks.py](file://backend/print_service/production_checks.py)
- [entrypoint.sh](file://backend/entrypoint.sh)
- [Dockerfile](file://backend/Dockerfile)
- [docker-compose.yml](file://docker-compose.yml)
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
This document explains how monitoring and logging are implemented for the printing service backend, including structured JSON logging, request correlation, containerized log collection and rotation, Prometheus-compatible metrics exposure, health endpoints, and operational guidance for alerting, dashboards, retention, and compliance. It also provides performance monitoring techniques and debugging strategies suitable for distributed deployments.

## Project Structure
The monitoring and logging implementation spans Django settings, a custom logging module, request middleware, URL routing for health and metrics, Docker configuration, and the frontend reverse proxy.

```mermaid
graph TB
subgraph "Container Runtime"
Nginx["Nginx SPA + Reverse Proxy<br/>frontend/nginx.conf"]
Backend["Django + Gunicorn<br/>print_service"]
Worker["Celery Worker / Beat"]
DB["PostgreSQL"]
Redis["Redis"]
end
subgraph "Observability"
Collector["Log Collector"]
MetricsScraper["Prometheus Scraper"]
HealthChecker["Kubernetes / Compose Health Check"]
end
Nginx --> Backend
Backend --> DB
Backend --> Redis
Worker --> Redis
Worker --> DB
Backend --> |stdout JSON logs| Collector
Nginx --> |access logs| Collector
Backend --> |/api/metrics/| MetricsScraper
Backend --> |/api/health/live/, /api/health/ready/| HealthChecker
```

**Diagram sources**
- [nginx.conf:1-78](file://frontend/nginx.conf#L1-L78)
- [urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

**Section sources**
- [nginx.conf:1-78](file://frontend/nginx.conf#L1-L78)
- [urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Core Components
- Structured JSON logging with automatic redaction of sensitive data and per-request correlation IDs.
- Request middleware that injects and propagates a stable request ID across requests and exceptions.
- Health endpoints for liveness and readiness, plus a Prometheus-compatible metrics endpoint.
- Container-level logging drivers with size-based rotation and file count limits.
- Production validation ensuring observability-related settings are correctly configured.

Key responsibilities:
- `logging.py`: Redaction, JSON formatting, and standard text formatting.
- `settings.py`: Logging configuration, format selection, level control, metrics toggle, and security exemptions for probes.
- `middleware.py`: Request ID generation, propagation, completion events, and exception handling.
- `urls.py`: Routing for `/api/health/*` and `/api/metrics/`.
- `docker-compose.yml`: Log driver configuration, rotation, and health checks.
- `Dockerfile`: Container health check targeting readiness.
- `nginx.conf`: Access log format without query strings and forwarding of request ID.

**Section sources**
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [settings.py:381-428](file://backend/print_service/settings.py#L381-L428)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [docker-compose.yml:119-162](file://docker-compose.yml#L119-L162)
- [Dockerfile:53-56](file://backend/Dockerfile#L53-L56)
- [nginx.conf:18-27](file://frontend/nginx.conf#L18-L27)

## Architecture Overview
The backend emits structured logs to stdout, which Docker captures via the `json-file` driver and rotates by size and file count. The frontend Nginx forwards API traffic to the backend and writes access logs without query strings. Health endpoints allow orchestrators to probe liveness and readiness. A metrics endpoint exposes application metrics for Prometheus scraping.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Nginx as "Nginx (frontend)"
participant Django as "Django (backend)"
participant Logger as "Structured Logger"
participant Orchestrator as "Orchestrator"
participant Prometheus as "Prometheus"
Client->>Nginx : HTTP Request
Nginx->>Django : Proxy /api/*
Django->>Logger : Emit structured event with request_id
Logger-->>Django : Redacted payload
Django-->>Nginx : Response with X-Request-ID
Nginx-->>Client : Response
Orchestrator->>Django : GET /api/health/ready/
Django-->>Orchestrator : 200 OK or error
Prometheus->>Django : GET /api/metrics/
Django-->>Prometheus : Application metrics
```

**Diagram sources**
- [nginx.conf:35-55](file://frontend/nginx.conf#L35-L55)
- [middleware.py:19-48](file://backend/print_service/middleware.py#L19-L48)
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)

## Detailed Component Analysis

### Structured JSON Logging and Redaction
- A custom filter redacts sensitive values from both dictionary payloads and string messages.
- Sensitive patterns include authorization headers, cookies, passwords, tokens, emails, phone numbers, and tracking identifiers.
- Two formatters are available:
  - JSON formatter produces timestamped, leveled, structured records with an embedded request ID and optional exception details.
  - Standard formatter outputs human-readable lines with redaction applied.
- The root logger is configured to use either JSON or standard output based on environment.

```mermaid
flowchart TD
Start(["Log Call"]) --> Filter["RedactingFilter"]
Filter --> IsDict{"Message is dict?"}
IsDict --> |Yes| RedactDict["Redact keys/values recursively"]
IsDict --> |No| RedactText["Redact text patterns"]
RedactDict --> Format["Formatter"]
RedactText --> Format
Format --> JsonFmt{"LOG_FORMAT == json?"}
JsonFmt --> |Yes| JsonOut["JSON line with fields"]
JsonFmt --> |No| StdOut["Standard line with request_id"]
JsonOut --> End(["Emit to stdout"])
StdOut --> End
```

**Diagram sources**
- [logging.py:51-130](file://backend/print_service/logging.py#L51-L130)
- [settings.py:387-426](file://backend/print_service/settings.py#L387-L426)

**Section sources**
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [settings.py:381-428](file://backend/print_service/settings.py#L381-L428)

### Request Correlation and Completion Events
- Middleware generates or validates a request ID and stores it in context.
- Every successful non-health/non-metrics request logs a completion event with method, path, status code, duration, and authenticated user key when present.
- Exceptions are logged with type and path; API responses return a sanitized error envelope containing the request ID.

```mermaid
sequenceDiagram
participant MW as "RequestIdMiddleware"
participant App as "Application View"
participant Log as "Logger"
MW->>MW : Validate or generate request_id
MW->>App : Dispatch request
App-->>MW : Response
MW->>Log : Log request_completed with duration and metadata
Note over MW,Log : Quiet paths /api/health/ and /api/metrics/ are skipped
MW-->>App : Add X-Request-ID header
App-->>MW : Exception?
MW->>Log : Log unhandled_exception
MW-->>App : Return JSON error with request_id
```

**Diagram sources**
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)

**Section sources**
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)

### Health Endpoints and Readiness Probes
- Liveness and readiness endpoints are exposed under `/api/health/`, `/api/health/live/`, and `/api/health/ready/`.
- The container’s HEALTHCHECK calls the readiness endpoint.
- Compose defines a matching healthcheck for the backend service.
- Security settings exempt health and metrics paths from HTTPS redirection so probes can run before TLS enforcement.

```mermaid
flowchart TD
Probe["Health Probe"] --> Live["GET /api/health/live/"]
Probe --> Ready["GET /api/health/ready/"]
Live --> Ok{"Service alive?"}
Ready --> Deps{"Dependencies ready?"}
Ok --> |Yes| 200["200 OK"]
Ok --> |No| 503["503 Service Unavailable"]
Deps --> |Yes| 200
Deps --> |No| 503
```

**Diagram sources**
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [Dockerfile:53-56](file://backend/Dockerfile#L53-L56)
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)
- [settings.py:370-373](file://backend/print_service/settings.py#L370-L373)

**Section sources**
- [urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [Dockerfile:53-56](file://backend/Dockerfile#L53-L56)
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)
- [settings.py:370-373](file://backend/print_service/settings.py#L370-L373)

### Prometheus-Compatible Metrics Endpoint
- A metrics view is mounted at `/api/metrics/`.
- Metrics exposure is controlled by `METRICS_ENABLED` and protected by `METRICS_TOKEN`.
- Production validation enforces that metrics are enabled and the token meets minimum length and uniqueness requirements.
- The metrics path is excluded from HTTPS redirect exemption list so internal scrapers can reach it without being redirected.

```mermaid
classDiagram
class Settings {
+bool METRICS_ENABLED
+string METRICS_TOKEN
}
class Urls {
+route "/api/metrics/" -> metrics()
}
class ProductionChecks {
+validate_production_settings()
}
Settings --> Urls : "controls availability"
ProductionChecks --> Settings : "validates config"
```

**Diagram sources**
- [urls.py:15](file://backend/print_service/urls.py#L15)
- [settings.py:381-385](file://backend/print_service/settings.py#L381-L385)
- [production_checks.py:87-91](file://backend/print_service/production_checks.py#L87-L91)

**Section sources**
- [urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [settings.py:381-385](file://backend/print_service/settings.py#L381-L385)
- [production_checks.py:87-91](file://backend/print_service/production_checks.py#L87-L91)

### Containerized Log Collection and Rotation
- All backend services use the `json-file` logging driver with `max-size` and `max-file` options.
- Frontend Nginx uses its own access log format without query strings and is also configured with rotation options.
- Logs are written to stdout/stderr, making them available to Docker’s logging subsystem.

```mermaid
flowchart TD
App["Application stdout"] --> Driver["Docker json-file driver"]
Driver --> Rotate["Rotate by max-size and max-file"]
Nginx["Nginx access.log"] --> RotateFront["Rotate by max-size and max-file"]
Rotate --> Collector["External log collector"]
RotateFront --> Collector
```

**Diagram sources**
- [docker-compose.yml:119-124](file://docker-compose.yml#L119-L124)
- [docker-compose.yml:257-261](file://docker-compose.yml#L257-L261)

**Section sources**
- [docker-compose.yml:119-124](file://docker-compose.yml#L119-L124)
- [docker-compose.yml:257-261](file://docker-compose.yml#L257-L261)

### Log Aggregation Strategies
- Because logs are emitted as JSON to stdout, they can be collected by any container-native aggregator (for example, Fluent Bit, Filebeat, or a cloud provider’s log agent).
- Recommended aggregation approach:
  - Collect stdout from all containers.
  - Parse JSON fields such as `timestamp`, `level`, `logger`, `event`, `message`, and `request_id`.
  - Enrich with container metadata (service name, pod id, node).
  - Forward to a centralized store (for example, Elasticsearch, Loki, or a managed log service).

[No sources needed since this section provides general guidance]

### Alerting Rules and Dashboard Setup
- Use request completion events to track latency percentiles and error rates.
- Alert on:
  - Elevated 5xx response codes.
  - High p95/p99 latency.
  - Increased unhandled exception events.
  - Health endpoint failures.
  - Metrics endpoint unreachable or missing expected time series.
- Dashboards should visualize:
  - Request rate and error rate by path.
  - Latency distribution.
  - Dependency health (database, Redis).
  - Queue backlog and worker activity.
  - Print job reconciliation and payment webhook reconciliation tasks.

[No sources needed since this section provides general guidance]

### Performance Monitoring and Debugging Techniques
- Duration is recorded per request in the completion event; aggregate by path and status code.
- Use `X-Request-ID` to trace a single request through logs and correlate errors.
- For Celery workers, inspect task queues and schedule persistence; the compose stack includes worker and beat services with healthchecks.
- When debugging production issues, enable higher log levels temporarily and ensure sensitive fields remain redacted.

**Section sources**
- [middleware.py:33-48](file://backend/print_service/middleware.py#L33-L48)
- [docker-compose.yml:125-195](file://docker-compose.yml#L125-L195)

### Log Retention Policies and Compliance Requirements
- Apply retention policies at the log collector layer based on business and compliance needs.
- Ensure redaction remains effective for PII and secrets in all downstream systems.
- Maintain audit trails by preserving structured events with request correlation and timestamps.
- Avoid storing raw SQL queries or sensitive payloads; the logging configuration disables raw database query logging by default.

**Section sources**
- [settings.py:413-425](file://backend/print_service/settings.py#L413-L425)
- [logging.py:15-49](file://backend/print_service/logging.py#L15-L49)

## Dependency Analysis
The following diagram shows how observability components depend on each other.

```mermaid
graph LR
Settings["settings.py"] --> Logging["logging.py"]
Settings --> Middleware["middleware.py"]
Middleware --> Logging
Urls["urls.py"] --> Health["Health Views"]
Urls --> Metrics["Metrics View"]
DockerCompose["docker-compose.yml"] --> Containers["Backend / Worker / Beat / Frontend"]
Containers --> Logs["Stdout JSON Logs"]
Containers --> Probes["Health Checks"]
Containers --> MetricsEndpoint["/api/metrics/"]
```

**Diagram sources**
- [settings.py:381-428](file://backend/print_service/settings.py#L381-L428)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

**Section sources**
- [settings.py:381-428](file://backend/print_service/settings.py#L381-L428)
- [logging.py:1-130](file://backend/print_service/logging.py#L1-L130)
- [middleware.py:1-67](file://backend/print_service/middleware.py#L1-L67)
- [urls.py:1-36](file://backend/print_service/urls.py#L1-L36)
- [docker-compose.yml:91-301](file://docker-compose.yml#L91-L301)

## Performance Considerations
- Keep log volume reasonable by using appropriate log levels and filtering noisy frameworks.
- Prefer structured events over verbose text logs to reduce parsing overhead.
- Avoid logging large payloads; rely on redaction and truncation already implemented.
- Monitor request durations and queue backlogs to detect bottlenecks early.
- Tune Celery concurrency and task limits according to workload characteristics.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- If health checks fail:
  - Verify readiness endpoint responds within timeout.
  - Confirm dependencies (database, Redis) are healthy.
- If metrics are not scraped:
  - Ensure `METRICS_ENABLED` is true and `METRICS_TOKEN` meets requirements.
  - Confirm `/api/metrics/` is reachable and not blocked by redirects.
- If logs appear unredacted:
  - Confirm the redacting filter is attached to handlers.
  - Check that LOG_FORMAT is set appropriately.
- If request correlation is missing:
  - Ensure middleware is active and X-Request-ID is propagated.
  - Verify quiet paths are not interfering with expected logging.

**Section sources**
- [Dockerfile:53-56](file://backend/Dockerfile#L53-L56)
- [docker-compose.yml:109-118](file://docker-compose.yml#L109-L118)
- [settings.py:381-428](file://backend/print_service/settings.py#L381-L428)
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)

## Conclusion
The printing service implements robust, secure, and container-friendly observability. Structured JSON logging with redaction and request correlation enables reliable tracing. Health endpoints support orchestration, while the metrics endpoint integrates with Prometheus. Container logging drivers provide rotation, and production validation ensures critical observability settings are enforced. With proper aggregation, alerting, and retention policies, teams gain strong operational visibility and compliance posture.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Configuration Reference
- `LOG_LEVEL`: Controls log verbosity.
- `LOG_FORMAT`: Selects JSON or standard formatter.
- `METRICS_ENABLED`: Enables the metrics endpoint.
- `METRICS_TOKEN`: Protects the metrics endpoint.

**Section sources**
- [settings.py:381-385](file://backend/print_service/settings.py#L381-L385)

### Environment Variables for Observability
- `LOG_LEVEL`, `LOG_FORMAT`
- `METRICS_ENABLED`, `METRICS_TOKEN`

**Section sources**
- [docker-compose.yml:78-81](file://docker-compose.yml#L78-L81)

### Health and Metrics URLs
- `/api/health/`
- `/api/health/live/`
- `/api/health/ready/`
- `/api/metrics/`

**Section sources**
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)