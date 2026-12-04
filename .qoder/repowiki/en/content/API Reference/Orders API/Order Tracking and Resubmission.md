# Order Tracking and Resubmission

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/orders/views.py)
- [models.py](file://backend/apps/orders/models.py)
- [urls.py](file://backend/apps/orders/urls.py)
- [tests.py](file://backend/apps/orders/tests.py)
- [TrackOrderPage.tsx](file://frontend/src/pages/TrackOrderPage.tsx)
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
This document explains the order tracking and resubmission capabilities of the printing service. It focuses on:
- The TrackOrderView endpoint for verifying guest credentials, establishing a scoped guest-order cookie, and returning real-time order status and progress history.
- The customer resubmission workflow that moves an order from revision_requested back to pending_review after revised files are uploaded.
- The admin resubmission workflow that retries failed or canceled print jobs without reprinting successful segments.

The goal is to help both developers and operators understand how tracking queries work, what responses they receive, and how resubmissions validate inputs and reset order state safely.

## Project Structure
The relevant endpoints live under the orders application and are exposed through Django REST Framework views. URL routing wires these views to public and admin paths.

```mermaid
graph TB
subgraph "Frontend"
FE["TrackOrderPage.tsx"]
end
subgraph "Backend - Orders App"
V1["TrackOrderView<br/>POST /api/orders/track/"]
V2["OrderResubmitView<br/>POST /api/orders/<pk>/resubmit/"]
V3["AdminResubmitView<br/>POST /api/admin/orders/<pk>/resubmit/"]
M1["Order model<br/>Status + History"]
M2["OrderFile model<br/>Versions + page selection"]
end
FE --> V1
V1 --> M1
V2 --> M1
V3 --> M1
V2 --> M2
V3 --> M2
```

**Diagram sources**
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)
- [views.py:758-811](file://backend/apps/orders/views.py#L758-L811)
- [views.py:1759-1840](file://backend/apps/orders/views.py#L1759-L1840)
- [views.py:2384-2485](file://backend/apps/orders/views.py#L2384-L2485)
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)

**Section sources**
- [urls.py:30-60](file://backend/apps/orders/urls.py#L30-L60)

## Core Components
- TrackOrderView: Verifies access (authenticated owner, shop staff, or verified guest), returns current order status, financial summary, file list, and status history, and issues a short-lived guest-order cookie for unauthenticated guests.
- OrderResubmitView: Customer-facing resubmission that requires the order to be in revision_requested, files to be processed, and at least one version-2+ file uploaded; transitions the order back to pending_review.
- AdminResubmitView: Staff-only retry of selected failed/canceled print jobs; validates job IDs, ensures only retryable jobs are retried, and delegates to the shared reprint logic while auditing changes.

Key data models involved:
- Order: Holds status, timestamps, pricing snapshots, and reprint count. Status transitions are audited via OrderStatusHistory.
- OrderFile: Tracks versions, page selection, color analysis, and print-ready artifacts. Versioning preserves prior uploads during revisions.

**Section sources**
- [views.py:758-811](file://backend/apps/orders/views.py#L758-L811)
- [views.py:1759-1840](file://backend/apps/orders/views.py#L1759-L1840)
- [views.py:2384-2485](file://backend/apps/orders/views.py#L2384-L2485)
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)

## Architecture Overview
The tracking flow authenticates the requestor, resolves the order, and returns a compact payload including status, files, and history. For guests, a scoped cookie is issued so subsequent requests can access the same order without re-entering credentials.

```mermaid
sequenceDiagram
participant Client as "Client App"
participant API as "TrackOrderView"
participant Auth as "Access Check"
participant DB as "Order + History"
participant Cookie as "Guest Cookie"
Client->>API : POST /api/orders/track/{tracking_id, contact}
API->>Auth : Verify ownership or guest match
Auth-->>API : Access granted or denied
API->>DB : Load order, files, history
DB-->>API : Order snapshot
API->>Cookie : Issue guest cookie (guests only)
API-->>Client : {id, tracking_id, status, files, history, ...}
```

**Diagram sources**
- [views.py:758-811](file://backend/apps/orders/views.py#L758-L811)
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)

## Detailed Component Analysis

### TrackOrderView: Real-Time Order Status and Progress
TrackOrderView provides:
- Input validation for tracking_id and contact (for guests).
- Access control for authenticated owners, shop staff, and verified guests.
- A response containing:
  - Order identifiers and status labels.
  - Financial fields in pesos.
  - File metadata including current_version.
  - Status history entries with human-readable labels and timestamps.
  - Timestamps for created_at and updated_at.
- Guest cookie issuance when the order has no user and the requester is not staff.

```mermaid
flowchart TD
Start(["POST /api/orders/track"]) --> Validate["Validate tracking_id and contact"]
Validate --> Access{"Authenticated owner/staff or verified guest?"}
Access -- No --> NotFound["Return 404 with code 'order_not_found'"]
Access -- Yes --> Load["Load order, files, history"]
Load --> BuildPayload["Build response payload"]
BuildPayload --> GuestCheck{"Guest order and non-staff?"}
GuestCheck -- Yes --> IssueCookie["Issue guest-order cookie"]
GuestCheck -- No --> Return["Return 200 with payload"]
IssueCookie --> Return
```

**Diagram sources**
- [views.py:758-811](file://backend/apps/orders/views.py#L758-L811)

Example tracking query and response shape:
- Request body:
  - tracking_id: string (e.g., PSP-XXXX-XXXX)
  - contact: string (required for guests)
- Success response includes:
  - id, tracking_id, status, status_display
  - client_name, subtotal_peso, amount_paid_peso, balance_due_peso
  - reprint_count
  - files: array of {id, file_name, page_count, file_type, current_version}
  - history: array of {to_status, to_status_display, note, created_at}
  - created_at, updated_at

Validation rules and error codes:
- Missing tracking_id: 400 with code "tracking_id_required".
- Missing contact for guests: 400 with code "contact_required".
- No matching order: 404 with code "order_not_found".

Throttling:
- Uses TrackingThrottle to limit abuse on this public endpoint.

Usage example in frontend:
- The frontend posts tracking_id and contact, handles errors, and navigates to the order detail page after success.

**Section sources**
- [views.py:758-811](file://backend/apps/orders/views.py#L758-L811)
- [tests.py:147-174](file://backend/apps/orders/tests.py#L147-L174)
- [TrackOrderPage.tsx:25-53](file://frontend/src/pages/TrackOrderPage.tsx#L25-L53)

### Customer Resubmission Workflow: Revision Requested to Pending Review
OrderResubmitView allows customers to resubmit an order after receiving a revision request. It enforces:
- Order must be in revision_requested.
- All files must be processed (processing_status == ready).
- At least one file must have current_version > 1 (a revised upload exists).

On success, it transitions the order to pending_review with an audit note.

```mermaid
flowchart TD
Start(["POST /api/orders/{pk}/resubmit"]) --> CheckStatus{"status == revision_requested?"}
CheckStatus -- No --> ErrStatus["409 invalid_order_status"]
CheckStatus -- Yes --> CheckProcessing{"processing_status == ready?"}
CheckProcessing -- No --> ErrProc["409 files_processing"]
CheckProcessing -- Yes --> CheckVersion{"Any file with current_version > 1?"}
CheckVersion -- No --> ErrVersion["409 revision_file_required"]
CheckVersion -- Yes --> Transition["transition_order -> pending_review"]
Transition --> Success["200 order payload"]
```

**Diagram sources**
- [views.py:1759-1840](file://backend/apps/orders/views.py#L1759-L1840)

Before/after states:
- Before:
  - status: revision_requested
  - processing_status: ready
  - files: at least one with current_version > 1
- After:
  - status: pending_review
  - history entry added with note indicating client resubmission

Error handling:
- Invalid order status: 409 with code "invalid_order_status".
- Files still processing: 409 with code "files_processing".
- No revised file: 409 with code "revision_file_required".
- Transition rejected: 409 with code from lifecycle service.

**Section sources**
- [views.py:1759-1840](file://backend/apps/orders/views.py#L1759-L1840)

### Admin Resubmission Workflow: Retry Failed/Canceled Print Jobs
AdminResubmitView enables staff to retry specific failed or canceled print jobs without reprinting successful segments. It supports:
- Selective job_ids or fallback to latest run’s failed/canceled jobs.
- Validation that job_ids are positive integers and belong to the order.
- Ensuring all selected jobs are in FAILED or CANCELED state and have associated order_file references.
- Delegation to shared reprint logic and comprehensive auditing.

```mermaid
flowchart TD
Start(["POST /api/admin/orders/{pk}/resubmit"]) --> Allowed{"Order status allows reprint?"}
Allowed -- No --> ErrTrans["409 invalid_transition"]
Allowed -- Yes --> ProcReady{"processing_status == ready?"}
ProcReady -- No --> ErrProc["409 files_processing"]
ProcReady -- Yes --> ParseIds{"job_ids provided?"}
ParseIds -- Yes --> ValidateIds["Validate positive ints and ownership"]
ValidateIds -- Fail --> ErrIds["400 invalid_job_ids or 404 jobs_not_found"]
ParseIds -- No --> LatestRun["Select latest run's failed/canceled jobs"]
LatestRun --> FilterJobs["Filter by FAILED/CANCELED and valid order_file"]
FilterJobs --> Empty{"Any jobs to retry?"}
Empty -- No --> ErrEmpty["409 no failed jobs"]
Empty -- Yes --> Reprint["Call shared _reprint()"]
Reprint --> Audit["Log activity and return order payload"]
```

**Diagram sources**
- [views.py:2384-2485](file://backend/apps/orders/views.py#L2384-L2485)

Validation rules and error codes:
- Invalid transition: 409 with code "invalid_transition".
- Files still processing: 409 with code "files_processing".
- Invalid job_ids: 400 with code "invalid_job_ids".
- Missing job_ids: 400 with code "job_ids_required".
- Jobs not found: 404 with code "jobs_not_found".
- Invalid job state: 409 with code "invalid_job_state".
- Files not found: 409 with code "files_not_found".
- No failed jobs: 409 with message "No failed print jobs to resubmit."

Audit trail:
- Activity log records attempted count, retained/new job IDs, file IDs, and after_status.

**Section sources**
- [views.py:2384-2485](file://backend/apps/orders/views.py#L2384-L2485)

## Dependency Analysis
Tracking and resubmission depend on:
- Order model for status, timestamps, and financial fields.
- OrderStatusHistory for status change audit.
- OrderFile for versioning and page selection metadata.
- Lifecycle services for safe transitions and locking.
- Printing services for job submission and synchronization.

```mermaid
classDiagram
class Order {
+string tracking_id
+string status
+datetime created_at
+datetime updated_at
+int subtotal
+int amount_paid
+int reprint_count
}
class OrderStatusHistory {
+string from_status
+string to_status
+string note
+datetime created_at
}
class OrderFile {
+int current_version
+int page_count
+string file_type
+bool replaced_by_admin
+bool rendered_by_admin
}
Order "1" --> "*" OrderStatusHistory : "history"
Order "1" --> "*" OrderFile : "files"
```

**Diagram sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)

## Performance Considerations
- Throttling:
  - TrackOrderView uses TrackingThrottle to protect against abuse.
  - Estimate and preview endpoints use dedicated throttles elsewhere; tracking remains lightweight but rate-limited.
- Database access:
  - TrackOrderView loads order, files, and history in a single response path; ensure indexes on status and created_at are used where applicable.
- File processing:
  - Resubmission requires processing_status == ready to avoid race conditions with background processing.
- Auditing:
  - Activity logging adds overhead; keep payloads minimal and avoid excessive logging in hot paths.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Tracking lookup fails:
  - Ensure tracking_id matches exactly (spaces removed, uppercase normalized).
  - For guests, provide the exact contact used at order creation.
  - Error codes: "tracking_id_required", "contact_required", "order_not_found".
- Customer resubmission blocked:
  - Confirm order status is revision_requested.
  - Wait until processing_status becomes ready.
  - Upload a revised file so current_version > 1.
  - Error codes: "invalid_order_status", "files_processing", "revision_file_required".
- Admin resubmission blocked:
  - Verify order status allows reprint actions.
  - Ensure all selected jobs are FAILED or CANCELED and belong to the order.
  - Provide valid positive integer job_ids if selecting specific jobs.
  - Error codes: "invalid_transition", "files_processing", "invalid_job_ids", "job_ids_required", "jobs_not_found", "invalid_job_state", "files_not_found".

Operational tips:
- Use the status history returned by TrackOrderView to diagnose lifecycle transitions.
- Inspect OrderFile.current_version and versions to confirm revision uploads.
- When retries fail, check print job error messages and printer connectivity before resubmitting.

**Section sources**
- [views.py:758-811](file://backend/apps/orders/views.py#L758-L811)
- [views.py:1759-1840](file://backend/apps/orders/views.py#L1759-L1840)
- [views.py:2384-2485](file://backend/apps/orders/views.py#L2384-L2485)

## Conclusion
The tracking and resubmission features provide secure, auditable workflows for both customers and staff:
- TrackOrderView offers a fast, rate-limited way to verify access and retrieve up-to-date order status and history, with guest cookies simplifying follow-up navigation.
- OrderResubmitView enforces strict preconditions to move orders back into review only when revised files are present and processed.
- AdminResubmitView enables targeted retries of failed or canceled print jobs with robust validation and detailed audit trails.

Together, these components ensure reliable order progress visibility and controlled resubmission behavior across the printing lifecycle.

[No sources needed since this section summarizes without analyzing specific files]