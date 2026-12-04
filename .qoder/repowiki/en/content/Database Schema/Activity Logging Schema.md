# Activity Logging Schema

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/activitylog/models.py)
- [services.py](file://backend/apps/activitylog/services.py)
- [views.py](file://backend/apps/activitylog/views.py)
- [admin.py](file://backend/apps/activitylog/admin.py)
- [0001_initial.py](file://backend/apps/activitylog/migrations/0001_initial.py)
- [0002_activitylog_changes_activitylog_outcome_and_more.py](file://backend/apps/activitylog/migrations/0002_activitylog_changes_activitylog_outcome_and_more.py)
- [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- [views.py (accounts)](file://backend/apps/accounts/views.py)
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
This document describes the data model and supporting implementation for activity logging used to provide an append-only audit trail across administrative and operational actions. It focuses on the ActivityLog schema, how entries are created, how users and affected resources are attributed, and how timestamps and change snapshots are captured. It also covers indexing, filtering, pagination, retention considerations, and privacy aspects relevant to audit logs.

## Project Structure
The activity logging feature is implemented as a Django app under backend/apps/activitylog with:
- A single core model defining the audit table
- A best-effort service function that writes log rows without failing business operations
- An API view exposing a paginated, filterable audit feed
- Admin configuration for inspecting logs
- Migrations defining the database schema evolution

```mermaid
graph TB
subgraph "Activity Log App"
M["models.ActivityLog"]
S["services.log_activity"]
V["views.ActivityLogView"]
A["admin.ActivityLogAdmin"]
end
subgraph "Callers"
OL["orders.lifecycle.transition_order"]
AC["accounts.views.AdminStaffDetailView"]
end
OL --> S
AC --> S
V --> M
A --> M
```

**Diagram sources**
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)
- [views.py:22-63](file://backend/apps/activitylog/views.py#L22-L63)
- [admin.py:6-11](file://backend/apps/activitylog/admin.py#L6-L11)
- [lifecycle.py:215-271](file://backend/apps/orders/services/lifecycle.py#L215-L271)
- [views.py (accounts):283-441](file://backend/apps/accounts/views.py#L283-L441)

**Section sources**
- [models.py:1-40](file://backend/apps/activitylog/models.py#L1-L40)
- [services.py:1-76](file://backend/apps/activitylog/services.py#L1-L76)
- [views.py:1-63](file://backend/apps/activitylog/views.py#L1-L63)
- [admin.py:1-11](file://backend/apps/activitylog/admin.py#L1-L11)
- [0001_initial.py:1-35](file://backend/apps/activitylog/migrations/0001_initial.py#L1-L35)
- [0002_activitylog_changes_activitylog_outcome_and_more.py:1-29](file://backend/apps/activitylog/migrations/0002_activitylog_changes_activitylog_outcome_and_more.py#L1-L29)

## Core Components
- ActivityLog model: Append-only audit row capturing actor attribution, action verb, resource reference, descriptive detail, structured changes, outcome, request correlation ID, and timestamp.
- log_activity service: Best-effort writer that serializes safe values, creates the log row, emits observability events, and never fails the caller operation.
- ActivityLogView: Paginated read-only API for staff/admins to query the audit feed with filters by action prefix, free-text search, and date range.
- Admin integration: Read-only listing and filtering in Django admin.

Key responsibilities:
- Data integrity: Foreign key uses SET_NULL; email and object_repr are snapshots so records remain meaningful after deletions.
- Performance: Indexed fields for common queries; JSON field for flexible change payloads.
- Observability: Emits events for successful and failed audit writes.

**Section sources**
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)
- [views.py:22-63](file://backend/apps/activitylog/views.py#L22-L63)
- [admin.py:6-11](file://backend/apps/activitylog/admin.py#L6-L11)

## Architecture Overview
The audit system is decoupled from business logic via a best-effort writer. Callers invoke log_activity with contextual metadata; the service persists the record and emits telemetry. Consumers access logs through a filtered, paginated API or Django admin.

```mermaid
sequenceDiagram
participant Caller as "Business View/Service"
participant Service as "services.log_activity"
participant DB as "ActivityLog table"
participant Obs as "Observability emitter"
Caller->>Service : log_activity(actor, action, object_type, object_repr, ...)
Service->>DB : INSERT ActivityLog
DB-->>Service : persisted
Service->>Obs : emit_event("admin.action" or "audit.recorded")
Note over Service,DB : Failures are logged; caller continues
```

**Diagram sources**
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)

## Detailed Component Analysis

### ActivityLog Model
The ActivityLog model defines the audit table structure. It captures who performed an action, what the action was, which resource was affected, human-readable context, structured before/after changes, outcome, request correlation, and when it happened.

```mermaid
erDiagram
ACTIVITYLOG {
bigint id PK
int actor_id FK
varchar actor_email
varchar action
varchar object_type
int object_id
varchar object_repr
text detail
json changes
varchar outcome
varchar request_id
datetime created_at
}
USER {
uuid id PK
varchar email
}
ACTIVITYLOG ||--o| USER : "actor (SET_NULL)"
```

Field definitions and behavior:
- actor: Optional foreign key to the authenticated user; set to NULL if unauthenticated. Uses SET_NULL so deletion of the user does not remove history.
- actor_email: Snapshot of the actor’s email at write time; remains valid even if the user account changes or is deleted.
- action: Dotted verb namespaced by area (for example, order.approve, pricing_rule.update). Indexed for efficient filtering.
- object_type: Short string identifying the affected domain entity (for example, order, user). Indexed.
- object_id: Primary key of the affected resource when available; nullable.
- object_repr: Human-friendly snapshot such as tracking ID or email; truncated to a fixed length.
- detail: Free-form description of the action.
- changes: JSON payload containing before/after values or error details; normalized to JSON-safe primitives.
- outcome: Status of the operation (default success); supports failure/partial_failure where applicable.
- request_id: Correlation identifier propagated from requests; indexed for tracing.
- created_at: Timestamp automatically set on insert; indexed and used for ordering.

Indexing strategy:
- action, object_type, request_id, and created_at are indexed to support common queries (filtering by action prefix, resource type, request tracing, and time ranges).

Ordering:
- Default ordering is newest first by created_at and id.

Privacy and retention:
- actor_email and object_repr are snapshots to preserve meaning after deletions.
- Changes may contain sensitive fields; callers should sanitize before passing into changes. The serializer exposes all fields except id; consumers should restrict access accordingly.

**Section sources**
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)
- [0001_initial.py:16-34](file://backend/apps/activitylog/migrations/0001_initial.py#L16-L34)
- [0002_activitylog_changes_activitylog_outcome_and_more.py:12-28](file://backend/apps/activitylog/migrations/0002_activitylog_changes_activitylog_outcome_and_more.py#L12-L28)

### Audit Writer Service
The log_activity function provides a best-effort audit write path that must never fail the calling operation. It normalizes values to JSON-safe types, creates the log row, and emits observability events.

```mermaid
flowchart TD
Start(["log_activity called"]) --> Normalize["Normalize inputs<br/>and build JSON-safe changes"]
Normalize --> CreateRow["Create ActivityLog row"]
CreateRow --> EmitOK{"Outcome == 'success'?"}
EmitOK --> |Yes| EmitInfo["emit_event('admin.action' or 'audit.recorded')"]
EmitOK --> |No| EmitWarn["emit_event with warning level"]
CreateRow --> TryCatch{"Exception?"}
TryCatch --> |Yes| LogFail["log.exception + emit_event('audit.write_failed')"]
TryCatch --> |No| End(["Return to caller"])
LogFail --> End
EmitInfo --> End
EmitWarn --> End
```

Key behaviors:
- Authentication-aware: actor_email is only populated for authenticated actors; otherwise empty.
- Safe serialization: Converts dates, UUIDs, decimals, storage files, and nested structures to JSON-safe values.
- Resilience: Any exception during writing is caught, logged, and reported via observability without raising to the caller.

**Section sources**
- [services.py:15-76](file://backend/apps/activitylog/services.py#L15-L76)

### Audit Feed API
ActivityLogView exposes a read-only, paginated audit feed restricted to authenticated shop admins. It supports:
- Action prefix filtering (for example, action=order or action=order.approve)
- Free-text search across object_repr, actor_email, and detail
- Date range filtering using YYYY-MM-DD boundaries on created_at

```mermaid
sequenceDiagram
participant Client as "Admin Client"
participant API as "ActivityLogView.get"
participant ORM as "ActivityLog.objects"
participant Page as "PageNumberPagination"
Client->>API : GET /activitylog?action=&search=&from=&to=
API->>ORM : Build queryset with filters
ORM-->>API : Filtered entries
API->>Page : paginate_queryset(entries)
Page-->>API : page items
API-->>Client : Paginated response with serialized logs
```

Security:
- Requires authentication and shop admin permission.

Serialization:
- All fields are read-only; includes identifiers, actor email, action, resource references, detail, changes, outcome, request_id, and created_at.

**Section sources**
- [views.py:14-63](file://backend/apps/activitylog/views.py#L14-L63)

### Admin Integration
ActivityLogAdmin configures list display, filters, and search fields for convenient inspection within Django admin.

- List columns: created_at, actor_email, action, object_type, object_repr
- Filters: object_type, action
- Search: object_repr, actor_email, detail

**Section sources**
- [admin.py:6-11](file://backend/apps/activitylog/admin.py#L6-L11)

### Usage Examples Across the System
Audit entries are written from multiple domains:

- Order lifecycle transitions: Captures before/after status, notes, and request correlation.
- Staff management: Records creation, updates, role changes, deactivation/reactivation, and failures with validation errors.

```mermaid
sequenceDiagram
participant Admin as "Admin API"
participant Lifecycle as "transition_order"
participant Service as "log_activity"
participant DB as "ActivityLog"
Admin->>Lifecycle : Transition order status
Lifecycle->>Service : log_activity(action="order.transition", object_type="order", ...)
Service->>DB : Insert audit row
DB-->>Service : OK
Service-->>Lifecycle : Return
Lifecycle-->>Admin : Updated order
```

**Diagram sources**
- [lifecycle.py:215-271](file://backend/apps/orders/services/lifecycle.py#L215-L271)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)

**Section sources**
- [lifecycle.py:215-271](file://backend/apps/orders/services/lifecycle.py#L215-L271)
- [views.py (accounts):283-441](file://backend/apps/accounts/views.py#L283-L441)

## Dependency Analysis
The ActivityLog model depends on the configured AUTH_USER_MODEL. Callers depend on services.log_activity to persist audit rows. The API view depends on permissions and pagination utilities. Migrations define schema evolution.

```mermaid
graph LR
U["AUTH_USER_MODEL"] --> AL["ActivityLog.actor"]
CALLERS["Order & Staff APIs"] --> LOG["services.log_activity"]
LOG --> AL
FEED["ActivityLogView"] --> AL
ADMIN["ActivityLogAdmin"] --> AL
```

**Diagram sources**
- [models.py:17-20](file://backend/apps/activitylog/models.py#L17-L20)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)
- [views.py:22-63](file://backend/apps/activitylog/views.py#L22-L63)
- [admin.py:6-11](file://backend/apps/activitylog/admin.py#L6-L11)

**Section sources**
- [models.py:1-40](file://backend/apps/activitylog/models.py#L1-L40)
- [services.py:1-76](file://backend/apps/activitylog/services.py#L1-L76)
- [views.py:1-63](file://backend/apps/activitylog/views.py#L1-L63)
- [admin.py:1-11](file://backend/apps/activitylog/admin.py#L1-L11)

## Performance Considerations
- Indexes: action, object_type, request_id, and created_at are indexed to optimize filtering and time-range queries.
- Ordering: Default ordering by created_at desc ensures recent entries surface quickly.
- Pagination: API responses are paginated to limit payload size and reduce memory pressure.
- JSON payload: changes is stored as JSON; keep payloads concise and avoid large binary data.
- Best-effort writes: Auditing is isolated from critical paths to prevent performance degradation or failures in business operations.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Audit row missing: Check that log_activity was invoked and that no exceptions were raised. The service logs failures and emits an audit.write_failed event.
- Empty actor_email: Occurs when the actor is unauthenticated; this is expected. Ensure the caller passes an authenticated user when required.
- Invalid date filters: The API returns a 400 error if from/to are not formatted as YYYY-MM-DD.
- Large changes payload: Keep changes small and JSON-safe; use model_snapshot to normalize values.

Operational checks:
- Verify observability events for admin.action, audit.recorded, and audit.write_failed.
- Use the API filters (action prefix, search, date range) to narrow down problematic entries.

**Section sources**
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)
- [views.py:32-63](file://backend/apps/activitylog/views.py#L32-L63)

## Conclusion
The ActivityLog schema provides a robust, append-only audit trail with strong attribution, resource referencing, and timestamping. Its design emphasizes resilience, performance, and clarity: indexed fields enable fast queries, JSON payloads capture structured changes, and best-effort writes ensure auditing never blocks business operations. For compliance and privacy, treat actor_email, object_repr, and changes as sensitive data; apply appropriate access controls and consider retention policies aligned with organizational requirements.

[No sources needed since this section summarizes without analyzing specific files]