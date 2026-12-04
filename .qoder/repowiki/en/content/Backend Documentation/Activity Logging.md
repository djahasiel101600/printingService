# Activity Logging

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/activitylog/models.py)
- [services.py](file://backend/apps/activitylog/services.py)
- [views.py](file://backend/apps/activitylog/views.py)
- [urls.py](file://backend/apps/activitylog/urls.py)
- [admin.py](file://backend/apps/activitylog/admin.py)
- [apps.py](file://backend/apps/activitylog/apps.py)
- [0001_initial.py](file://backend/apps/activitylog/migrations/0001_initial.py)
- [accounts_views.py](file://backend/apps/accounts/views.py)
- [pricing_views.py](file://backend/apps/pricing/views.py)
- [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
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
This document explains the activity logging and audit trail system used across the printing service backend. It covers the append-only `ActivityLog` model, best-effort audit writing, automatic action tracking in order lifecycle and payment flows, admin staff and pricing changes, and the owner-only query interface for audit reports. It also documents integration patterns, data retention guidance, performance characteristics, and practical examples for extending the system with custom decorators and report generation.

## Project Structure
The activity logging feature lives in a dedicated Django application under `backend/apps/activitylog`. Other apps import its services to record actions without depending on views or URLs.

```mermaid
graph TB
subgraph "activitylog app"
M["models.ActivityLog"]
S["services.log_activity<br/>services.model_snapshot"]
V["views.ActivityLogView"]
U["urls.admin-activity-logs"]
A["admin.ActivityLogAdmin"]
C["apps.ActivitylogConfig"]
end
subgraph "consumer apps"
ACV["accounts.views.AdminStaffView"]
PRV["pricing.views.PriceRuleViewSet<br/>PricingSettingsView"]
ORD["orders.services.lifecycle.transition_order"]
PAY["payments.refunds._audit_refund"]
end
ACV --> S
PRV --> S
ORD --> S
PAY --> S
V --> M
U --> V
A --> M
C --> M
```

**Diagram sources**
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)
- [services.py:15-76](file://backend/apps/activitylog/services.py#L15-L76)
- [views.py:14-62](file://backend/apps/activitylog/views.py#L14-L62)
- [urls.py:5-9](file://backend/apps/activitylog/urls.py#L5-L9)
- [admin.py:6-10](file://backend/apps/activitylog/admin.py#L6-L10)
- [apps.py:4-6](file://backend/apps/activitylog/apps.py#L4-L6)
- [accounts_views.py:283-440](file://backend/apps/accounts/views.py#L283-L440)
- [pricing_views.py:33-95](file://backend/apps/pricing/views.py#L33-L95)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [refunds.py:41-75](file://backend/apps/payments/refunds.py#L41-L75)

**Section sources**
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)
- [services.py:1-76](file://backend/apps/activitylog/services.py#L1-L76)
- [views.py:1-63](file://backend/apps/activitylog/views.py#L1-L63)
- [urls.py:1-9](file://backend/apps/activitylog/urls.py#L1-L9)
- [admin.py:1-10](file://backend/apps/activitylog/admin.py#L1-L10)
- [apps.py:1-6](file://backend/apps/activitylog/apps.py#L1-L6)

## Core Components
- Append-only audit model: stores actor identity, namespaced action, object type and identifier, human-readable snapshot, optional detail, JSON-safe change diff, outcome, request correlation ID, and timestamp.
- Best-effort writer: creates log rows without failing the audited operation; failures are logged and emitted as observability events.
- Admin query feed: paginated, owner-only endpoint supporting action prefix filtering, free-text search, and date range filters.
- Integration points: accounts, orders, payments, and pricing modules call the shared writer to record staff, order lifecycle, refund, and pricing changes.

Key responsibilities:
- Model: durable, immutable history with indexed fields for efficient querying.
- Services: safe serialization of model values into JSON-compatible snapshots and robust write behavior.
- Views: read-only API for audit reports with strict permission checks.
- Admin: simple list/filter/search for Django admin users.

**Section sources**
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)
- [services.py:15-76](file://backend/apps/activitylog/services.py#L15-L76)
- [views.py:14-62](file://backend/apps/activitylog/views.py#L14-L62)
- [admin.py:6-10](file://backend/apps/activitylog/admin.py#L6-L10)

## Architecture Overview
The system follows an append-only design where every significant administrative or operational action records an audit row through a single writer. Consumers do not need to know about persistence details; they pass structured parameters describing who acted, what changed, and the outcome. The writer guarantees that auditing never blocks business operations.

```mermaid
sequenceDiagram
participant Client as "Admin Client"
participant View as "Business View"
participant Service as "activitylog.services"
participant DB as "ActivityLog table"
participant Obs as "Observability emitter"
Client->>View : "Perform admin action"
View->>Service : "log_activity(actor, action, object_type, ...)"
Service->>DB : "Create ActivityLog row"
DB-->>Service : "Persisted"
Service->>Obs : "Emit admin.action or audit.recorded"
Service-->>View : "Return (best-effort)"
View-->>Client : "Action result"
```

**Diagram sources**
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)

## Detailed Component Analysis

### ActivityLog Model
The model is designed as an immutable audit log. Actor and object references use `SET_NULL`, while email and representation fields store snapshots so entries remain meaningful after related objects are deleted. Fields include:
- Actor identity and email snapshot
- Namespaced action string
- Object type, ID, and representative string
- Detail text and JSON change diff
- Outcome and request correlation ID
- Timestamp with default ordering by newest first

Indexes on `action`, `object_type`, `request_id`, and `created_at` support common audit queries.

```mermaid
classDiagram
class ActivityLog {
+actor_email
+action
+object_type
+object_id
+object_repr
+detail
+changes
+outcome
+request_id
+created_at
+__str__()
}
```

**Diagram sources**
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)

**Section sources**
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)
- [0001_initial.py:16-33](file://backend/apps/activitylog/migrations/0001_initial.py#L16-L33)

### Audit Writer Services
The writer provides:
- `_json_safe`: recursively converts model attributes into JSON-compatible values, handling dates, UUIDs, decimals, file-like objects, and nested structures.
- `model_snapshot`: returns before/after snapshots for selected fields.
- `log_activity`: creates an `ActivityLog` row and emits an observability event. It catches exceptions, logs them, and emits a failure event so auditing remains non-blocking.

```mermaid
flowchart TD
Start(["log_activity called"]) --> CheckAuth["Detect authenticated actor"]
CheckAuth --> Serialize["Serialize changes via _json_safe"]
Serialize --> CreateRow["Create ActivityLog row"]
CreateRow --> EmitEvent["Emit admin.action or audit.recorded"]
EmitEvent --> End(["Return"])
CreateRow --> |Exception| LogFail["Log exception and emit audit.write_failed"]
LogFail --> End
```

**Diagram sources**
- [services.py:15-76](file://backend/apps/activitylog/services.py#L15-L76)

**Section sources**
- [services.py:15-76](file://backend/apps/activitylog/services.py#L15-L76)

### Admin Query Interface
The read-only view exposes a paginated audit feed restricted to authenticated shop admins. Filters include:
- Action prefix matching
- Free-text search across object representation, actor email, and detail
- Date range filters using day-level granularity
- Standard page-based pagination

```mermaid
sequenceDiagram
participant Admin as "Shop Admin"
participant URL as "urls.admin-activity-logs"
participant View as "views.ActivityLogView"
participant DB as "ActivityLog.objects"
participant Ser as "ActivityLogSerializer"
Admin->>URL : "GET /api/admin/activity-logs/?action=order&search=...&from=...&to=..."
URL->>View : "Dispatch GET"
View->>DB : "Filter by action, search, date range"
DB-->>View : "QuerySet"
View->>Ser : "Serialize page"
Ser-->>View : "JSON payload"
View-->>Admin : "Paginated response"
```

**Diagram sources**
- [urls.py:5-9](file://backend/apps/activitylog/urls.py#L5-L9)
- [views.py:22-62](file://backend/apps/activitylog/views.py#L22-L62)

**Section sources**
- [views.py:14-62](file://backend/apps/activitylog/views.py#L14-L62)
- [urls.py:5-9](file://backend/apps/activitylog/urls.py#L5-L9)

### Automatic Action Tracking

#### Order Lifecycle Transitions
Order transitions validate allowed state changes, lock rows, update timestamps, record status history, and emit both audit and observability events. The same-status mode supports operational events such as reprints.

```mermaid
flowchart TD
Start(["transition_order(order, new_status)"]) --> Lock["select_for_update()"]
Lock --> Validate{"Allowed transition?"}
Validate --> |No| Reject["Emit order.transition_rejected<br/>Raise TransitionRejected"]
Validate --> |Yes| Apply["_apply_transition(...)"]
Apply --> History["Create OrderStatusHistory"]
History --> Audit["log_activity(audit_action, changes)"]
Audit --> Notify["notify_status_change(...)"]
Notify --> Observe["emit_event('order.transition')"]
Observe --> End(["Return Order"])
```

**Diagram sources**
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

**Section sources**
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

#### Refund Processing and Webhooks
Refund workflows create or reuse refunds, enqueue gateway processing, reconcile provider webhooks, and record outcomes. Every important step emits audit rows with before/after snapshots and error codes.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Req as "request_refund(...)"
participant Proc as "_process_refund_now(...)"
participant GW as "Gateway Client"
participant Aud as "log_activity"
Caller->>Req : "Request refund(payment, amount, reason)"
Req->>Aud : "refund.request (before=None)"
Req-->>Caller : "Refund created/enqueued"
Caller->>Proc : "process_refund_now(refund_id)"
Proc->>GW : "create_refund(...)"
GW-->>Proc : "Result or error"
Proc->>Aud : "refund.process (success/failure/pending)"
Proc-->>Caller : "Refund updated"
```

**Diagram sources**
- [refunds.py:88-123](file://backend/apps/payments/refunds.py#L88-L123)
- [refunds.py:259-316](file://backend/apps/payments/refunds.py#L259-L316)
- [refunds.py:41-75](file://backend/apps/payments/refunds.py#L41-L75)

**Section sources**
- [refunds.py:88-123](file://backend/apps/payments/refunds.py#L88-L123)
- [refunds.py:259-316](file://backend/apps/payments/refunds.py#L259-L316)
- [refunds.py:41-75](file://backend/apps/payments/refunds.py#L41-L75)

#### Staff Management
Staff creation, updates, demotions, promotions, deactivations, and reactivations are recorded with before/after snapshots and explicit failure paths when validation or policy checks fail.

```mermaid
flowchart TD
Start(["AdminStaffView.post/patch/delete"]) --> Validate["Validate serializer"]
Validate --> |Failure| FailAudit["log_activity(staff.*.update/create, outcome=failure)"]
Validate --> |Success| Save["Save user"]
Save --> Determine["Determine action: create/update/demote/promote/deactivate/reactivate"]
Determine --> SuccessAudit["log_activity(staff.*, changes={before, after})"]
SuccessAudit --> End(["Return Response"])
```

**Diagram sources**
- [accounts_views.py:283-306](file://backend/apps/accounts/views.py#L283-L306)
- [accounts_views.py:350-412](file://backend/apps/accounts/views.py#L350-L412)
- [accounts_views.py:414-440](file://backend/apps/accounts/views.py#L414-L440)

**Section sources**
- [accounts_views.py:283-306](file://backend/apps/accounts/views.py#L283-L306)
- [accounts_views.py:350-412](file://backend/apps/accounts/views.py#L350-L412)
- [accounts_views.py:414-440](file://backend/apps/accounts/views.py#L414-L440)

#### Pricing Rules and Settings
Price rule CRUD and global pricing settings updates are audited with field-level snapshots and validation failure recording.

```mermaid
flowchart TD
Start(["PriceRuleViewSet.perform_create/update/destroy"]) --> Snapshot["model_snapshot(SNAPSHOT_FIELDS)"]
Snapshot --> Persist["Save/Delete instance"]
Persist --> Audit["log_activity(pricing_rule.create/update/delete)"]
Audit --> End(["Return Response"])
```

**Diagram sources**
- [pricing_views.py:33-95](file://backend/apps/pricing/views.py#L33-L95)
- [pricing_views.py:126-184](file://backend/apps/pricing/views.py#L126-L184)

**Section sources**
- [pricing_views.py:33-95](file://backend/apps/pricing/views.py#L33-L95)
- [pricing_views.py:126-184](file://backend/apps/pricing/views.py#L126-L184)

### Compliance Features
- Append-only storage: rows are never mutated or deleted by normal operations.
- Snapshot fields: actor email and object representation persist even if related entities are removed.
- Outcome tracking: success, failure, partial_failure, and unknown states are captured.
- Request correlation: `request_id` links audit rows to specific requests for traceability.
- Observability emission: audit writes and failures emit events for centralized monitoring.

These properties support compliance audits by preserving context around sensitive changes and enabling reconstruction of who did what, when, and whether it succeeded.

**Section sources**
- [models.py:5-39](file://backend/apps/activitylog/models.py#L5-L39)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)

### Integration Patterns for Automatic Logging
- Import the shared writer from `apps.activitylog.services` in any business module.
- Use `model_snapshot` to capture before/after values for relevant fields.
- Pass a namespaced action string (for example, `order.approve`, `staff.deactivate`, `pricing_settings.update`).
- Include `request_id` from the request context for cross-service tracing.
- Record failures explicitly with `outcome="failure"` and attach error codes or validation errors.

Examples of integration points:
- Accounts staff management endpoints
- Orders lifecycle transitions
- Payments refund workflow
- Pricing rule and settings endpoints

**Section sources**
- [accounts_views.py:283-440](file://backend/apps/accounts/views.py#L283-L440)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [refunds.py:41-75](file://backend/apps/payments/refunds.py#L41-L75)
- [pricing_views.py:33-95](file://backend/apps/pricing/views.py#L33-L95)

### Data Retention Policies
The current implementation does not enforce automatic deletion of audit rows. To meet retention requirements:
- Implement a scheduled job that archives or purges rows older than the required retention window.
- Preserve indexes on `created_at`, `action`, and `object_type` to keep historical queries efficient.
- Ensure archival preserves `request_id` and `actor_email` for compliance reporting.
- Avoid soft-deleting audit rows; prefer immutable archival tables.

[No sources needed since this section provides general guidance]

### Performance Considerations
- Indexes: `action`, `object_type`, `request_id`, and `created_at` are indexed to support common filters and sorting.
- Best-effort writes: auditing is wrapped in try/except to prevent blocking business operations.
- Pagination: the audit feed uses standard page-based pagination to avoid large payloads.
- Snapshot size: limit `SNAPSHOT_FIELDS` to essential columns to reduce JSON payload size.
- Batch writes: for high-volume operations, consider batching audit rows or deferring to background tasks while keeping request correlation.

**Section sources**
- [models.py:24-32](file://backend/apps/activitylog/models.py#L24-L32)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)
- [views.py:59-62](file://backend/apps/activitylog/views.py#L59-L62)

## Dependency Analysis
The activity logging app is intentionally decoupled from business logic. Consumers depend only on the writer and snapshot utilities.

```mermaid
graph LR
AC["accounts.views"] --> SL["activitylog.services"]
PR["pricing.views"] --> SL
OR["orders.services.lifecycle"] --> SL
PA["payments.refunds"] --> SL
SL --> MD["activitylog.models"]
VL["activitylog.views"] --> MD
UR["activitylog.urls"] --> VL
AD["activitylog.admin"] --> MD
```

**Diagram sources**
- [accounts_views.py:16](file://backend/apps/accounts/views.py#L16)
- [pricing_views.py:5](file://backend/apps/pricing/views.py#L5)
- [lifecycle.py:9](file://backend/apps/orders/services/lifecycle.py#L9)
- [refunds.py:13](file://backend/apps/payments/refunds.py#L13)
- [services.py:10](file://backend/apps/activitylog/services.py#L10)
- [models.py:1-3](file://backend/apps/activitylog/models.py#L1-L3)
- [views.py:11](file://backend/apps/activitylog/views.py#L11)
- [urls.py:3](file://backend/apps/activitylog/urls.py#L3)
- [admin.py:3](file://backend/apps/activitylog/admin.py#L3)

**Section sources**
- [accounts_views.py:16](file://backend/apps/accounts/views.py#L16)
- [pricing_views.py:5](file://backend/apps/pricing/views.py#L5)
- [lifecycle.py:9](file://backend/apps/orders/services/lifecycle.py#L9)
- [refunds.py:13](file://backend/apps/payments/refunds.py#L13)
- [services.py:10](file://backend/apps/activitylog/services.py#L10)
- [models.py:1-3](file://backend/apps/activitylog/models.py#L1-L3)
- [views.py:11](file://backend/apps/activitylog/views.py#L11)
- [urls.py:3](file://backend/apps/activitylog/urls.py#L3)
- [admin.py:3](file://backend/apps/activitylog/admin.py#L3)

## Performance Considerations
- Prefer narrow snapshots: only include fields necessary for audit diffs.
- Use action prefixes to filter efficiently at the database level.
- Keep `request_id` short and consistent across services for correlated tracing.
- Monitor `audit.write_failed` events to detect persistent persistence issues.
- For bulk operations, batch audit rows or defer to background jobs to minimize request latency.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing audit rows: check `audit.write_failed` events and application logs for database or serialization errors.
- Empty snapshots: ensure `model_snapshot` includes all relevant fields and that values are JSON-safe.
- Incorrect action names: verify namespaced action strings match expected prefixes for filtering.
- Date filter errors: confirm `from` and `to` parameters use `YYYY-MM-DD` format.
- Permission denied: confirm the caller is authenticated and has shop admin privileges.

**Section sources**
- [services.py:67-76](file://backend/apps/activitylog/services.py#L67-L76)
- [views.py:47-57](file://backend/apps/activitylog/views.py#L47-L57)

## Conclusion
The activity logging system provides a resilient, append-only audit trail integrated across key administrative and operational flows. Its best-effort writer ensures business continuity, while rich metadata, snapshots, and observability emissions support compliance and troubleshooting. The owner-only query interface enables efficient audit reporting, and the modular design allows other apps to integrate automatically with minimal coupling.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Practical Examples

#### Custom Logging Decorator Pattern
To add automatic logging to a view method:
- Extract `request.user`, `request_id`, and validated payload.
- Call `log_activity` with a namespaced action and `model_snapshot` for affected fields.
- Wrap failure paths with `outcome="failure"` and attach error codes.
- Reuse existing `IsShopAdmin` permission classes to restrict access.

Reference integration points:
- Staff creation and updates
- Pricing rule CRUD
- Order lifecycle transitions
- Refund request and processing

**Section sources**
- [accounts_views.py:283-440](file://backend/apps/accounts/views.py#L283-L440)
- [pricing_views.py:33-95](file://backend/apps/pricing/views.py#L33-L95)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [refunds.py:88-123](file://backend/apps/payments/refunds.py#L88-L123)

#### Report Generation Workflow
To generate an audit report:
- Query `/api/admin/activity-logs/` with `action` prefix, optional `search`, and `from`/`to` dates.
- Paginate results and aggregate by `action`, `object_type`, and `outcome`.
- Export serialized data for downstream analysis or BI tools.

**Section sources**
- [views.py:22-62](file://backend/apps/activitylog/views.py#L22-L62)

#### Audit Trail Analysis Tips
- Filter by `action__startswith` to group related operations.
- Correlate rows using `request_id` across services.
- Inspect `changes` JSON for before/after diffs.
- Track `outcome` to identify failures and retry patterns.

**Section sources**
- [models.py:24-32](file://backend/apps/activitylog/models.py#L24-L32)
- [services.py:15-37](file://backend/apps/activitylog/services.py#L15-L37)