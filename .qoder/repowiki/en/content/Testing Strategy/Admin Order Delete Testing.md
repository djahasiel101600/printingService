# Admin Order Delete Testing

<cite>
**Referenced Files in This Document**
- [test_admin_delete.py](file://backend/apps/orders/test_admin_delete.py)
- [views.py](file://backend/apps/orders/views.py)
- [models.py](file://backend/apps/orders/models.py)
- [AdminOrderDetailPage.tsx](file://frontend/src/pages/AdminOrderDetailPage.tsx)
- [admin-order-delete.test.tsx](file://frontend/src/test/admin-order-delete.test.tsx)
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
This document explains how admin order deletion is tested across the backend and frontend. The feature performs a soft delete, requires an explicit reason, enforces shop-admin-only access, and blocks deletion when financial or printer-state conditions are unresolved. Tests verify both server-side guards and the user interface contract that collects reasons, supports override reasons for refund scenarios, and hides the control from approvers.

## Project Structure
The testing surface spans two layers:

- Backend tests validate permissions, required fields, evidence retention, refund handling, print-job blocking, and role restrictions.
- Frontend tests assert dialog behavior, body shape, error display, retry flow with override reasons, and visibility based on user role.

```mermaid
graph TB
subgraph "Frontend"
A["AdminOrderDetailPage.tsx"]
B["admin-order-delete.test.tsx"]
end
subgraph "Backend"
C["views.py<br/>AdminOrderDeleteView.delete()"]
D["models.py<br/>Order + managers"]
E["test_admin_delete.py"]
end
B --> A
A --> C
C --> D
E --> C
E --> D
```

**Diagram sources**
- [AdminOrderDetailPage.tsx:233-268](file://frontend/src/pages/AdminOrderDetailPage.tsx#L233-L268)
- [admin-order-delete.test.tsx:1-217](file://frontend/src/test/admin-order-delete.test.tsx#L1-L217)
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)
- [models.py:17-31](file://backend/apps/orders/models.py#L17-L31)
- [test_admin_delete.py:1-193](file://backend/apps/orders/test_admin_delete.py#L1-L193)

**Section sources**
- [AdminOrderDetailPage.tsx:233-268](file://frontend/src/pages/AdminOrderDetailPage.tsx#L233-L268)
- [admin-order-delete.test.tsx:1-217](file://frontend/src/test/admin-order-delete.test.tsx#L1-L217)
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)
- [models.py:17-31](file://backend/apps/orders/models.py#L17-L31)
- [test_admin_delete.py:1-193](file://backend/apps/orders/test_admin_delete.py#L1-L193)

## Core Components
- Admin order delete endpoint: validates role, requires a reason, delegates to a service that performs soft deletion while retaining evidence and enforcing financial/printer guards.
- Order model: provides active vs all-object managers and stores deletion metadata such as `deleted_at`, `deleted_by`, and `deletion_reason`.
- Frontend delete dialog: collects a mandatory reason, optionally an override reason, sends a JSON body, handles block codes, and navigates away on success.
- Test suites: backend tests cover permission, validation, refund lifecycle, print job state, and evidence retention; frontend tests cover dialog UX, API contract, error flows, and role-based visibility.

**Section sources**
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)
- [models.py:17-31](file://backend/apps/orders/models.py#L17-L31)
- [models.py:115-121](file://backend/apps/orders/models.py#L115-L121)
- [AdminOrderDetailPage.tsx:233-268](file://frontend/src/pages/AdminOrderDetailPage.tsx#L233-L268)
- [test_admin_delete.py:102-193](file://backend/apps/orders/test_admin_delete.py#L102-L193)
- [admin-order-delete.test.tsx:88-217](file://frontend/src/test/admin-order-delete.test.tsx#L88-L217)

## Architecture Overview
The delete flow connects UI input to server-side guards and audit trails.

```mermaid
sequenceDiagram
participant Admin as "Admin User"
participant UI as "AdminOrderDetailPage.tsx"
participant API as "views.py<br/>AdminOrderDeleteView"
participant Service as "soft_delete_order()"
participant DB as "models.py<br/>Order + related"
Admin->>UI : Click "Delete order"
UI->>UI : Validate reason field
Admin->>UI : Enter reason (and optional override)
UI->>API : DELETE /api/admin/orders/{id}/ {reason, override_reason?}
API->>API : Check shop admin role
API->>API : Require non-empty reason
API->>Service : Call soft_delete_order(order, actor, reason, override_reason)
Service->>DB : Check refunds/print jobs
alt Refund unresolved
Service-->>API : DeletionBlocked(refund_unresolved)
API-->>UI : 409 {code : "refund_unresolved", detail}
UI->>UI : Show inline alert + override field
Admin->>UI : Provide override reason
UI->>API : Resubmit with override_reason
Service->>DB : Proceed after override
else Print job in flight
Service-->>API : DeletionBlocked(print_job_in_flight)
API-->>UI : 409 {code : "print_job_in_flight", detail}
UI->>UI : Keep dialog open without override
else Success
Service->>DB : Soft delete + retain files/history/payment
API-->>UI : 204 No Content
UI->>UI : Toast success + navigate away
end
```

**Diagram sources**
- [AdminOrderDetailPage.tsx:233-268](file://frontend/src/pages/AdminOrderDetailPage.tsx#L233-L268)
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)
- [models.py:17-31](file://backend/apps/orders/models.py#L17-L31)

## Detailed Component Analysis

### Backend Admin Order Delete Endpoint
The endpoint enforces:
- Shop-admin-only access.
- Mandatory deletion reason.
- Financial and printer-state guards via the deletion service.
- Structured error responses with `detail` and `code`.
- Audit logging for every failure path.

```mermaid
flowchart TD
Start(["DELETE /api/admin/orders/{pk}/"]) --> Auth["Check request.user.is_shop_admin"]
Auth --> |No| Deny["403 admin_required"]
Auth --> |Yes| Reason["Read & strip 'reason'"]
Reason --> |Empty| MissingReason["400 deletion_reason_required"]
Reason --> |Present| CallService["Call soft_delete_order(...)"]
CallService --> Guard{"Guard result"}
Guard --> |DeletionBlocked| Block["409 {code,detail}"]
Guard --> |ValueError| Reject["400 deletion_rejected"]
Guard --> |Success| Done["204 No Content"]
```

**Diagram sources**
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)

**Section sources**
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)

### Order Model and Managers
Soft deletion relies on:
- An active manager that excludes rows with `deleted_at`.
- An `all_objects` manager for full access used by tests and internal logic.
- Fields storing deletion timestamp, actor, and reason.

```mermaid
classDiagram
class Order {
+tracking_id
+status
+deleted_at
+deleted_by
+deletion_reason
+files_purged_at
}
class OrderManager {
+get_queryset()
}
class OrderQuerySet {
+active()
}
OrderManager --> Order : "filters deleted_at"
OrderQuerySet --> Order : "active filter"
```

**Diagram sources**
- [models.py:17-31](file://backend/apps/orders/models.py#L17-L31)
- [models.py:115-121](file://backend/apps/orders/models.py#L115-L121)

**Section sources**
- [models.py:17-31](file://backend/apps/orders/models.py#L17-L31)
- [models.py:115-121](file://backend/apps/orders/models.py#L115-L121)

### Frontend Delete Dialog and Mutation
The page implements:
- A confirmation dialog requiring a reason before submission.
- A mutation that posts `{reason}` and conditionally `{override_reason}`.
- Inline handling of `refund_unresolved` and `print_job_in_flight` codes.
- Navigation away on success and toast errors for other failures.
- Visibility restricted to shop admins.

```mermaid
sequenceDiagram
participant User as "Shop Admin"
participant Page as "AdminOrderDetailPage.tsx"
participant Api as "api.delete(...)"
participant Server as "views.py"
User->>Page : Open delete dialog
Page->>User : Render reason field (required)
User->>Page : Type reason (+ override if shown)
Page->>Api : POST {reason, override_reason?}
Api->>Server : DELETE /admin/orders/{id}/
Server-->>Api : 204 | 409 {code,detail} | 400
Api-->>Page : status or error
alt 204
Page->>Page : Invalidate queries + navigate
else 409 refund_unresolved
Page->>User : Show alert + override field
else 409 print_job_in_flight
Page->>User : Show alert, keep dialog open
else other error
Page->>User : Show toast error
end
```

**Diagram sources**
- [AdminOrderDetailPage.tsx:233-268](file://frontend/src/pages/AdminOrderDetailPage.tsx#L233-L268)
- [AdminOrderDetailPage.tsx:933-1012](file://frontend/src/pages/AdminOrderDetailPage.tsx#L933-L1012)
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)

**Section sources**
- [AdminOrderDetailPage.tsx:233-268](file://frontend/src/pages/AdminOrderDetailPage.tsx#L233-L268)
- [AdminOrderDetailPage.tsx:933-1012](file://frontend/src/pages/AdminOrderDetailPage.tsx#L933-L1012)

### Backend Test Coverage
Tests create orders, simulate payments, and exercise:
- Successful soft deletion with evidence retention.
- Rejection when no reason is provided.
- Refund resolution requirement and override support.
- Approver and anonymous rejection.
- Blocking due to in-flight print jobs and recovery after completion.

```mermaid
flowchart TD
TStart(["Test Suite Entry"]) --> CreateOrder["Create order + upload file"]
CreateOrder --> Pay{"Paid?"}
Pay --> |No| DeleteNormal["DELETE with reason"]
Pay --> |Yes| RefundCheck["Check refund state"]
RefundCheck --> Unresolved{"Unresolved?"}
Unresolved --> |Yes| Override["Try DELETE with override_reason"]
Unresolved --> |No| DeleteAfterRefund["DELETE succeeds"]
DeleteNormal --> AssertEvidence["Assert soft delete + retained files/history/storage"]
Override --> AssertOverride["Assert 204 + refund status preserved"]
DeleteAfterRefund --> AssertEvidence
CreateOrder --> RoleChecks["Approver/anonymous checks"]
CreateOrder --> JobChecks["In-flight print job check"]
RoleChecks --> Assert403or401["Assert 403/401"]
JobChecks --> Assert409["Assert 409 until job completes"]
```

**Diagram sources**
- [test_admin_delete.py:102-193](file://backend/apps/orders/test_admin_delete.py#L102-L193)

**Section sources**
- [test_admin_delete.py:102-193](file://backend/apps/orders/test_admin_delete.py#L102-L193)

### Frontend Test Coverage
Tests mock API calls and assert:
- Button disabled until reason is entered.
- Correct DELETE body shape.
- Success navigation and toast.
- Override flow for `refund_unresolved`.
- No override field for `print_job_in_flight`.
- Generic errors displayed as toasts.
- Control hidden for approvers.

```mermaid
flowchart TD
FStart(["Render AdminOrderDetailPage"]) --> OpenDialog["Open delete dialog"]
OpenDialog --> EmptyReason{"Reason empty?"}
EmptyReason --> |Yes| DisableConfirm["Disable confirm button"]
EmptyReason --> |No| Submit["Submit DELETE"]
Submit --> Response{"Response code"}
Response --> |204| Navigate["Navigate away + toast"]
Response --> |409 refund_unresolved| ShowOverride["Show override field"]
Response --> |409 print_job_in_flight| KeepDialog["Keep dialog, no override"]
Response --> |other| ToastError["Toast error"]
ShowOverride --> Resubmit["Resubmit with override_reason"]
Resubmit --> Navigate
```

**Diagram sources**
- [admin-order-delete.test.tsx:88-217](file://frontend/src/test/admin-order-delete.test.tsx#L88-L217)

**Section sources**
- [admin-order-delete.test.tsx:88-217](file://frontend/src/test/admin-order-delete.test.tsx#L88-L217)

## Dependency Analysis
Key dependencies and relationships:

- Views depend on models for order retrieval and on services for deletion logic.
- Models expose managers that enforce soft-deletion semantics.
- Frontend depends on API contracts for body shape and error codes.
- Tests depend on fixtures, simulated payments, and storage assertions.

```mermaid
graph LR
V["views.py<br/>AdminOrderDeleteView"] --> M["models.py<br/>Order + managers"]
V --> S["services.soft_delete_order()"]
F["AdminOrderDetailPage.tsx"] --> V
FT["admin-order-delete.test.tsx"] --> F
BT["test_admin_delete.py"] --> V
BT --> M
```

**Diagram sources**
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)
- [models.py:17-31](file://backend/apps/orders/models.py#L17-L31)
- [AdminOrderDetailPage.tsx:233-268](file://frontend/src/pages/AdminOrderDetailPage.tsx#L233-L268)
- [admin-order-delete.test.tsx:1-217](file://frontend/src/test/admin-order-delete.test.tsx#L1-L217)
- [test_admin_delete.py:1-193](file://backend/apps/orders/test_admin_delete.py#L1-L193)

**Section sources**
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)
- [models.py:17-31](file://backend/apps/orders/models.py#L17-L31)
- [AdminOrderDetailPage.tsx:233-268](file://frontend/src/pages/AdminOrderDetailPage.tsx#L233-L268)
- [admin-order-delete.test.tsx:1-217](file://frontend/src/test/admin-order-delete.test.tsx#L1-L217)
- [test_admin_delete.py:1-193](file://backend/apps/orders/test_admin_delete.py#L1-L193)

## Performance Considerations
- The delete operation is guarded by database-level checks for refunds and print jobs; these should be indexed where applicable to avoid slow scans on large datasets.
- Evidence retention means files and history remain intact; ensure storage cleanup policies do not interfere with retained artifacts.
- Frontend avoids unnecessary retries by disabling the submit button until a reason is present and by showing inline alerts for recoverable blocks.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:

- 400 missing reason: Ensure the UI always includes a trimmed reason in the DELETE body.
- 403 admin required: Confirm the authenticated user has shop-admin privileges.
- 409 refund_unresolved: Complete the refund first or provide an override reason through the UI’s override field.
- 409 print_job_in_flight: Wait for print jobs to complete; the UI will not offer an override.
- Generic errors: Displayed as toasts; inspect the error message returned by the API.

**Section sources**
- [views.py:1026-1086](file://backend/apps/orders/views.py#L1026-L1086)
- [AdminOrderDetailPage.tsx:233-268](file://frontend/src/pages/AdminOrderDetailPage.tsx#L233-L268)
- [admin-order-delete.test.tsx:131-199](file://frontend/src/test/admin-order-delete.test.tsx#L131-L199)
- [test_admin_delete.py:117-193](file://backend/apps/orders/test_admin_delete.py#L117-L193)

## Conclusion
Admin order deletion is protected by strict permissions, mandatory reasoning, and financial/printer-state guards. Backend tests validate the full lifecycle including evidence retention and override handling, while frontend tests ensure the dialog enforces the API contract and guides admins through recoverable errors. Together, they provide confidence that deletions are safe, auditable, and user-friendly.

[No sources needed since this section summarizes without analyzing specific files]