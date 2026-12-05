# Order Lifecycle Management

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/orders/models.py)
- [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- [notifications.py](file://backend/apps/orders/services/notifications.py)
- [views.py](file://backend/apps/orders/views.py)
- [urls.py](file://backend/apps/orders/urls.py)
- [promotions_models.py](file://backend/apps/promotions/models.py)
- [promotions_services.py](file://backend/apps/promotions/services.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
</cite>

## Update Summary
**Changes Made**
- Added comprehensive documentation for Buy 1 Take 1 promotion support
- Updated order lifecycle integration with promotion redemption and budget tracking
- Enhanced validation rules section to include B1T1-specific constraints
- Added new sections covering promotion lifecycle integration and budget management
- Updated diagrams to show promotion flow integration
- **Updated** Enhanced B1T1 quantity resolution with new helper functions for paid/bonus/delivered quantities
- **Updated** Improved quote recalculation when delivered quantity differs from paid quantity
- **Updated** Added detailed documentation for B1T1 quantity calculation methods and their integration points

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Promotion Integration](#promotion-integration)
7. [B1T1 Quantity Resolution](#b1t1-quantity-resolution)
8. [Dependency Analysis](#dependency-analysis)
9. [Performance Considerations](#performance-considerations)
10. [Troubleshooting Guide](#troubleshooting-guide)
11. [Conclusion](#conclusion)

## Introduction
This document explains the order lifecycle management system for the printing service. It covers the complete status workflow from DRAFT through COMPLETED, including valid transitions, validation rules, business constraints, audit logging, notifications, role-based access control, error handling, and rollback behavior. The system now supports Buy 1 Take 1 promotions with proper validation and budget tracking for quantity-based discounts. Practical workflows such as order approval, revision requests, completion, and promotion redemption are illustrated with sequence diagrams derived from the actual implementation.

## Project Structure
The order lifecycle is implemented primarily in the orders application with integrated promotion support:
- Data model and status definitions live in the order models.
- The locked transition engine lives in a dedicated lifecycle service.
- Customer-facing and admin-facing HTTP endpoints live in views.
- URL routing wires endpoints to views.
- Notifications are emitted after successful transitions.
- Promotion integration handles Buy 1 Take 1 validations and budget tracking.
- **Updated** B1T1 quantity resolution provides helper functions for calculating paid, bonus, and delivered quantities during quote and order creation.

```mermaid
graph TB
subgraph "Orders App"
M["Order Model<br/>Status choices"]
L["Lifecycle Service<br/>transition_order()"]
N["Notifications<br/>notify_status_change()"]
V["Views<br/>Admin & customer endpoints"]
U["URLs<br/>Route mapping"]
P["Promotion Integration<br/>B1T1 & Budget Tracking"]
R["Repricing Service<br/>Quote Recalculation"]
end
subgraph "Promotions App"
PM["Promotion Models<br/>B1T1 Support"]
PS["Promotion Services<br/>Evaluation & Redemption"]
end
U --> V
V --> L
L --> M
L --> N
L --> P
L --> R
P --> PM
P --> PS
R --> P
```

**Diagram sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [lifecycle.py:20-78](file://backend/apps/orders/services/lifecycle.py#L20-L78)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [promotions_models.py:11-78](file://backend/apps/promotions/models.py#L11-L78)
- [promotions_services.py:173-284](file://backend/apps/promotions/services.py#L173-L284)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [lifecycle.py:20-78](file://backend/apps/orders/services/lifecycle.py#L20-L78)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)
- [promotions_models.py:11-78](file://backend/apps/promotions/models.py#L11-L78)

## Core Components
- Order status model defines all lifecycle states and helper properties used by the workflow.
- Transition engine enforces allowed transitions, terminal-state protection, balance checks, print-job completeness, and audit/notification side effects.
- Notification service emits durable, best-effort emails on customer-visible transitions.
- Views implement creation, editing, resubmission, reprinting, and admin actions that drive transitions.
- **Updated** Promotion integration handles Buy 1 Take 1 validations, quantity calculations, and budget tracking during order lifecycle transitions.
- **Updated** Repricing service manages quote recalculation with B1T1 quantity resolution when delivered quantity differs from paid quantity.

Key responsibilities:
- Status definition and persistence helpers: [models.py](file://backend/apps/orders/models.py)
- Allowed transitions and validation: [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- Audit and notification triggers: [lifecycle.py](file://backend/apps/orders/services/lifecycle.py), [notifications.py](file://backend/apps/orders/services/notifications.py)
- API entry points and orchestration: [views.py](file://backend/apps/orders/views.py)
- **New** Promotion evaluation and redemption: [promotions_services.py](file://backend/apps/promotions/services.py)
- **New** Quote recalculation and B1T1 integration: [repricing.py](file://backend/apps/orders/services/repricing.py)

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [notifications.py:38-95](file://backend/apps/orders/services/notifications.py#L38-L95)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [promotions_services.py:173-284](file://backend/apps/promotions/services.py#L173-L284)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)

## Architecture Overview
The lifecycle is enforced centrally by the transition service with integrated promotion support. All status changes flow through it, ensuring consistent validation, locking, auditing, notifications, and promotion redemption/release handling.

```mermaid
sequenceDiagram
participant Client as "Client / Admin UI"
participant View as "Order View"
participant Tx as "Transaction Lock"
participant Life as "transition_order()"
participant Promo as "Promotion Service"
participant Reprice as "Repricing Service"
participant DB as "Order + History"
participant Mail as "Notification Queue"
Client->>View : "Request status change"
View->>Tx : "Begin atomic transaction"
View->>Life : "Call transition_order(order, new_status)"
Life->>Tx : "select_for_update()"
Life->>Life : "_validate_target()"
alt Valid transition
Life->>DB : "Update status + timestamps"
Life->>Promo : "mark_order_promotion_redeemed()"
Promo->>DB : "Create PromotionRedemption"
Life->>Reprice : "recalculate_locked_quote()"
Reprice->>DB : "Update quote_breakdown"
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
- [promotions_services.py:450-467](file://backend/apps/promotions/services.py#L450-L467)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)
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
- **Updated** Promotion redemption/release adjustments during DRAFT transitions and terminal state changes.
- **Updated** Quote recalculation integration for B1T1 quantity resolution.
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
class PromotionRedemption {
+string status
+int discount_amount
+int reserved_budget_amount
}
class LifecycleService {
+transition_order(order, new_status, ...)
-_validate_target(order, target)
-_apply_transition(order, target, ...)
}
class RepricingService {
+recalculate_locked_quote(order)
+reprice_order(order, force_analysis)
}
class Notifications {
+notify_status_change(order, old, new, note)
}
LifecycleService --> Order : "updates"
LifecycleService --> OrderStatusHistory : "creates"
LifecycleService --> PromotionRedemption : "manages"
LifecycleService --> RepricingService : "calls"
LifecycleService --> Notifications : "emits"
```

**Diagram sources**
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [promotions_models.py:198-227](file://backend/apps/promotions/models.py#L198-L227)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)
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
- **Updated** Promotion redemptions are released when orders are cancelled or rejected.
- **Updated** Quote recalculation failures preserve original pricing data.

**Section sources**
- [lifecycle.py:81-106](file://backend/apps/orders/services/lifecycle.py#L81-L106)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [views.py:1447-1548](file://backend/apps/orders/views.py#L1447-L1548)
- [views.py:1624-1756](file://backend/apps/orders/views.py#L1624-L1756)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)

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
- [views.py:1400-1548](file://backend/apps/orders/views.py#L1400-1548)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

**Section sources**
- [views.py:1400-1548](file://backend/apps/orders/views.py#L1400-1548)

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
- [views.py:1555-1756](file://backend/apps/orders/views.py#L1555-1756)
- [views.py:1759-1840](file://backend/apps/orders/views.py#L1759-1840)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

**Section sources**
- [views.py:1555-1756](file://backend/apps/orders/views.py#L1555-1756)
- [views.py:1759-1840](file://backend/apps/orders/views.py#L1759-1840)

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

## Promotion Integration

### Buy 1 Take 1 Promotion Support
The system now supports Buy 1 Take 1 promotions with sophisticated quantity-based discount logic:

**Key Features:**
- **Quantity Thresholds**: Configurable `b1t1_quantity_threshold` determines how many pieces customers must buy to earn free ones
- **Automatic Quantity Calculation**: `resolve_b1t1_delivered_quantity()` calculates total pieces including free units
- **Budget Tracking**: Proper validation and reservation of promotional budgets
- **Validation Rules**: Ensures minimum quantities and product eligibility

**B1T1 Logic:**
- Free units are calculated as `(quantity // (threshold * 2)) * threshold`
- Delivered quantity equals paid quantity plus earned free units
- Budget holds are validated against available promotional budgets
- Product eligibility and category restrictions apply

```mermaid
flowchart TD
B1T1["Buy 1 Take 1 Evaluation"] --> CheckThreshold{"Quantity >= threshold * 2?"}
CheckThreshold --> |No| RejectQty["Reject: quantity_not_eligible"]
CheckThreshold --> |Yes| CalculateFree["Calculate free units:<br/>(quantity // (threshold * 2)) * threshold"]
CalculateFree --> ValidateBudget{"Budget available?"}
ValidateBudget --> |No| RejectBudget["Reject: budget_exhausted"]
ValidateBudget --> |Yes| Reserve["Reserve budget amount"]
Reserve --> CreateRedemption["Create PromotionRedemption"]
CreateRedemption --> Success["Success: Apply discount"]
RejectQty --> End(["Failed"])
RejectBudget --> End
Success --> End
```

**Diagram sources**
- [promotions_services.py:211-226](file://backend/apps/promotions/services.py#L211-L226)
- [promotions_services.py:263-268](file://backend/apps/promotions/services.py#L263-L268)
- [promotions_services.py:385-439](file://backend/apps/promotions/services.py#L385-L439)

### Order Lifecycle Integration with Promotions
Promotion redemption is automatically managed during order lifecycle transitions:

**DRAFT to AWAITING_PAYMENT/PENDING_REVIEW:**
- Automatically calls `mark_order_promotion_redeemed()` to finalize promotion reservations
- Converts reserved budget amounts to redeemed status
- Records promotion events for analytics

**Terminal State Changes (CANCELLED/REJECTED):**
- Automatically calls `release_order_promotion()` to release held budgets
- Records release reasons for audit trail
- Updates promotion event logs

**Budget Management:**
- Active redemptions sum `reserved_budget_amount` for budget validation
- Budget exhaustion prevents new promotion applications
- Released budgets become available for other orders

**Section sources**
- [lifecycle.py:202-210](file://backend/apps/orders/services/lifecycle.py#L202-L210)
- [promotions_services.py:450-489](file://backend/apps/promotions/services.py#L450-L489)
- [promotions_models.py:170-174](file://backend/apps/promotions/models.py#L170-174)

### Promotion Validation and Error Handling
Enhanced validation ensures promotion integrity throughout the order lifecycle:

**Validation Rules:**
- Minimum quantity requirements for B1T1 promotions
- Product eligibility checks for specific catalogue items
- Category restrictions for targeted promotions
- Email verification requirements for certain offers
- Per-customer and per-code redemption limits

**Error Codes:**
- `quantity_not_eligible`: Insufficient quantity for B1T1 threshold
- `budget_exhausted`: Promotional budget fully utilized
- `product_not_eligible`: Product doesn't match promotion criteria
- `code_exhausted`: Promotion code redemption limit reached
- `already_redeemed`: Customer exceeded per-customer limit

**Section sources**
- [promotions_services.py:173-284](file://backend/apps/promotions/services.py#L173-L284)
- [promotions_models.py:81-98](file://backend/apps/promotions/models.py#L81-L98)

## B1T1 Quantity Resolution

### Helper Functions for Quantity Calculations
The system provides specialized helper functions for Buy 1 Take 1 quantity resolution during quote and order creation:

**Core Methods:**
- `b1t1_earned_free_units(paid_quantity)`: Calculates extra pieces earned for buying paid_quantity pieces
- `b1t1_delivered_quantity(paid_quantity, max_quantity=None)`: Returns total pieces the shop must produce
- `b1t1_free_units(quantity)`: Returns free pieces inside a delivered basket

**Integration Points:**
- Quote response generation includes paid/bonus/delivered quantity breakdown
- Order creation workflow applies B1T1 calculations during price computation
- Repricing service handles quantity recalculation when delivered quantity differs from paid quantity

```mermaid
flowchart TD
Paid["Paid Quantity"] --> Earned["b1t1_earned_free_units()"]
Earned --> Bonus["Bonus Quantity"]
Bonus --> Delivered["b1t1_delivered_quantity()"]
Delivered --> Total["Total Delivered"]
Total --> Quote["Quote Response"]
Quote --> Breakdown["Quote Breakdown"]
Breakdown --> UI["Frontend Display"]
```

**Diagram sources**
- [promotions_models.py:114-155](file://backend/apps/promotions/models.py#L114-L155)
- [views.py:97-110](file://backend/apps/orders/views.py#L97-L110)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)

### Quote Response Enhancement
The `_b1t1_quantities` function enhances quote responses with detailed quantity information:

**Functionality:**
- Calculates bonus quantity as difference between delivered and paid quantities
- Adds paid_quantity, bonus_quantity, and delivered_quantity to payload when bonus exists
- Provides clear explanation of "you pay for X, we print Y" relationship
- Prevents frontend from redoing promotion mathematics

**Response Structure:**
```python
{
    "paid_quantity": int,      # Pieces customer pays for
    "bonus_quantity": int,     # Free pieces earned
    "delivered_quantity": int  # Total pieces printed
}
```

**Section sources**
- [views.py:97-110](file://backend/apps/orders/views.py#L97-L110)
- [promotions_models.py:114-155](file://backend/apps/promotions/models.py#L114-L155)

### Quote Recalculation Integration
The repricing service integrates B1T1 quantity resolution during quote recalculation:

**Recalculation Process:**
- `recalculate_locked_quote()` validates that subtotal hasn't changed
- Applies snapshotted promotions to maintain historical accuracy
- Updates quote_breakdown with promotion lines including B1T1 details
- Preserves original pricing while updating display information

**Safety Mechanisms:**
- Refuses to persist changed paid subtotals
- Raises PricingLocked when price changes would affect paid orders
- Maintains quote stability for historical accuracy
- Integrates with existing promotion snapshot system

**Section sources**
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)
- [promotions_services.py:492-502](file://backend/apps/promotions/services.py#L492-L502)

## Dependency Analysis
The lifecycle depends on:
- Order model for status values and timestamps.
- OrderStatusHistory for audit trail.
- Activity logging for operational context.
- Notification service for durable email delivery.
- **Updated** Promotion services for redemption management and budget tracking.
- **Updated** Repricing service for quote recalculation and B1T1 integration.
- Printing services indirectly through views that call submit/resubmit functions.

```mermaid
graph LR
Models["Order + OrderStatusHistory"]
Lifecycle["transition_order()"]
Notif["notify_status_change()"]
Views["Admin/Customer Views"]
PrintSvc["Printing Services"]
PromoSvc["Promotion Services"]
PromoModels["Promotion Models"]
Reprice["Repricing Service"]
Views --> Lifecycle
Lifecycle --> Models
Lifecycle --> Notif
Lifecycle --> PromoSvc
Lifecycle --> Reprice
PromoSvc --> PromoModels
Reprice --> PromoSvc
Views --> PrintSvc
```

**Diagram sources**
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [promotions_services.py:450-489](file://backend/apps/promotions/services.py#L450-L489)
- [promotions_models.py:198-227](file://backend/apps/promotions/models.py#L198-L227)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)
- [views.py:1400-1548](file://backend/apps/orders/views.py#L1400-1548)

**Section sources**
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [notifications.py:60-95](file://backend/apps/orders/services/notifications.py#L60-L95)
- [promotions_services.py:450-489](file://backend/apps/promotions/services.py#L450-L489)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)
- [views.py:1400-1548](file://backend/apps/orders/views.py#L1400-1548)

## Performance Considerations
- Use select_for_update to avoid contention on concurrent transitions.
- Keep transition logic minimal and deterministic to reduce lock hold time.
- Prefer asynchronous file processing where enabled to avoid blocking transitions.
- Deduplicate notifications to prevent redundant mail operations.
- Indexes on status and user help query performance for listing and filtering.
- **Updated** Promotion budget queries use aggregated sums for efficient budget validation.
- **Updated** B1T1 quantity calculations are optimized with integer arithmetic.
- **Updated** Quote recalculation avoids unnecessary database writes when prices unchanged.

## Troubleshooting Guide
Common issues and resolutions:
- Invalid transition: Ensure the requested target is allowed from the current status.
- Terminal order: Reopen the order as a shop admin before attempting changes.
- Balance due: Record remaining payment before completing.
- Print jobs incomplete: Wait for all jobs in the current run to complete before marking ready or completing.
- Catalogue layout required: Ensure every catalogue file has replaced_by_admin and final_file for in-house completion.
- Reprint failures: The order falls back to ON_HOLD; review logs and retry after fixing file/print issues.
- **Updated** Promotion budget exhausted: Check promotional budget limits and adjust `budget_amount` configuration.
- **Updated** B1T1 quantity not eligible: Ensure order quantity meets minimum threshold (threshold × 2).
- **Updated** Promotion redemption conflicts: Verify per-customer limits and code redemption counts.
- **Updated** Quote recalculation errors: Check if pricing is locked or if subtotal has changed unexpectedly.
- **Updated** B1T1 quantity display issues: Verify paid_quantity, bonus_quantity, and delivered_quantity are properly calculated.

**Section sources**
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [views.py:1447-1548](file://backend/apps/orders/views.py#L1447-L1548)
- [promotions_services.py:211-226](file://backend/apps/promotions/services.py#L211-L226)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)

## Conclusion
The order lifecycle system enforces a robust, auditable, and secure workflow from DRAFT to COMPLETED. Centralized validation, row-level locking, and comprehensive audit trails ensure consistency. Notifications provide reliable customer communication, while role-based controls and structured error handling protect against misuse and concurrency issues. The system now seamlessly integrates Buy 1 Take 1 promotions with proper validation, budget tracking, and automatic redemption management throughout the order lifecycle. Enhanced B1T1 quantity resolution provides precise paid/bonus/delivered quantity calculations during quote and order creation, with improved quote recalculation when delivered quantity differs from paid quantity. The documented workflows illustrate how approval, revision, completion, and promotion redemption proceed safely within the system's constraints.