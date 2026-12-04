# Order Lifecycle Management

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/orders/models.py)
- [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- [notifications.py](file://backend/apps/orders/services/notifications.py)
- [views.py](file://backend/apps/orders/views.py)
- [urls.py](file://backend/apps/orders/urls.py)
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
This document explains the order lifecycle management system for the printing service. It covers the complete status workflow from DRAFT through COMPLETED, including valid transitions, validation rules, business constraints, audit logging, notifications, role-based access control, error handling, and rollback behavior. Practical workflows such as order approval, revision requests, and completion are illustrated with sequence diagrams derived from the actual implementation.

## Project Structure
The order lifecycle is implemented primarily in the orders application:
- Data model and status definitions live in the order models.
- The locked transition engine lives in a dedicated lifecycle service.
- Customer-facing and admin-facing HTTP endpoints live in views.
- URL routing wires endpoints to views.
- Notifications are emitted after successful transitions.

```mermaid
graph TB
subgraph "Orders App"
M["Order Model<br/>Status choices"]
L["Lifecycle Service<br/>transition_order()"]
N["Notifications<br/>notify_status_change()"]
V["Views<br/>Admin & customer endpoints"]
U["URLs<br/>Route mapping"]
end
U --> V
V --> L
L --> M
L --> N
L --> M
```

**Diagram sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [lifecycle.py:20-78](file://backend/apps/orders/services/lifecycle.py#L20-L78)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [lifecycle.py:20-78](file://backend/apps/orders/services/lifecycle.py#L20-L78)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)

## Core Components
- Order status model defines all lifecycle states and helper properties used by the workflow.
- Transition engine enforces allowed transitions, terminal-state protection, balance checks, print-job completeness, and audit/notification side effects.
- Notification service emits durable, best-effort emails on customer-visible transitions.
- Views implement creation, editing, resubmission, reprinting, and admin actions that drive transitions.

Key responsibilities:
- Status definition and persistence helpers: [models.py](file://backend/apps/orders/models.py)
- Allowed transitions and validation: [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- Audit and notification triggers: [lifecycle.py](file://backend/apps/orders/services/lifecycle.py), [notifications.py](file://backend/apps/orders/services/notifications.py)
- API entry points and orchestration: [views.py](file://backend/apps/orders/views.py)

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [notifications.py:38-95](file://backend/apps/orders/services/notifications.py#L38-L95)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)

## Architecture Overview
The lifecycle is enforced centrally by the transition service. All status changes flow through it, ensuring consistent validation, locking, auditing, and notifications.

```mermaid
sequenceDiagram
participant Client as "Client / Admin UI"
participant View as "Order View"
participant Tx as "Transaction Lock"
participant Life as "transition_order()"
participant DB as "Order + History"
participant Mail as "Notification Queue"
Client->>View : "Request status change"
View->>Tx : "Begin atomic transaction"
View->>Life : "Call transition_order(order, new_status)"
Life->>Tx : "select_for_update()"
Life->>Life : "_validate_target()"
alt Valid transition
Life->>DB : "Update status + timestamps"
Life->>DB : "Create OrderStatusHistory"
Life->>Mail : "notify_status_change()"
Life-->>View : "Return updated Order"
View-->>Client : "200 OK with new state"
else Invalid transition
Life-->>View : "Raise TransitionRejected"
View-->>Client : "409 with code and detail"
end
```

**Diagram sources**
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)

## Detailed Component Analysis

### Status Model and Lifecycle States
The Order model enumerates all lifecycle statuses and provides helpers used across the workflow. Terminal statuses include COMPLETED, REJECTED, and CANCELLED. Additional fields track approvals, completions, pricing locks, and processing metadata.

Important aspects:
- Status choices define the full set of lifecycle states.
- Terminal statuses block further transitions except via explicit reopening.
- Pricing lock timestamp is set when transitioning into terminal states.
- Timestamps (approved_at, completed_at) are managed during transitions.

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)

### Allowed Transitions and Validation Rules
The lifecycle service defines ALLOWED_TRANSITIONS and enforces additional business rules:
- Invalid target status or deleted order blocks the transition.
- Terminal orders require admin reopening before any change.
- Completing an order requires zero balance due.
- In-house completion from PENDING_REVIEW requires shop-prepared layouts for every catalogue file.
- PRINTED_READY requires all print jobs in the current run to be completed and no active jobs remaining.

```mermaid
flowchart TD
Start(["Transition Request"]) --> CheckTarget["Validate target status"]
CheckTarget --> Deleted{"Order deleted?"}
Deleted --> |Yes| RejectDeleted["Reject: order_deleted"]
Deleted --> |No| Terminal{"Current status terminal?"}
Terminal --> |Yes| RejectTerminal["Reject: terminal_order"]
Terminal --> |No| Allowed{"In ALLOWED_TRANSITIONS?"}
Allowed --> |No| RejectInvalid["Reject: invalid_transition"]
Allowed --> |Yes| CompleteCheck{"Target = COMPLETED?"}
CompleteCheck --> |Yes| Balance{"Balance due > 0?"}
Balance --> |Yes| RejectBalance["Reject: balance_due"]
Balance --> |No| CatalogueCheck{"From PENDING_REVIEW<br/>and catalogue order?"}
CatalogueCheck --> |Yes| LayoutCheck{"Every file has<br/>replaced_by_admin AND final_file?"}
LayoutCheck --> |No| RejectLayout["Reject: catalogue_layout_required"]
LayoutCheck --> |Yes| Apply["Apply transition"]
CompleteCheck --> |No| ReadyCheck{"Target = PRINTED_READY?"}
ReadyCheck --> |Yes| JobsCheck{"All print jobs completed<br/>and none active?"}
JobsCheck --> |No| RejectJobs["Reject: print_jobs_incomplete"]
JobsCheck --> |Yes| Apply
ReadyCheck --> |No| Apply
Apply --> End(["Success"])
RejectDeleted --> End
RejectTerminal --> End
RejectInvalid --> End
RejectBalance --> End
RejectLayout --> End
RejectJobs --> End
```

**Diagram sources**
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)

**Section sources**
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)

### Transition Engine: transition_order
The central function performs:
- Row-level locking with select_for_update inside an atomic transaction.
- Optional expected_status guard to prevent concurrent modifications.
- Same-status handling with optional record_same_status for operational events.
- Target validation and application of side effects.
- Promotion redemption/release adjustments.
- Audit history creation and activity logging.
- Notification emission and observability event emission.

```mermaid
classDiagram
class Order {
+string status
+datetime approved_at
+datetime completed_at
+datetime pricing_locked_at
}
class OrderStatusHistory {
+string from_status
+string to_status
+string note
+User actor
}
class LifecycleService {
+transition_order(order, new_status, ...)
-_validate_target(order, target)
-_apply_transition(order, target, ...)
}
class Notifications {
+notify_status_change(order, old, new, note)
}
LifecycleService --> Order : "updates"
LifecycleService --> OrderStatusHistory : "creates"
LifecycleService --> Notifications : "emits"
```

**Diagram sources**
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)

**Section sources**
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

### Role-Based Access Control for Status Changes
Access control is enforced at the view layer:
- Owner-or-tracking-ID gate ensures only the order owner or verified guest can act on their order.
- Shop staff/admin roles gate financial and administrative actions.
- Reopening terminal orders is restricted to authenticated shop admins.

Examples:
- File edits and reuploads check EDITABLE_STATUSES and ownership.
- Admin actions require IsShopStaff or IsShopAdmin permissions.
- reopen_order explicitly rejects non-admin actors.

**Section sources**
- [views.py:153-163](file://backend/apps/orders/views.py#L153-L163)
- [views.py:592-665](file://backend/apps/orders/views.py#L592-L665)
- [views.py:1555-1756](file://backend/apps/orders/views.py#L1555-L1756)
- [lifecycle.py:335-369](file://backend/apps/orders/services/lifecycle.py#L335-L369)

### Audit Logging and Notification Triggers
After a successful transition:
- An OrderStatusHistory row records from_status, to_status, note, and actor.
- Activity log captures before/after snapshots and request context.
- notify_status_change sends durable, deduplicated emails for customer-visible transitions.
- Observability events record transition details for monitoring.

Email behavior:
- Silent for DRAFT and same-status re-applications.
- Placement email includes tracking ID; subsequent updates use status template.
- Payment receipt emails are separate and include method, amount, and reference.

**Section sources**
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [notifications.py:38-95](file://backend/apps/orders/services/notifications.py#L38-L95)
- [notifications.py:98-129](file://backend/apps/orders/services/notifications.py#L98-L129)

### Error Handling Patterns and Rollback Mechanisms
Error handling patterns:
- TransitionRejected carries structured codes and messages; views return 409 responses.
- Atomic transactions ensure partial writes do not persist.
- Select-for-update prevents race conditions on concurrent transitions.
- Reprint flows claim the intended state, then fall back to ON_HOLD if printer submission fails.
- PricingLocked errors surface safe messages without exposing internals.

Rollback behavior:
- Transaction boundaries roll back on exceptions.
- Reprint attempts preserve claimed run and revert to ON_HOLD on failure.
- Storage cleanup discards staged uploads and created names on failure paths.

**Section sources**
- [lifecycle.py:81-106](file://backend/apps/orders/services/lifecycle.py#L81-L106)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [views.py:1447-1548](file://backend/apps/orders/views.py#L1447-L1548)
- [views.py:1624-1756](file://backend/apps/orders/views.py#L1624-L1756)

### Practical Workflows

#### Order Approval Workflow
A pending review order is approved and moved toward printing. The admin action triggers a transition to APPROVED_QUEUED, optionally followed by printing or on-hold depending on printer readiness.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant View as "AdminOrderActionView"
participant Life as "transition_order()"
participant Printer as "Printing Service"
Admin->>View : "POST approve"
View->>Life : "DRAFT/PENDING_REVIEW -> APPROVED_QUEUED"
Life-->>View : "Updated order"
View->>Printer : "submit_order_to_printer()"
Printer-->>View : "Job results"
View-->>Admin : "Status updated"
```

**Diagram sources**
- [views.py:1400-1548](file://backend/apps/orders/views.py#L1400-L1548)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

**Section sources**
- [views.py:1400-1548](file://backend/apps/orders/views.py#L1400-L1548)

#### Revision Request and Resubmit Workflow
When files need changes, the shop requests a revision. The customer re-uploads a revised file, which creates a version snapshot and bumps the current version. The customer then resubmits to return the order to PENDING_REVIEW.

```mermaid
sequenceDiagram
participant Shop as "Shop Staff"
participant Cust as "Customer"
participant View as "OrderFileReuploadView"
participant Life as "transition_order()"
Shop->>Cust : "Request revision with note"
Cust->>View : "POST reupload file"
View->>View : "Snapshot previous version"
View->>Life : "Record version bump (same status)"
Cust->>View : "POST resubmit"
View->>Life : "REVISION_REQUESTED -> PENDING_REVIEW"
Life-->>View : "Updated order"
View-->>Cust : "Order back in review queue"
```

**Diagram sources**
- [views.py:1555-1756](file://backend/apps/orders/views.py#L1555-L1756)
- [views.py:1759-1840](file://backend/apps/orders/views.py#L1759-L1840)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

**Section sources**
- [views.py:1555-1756](file://backend/apps/orders/views.py#L1555-L1756)
- [views.py:1759-1840](file://backend/apps/orders/views.py#L1759-L1840)

#### Completion Workflow
Completion requires:
- Zero balance due.
- For in-house completion from PENDING_REVIEW, every catalogue file must have replaced_by_admin and final_file.
- If coming from PRINTED_READY, all print jobs in the current run must be completed and none active.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant View as "Admin Action"
participant Life as "transition_order()"
Admin->>View : "POST complete"
View->>Life : "PENDING_REVIEW/PRINTED_READY -> COMPLETED"
Life->>Life : "Validate balance and job completeness"
Life-->>View : "Updated order with completed_at"
View-->>Admin : "Order completed"
```

**Diagram sources**
- [lifecycle.py:128-172](file://backend/apps/orders/services/lifecycle.py#L128-L172)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

**Section sources**
- [lifecycle.py:128-172](file://backend/apps/orders/services/lifecycle.py#L128-L172)

## Dependency Analysis
The lifecycle depends on:
- Order model for status values and timestamps.
- OrderStatusHistory for audit trail.
- Activity logging for operational context.
- Notification service for durable email delivery.
- Printing services indirectly through views that call submit/resubmit functions.

```mermaid
graph LR
Models["Order + OrderStatusHistory"]
Lifecycle["transition_order()"]
Notif["notify_status_change()"]
Views["Admin/Customer Views"]
PrintSvc["Printing Services"]
Views --> Lifecycle
Lifecycle --> Models
Lifecycle --> Notif
Views --> PrintSvc
```

**Diagram sources**
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [views.py:1400-1548](file://backend/apps/orders/views.py#L1400-L1548)

**Section sources**
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [views.py:1400-1548](file://backend/apps/orders/views.py#L1400-L1548)

## Performance Considerations
- Use select_for_update to avoid contention on concurrent transitions.
- Keep transition logic minimal and deterministic to reduce lock hold time.
- Prefer asynchronous file processing where enabled to avoid blocking transitions.
- Deduplicate notifications to prevent redundant mail operations.
- Indexes on status and user help query performance for listing and filtering.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid transition: Ensure the requested target is allowed from the current status.
- Terminal order: Reopen the order as a shop admin before attempting changes.
- Balance due: Record remaining payment before completing.
- Print jobs incomplete: Wait for all jobs in the current run to complete before marking ready or completing.
- Catalogue layout required: Ensure every catalogue file has replaced_by_admin and final_file for in-house completion.
- Reprint failures: The order falls back to ON_HOLD; review logs and retry after fixing file/print issues.

**Section sources**
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [views.py:1447-1548](file://backend/apps/orders/views.py#L1447-L1548)

## Conclusion
The order lifecycle system enforces a robust, auditable, and secure workflow from DRAFT to COMPLETED. Centralized validation, row-level locking, and comprehensive audit trails ensure consistency. Notifications provide reliable customer communication, while role-based controls and structured error handling protect against misuse and concurrency issues. The documented workflows illustrate how approval, revision, and completion proceed safely within the system’s constraints.