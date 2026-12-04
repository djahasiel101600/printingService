# Order Lifecycle Management

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/orders/models.py)
- [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- [notifications.py](file://backend/apps/orders/services/notifications.py)
- [views.py](file://backend/apps/orders/views.py)
- [urls.py](file://backend/apps/orders/urls.py)
- [constants.ts](file://frontend/src/lib/constants.ts)
- [OrderDetailPage.tsx](file://frontend/src/pages/OrderDetailPage.tsx)
- [AdminOrderDetailPage.tsx](file://frontend/src/pages/AdminOrderDetailPage.tsx)
- [index.css](file://frontend/src/index.css)
- [tailwind.config.js](file://frontend/tailwind.config.js)
</cite>

## Update Summary
**Changes Made**
- Updated Frontend Status Mapping and Phases section to document new brand color system and component styling
- Added documentation for brand-specific visual components used in order detail pages
- Enhanced UI presentation details for both customer and admin order interfaces
- Updated references to reflect new CSS classes and Tailwind configuration for brand consistency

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
This document explains the order lifecycle state management for the printing service. It covers all supported order states, valid transitions, validation rules, business logic that governs changes, example progressions from creation to completion, error scenarios when invalid transitions are attempted, and webhook/email notifications triggered by state changes. The backend enforces a locked state machine; the frontend exposes human-friendly labels and phases for both customers and staff with updated brand styling and consistent visual components.

## Project Structure
The order lifecycle spans several layers:
- Data model and status definitions live in the orders app models.
- A dedicated lifecycle service validates and applies transitions atomically.
- Views expose endpoints that call into the lifecycle service.
- Notifications enqueue customer emails on relevant transitions.
- Frontend constants map backend statuses to readable labels and phases.
- Brand-specific CSS components provide consistent visual styling across order detail pages.

```mermaid
graph TB
subgraph "Frontend"
FE_CONST["Frontend Status Constants"]
FE_ADMIN["Admin Order Detail Page"]
FE_CUSTOMER["Customer Order Detail Page"]
BRAND_STYLES["Brand CSS Components"]
end
subgraph "Backend Orders App"
URLS["URL Router"]
VIEWS["API Views"]
MODELS["Order Model + Choices"]
LIFECYCLE["Lifecycle Service"]
NOTIFICATIONS["Notification Service"]
end
FE_CONST --> VIEWS
FE_ADMIN --> URLS
FE_CUSTOMER --> URLS
BRAND_STYLES --> FE_ADMIN
BRAND_STYLES --> FE_CUSTOMER
URLS --> VIEWS
VIEWS --> MODELS
VIEWS --> LIFECYCLE
LIFECYCLE --> MODELS
LIFECYCLE --> NOTIFICATIONS
```

**Diagram sources**
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [notifications.py:41-57](file://backend/apps/orders/services/notifications.py#L41-L57)
- [constants.ts:39-167](file://frontend/src/lib/constants.ts#L39-L167)
- [OrderDetailPage.tsx:43-83](file://frontend/src/pages/OrderDetailPage.tsx#L43-L83)
- [AdminOrderDetailPage.tsx:43-83](file://frontend/src/pages/AdminOrderDetailPage.tsx#L43-L83)
- [index.css:74-179](file://frontend/src/index.css#L74-L179)
- [tailwind.config.js:7-85](file://frontend/tailwind.config.js#L7-L85)

**Section sources**
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [notifications.py:41-57](file://backend/apps/orders/services/notifications.py#L41-L57)
- [constants.ts:39-167](file://frontend/src/lib/constants.ts#L39-L167)
- [OrderDetailPage.tsx:43-83](file://frontend/src/pages/OrderDetailPage.tsx#L43-L83)
- [AdminOrderDetailPage.tsx:43-83](file://frontend/src/pages/AdminOrderDetailPage.tsx#L43-L83)
- [index.css:74-179](file://frontend/src/index.css#L74-L179)
- [tailwind.config.js:7-85](file://frontend/tailwind.config.js#L7-L85)

## Core Components
- Order model defines all status choices and timestamps used by the lifecycle (for example, approved_at and completed_at).
- Lifecycle service defines terminal states, allowed transitions, validation rules, and atomic application of changes with audit history and event emission.
- Notification service sends customer-facing emails for placement and status updates, while remaining best-effort so failures never block transitions.
- API views orchestrate order creation, resubmission, admin actions, and delegate status changes to the lifecycle service.
- Frontend constants provide display labels, phases, and terminal-state detection for UI rendering.
- Brand-specific CSS components provide consistent visual styling including gradients, shadows, and semantic color tokens.

Key responsibilities:
- State definition and persistence: models.py
- Transition validation and enforcement: lifecycle.py
- Customer communication: notifications.py
- Endpoint entry points: views.py and urls.py
- User-facing labels and phases: constants.ts, OrderDetailPage.tsx, and AdminOrderDetailPage.tsx
- Visual branding and styling: index.css and tailwind.config.js

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [notifications.py:41-57](file://backend/apps/orders/services/notifications.py#L41-L57)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)
- [constants.ts:39-167](file://frontend/src/lib/constants.ts#L39-L167)
- [OrderDetailPage.tsx:43-83](file://frontend/src/pages/OrderDetailPage.tsx#L43-L83)
- [AdminOrderDetailPage.tsx:43-83](file://frontend/src/pages/AdminOrderDetailPage.tsx#L43-L83)
- [index.css:74-179](file://frontend/src/index.css#L74-L179)
- [tailwind.config.js:7-85](file://frontend/tailwind.config.js#L7-L85)

## Architecture Overview
The lifecycle is enforced centrally. Any status change goes through a single transition function that:
- Locks the order row.
- Validates target status against allowed transitions and business rules.
- Persists the new status, timestamps, and audit history.
- Emits observability events.
- Triggers customer notifications.

```mermaid
sequenceDiagram
participant Client as "Client / Admin UI"
participant View as "Order View"
participant Lifecycle as "Lifecycle Service"
participant DB as "Order Model"
participant Notify as "Notifications"
Client->>View : "POST /admin/orders/{id}/actions/{action}"
View->>Lifecycle : "transition_order(order, new_status, note, actor)"
Lifecycle->>DB : "select_for_update()"
Lifecycle->>Lifecycle : "Validate target & business rules"
Lifecycle->>DB : "Update status, timestamps, history"
Lifecycle->>Notify : "notify_status_change(order, old, new, note)"
Notify-->>Lifecycle : "Enqueued (best-effort)"
Lifecycle-->>View : "Updated Order"
View-->>Client : "200 OK with updated order"
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [models.py:197-211](file://backend/apps/orders/models.py#L197-L211)

## Detailed Component Analysis

### Order States and Valid Transitions
Supported order states include draft, awaiting_payment, pending_review, revision_requested, approved_queued, printing, on_hold, printed_ready, print_cancelled, rejected, cancelled, and completed. Terminal states are completed, rejected, and cancelled.

Valid transitions are defined centrally and enforced at runtime. Examples:
- Draft can move to awaiting_payment or pending_review, or be cancelled.
- Pending review can move to revision_requested, approved_queued, rejected, cancelled, or completed (with extra checks).
- Approved queued can move to printing, on_hold, print_cancelled, or cancelled.
- Printing can move to on_hold, printed_ready, print_cancelled, back to approved_queued, or cancelled.
- Printed ready can move to approved_queued, on_hold, completed, or cancelled.
- Rejected and cancelled cannot transition further without reopening.

```mermaid
stateDiagram-v2
[*] --> Draft
Draft --> AwaitingPayment : "Submit order"
Draft --> PendingReview : "Free promo / direct submit"
Draft --> Cancelled : "Cancel"
AwaitingPayment --> PendingReview : "Pay or skip payment"
AwaitingPayment --> Rejected : "Decline"
AwaitingPayment --> Cancelled : "Cancel"
PendingReview --> RevisionRequested : "Request revision"
PendingReview --> ApprovedQueued : "Approve"
PendingReview --> Rejected : "Reject"
PendingReview --> Cancelled : "Cancel"
PendingReview --> Completed : "In-house complete (catalogue only)"
RevisionRequested --> PendingReview : "Resubmit revised files"
RevisionRequested --> Cancelled : "Cancel"
ApprovedQueued --> Printing : "Start print run"
ApprovedQueued --> OnHold : "Printer issue"
ApprovedQueued --> PrintCancelled : "Job dropped"
ApprovedQueued --> Cancelled : "Cancel"
Printing --> OnHold : "Pause for issue"
Printing --> PrintedReady : "All jobs done"
Printing --> PrintCancelled : "Job dropped"
Printing --> ApprovedQueued : "Requeue"
Printing --> Cancelled : "Cancel"
OnHold --> ApprovedQueued : "Resolve hold"
OnHold --> Printing : "Resume"
OnHold --> PrintedReady : "Skip to ready"
OnHold --> PrintCancelled : "Job dropped"
OnHold --> Rejected : "Reject"
OnHold --> Cancelled : "Cancel"
PrintedReady --> ApprovedQueued : "Requeue"
PrintedReady --> OnHold : "Issue"
PrintedReady --> Completed : "Collect & close"
PrintedReady --> Cancelled : "Cancel"
PrintCancelled --> ApprovedQueued : "Retry"
PrintCancelled --> OnHold : "Issue"
PrintCancelled --> Rejected : "Reject"
PrintCancelled --> Cancelled : "Cancel"
Rejected --> [*]
Cancelled --> [*]
Completed --> [*]
```

**Diagram sources**
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)

**Section sources**
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [models.py:33-49](file://backend/apps/orders/models.py#L33-L49)

### Status Change Endpoints and Validation Rules
Endpoints that drive lifecycle changes:
- Create order: POST /api/orders/
- Resubmit after revision: POST /api/orders/{id}/resubmit/
- Admin actions: POST /api/admin/orders/{id}/actions/{action}/ where action includes approve, reject, request_revision, hold, resolve_hold, ready, complete, cancel, record_payment, reprint.

Validation rules enforced during transitions:
- Target must be a valid status.
- Deleted orders cannot change status.
- Terminal orders cannot transition without reopening.
- Only explicitly allowed transitions are permitted.
- Completing an order requires no outstanding balance.
- In-house completion from pending review requires shop-prepared layouts for every catalogue file.
- Marking printed ready requires at least one completed print job and no active jobs in the current run.

```mermaid
flowchart TD
Start(["Transition Request"]) --> ValidateTarget["Validate target status<br/>and business rules"]
ValidateTarget --> Allowed{"Allowed?"}
Allowed -- "No" --> Reject["Return error code<br/>(invalid_status,<br/>terminal_order,<br/>invalid_transition,<br/>balance_due,<br/>print_jobs_incomplete)"]
Allowed -- "Yes" --> Apply["Apply transition:<br/>update status, timestamps,<br/>history, audit log"]
Apply --> Notify["Enqueue customer notification"]
Notify --> Done(["Order Updated"])
```

**Diagram sources**
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)

**Section sources**
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:1800-1840](file://backend/apps/orders/views.py#L1800-L1840)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)

### Business Logic Governing State Changes
- Creation: OrderCreateView creates an order in draft, processes uploads, computes quotes, reserves promotions, and transitions to awaiting_payment or pending_review depending on pricing.
- Resubmission: After a revision request, clients can resubmit revised files; the view enforces presence of a newer version and transitions back to pending review.
- Admin actions: AdminOrderActionView routes actions like approve, reject, request_revision, hold, resolve_hold, ready, complete, cancel, record_payment, and reprint. Each action calls transition_order with appropriate notes and actors.
- Terminal handling: Completed, rejected, and cancelled orders require admin reopening to continue workflow.
- Audit trail: Every transition records from/to status, note, actor, and emits observability events.

Examples:
- Free promotional orders go directly to pending review.
- Paid orders transition to awaiting_payment first.
- Rejections release reserved promotions.
- Completion locks pricing and sets completed timestamp.

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:1800-1840](file://backend/apps/orders/views.py#L1800-L1840)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [lifecycle.py:335-369](file://backend/apps/orders/services/lifecycle.py#L335-L369)

### Example Progression: Creation to Completion
A typical successful flow:
1. Client submits files and specs → order created in draft.
2. Payment processed or free promo → transition to awaiting_payment or pending_review.
3. Staff reviews → approve to approved_queued or request revision.
4. If revision requested → client resubmits → back to pending_review.
5. Approve → approved_queued.
6. Start printing → printing.
7. All jobs complete → printed_ready.
8. Settle any remaining balance → complete.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Create as "OrderCreateView"
participant Lifecycle as "Lifecycle Service"
participant Admin as "Admin Actions"
participant Printer as "Printing Service"
Client->>Create : "POST /api/orders/"
Create->>Lifecycle : "transition to awaiting_payment or pending_review"
Lifecycle-->>Create : "Order updated"
Admin->>Lifecycle : "approve -> approved_queued"
Admin->>Lifecycle : "start printing -> printing"
Printer-->>Admin : "jobs completed"
Admin->>Lifecycle : "mark ready -> printed_ready"
Admin->>Lifecycle : "record payment if needed"
Admin->>Lifecycle : "complete -> completed"
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:1800-1840](file://backend/apps/orders/views.py#L1800-L1840)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

### Error Scenarios When Invalid Transitions Are Attempted
Common errors returned by the lifecycle:
- invalid_status: target not recognized.
- order_deleted: attempting to change a deleted order.
- terminal_order: trying to move a terminal order without reopening.
- invalid_transition: transition not allowed from current status.
- balance_due: completing with unpaid balance.
- catalogue_layout_required: in-house completion missing prepared layouts.
- print_jobs_incomplete: marking ready without completed jobs or with active jobs.

These errors are surfaced via TransitionRejected with descriptive codes and details.

**Section sources**
- [lifecycle.py:81-106](file://backend/apps/orders/services/lifecycle.py#L81-L106)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)

### Webhook and Email Notifications Triggered by State Changes
Customer notifications are sent for:
- Placement: first transition out of draft into awaiting_payment or pending_review.
- Status updates: subsequent customer-visible transitions.
- Payment receipts: newly applied payments.

Behavior:
- Draft is silent (internal working state).
- Same-status re-application does not send duplicate emails.
- Notifications are best-effort and enqueued asynchronously; failures do not block transitions.
- Settings flag EMAIL_NOTIFICATIONS_ENABLED controls whether emails are sent.

```mermaid
flowchart TD
Transition["Status Change"] --> Silent{"Silent status?"}
Silent -- "Yes" --> Skip["Skip email"]
Silent -- "No" --> Dedup{"Same status re-applied?"}
Dedup -- "Yes" --> Skip
Dedup -- "No" --> Enabled{"Emails enabled?"}
Enabled -- "No" --> Log["Log and skip"]
Enabled -- "Yes" --> Recipient{"Has email?"}
Recipient -- "No" --> Log
Recipient -- "Yes" --> Enqueue["Enqueue email"]
Enqueue --> Done(["Best-effort delivery"])
```

**Diagram sources**
- [notifications.py:41-57](file://backend/apps/orders/services/notifications.py#L41-L57)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [notifications.py:176-195](file://backend/apps/orders/services/notifications.py#L176-L195)

**Section sources**
- [notifications.py:41-57](file://backend/apps/orders/services/notifications.py#L41-L57)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [notifications.py:176-195](file://backend/apps/orders/services/notifications.py#L176-L195)

### Frontend Status Mapping and Phases
Frontend constants define:
- Human-readable labels for customers and staff.
- Phase mapping (placed, review, printing, ready, done).
- Terminal status detection.
- Attention statuses requiring human decisions.

This ensures consistent messaging across UI components such as badges, banners, and steppers.

**Updated** The order detail pages now use brand-specific styling components that provide consistent visual presentation across both customer and admin interfaces.

**Section sources**
- [constants.ts:39-167](file://frontend/src/lib/constants.ts#L39-L167)
- [OrderDetailPage.tsx:43-83](file://frontend/src/pages/OrderDetailPage.tsx#L43-L83)
- [AdminOrderDetailPage.tsx:43-83](file://frontend/src/pages/AdminOrderDetailPage.tsx#L43-L83)

### Brand Styling and Visual Components
The order detail pages utilize a comprehensive brand styling system that provides consistent visual presentation:

**Color System:**
- Royal blue primary color (#2B6CB0) for brand actions
- Gold accent color (#F6AD55) for highlights and decorative elements  
- Semantic status colors (info, progress, attention, success, danger) for order states
- Pale blue background (#E2E8F0) for page ground
- Navy ink text (#1A202C) for readability

**Visual Components:**
- `.brand-gradient`: Blue gradient backgrounds using brand-deep to brand-bright
- `.brand-wash`: Subtle blue wash effects for panels
- `.brand-shadow`: Blue-tinted elevation shadows
- `.pill-gold` and `.pill-brand`: Consistent pill-shaped badges
- `.card-shadow`: Standard card elevation with blue tint

**CSS Architecture:**
- All colors defined as CSS custom properties for easy theming
- Semantic tokens separate status colors from brand colors
- Component classes encapsulate complex styling patterns
- Print-scoped styles ensure proper output formatting

**Section sources**
- [index.css:6-54](file://frontend/src/index.css#L6-L54)
- [index.css:74-179](file://frontend/src/index.css#L74-L179)
- [tailwind.config.js:7-85](file://frontend/tailwind.config.js#L7-L85)

## Dependency Analysis
The lifecycle depends on:
- Models for status choices and timestamps.
- Activity logging for audit trails.
- Observability events for monitoring.
- Promotions services for reservation/release on certain transitions.
- Notifications for customer communication.

```mermaid
graph LR
MODELS["Order Model"] --> LIFECYCLE["Lifecycle Service"]
LOGGING["Activity Logging"] --> LIFECYCLE
OBSERVABILITY["Observability Events"] --> LIFECYCLE
PROMOTIONS["Promotions Services"] --> LIFECYCLE
NOTIFICATIONS["Notifications"] --> LIFECYCLE
VIEWS["API Views"] --> LIFECYCLE
```

**Diagram sources**
- [lifecycle.py:1-12](file://backend/apps/orders/services/lifecycle.py#L1-L12)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)

**Section sources**
- [lifecycle.py:1-12](file://backend/apps/orders/services/lifecycle.py#L1-L12)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)

## Performance Considerations
- Atomic transactions and row locking prevent race conditions during concurrent status changes.
- Notifications are asynchronous and best-effort to avoid blocking critical operations.
- Audit logging and event emission add minimal overhead but improve traceability.
- Frontend label resolution is centralized to reduce duplication and ensure consistency.
- Brand styling components are optimized for performance with CSS custom properties and efficient class composition.

## Troubleshooting Guide
When encountering lifecycle issues:
- Check the error code returned by transition_order (for example, invalid_transition, balance_due, print_jobs_incomplete).
- Verify the current order status and allowed transitions.
- Ensure required prerequisites are met (for example, completed print jobs before marked ready).
- Confirm email settings if notifications were expected but not received.
- Review audit history and activity logs for the order's transition trail.
- Verify brand styling is properly loaded if visual components appear incorrectly.

**Section sources**
- [lifecycle.py:81-106](file://backend/apps/orders/services/lifecycle.py#L81-L106)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)

## Conclusion
The order lifecycle is strictly enforced through a central transition service that validates allowed moves, applies business rules, persists audit history, emits events, and triggers customer notifications. Endpoints route user actions into this service, ensuring consistency across creation, review, approval, printing, readiness, completion, cancellation, and rejection. Frontend constants provide clear, audience-appropriate labels and phases, improving usability while preserving backend integrity. The updated brand styling system ensures consistent visual presentation across both customer and admin order interfaces, with semantic color separation between brand actions and order status indicators.