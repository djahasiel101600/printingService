# Admin Order Management

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/orders/views.py)
- [urls.py](file://backend/apps/orders/urls.py)
- [models.py](file://backend/apps/orders/models.py)
- [test_staff_management.py](file://backend/apps/accounts/test_staff_management.py)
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
This document describes the administrative order management endpoints for a printing service. It covers admin-only views and workflows for:
- Listing orders
- Viewing order details
- Performing lifecycle actions (approve, reject, request revision, hold, resolve hold, ready, complete, cancel, reopen, record payment, reprint)
- Financial adjustments
- Internal notes
- Product configuration for catalogue orders
- File management (page selection, color overrides, replacing unprintable files)
- Resubmitting failed print jobs

It also explains permissions, audit logging, error handling, and example admin workflows.

## Project Structure
The admin order management functionality is implemented as Django REST Framework APIViews under the orders application. URL routing maps clean paths to view classes that enforce role-based access and orchestrate business logic.

```mermaid
graph TB
subgraph "Orders App"
A["AdminOrderListView<br/>List orders"]
B["AdminOrderDetailView<br/>Read / soft-delete"]
C["AdminOrderActionView<br/>Lifecycle actions"]
D["AdminOrderFinancialAdjustmentView<br/>Price adjustment"]
E["AdminOrderNotesView<br/>Internal notes"]
F["AdminOrderProductView<br/>Catalogue quantity"]
G["AdminOrderSpecView<br/>Print spec edit"]
H["AdminOrderFileColorView<br/>Page color override"]
I["AdminOrderFilePagesView<br/>Page selection"]
J["AdminOrderFileReplaceView<br/>Replace file"]
K["AdminResubmitView<br/>Resubmit jobs"]
end
R["URL Router<br/>urls.py"]
M["Order Model<br/>lifecycle + snapshots"]
R --> A
R --> B
R --> C
R --> D
R --> E
R --> F
R --> G
R --> H
R --> I
R --> J
R --> K
A --> M
B --> M
C --> M
D --> M
E --> M
F --> M
G --> M
H --> M
I --> M
J --> M
K --> M
```

**Diagram sources**
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)
- [views.py:833-860](file://backend/apps/orders/views.py#L833-L860)
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)

**Section sources**
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)

## Core Components
- Admin order list: paginated, filterable by status, searchable by tracking ID, guest name, or user fields.
- Admin order detail: reads full order data; syncs printer state before display; supports soft delete by shop admins only.
- Admin action endpoint: central hub for all lifecycle transitions with strict permission checks, allowed-state validation, and comprehensive audit logging.
- Financial adjustment: audited subtotal correction requiring shop admin privileges.
- Notes: internal, non-client-visible notes update with audit trail.
- Product configuration: adjusts unpaid catalogue order quantity and re-quotes.
- Print specification: edits per-file or order-wide print parameters and rebuilds artifacts.
- File color override: sets page-level color mode overrides and optionally reruns analysis.
- Page selection: chooses which pages to print, generates final artifact, and re-quotes based on selected pages.
- File replacement: swaps an unprintable upload for a printable PDF/image while preserving audit history.
- Resubmit: retries specific failed/canceled print jobs without reprinting successful segments.

**Section sources**
- [views.py:833-860](file://backend/apps/orders/views.py#L833-L860)
- [views.py:925-976](file://backend/apps/orders/views.py#L925-L976)
- [views.py:978-1321](file://backend/apps/orders/views.py#L978-L1321)
- [views.py:1843-1919](file://backend/apps/orders/views.py#L1843-L1919)
- [views.py:1922-2000](file://backend/apps/orders/views.py#L1922-L2000)
- [views.py:2003-2087](file://backend/apps/orders/views.py#L2003-L2087)
- [views.py:2090-2123](file://backend/apps/orders/views.py#L2090-L2123)
- [views.py:2126-2217](file://backend/apps/orders/views.py#L2126-L2217)
- [views.py:2220-2381](file://backend/apps/orders/views.py#L2220-L2381)
- [views.py:2384-2399](file://backend/apps/orders/views.py#L2384-L2399)

## Architecture Overview
The admin workflow follows a consistent pattern:
1. Client calls an admin endpoint.
2. DRF enforces authentication and shop staff/admin roles.
3. View validates inputs and current order state.
4. Business services transition order state, compute quotes, interact with printers, and write audit logs.
5. Response includes updated order data and outcome metadata.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant Router as "Django URLs"
participant View as "AdminOrderActionView"
participant Lifecycle as "transition_order()"
participant Printer as "submit_order_to_printer()"
participant Audit as "log_activity()"
Admin->>Router : POST /api/admin/orders/{pk}/actions/approve/
Router->>View : Dispatch post(pk, action="approve")
View->>View : Validate permissions & allowed states
View->>Lifecycle : Transition to approved_queued
Lifecycle-->>View : Updated order
View->>Printer : Submit order to printer
alt Submission succeeds
Printer-->>View : Jobs created/executed
View->>Audit : Log success with job counts
View-->>Admin : 200 OK + order
else Submission fails
Printer-->>View : Exception
View->>Lifecycle : Move to on_hold
View->>Audit : Log failure with error_code
View-->>Admin : 502 + error_code
end
```

**Diagram sources**
- [views.py:978-1321](file://backend/apps/orders/views.py#L978-L1321)

## Detailed Component Analysis

### Admin Order List
- Endpoint: GET /api/admin/orders/
- Permissions: authenticated shop staff
- Features:
  - Filter by status query parameter
  - Search across tracking ID, guest name, user email/name, guest contact value
  - Paginated response using shared pagination helper

```mermaid
flowchart TD
Start(["GET /admin/orders/"]) --> Auth["Check IsAuthenticated + IsShopStaff"]
Auth --> BuildQuery["Build base queryset"]
BuildQuery --> StatusFilter{"status param?"}
StatusFilter --> |Yes| ApplyStatus["Filter by status"]
StatusFilter --> |No| SearchCheck
ApplyStatus --> SearchCheck{"search param?"}
SearchCheck --> |Yes| ApplySearch["Apply multi-field search"]
SearchCheck --> |No| OrderBy
ApplySearch --> OrderBy["Order by created_at desc"]
OrderBy --> Paginate["paginate() with AdminOrderListSerializer"]
Paginate --> End(["Return results"])
```

**Diagram sources**
- [views.py:833-851](file://backend/apps/orders/views.py#L833-L851)

**Section sources**
- [views.py:833-851](file://backend/apps/orders/views.py#L833-L851)

### Admin Order Detail
- Endpoints:
  - GET /api/admin/orders/{pk}/
  - DELETE /api/admin/orders/{pk}/
- Permissions:
  - Read: authenticated shop staff
  - Delete: shop admin only
- Behavior:
  - Reads full order via serializer
  - Syncs printer state before read
  - Soft-deletes order with required reason; logs detailed audit entries; returns 204 on success

**Section sources**
- [views.py:854-922](file://backend/apps/orders/views.py#L854-L922)

### Admin Actions (Approve, Reject, Request Revision, Hold, Resolve Hold, Ready, Complete, Cancel, Reopen, Record Payment, Reprint)
- Endpoint: POST /api/admin/orders/{pk}/actions/{action}/
- Permissions:
  - General actions: authenticated shop staff
  - Money-side and destructive actions (cancel, record_payment, complete_in_house): shop admin only
- Allowed transitions are explicitly defined per action and current order status.
- Key behaviors:
  - Approve:
    - Validates files are printable
    - Transitions to approved_queued
    - Submits to printer; if submission fails, moves to on_hold and logs failure
  - Reject/Cancel:
    - Transitions to rejected or cancelled
    - Requests refunds where applicable
    - Cancels pending print jobs
  - Request Revision:
    - Requires note; stores revision_note and transitions to revision_requested
  - Hold/Resolve Hold:
    - Moves between printing/approved_queued and on_hold; resolves by syncing printer state
  - Ready/Complete:
    - Marks printed_ready or completed
  - Reopen:
    - Requires reason; reopens terminal orders
  - Record Payment:
    - Records manual payment against outstanding balance
  - Reprint:
    - Supports exact resubmission of selected failed/canceled jobs or full reprint
    - Increments reprint_count; preserves prior job outcomes
    - Handles partial failures and moves to on_hold when needed

```mermaid
flowchart TD
A["POST /admin/orders/{pk}/actions/{action}/"] --> P["Validate action & permissions"]
P --> S["Validate current status allows action"]
S --> V["Validate prerequisites (files processing, catalogue layout, reasons)"]
V --> T["Transition order state"]
T --> O{"Action type?"}
O --> |approve| PR["Submit to printer"]
O --> |reject| RF["Request refund + cancel jobs"]
O --> |request_revision| RN["Store revision_note + transition"]
O --> |hold| H["Transition to on_hold"]
O --> |resolve_hold| RH["Transition back to approved_queued + sync"]
O --> |ready| RD["Transition to printed_ready"]
O --> |complete| CM["Transition to completed"]
O --> |reopen| RP["Reopen terminal order"]
O --> |record_payment| PM["Record manual payment"]
O --> |reprint| RT["Reprint: select jobs/files + submit"]
PR --> L["Log activity with outcome & changes"]
RF --> L
RN --> L
H --> L
RH --> L
RD --> L
CM --> L
RP --> L
PM --> L
RT --> L
L --> R["Return updated order"]
```

**Diagram sources**
- [views.py:978-1321](file://backend/apps/orders/views.py#L978-L1321)
- [views.py:1323-1548](file://backend/apps/orders/views.py#L1323-L1548)

**Section sources**
- [views.py:978-1321](file://backend/apps/orders/views.py#L978-L1321)
- [views.py:1323-1548](file://backend/apps/orders/views.py#L1323-L1548)

### Financial Adjustments
- Endpoint: POST /api/admin/orders/{pk}/adjustments/
- Permissions: shop admin
- Purpose: Audited subtotal correction after payment, supporting cash collection flags.
- Validation and rejection codes are logged with before/after snapshots.

**Section sources**
- [views.py:925-976](file://backend/apps/orders/views.py#L925-L976)

### Notes
- Endpoint: PATCH /api/admin/orders/{pk}/notes/
- Permissions: shop staff
- Purpose: Save internal notes not visible to clients; fully audited.

**Section sources**
- [views.py:2090-2123](file://backend/apps/orders/views.py#L2090-L2123)

### Product Configuration (Catalogue Orders)
- Endpoint: PATCH /api/admin/orders/{pk}/product/
- Permissions: shop admin
- Purpose: Adjust product quantity for unpaid catalogue orders; re-quotes and updates related files’ prepared artifacts.

**Section sources**
- [views.py:2003-2087](file://backend/apps/orders/views.py#L2003-L2087)

### Print Specification Editing
- Endpoint: PATCH /api/admin/orders/{order_pk}/specs/{spec_pk}/
- Permissions: shop admin
- Purpose: Edit per-file or order-wide print parameters; rebuild print artifacts and recalculate quote when pricing is locked.

**Section sources**
- [views.py:1843-1919](file://backend/apps/orders/views.py#L1843-L1919)

### File Color Overrides
- Endpoint: PATCH /api/admin/orders/{order_pk}/files/{file_pk}/color/
- Permissions: shop admin
- Purpose: Override detected page modes or rerun color analysis; reprice accordingly.

**Section sources**
- [views.py:1922-2000](file://backend/apps/orders/views.py#L1922-L2000)

### Page Selection
- Endpoint: PATCH /api/admin/orders/{order_pk}/files/{file_pk}/pages/
- Permissions: shop admin
- Purpose: Choose which pages to print; generate final artifact; reprice based on selected pages; return print area label.

**Section sources**
- [views.py:2126-2217](file://backend/apps/orders/views.py#L2126-L2217)

### File Replacement
- Endpoint: POST /api/admin/orders/{order_pk}/files/{file_pk}/replace/
- Permissions: shop admin
- Purpose: Replace unprintable uploads with printable PDF/image; preserve original for audit; mark replaced_by_admin; rebuild artifacts and adjust quote safely.

**Section sources**
- [views.py:2220-2381](file://backend/apps/orders/views.py#L2220-L2381)

### Admin Resubmit (Selective Job Retry)
- Endpoint: POST /api/admin/orders/{pk}/resubmit/
- Permissions: shop staff
- Purpose: Retry selected failed/canceled jobs without reprinting successful segments; delegates to reprint logic with targeted job IDs.

**Section sources**
- [views.py:2384-2399](file://backend/apps/orders/views.py#L2384-L2399)

### Example Admin Workflows

#### Approve and Release to Printer
- Prerequisites:
  - Order in pending_review
  - All files processed and printable
- Steps:
  - Call approve action
  - System transitions to approved_queued and submits to printer
  - On success: log success with job counts
  - On failure: move to on_hold and log failure with error code

```mermaid
sequenceDiagram
participant Admin as "Admin"
participant API as "Actions Endpoint"
participant Order as "Order"
participant Printer as "Printer Service"
Admin->>API : POST actions/approve
API->>Order : Validate & transition to approved_queued
API->>Printer : submit_order_to_printer(order)
alt Success
Printer-->>API : Jobs created/executed
API-->>Admin : 200 + updated order
else Failure
Printer-->>API : Exception
API->>Order : Move to on_hold
API-->>Admin : 502 + error_code
end
```

**Diagram sources**
- [views.py:1098-1203](file://backend/apps/orders/views.py#L1098-L1203)

#### Request Revision
- Prerequisites:
  - Order in pending_review
- Steps:
  - Provide a note explaining required changes
  - System stores revision_note and transitions to revision_requested
  - Customer can later resubmit revised files

**Section sources**
- [views.py:1233-1248](file://backend/apps/orders/views.py#L1233-L1248)

#### Reprint After Partial Failure
- Prerequisites:
  - Order in approved_queued/printing/on_hold/printed_ready/print_cancelled
  - Files processed and printable
- Steps:
  - Optionally select failed job IDs for exact resubmission
  - Increment reprint_count and transition to approved_queued
  - Submit to printer; handle partial failures and move to on_hold if necessary
  - Log detailed outcome including attempted/executed/queued/failed counts

**Section sources**
- [views.py:1323-1548](file://backend/apps/orders/views.py#L1323-L1548)

### Permission Requirements Summary
- Shop Staff:
  - List orders
  - Read order detail
  - Perform review-oriented actions (approve, request_revision, hold, resolve_hold, ready, complete)
  - Resubmit print jobs
- Shop Admin:
  - Delete orders (soft delete with reason)
  - Financial adjustments
  - Catalogue product quantity changes
  - Print specification edits
  - File color overrides
  - Page selection
  - File replacement
  - Cancel/reopen/record_payment actions

**Section sources**
- [views.py:833-860](file://backend/apps/orders/views.py#L833-L860)
- [views.py:925-976](file://backend/apps/orders/views.py#L925-L976)
- [views.py:978-1321](file://backend/apps/orders/views.py#L978-L1321)
- [views.py:1843-1919](file://backend/apps/orders/views.py#L1843-L1919)
- [views.py:1922-2000](file://backend/apps/orders/views.py#L1922-L2000)
- [views.py:2003-2087](file://backend/apps/orders/views.py#L2003-L2087)
- [views.py:2090-2123](file://backend/apps/orders/views.py#L2090-L2123)
- [views.py:2126-2217](file://backend/apps/orders/views.py#L2126-L2217)
- [views.py:2220-2381](file://backend/apps/orders/views.py#L2220-L2381)
- [views.py:2384-2399](file://backend/apps/orders/views.py#L2384-L2399)

### Audit Logging and State Snapshots
- Every admin action logs:
  - Actor, object type, object representation (tracking ID), object id
  - Before/after snapshots of relevant fields
  - Outcome (success, failure, partial_failure)
  - Error codes where applicable
- Snapshot helpers capture:
  - Order financial and lifecycle fields
  - File metadata such as type, page count, page selection, color overrides, and admin flags
  - Print specification fields

**Section sources**
- [views.py:171-208](file://backend/apps/orders/views.py#L171-L208)
- [views.py:1015-1036](file://backend/apps/orders/views.py#L1015-L1036)
- [views.py:1315-1321](file://backend/apps/orders/views.py#L1315-L1321)

### Data Models Relevant to Admin Workflows
- Order:
  - Status lifecycle choices include draft, awaiting_payment, pending_review, revision_requested, approved_queued, printing, on_hold, printed_ready, print_cancelled, rejected, cancelled, completed
  - Financial fields: subtotal, gross_subtotal, discount_total, amount_paid
  - Processing fields: processing_status, processing_error_code, processing_attempts, processing_completed_at, processing_key
  - Admin fields: admin_notes, revision_note, reprint_count, timestamps for approval/completion
- OrderFile:
  - Tracks original, edited, and final files; page selection; color analysis and overrides; versioning metadata
- PrintSpecification:
  - Per-file or order-wide print options mapped to Epson Connect parameters
- OrderStatusHistory:
  - Immutable record of status transitions with actor and note

**Section sources**
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)
- [models.py:516-531](file://backend/apps/orders/models.py#L516-L531)

## Dependency Analysis
- URL routing wires admin endpoints to view classes.
- Views depend on:
  - Shared serializers for admin responses
  - Pricing and quotation services
  - Printing services for submission and cancellation
  - Lifecycle services for state transitions
  - Activity logging for audit trails
  - Storage utilities for staged uploads and cleanup

```mermaid
graph LR
U["urls.py"] --> V1["AdminOrderListView"]
U --> V2["AdminOrderDetailView"]
U --> V3["AdminOrderActionView"]
U --> V4["AdminOrderFinancialAdjustmentView"]
U --> V5["AdminOrderNotesView"]
U --> V6["AdminOrderProductView"]
U --> V7["AdminOrderSpecView"]
U --> V8["AdminOrderFileColorView"]
U --> V9["AdminOrderFilePagesView"]
U --> V10["AdminOrderFileReplaceView"]
U --> V11["AdminResubmitView"]
V3 --> L["Lifecycle Services"]
V3 --> P["Pricing Services"]
V3 --> PR["Printing Services"]
V3 --> A["Activity Logging"]
V4 --> P
V6 --> P
V7 --> P
V8 --> P
V9 --> P
V10 --> P
```

**Diagram sources**
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)
- [views.py:978-1321](file://backend/apps/orders/views.py#L978-L1321)

**Section sources**
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)

## Performance Considerations
- Pagination reduces payload size for large order lists.
- Selective queries use select_related/prefetch_related to minimize N+1 queries.
- Async file processing can be enabled to avoid blocking requests during heavy transformations.
- Throttling protects public estimate and preview endpoints; admin endpoints rely on authentication and role checks.
- Avoid unnecessary repricing by validating prerequisites (e.g., waiting for file processing).

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and their indicators:
- Invalid action or transition:
  - Error code: invalid_transition
  - Cause: Action not allowed for current order status
- Missing deletion reason:
  - Error code: deletion_reason_required
  - Cause: Deleting an order requires a reason
- Files still processing:
  - Error code: files_processing
  - Cause: Approve/reprint/resubmit require all files to be ready
- Unprintable files:
  - Error code: files_not_printable
  - Cause: Non-PDF/image uploads must be converted or replaced
- Catalogue layout required:
  - Error code: catalogue_layout_required
  - Cause: In-house completion or approval requires shop-prepared layout
- Pricing locked:
  - Error code: pricing_locked
  - Cause: Paid orders cannot be silently repriced; use financial adjustment
- Printer submission failed:
  - Error code: printer_submission_failed
  - Cause: External printer integration error; order moved to on_hold
- No balance due:
  - Error code: no_balance_due
  - Cause: Recording payment on an already settled order

**Section sources**
- [views.py:862-922](file://backend/apps/orders/views.py#L862-L922)
- [views.py:1066-1090](file://backend/apps/orders/views.py#L1066-L1090)
- [views.py:1098-1203](file://backend/apps/orders/views.py#L1098-L1203)
- [views.py:1323-1548](file://backend/apps/orders/views.py#L1323-L1548)
- [views.py:2220-2381](file://backend/apps/orders/views.py#L2220-L2381)

## Conclusion
The admin order management system provides a robust, auditable, and permission-gated interface for managing print orders throughout their lifecycle. Administrators can review, adjust, and control every aspect of an order—from file preparation and pricing to release to the printer and final completion—while maintaining clear audit trails and safe error handling. The design separates concerns cleanly between routing, views, models, and services, enabling predictable behavior and extensibility.

[No sources needed since this section summarizes without analyzing specific files]