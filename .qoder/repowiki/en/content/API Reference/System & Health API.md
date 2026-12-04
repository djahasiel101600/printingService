# System & Health API

<cite>
**Referenced Files in This Document**
- [urls.py](file://backend/print_service/urls.py)
- [health_views.py](file://backend/apps/common/health_views.py)
- [health.py](file://backend/apps/common/health.py)
- [metrics.py](file://backend/apps/common/metrics.py)
- [settings.py](file://backend/print_service/settings.py)
- [Dockerfile](file://frontend/Dockerfile)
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

This document describes the system health and monitoring endpoints exposed by the backend service. It covers:

- Liveness probe endpoint for container orchestration liveness checks.
- Readiness probe endpoint for dependency-aware readiness checks.
- Metrics collection endpoint for Prometheus-style performance monitoring.
- Administrative access through Django admin.
- Response schemas, authentication behavior, error handling, and integration guidance for Kubernetes and Docker environments.

The endpoints are registered under the `/api` namespace and are intended for internal or infrastructure use rather than public clients.

## Project Structure

The health and metrics functionality is implemented as lightweight Django views and shared modules:

| File | Responsibility |
|---|---|
| `backend/print_service/urls.py` | Registers `/api/health/`, `/api/health/live/`, `/api/health/ready/`, and `/api/metrics/`. |
| `backend/apps/common/health_views.py` | Implements liveness, readiness, and metrics HTTP handlers. |
| `backend/apps/common/health.py` | Performs dependency checks for database, cache, Redis, and media storage. |
| `backend/apps/common/metrics.py` | Collects counters and queue snapshots into Prometheus format. |
| `backend/print_service/settings.py` | Controls metrics enablement, token configuration, caching, and database settings. |
| `frontend/Dockerfile` | Demonstrates a container readiness check against a readiness path. |
| `DOCKER.md` | Describes deployment topology and reverse proxy routing. |

```mermaid
graph TB
Client["Container Orchestrator<br/>or Monitoring System"] --> Urls["Django URL Router<br/>print_service.urls"]
Urls --> Liveness["Liveness View<br/>apps.common.health_views.liveness"]
Urls --> Readiness["Readiness View<br/>apps.common.health_views.readiness"]
Urls --> Metrics["Metrics View<br/>apps.common.health_views.metrics"]
Readiness --> HealthChecks["Readiness Checks<br/>apps.common.health"]
Metrics --> MetricsRender["Metrics Renderer<br/>apps.common.metrics"]
MetricsRender --> Cache["Cache Layer"]
MetricsRender --> Database["Database Layer"]
```

**Diagram sources**
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [health_views.py:18-54](file://backend/apps/common/health_views.py#L18-L54)
- [health.py:14-71](file://backend/apps/common/health.py#L14-L71)
- [metrics.py:22-111](file://backend/apps/common/metrics.py#L22-L111)

**Section sources**
- [urls.py:1-30](file://backend/print_service/urls.py#L1-L30)
- [health_views.py:1-55](file://backend/apps/common/health_views.py#L1-L55)
- [health.py:1-72](file://backend/apps/common/health.py#L1-L72)
- [metrics.py:1-112](file://backend/apps/common/metrics.py#L1-L112)
- [settings.py:1-250](file://backend/print_service/settings.py#L1-L250)

## Core Components

### Liveness Endpoint

The liveness endpoint confirms that the process is alive and able to respond. It does not perform expensive or external dependency checks.

| Field | Value |
|---|---|
| Method | `GET` |
| Path | `/api/health/` |
| Alternative Path | `/api/health/live/` |
| Authentication | Not required |
| Success Status | `200 OK` |
| Response Body | JSON object with status field |
| Failure Behavior | Returns `200 OK` when the view executes; failures should be surfaced at the application or container level rather than through this endpoint |

Response schema:

| Property | Type | Description |
|---|---|---|
| `status` | string | Process-level health indicator. A successful response indicates the process is running. |

Example response:

```json
{
  "status": "ok"
}
```

The implementation returns a simple JSON response without touching databases, caches, or external services. This makes it suitable for fast liveness probes.

**Section sources**
- [urls.py:12-13](file://backend/print_service/urls.py#L12-L13)
- [health_views.py:18-21](file://backend/apps/common/health_views.py#L18-L21)

### Readiness Endpoint

The readiness endpoint evaluates dependency health before accepting traffic. It runs configured checks and returns an aggregated result.

| Field | Value |
|---|---|
| Method | `GET` |
| Path | `/api/health/ready/` |
| Authentication | Not required |
| Success Status | `200 OK` when all checks pass |
| Unhealthy Status | `503 Service Unavailable` when any check fails |
| Response Body | JSON object with overall status and per-check results |

Response schema:

| Property | Type | Description |
|---|---|---|
| `status` | string | Overall readiness. Values include `ok` and `unavailable`. |
| `checks` | object | Per-dependency check results keyed by check name. |

Check names and values:

| Check Name | Healthy Value | Unhealthy Value Pattern |
|---|---|---|
| `database` | `ok` | `failed:<ExceptionName>` |
| `redis` | `ok` | `failed:<ExceptionName>` |
| `media` | `ok` | `failed:<ExceptionName>` |

The readiness logic aggregates individual check results. If every check reports `ok`, the endpoint returns `200 OK`. Otherwise, it returns `503 Service Unavailable` while still including detailed check information.

```mermaid
flowchart TD
Start["GET /api/health/ready/"] --> RunChecks["Run readiness_checks()"]
RunChecks --> DatabaseCheck["Database check"]
RunChecks --> CacheCheck["Cache or Redis check"]
RunChecks --> MediaCheck["Media write check"]
DatabaseCheck --> Aggregate["Aggregate results"]
CacheCheck --> Aggregate
MediaCheck --> Aggregate
Aggregate --> AllOk{"All checks ok?"}
AllOk --> |Yes| OkResponse["Return 200 with status ok"]
AllOk --> |No| UnavailableResponse["Return 503 with status unavailable"]
```

**Diagram sources**
- [health_views.py:24-30](file://backend/apps/common/health_views.py#L24-L30)
- [health.py:59-71](file://backend/apps/common/health.py#L59-L71)

**Section sources**
- [urls.py:14](file://backend/print_service/urls.py#L14)
- [health_views.py:24-30](file://backend/apps/common/health_views.py#L24-L30)
- [health.py:14-71](file://backend/apps/common/health.py#L14-L71)

### Metrics Endpoint

The metrics endpoint exposes Prometheus-compatible metrics. It is intentionally protected and disabled unless explicitly enabled.

| Field | Value |
|---|---|
| Method | `GET` |
| Path | `/api/metrics/` |
| Authentication | Required |
| Authorization Header | `Bearer <METRICS_TOKEN>` |
| Enabled Condition | Both `METRICS_ENABLED` and `METRICS_TOKEN` must be set |
| Success Status | `200 OK` with Prometheus text format |
| Disabled Status | `404 Not Found` when metrics are disabled |
| Wrong Method Status | `405 Method Not Allowed` |
| Missing Token Status | `401 Unauthorized` with `WWW-Authenticate: Bearer` |
| Render Error Status | `503 Service Unavailable` |

Authentication behavior:

- The endpoint compares the supplied `Authorization` header against the expected `Bearer <METRICS_TOKEN>` value using constant-time comparison.
- If metrics are disabled, the endpoint returns `404` instead of performing authentication.
- Non-GET methods return `405`.
- Rendering errors are logged and converted to `503`.

Response content type:

| Header | Value |
|---|---|
| `Content-Type` | Prometheus latest text format |
| `Cache-Control` | `no-store` |

Prometheus metrics exposed:

| Metric Name | Type | Labels | Description |
|---|---|---|---|
| `printservice_email_delivery_failures_total` | Counter | None | Email delivery attempts that failed. |
| `printservice_webhook_failures_total` | Counter | None | Payment webhook processing attempts that failed. |
| `printservice_refund_failures_total` | Counter | None | Refund processing attempts that failed. |
| `printservice_epson_failures_total` | Counter | None | Epson API or durable print-stage failures. |
| `printservice_queue_lag_seconds` | Gauge | `queue` | Age of the oldest durable record awaiting queue processing. |
| `printservice_queue_backlog` | Gauge | `queue` | Number of durable records awaiting queue processing. |

Queue labels include:

| Queue Label | Source Model | Processing Statuses Monitored |
|---|---|---|
| `default` | Order | Pending and processing orders. |
| `notifications` | EmailOutbox | Pending and processing email outbox entries. |
| `printing` | PrintJob | Jobs not completed or canceled. |
| `payments` | WebhookEvent | Received and processing webhook events. |
| `refunds` | Refund | Requested, processing, and unknown refund statuses. |

```mermaid
sequenceDiagram
participant Scrape as "Prometheus Scrape"
participant Urls as "Django Router"
participant View as "Metrics View"
participant Settings as "Django Settings"
participant Collector as "SnapshotCollector"
participant Cache as "Cache Layer"
participant DB as "Database"
Scrape->>Urls : GET /api/metrics/
Urls->>View : Route to metrics handler
View->>Settings : Check METRICS_ENABLED and METRICS_TOKEN
alt Metrics disabled
View-->>Scrape : 404 Not Found
else Metrics enabled
View->>View : Validate Authorization header
alt Invalid or missing token
View-->>Scrape : 401 Unauthorized
else Valid token
View->>Collector : render_metrics()
Collector->>Cache : Read counter values
Collector->>DB : Query queue snapshots
Cache-->>Collector : Counter values
DB-->>Collector : Queue lag and backlog
Collector-->>View : Prometheus payload
View-->>Scrape : 200 with Prometheus text
end
end
```

**Diagram sources**
- [health_views.py:33-54](file://backend/apps/common/health_views.py#L33-L54)
- [metrics.py:22-111](file://backend/apps/common/metrics.py#L22-L111)

**Section sources**
- [urls.py:15](file://backend/print_service/urls.py#L15)
- [health_views.py:33-54](file://backend/apps/common/health_views.py#L33-L54)
- [metrics.py:1-112](file://backend/apps/common/metrics.py#L1-L112)
- [settings.py:209-221](file://backend/print_service/settings.py#L209-L221)

### Administrative Endpoints

Django admin is available under `/django-admin/`. This provides administrative access to models registered with Django admin, including activity logs and other operational data.

| Field | Value |
|---|---|
| Base Path | `/django-admin/` |
| Purpose | Human-operated administration interface |
| Authentication | Django admin session-based authentication |
| Security Note | Restrict access through reverse proxy, network policy, or additional middleware in production |

Administrative access should be secured by deployment controls because the base URL is registered directly in the root URL configuration.

**Section sources**
- [urls.py:16](file://backend/print_service/urls.py#L16)

## Architecture Overview

The health and monitoring layer sits above shared dependency and metrics modules. Container orchestration systems call liveness and readiness endpoints, while Prometheus scrapes the metrics endpoint.

```mermaid
graph TB
subgraph "Container Orchestration"
Kube["Kubernetes Probe"]
Docker["Docker Healthcheck"]
end
subgraph "Reverse Proxy"
Nginx["Nginx Ingress"]
end
subgraph "Backend Service"
Router["Django URL Router"]
HealthViews["Health Views"]
MetricsView["Metrics View"]
HealthChecks["Health Checks"]
MetricsModule["Metrics Module"]
Cache["Redis or LocMem Cache"]
Database["PostgreSQL or SQLite"]
end
Kube --> Nginx
Docker --> Nginx
Nginx --> Router
Router --> HealthViews
Router --> MetricsView
HealthViews --> HealthChecks
MetricsView --> MetricsModule
MetricsModule --> Cache
MetricsModule --> Database
HealthChecks --> Database
HealthChecks --> Cache
```

**Diagram sources**
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [health_views.py:18-54](file://backend/apps/common/health_views.py#L18-L54)
- [health.py:14-71](file://backend/apps/common/health.py#L14-L71)
- [metrics.py:22-111](file://backend/apps/common/metrics.py#L22-L111)
- [settings.py:93-114](file://backend/print_service/settings.py#L93-L114)
- [settings.py:209-221](file://backend/print_service/settings.py#L209-L221)

## Detailed Component Analysis

### Liveness Implementation

The liveness view is intentionally minimal. It returns a stable JSON response without acquiring locks, querying databases, or calling external APIs. This design ensures that container restarts are triggered only when the process itself is unhealthy, not when downstream dependencies are temporarily degraded.

Key characteristics:

- No request body parsing beyond standard Django request handling.
- No database connection during normal operation.
- No cache or Redis access.
- Predictable latency suitable for frequent liveness probing.

**Section sources**
- [health_views.py:18-21](file://backend/apps/common/health_views.py#L18-L21)

### Readiness Implementation

The readiness view delegates dependency validation to `readiness_checks()`. Each check is wrapped in exception handling so a single failing dependency does not prevent the response from being returned.

Dependency checks:

| Check | Behavior |
|---|---|
| Database | Executes a lightweight query against the default database connection. |
| Cache | Uses the configured cache backend. When Redis is configured, it performs a Redis ping. Otherwise, it writes and reads a temporary key. |
| Media | Creates the media root directory if needed and writes a temporary file to verify write permissions. |

The aggregate result maps each check name to either `ok` or a failure string containing the exception class name. This makes troubleshooting faster because the response includes diagnostic context.

```mermaid
classDiagram
class HealthViews {
+liveness(request) JsonResponse
+readiness(request) JsonResponse
+metrics(request) HttpResponse
}
class HealthChecks {
+check_database() void
+check_redis() void
+check_cache() void
+check_media_writable() void
+readiness_checks() dict
}
class MetricsModule {
+increment_counter(name, amount) void
+collect_queue_snapshot() dict
+render_metrics() bytes
}
HealthViews --> HealthChecks : "calls"
HealthViews --> MetricsModule : "renders"
```

**Diagram sources**
- [health_views.py:18-54](file://backend/apps/common/health_views.py#L18-L54)
- [health.py:14-71](file://backend/apps/common/health.py#L14-L71)
- [metrics.py:22-111](file://backend/apps/common/metrics.py#L22-L111)

**Section sources**
- [health_views.py:24-30](file://backend/apps/common/health_views.py#L24-L30)
- [health.py:14-71](file://backend/apps/common/health.py#L14-L71)

### Metrics Implementation

The metrics module collects low-cardinality counters and queue snapshots. Counters are stored in the cache with a long TTL to avoid database pressure on every scrape. Queue snapshots compute the oldest record age and current backlog for several durable queues.

Important behaviors:

- Counter increments fail silently with a warning log instead of raising exceptions. This prevents metric collection failures from affecting business operations.
- Queue snapshot queries are grouped by model and status filters.
- Prometheus output is generated from a collector registry.
- The metrics endpoint sets `Cache-Control: no-store` to prevent stale scraping.

```mermaid
flowchart TD
Increment["increment_counter(name, amount)"] --> Validate["Validate metric name and amount"]
Validate --> CacheAdd["cache.add(key, 0)"]
CacheAdd --> CacheIncr["cache.incr(key, amount)"]
CacheIncr --> Done["Counter updated"]
Render["render_metrics()"] --> Registry["Create CollectorRegistry"]
Registry --> Register["Register SnapshotCollector"]
Register --> Collect["Collect counters and queue snapshots"]
Collect --> Generate["Generate Prometheus text"]
Generate --> Response["Return bytes with Prometheus content type"]
```

**Diagram sources**
- [metrics.py:22-38](file://backend/apps/common/metrics.py#L22-L38)
- [metrics.py:41-81](file://backend/apps/common/metrics.py#L41-L81)
- [metrics.py:84-111](file://backend/apps/common/metrics.py#L84-L111)

**Section sources**
- [metrics.py:1-112](file://backend/apps/common/metrics.py#L1-L112)

### Configuration and Environment Variables

The metrics endpoint depends on two settings:

| Setting | Purpose |
|---|---|
| `METRICS_ENABLED` | Enables or disables the metrics endpoint entirely. |
| `METRICS_TOKEN` | Required bearer token for authenticating Prometheus scrapes. |

If either setting is missing or falsy, the endpoint returns `404 Not Found`. This is a deliberate safety measure to avoid exposing metrics unintentionally.

Caching and database configuration also influence readiness and metrics behavior:

| Setting | Influence |
|---|---|
| `CACHE_REDIS_URL` | Used by Redis readiness check and cache-backed counters. |
| `CACHES.default.BACKEND` | Determines whether readiness checks use Redis or in-memory cache. |
| `DATABASES.default` | Used by database readiness check. |
| `MEDIA_ROOT` | Used by media writability check. |

**Section sources**
- [health_views.py:33-43](file://backend/apps/common/health_views.py#L33-L43)
- [settings.py:93-114](file://backend/print_service/settings.py#L93-L114)
- [settings.py:209-221](file://backend/print_service/settings.py#L209-L221)

## Dependency Analysis

The health and monitoring subsystem has clear separation between HTTP handling, dependency checking, and metrics collection.

```mermaid
graph LR
Urls["print_service.urls"] --> HealthViews["apps.common.health_views"]
HealthViews --> HealthModule["apps.common.health"]
HealthViews --> MetricsModule["apps.common.metrics"]
HealthModule --> Database["Django Database"]
HealthModule --> Cache["Django Cache"]
MetricsModule --> Cache
MetricsModule --> Database
```

**Diagram sources**
- [urls.py:11-15](file://backend/print_service/urls.py#L11-L15)
- [health_views.py:1-55](file://backend/apps/common/health_views.py#L1-L55)
- [health.py:1-72](file://backend/apps/common/health.py#L1-L72)
- [metrics.py:1-112](file://backend/apps/common/metrics.py#L1-L112)

Coupling characteristics:

- `health_views.py` depends on `health.py` and `metrics.py`.
- `health.py` depends on Django database, cache, and Redis client libraries.
- `metrics.py` depends on Django cache, database models, and Prometheus client.
- URL registration is centralized in `print_service/urls.py`.

There are no circular imports among these modules. The design keeps HTTP concerns separate from dependency checks and metrics collection.

**Section sources**
- [urls.py:1-30](file://backend/print_service/urls.py#L1-L30)
- [health_views.py:1-55](file://backend/apps/common/health_views.py#L1-L55)
- [health.py:1-72](file://backend/apps/common/health.py#L1-L72)
- [metrics.py:1-112](file://backend/apps/common/metrics.py#L1-L112)

## Performance Considerations

### Liveness Probes

Liveness probes should run frequently but must remain cheap. The current implementation avoids database and cache calls, making it safe for high-frequency polling.

Recommendations:

- Keep liveness checks free of I/O.
- Avoid timeouts longer than necessary.
- Do not add business logic to liveness checks.

### Readiness Probes

Readiness checks touch the database, cache, and filesystem. These operations can be slower than liveness checks.

Recommendations:

- Use reasonable timeouts for Redis connections.
- Avoid adding heavy queries to readiness checks.
- Treat `503` responses as signals to remove the pod from load balancers rather than retry aggressively.

### Metrics Scraping

Metrics collection reads counters from cache and queries database models for queue snapshots.

Recommendations:

- Configure Prometheus scrape intervals to balance freshness and load.
- Avoid scraping more frequently than necessary.
- Monitor scrape duration and error rates.
- Keep metric cardinality low to prevent memory growth.

### Container Integration

The frontend Dockerfile demonstrates a readiness-style health check. For the backend, configure orchestrators to poll `/api/health/live/` for liveness and `/api/health/ready/` for readiness.

```mermaid
stateDiagram-v2
[*] --> Starting
Starting --> LivenessOk : "Process responds"
LivenessOk --> ReadinessChecking : "Process alive"
ReadinessChecking --> Ready : "All checks ok"
ReadinessChecking --> NotReady : "Dependency failed"
NotReady --> ReadinessChecking : "Retry probe"
Ready --> Terminating : "Shutdown signal"
NotReady --> Terminating : "Crash loop detected"
Terminating --> [*]
```

[No sources needed since this diagram shows conceptual lifecycle behavior, not exact code structure]

## Troubleshooting Guide

### Liveness Always Returns 200

This is expected. The liveness endpoint only confirms that the process can respond. If the process is unresponsive, the orchestrator will detect it at the container runtime level.

### Readiness Returns 503

Inspect the `checks` object in the response:

| Check | Common Causes |
|---|---|
| `database` | Wrong credentials, unreachable host, connection timeout, migration issues. |
| `redis` | Wrong `CACHE_REDIS_URL`, Redis down, network policy blocking access. |
| `media` | Missing `MEDIA_ROOT`, insufficient filesystem permissions, read-only volume. |

### Metrics Returns 404

Verify both `METRICS_ENABLED` and `METRICS_TOKEN` are set. If either is missing, the endpoint intentionally returns `404`.

### Metrics Returns 401

Ensure the scrape request includes:

```
Authorization: Bearer <METRICS_TOKEN>
```

Use the same token value configured in environment variables.

### Metrics Returns 503

A rendering exception occurred. Check application logs for `metrics_render_failed`. The response includes the exception class name for quick diagnosis.

### Prometheus Cannot Parse Output

Confirm the `Content-Type` header is Prometheus text format and that the response is not wrapped by compression or proxy transformation. The endpoint sets `Cache-Control: no-store` to prevent cached responses.

**Section sources**
- [health_views.py:18-54](file://backend/apps/common/health_views.py#L18-L54)
- [health.py:14-71](file://backend/apps/common/health.py#L14-L71)
- [metrics.py:22-111](file://backend/apps/common/metrics.py#L22-L111)

## Conclusion

The system health and monitoring API provides three essential capabilities:

- A fast liveness endpoint for process detection.
- A dependency-aware readiness endpoint for traffic control.
- A protected Prometheus metrics endpoint for performance and queue monitoring.

For reliable operation:

- Use `/api/health/live/` for liveness.
- Use `/api/health/ready/` for readiness.
- Enable and secure `/api/metrics/` with `METRICS_ENABLED` and `METRICS_TOKEN`.
- Restrict Django admin access through deployment controls.
- Configure orchestrators to interpret `503` from readiness as a signal to stop sending traffic.
- Set Prometheus scrape intervals appropriate for your workload and infrastructure cost.