# Order Management

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/orders/models.py)
- [views.py](file://backend/apps/orders/views.py)
- [serializers.py](file://backend/apps/orders/serializers.py)
- [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- [processing.py](file://backend/apps/orders/services/processing.py)
- [tasks.py](file://backend/apps/orders/tasks.py)
- [color_analysis.py](file://backend/apps/orders/services/color_analysis.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
- [storage.py](file://backend/apps/orders/services/storage.py)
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
This document explains the order management system for a printing service. It covers the complete order lifecycle from creation to completion, including status transitions, validation rules, business logic, order models, file upload handling, version control, quote generation, the service layer pattern, background processing with Celery, and integration points with pricing and payment systems. Practical examples illustrate order creation workflows, status updates, and error handling patterns.

## Project Structure
The order subsystem lives under `backend/apps/orders` and is organized by responsibility:
- Models define orders, files, versions, specifications, and history.
- Views implement REST endpoints for creation, quoting, editing, previewing, tracking, and listing.
- Serializers serialize responses and validate input.
- Services encapsulate business logic: lifecycle transitions, repricing, color analysis, storage, print preparation, and queued processing.
- Celery tasks schedule background work such as processing and cleanup.

```mermaid
graph TB
subgraph "API Layer"
V["views.py"]
S["serializers.py"]
end
subgraph "Domain Models"
M["models.py"]
end
subgraph "Service Layer"
L["services/lifecycle.py"]
R["services/repricing.py"]
C["services/color_analysis.py"]
ST["services/storage.py"]
P["services/processing.py"]
end
subgraph "Background Workers"
T["tasks.py"]
end
V --> S
V --> M
V --> L
V --> R
V --> C
V --> ST
V --> P
P --> T
P --> C
P --> R
L --> M
R --> M
C --> M
ST --> M
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [repricing.py:202-221](file://backend/apps/orders/services/repricing.py#L202-L221)
- [color_analysis.py:203-239](file://backend/apps/orders/services/color_analysis.py#L203-L239)
- [storage.py:114-187](file://backend/apps/orders/services/storage.py#L114-L187)
- [processing.py:73-109](file://backend/apps/orders/services/processing.py#L73-L109)
- [tasks.py:7-14](file://backend/apps/orders/tasks.py#L7-L14)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)

## Core Components
- Order model: tracks lifecycle state, financials, catalogue snapshots, processing metadata, and audit fields.
- OrderFile and OrderFileVersion: manage uploads, edits, final artifacts, page selection, and immutable version history.
- PrintSpecification: maps client-facing print options to printer parameters.
- OrderStatusHistory: records every status transition with actor and note.
- Service layer: lifecycle transitions, repricing, color analysis, storage helpers, and asynchronous processing.
- API views: create, quote, estimate, edit, preview, track, list, and detail endpoints.

Key responsibilities:
- Enforce status machine rules and audit transitions.
- Validate and stage uploads; compute checksums and sizes.
- Analyze pages for color vs mono and derive effective modes.
- Compute quotes, apply promotions, and lock pricing after payment.
- Queue background work for heavy processing and keep UI responsive.

**Section sources**
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)
- [models.py:284-425](file://backend/apps/orders/models.py#L284-L425)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [serializers.py:19-48](file://backend/apps/orders/serializers.py#L19-L48)
- [serializers.py:79-159](file://backend/apps/orders/serializers.py#L79-L159)
- [serializers.py:245-315](file://backend/apps/orders/serializers.py#L245-L315)

## Architecture Overview
The system follows a layered architecture:
- API layer (views + serializers) validates requests and returns structured responses.
- Domain models represent orders, files, specs, and history.
- Service layer centralizes business rules: lifecycle, repricing, color analysis, storage, and processing.
- Background workers execute long-running tasks via Celery.

```mermaid
sequenceDiagram
participant Client as "Client"
participant View as "OrderCreateView"
participant Storage as "Storage Helpers"
participant Processing as "Processing Service"
participant Task as "Celery Task"
participant Worker as "Worker Process"
participant Pricing as "Pricing & Promotions"
participant Lifecycle as "Lifecycle Service"
Client->>View : POST /orders (files + spec)
View->>Storage : Stage uploads, validate, activate
View->>View : Create Order + OrderFile rows
alt Async enabled
View->>Processing : queue_order_processing(order, files)
Processing->>Task : process_order_task.delay(...)
Task-->>Worker : scheduled job
Worker->>Processing : process_order(...)
Processing->>Pricing : reprice / finalize promotion
Processing->>Lifecycle : transition to AWAITING_PAYMENT or PENDING_REVIEW
else Sync path
View->>Processing : ensure analysis + rebuild
View->>Pricing : reprice + reserve promotion
View->>Lifecycle : transition to AWAITING_PAYMENT or PENDING_REVIEW
end
View-->>Client : 201 Created + order + quote
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [storage.py:114-187](file://backend/apps/orders/services/storage.py#L114-L187)
- [processing.py:73-109](file://backend/apps/orders/services/processing.py#L73-L109)
- [tasks.py:7-14](file://backend/apps/orders/tasks.py#L7-L14)
- [processing.py:404-430](file://backend/apps/orders/services/processing.py#L404-L430)
- [repricing.py:202-221](file://backend/apps/orders/services/repricing.py#L202-L221)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

## Detailed Component Analysis

### Order Lifecycle and Status Transitions
The order lifecycle enforces strict transitions, terminal states, balance checks, and print-job prerequisites. Transitions are validated atomically and recorded with audit logs and notifications.

```mermaid
stateDiagram-v2
[*] --> Draft
Draft --> AwaitingPayment : "submit order"
Draft --> PendingReview : "free promotional order"
AwaitingPayment --> PendingReview : "review"
AwaitingPayment --> Rejected : "reject"
AwaitingPayment --> Cancelled : "cancel"
PendingReview --> RevisionRequested : "request revision"
PendingReview --> ApprovedQueued : "approve"
PendingReview --> Rejected : "reject"
PendingReview --> Cancelled : "cancel"
PendingReview --> Completed : "complete (catalogue layout required)"
RevisionRequested --> PendingReview : "re-upload"
RevisionRequested --> Cancelled : "cancel"
ApprovedQueued --> Printing : "start print"
ApprovedQueued --> OnHold : "hold"
ApprovedQueued --> PrintCancelled : "printer cancel"
ApprovedQueued --> Cancelled : "cancel"
Printing --> OnHold : "hold"
Printing --> PrintedReady : "all jobs completed"
Printing --> PrintCancelled : "printer cancel"
Printing --> ApprovedQueued : "retry"
Printing --> Cancelled : "cancel"
OnHold --> ApprovedQueued : "resume"
OnHold --> Printing : "print"
OnHold --> PrintedReady : "ready"
OnHold --> PrintCancelled : "cancel at printer"
OnHold --> Rejected : "reject"
OnHold --> Cancelled : "cancel"
PrintedReady --> ApprovedQueued : "reprint"
PrintedReady --> OnHold : "hold"
PrintedReady --> Completed : "complete"
PrintedReady --> Cancelled : "cancel"
PrintCancelled --> ApprovedQueued : "reprint"
PrintCancelled --> OnHold : "hold"
PrintCancelled --> Rejected : "reject"
PrintCancelled --> Cancelled : "cancel"
Rejected --> [*]
Cancelled --> [*]
Completed --> [*]
```

Validation highlights:
- Terminal states cannot be changed without admin reopening.
- Completing an order requires zero balance due.
- Completing a catalogue order requires shop-prepared layouts for all files.
- Marking printed ready requires all current-run print jobs to be completed.

**Diagram sources**
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

**Section sources**
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

### Order Creation Workflow
Creation supports both custom and catalogue orders, guest and authenticated users, promotion codes, and per-file specifications. Files are staged, validated, activated into private storage, and either processed synchronously or queued asynchronously.

Key steps:
- Validate order mode, product, quantity, and per-file specs.
- Validate uploads and compute checksums/sizes.
- Create Order and OrderFile rows with initial processing status.
- For async: enqueue processing; for sync: analyze, rebuild, reprice, reserve promotion, then transition.
- Return order plus quote and processing flag.

```mermaid
flowchart TD
Start(["POST /orders"]) --> Mode{"order_mode?"}
Mode --> |custom| Custom["Validate files + per-file specs"]
Mode --> |catalogue| Catalogue["Validate single file + product + quantity"]
Custom --> Uploads["validate_upload_batch()"]
Catalogue --> Uploads
Uploads --> Create["Create Order + OrderFile(s)"]
Create --> Async{"ASYNC_FILE_PROCESSING_ENABLED?"}
Async --> |Yes| Queue["queue_order_processing()"]
Async --> |No| Sync["analyze + rebuild + reprice + reserve promotion"]
Queue --> Transition["transition to AWAITING_PAYMENT or PENDING_REVIEW"]
Sync --> Transition
Transition --> Response(["201 Created + order + quote"])
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [storage.py:114-187](file://backend/apps/orders/services/storage.py#L114-L187)
- [processing.py:73-109](file://backend/apps/orders/services/processing.py#L73-L109)
- [repricing.py:202-221](file://backend/apps/orders/services/repricing.py#L202-L221)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)

### File Upload Handling and Version Control
Uploads are sanitized, staged, hashed, and only moved to private storage after validation. Generated artifacts (rendered PDFs, prepared print files) use atomic replacement helpers that preserve old files until commit.

Version control:
- Each customer re-upload archives the previous source bytes in `OrderFileVersion`.
- The live `OrderFile` is replaced; derived artifacts are discarded with the old version.
- Page selection and edit actions are tracked; selected pages determine billing.

```mermaid
classDiagram
class Order {
+tracking_id
+status
+subtotal
+amount_paid
+quote_breakdown
+files
}
class OrderFile {
+file
+edited_file
+final_file
+page_count
+page_selection
+current_version
+versions
}
class OrderFileVersion {
+version_number
+file
+file_name
+page_count
}
class PrintSpecification {
+media_size
+media_type
+color_mode
+copies
+orientation
}
Order "1" --> "*" OrderFile : "has many"
OrderFile "1" --> "*" OrderFileVersion : "archives"
OrderFile "1" --> "0..1" PrintSpecification : "per file"
```

**Diagram sources**
- [models.py:284-425](file://backend/apps/orders/models.py#L284-L425)
- [models.py:427-463](file://backend/apps/orders/models.py#L427-L463)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)

**Section sources**
- [models.py:284-425](file://backend/apps/orders/models.py#L284-L425)
- [models.py:427-463](file://backend/apps/orders/models.py#L427-L463)
- [storage.py:114-187](file://backend/apps/orders/services/storage.py#L114-L187)

### Quote Generation and Repricing
Quotes are computed from per-file specifications, page counts, and detected color modes. Promotions can be evaluated and applied. Once paid or locked, repricing is blocked unless using audited financial adjustments.

Highlights:
- Live quote endpoint computes totals and minimum partial payment.
- Repricing recalculates line items, applies promotions, and persists breakdown.
- Paid orders require same-price replacements; otherwise, financial adjustments are used.

```mermaid
flowchart TD
QStart(["Compute Quote"]) --> Specs["Collect specs + page counts"]
Specs --> Modes["Effective page modes (auto/mono/color)"]
Modes --> Lines["Line-level pricing"]
Lines --> Promo["Evaluate promotion"]
Promo --> Total["Subtotal, discount, gross subtotal"]
Total --> Save["Persist quote_breakdown"]
Save --> QEnd(["Quote response"])
```

**Diagram sources**
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [repricing.py:153-186](file://backend/apps/orders/services/repricing.py#L153-L186)
- [repricing.py:202-221](file://backend/apps/orders/services/repricing.py#L202-L221)

**Section sources**
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [repricing.py:153-186](file://backend/apps/orders/services/repricing.py#L153-L186)
- [repricing.py:202-221](file://backend/apps/orders/services/repricing.py#L202-L221)

### Color Analysis and Effective Page Modes
Per-page visible-color analysis determines whether each page should be printed in color or mono. Results influence pricing and print preparation.

Behavior:
- Images and PDFs are analyzed with chroma thresholds and pixel ratios.
- Office/text documents are treated as monochrome.
- Auto mode uses detection with optional overrides; missing analysis defaults conservatively to color.

```mermaid
flowchart TD
AStart(["Analyze Source"]) --> Type{"File type?"}
Type --> |Image| Img["Render image stats"]
Type --> |PDF| Pdf["Render pages, measure chroma"]
Type --> |Document| Doc["Assume mono pages"]
Img --> Result["Page results with mode/confidence"]
Pdf --> Result
Doc --> Result
Result --> Persist["Store color_analysis + clear stale overrides"]
Persist --> AEnd(["Effective modes available"])
```

**Diagram sources**
- [color_analysis.py:90-111](file://backend/apps/orders/services/color_analysis.py#L90-L111)
- [color_analysis.py:114-177](file://backend/apps/orders/services/color_analysis.py#L114-L177)
- [color_analysis.py:180-191](file://backend/apps/orders/services/color_analysis.py#L180-L191)
- [color_analysis.py:203-239](file://backend/apps/orders/services/color_analysis.py#L203-L239)
- [color_analysis.py:249-274](file://backend/apps/orders/services/color_analysis.py#L249-L274)

**Section sources**
- [color_analysis.py:90-111](file://backend/apps/orders/services/color_analysis.py#L90-L111)
- [color_analysis.py:114-177](file://backend/apps/orders/services/color_analysis.py#L114-L177)
- [color_analysis.py:180-191](file://backend/apps/orders/services/color_analysis.py#L180-L191)
- [color_analysis.py:203-239](file://backend/apps/orders/services/color_analysis.py#L203-L239)
- [color_analysis.py:249-274](file://backend/apps/orders/services/color_analysis.py#L249-L274)

### Background Task Processing with Celery
Heavy processing is offloaded to Celery workers. The service sets pending keys, enqueues tasks, and handles stalled work. Workers mark start, compute results, save artifacts, recalculate quotes, and update lifecycle state.

```mermaid
sequenceDiagram
participant View as "OrderCreateView"
participant Proc as "Processing Service"
participant Celery as "Celery Broker"
participant Worker as "Worker"
participant DB as "Database"
View->>Proc : queue_order_processing(order, files)
Proc->>DB : set processing_key/status=pending
Proc->>Celery : process_order_task.delay(order_id, key, file_ids)
Celery-->>Worker : deliver task
Worker->>Proc : process_order(order_id, key, file_ids)
Proc->>DB : _mark_started(...)
Proc->>Proc : _compute_file_result(...)
Proc->>DB : _save_results(...)
Proc->>DB : reprice / transition
```

**Diagram sources**
- [processing.py:73-109](file://backend/apps/orders/services/processing.py#L73-L109)
- [processing.py:236-264](file://backend/apps/orders/services/processing.py#L236-L264)
- [processing.py:267-367](file://backend/apps/orders/services/processing.py#L267-L367)
- [processing.py:404-430](file://backend/apps/orders/services/processing.py#L404-L430)
- [tasks.py:7-14](file://backend/apps/orders/tasks.py#L7-L14)

**Section sources**
- [processing.py:73-109](file://backend/apps/orders/services/processing.py#L73-L109)
- [processing.py:236-264](file://backend/apps/orders/services/processing.py#L236-L264)
- [processing.py:267-367](file://backend/apps/orders/services/processing.py#L267-L367)
- [processing.py:404-430](file://backend/apps/orders/services/processing.py#L404-L430)
- [tasks.py:7-14](file://backend/apps/orders/tasks.py#L7-L14)

### Integration with Pricing and Payment Systems
- Pricing settings drive minimum partial payments and validation of Epson-compatible options.
- Promotions are reserved on creation, finalized during processing, and released on cancellation/rejection.
- Financial adjustments allow audited changes without bypassing price locks.
- Payments and refunds are surfaced through serializers and order properties.

Practical notes:
- Use `_quote_response()` to include lines, discounts, and minimum partial amount.
- Repricing is protected by `lock_pricing_order()` and `PricingLocked` exceptions.
- After successful payment flows, orders move toward review/printing stages.

**Section sources**
- [views.py:84-128](file://backend/apps/orders/views.py#L84-L128)
- [serializers.py:19-48](file://backend/apps/orders/serializers.py#L19-L48)
- [serializers.py:217-221](file://backend/apps/orders/serializers.py#L217-L221)
- [repricing.py:30-63](file://backend/apps/orders/services/repricing.py#L30-L63)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)

## Dependency Analysis
The order module depends on:
- Catalogue services for product lookup and instructions.
- Pricing services for quotation and settings.
- Promotions services for evaluation, reservation, and redemption.
- Printing services for job submission and synchronization.
- Activity logging for audit trails.
- Common utilities for throttling, pagination, media access, and observability.

```mermaid
graph LR
Orders["apps.orders"] --> Catalogue["apps.catalogue.services"]
Orders --> Pricing["apps.pricing.*"]
Orders --> Promotions["apps.promotions.*"]
Orders --> Printing["apps.printing.*"]
Orders --> Activity["apps.activitylog.services"]
Orders --> Common["apps.common.*"]
```

**Diagram sources**
- [views.py:20-40](file://backend/apps/orders/views.py#L20-L40)
- [views.py:28-35](file://backend/apps/orders/views.py#L28-L35)

**Section sources**
- [views.py:20-40](file://backend/apps/orders/views.py#L20-L40)
- [views.py:28-35](file://backend/apps/orders/views.py#L28-L35)

## Performance Considerations
- Asynchronous processing avoids blocking HTTP requests for heavy analysis and rendering.
- Staging prevents writing unvalidated data to production storage.
- Color analysis includes safeguards: page limits, time caps, and conservative fallbacks.
- Repricing is guarded by row locks and status checks to prevent expensive recomputation on paid orders.
- Throttling protects public endpoints like estimates and previews.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid transition: verify current status and allowed targets; reopen terminal orders if necessary.
- Pricing locked: paid or locked orders require financial adjustments; do not attempt direct repricing.
- Promotion errors: check code validity and availability; reservations may be released on failure paths.
- File processing failures: inspect `processing_error_code`, `processing_attempts`, and worker logs; requeue stalled processing if needed.
- Preview unavailable: unsupported formats or corrupted documents return specific error codes.

Operational tips:
- Use `record_operational_audit()` for non-state-changing events.
- Monitor `processing_status`, `processing_key`, and `processing_completed_at` to detect stalls.
- Clean up orphaned staging and generated files with provided management tasks.

**Section sources**
- [lifecycle.py:81-106](file://backend/apps/orders/services/lifecycle.py#L81-L106)
- [lifecycle.py:248-272](file://backend/apps/orders/services/lifecycle.py#L248-L272)
- [processing.py:36-41](file://backend/apps/orders/services/processing.py#L36-L41)
- [processing.py:127-172](file://backend/apps/orders/services/processing.py#L127-L172)
- [views.py:166-169](file://backend/apps/orders/views.py#L166-L169)

## Conclusion
The order management system combines robust domain modeling, strict lifecycle enforcement, and scalable background processing. It ensures accurate quoting, safe file handling, and reliable transitions while integrating seamlessly with pricing, promotions, and payment systems. By following the documented workflows and error-handling patterns, teams can maintain consistency, auditability, and performance across the entire order lifecycle.

[No sources needed since this section summarizes without analyzing specific files]