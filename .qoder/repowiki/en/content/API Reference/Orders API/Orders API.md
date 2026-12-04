# Orders API

<cite>
**Referenced Files in This Document**
- [urls.py](file://backend/apps/orders/urls.py)
- [views.py](file://backend/apps/orders/views.py)
- [models.py](file://backend/apps/orders/models.py)
- [serializers.py](file://backend/apps/orders/serializers.py)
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
This document provides comprehensive API documentation for the order management endpoints. It covers:
- Order creation, listing, retrieval, and tracking
- File upload and preview endpoints for order documents
- Quote generation without creating an order
- Page-count estimation for uploaded files
- Admin actions that drive order lifecycle transitions (draft → pending review → approved/queued → printing → ready → completed; plus reject/cancel/reopen/reprint)
- Request/response schemas, validation rules, error responses, and complete workflow examples

The implementation is a Django REST Framework application with DRF views, serializers, and models under the orders app.

## Project Structure
The orders module exposes customer-facing and admin-only endpoints through URL routing. Views implement business logic such as file processing, quoting, lifecycle transitions, and printer submission. Serializers define request/response shapes and validations. Models define the order domain including status lifecycle, files, specifications, and history.

```mermaid
graph TB
subgraph "Orders App"
U["urls.py"]
V["views.py"]
S["serializers.py"]
M["models.py"]
end
Client["Client / Frontend"] --> U
U --> V
V --> S
V --> M
V --> |"Calls"| P["Pricing / Catalogue / Printing services"]
```

**Diagram sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:1-800](file://backend/apps/orders/views.py#L1-L800)
- [serializers.py:1-414](file://backend/apps/orders/serializers.py#L1-L414)
- [models.py:1-531](file://backend/apps/orders/models.py#L1-L531)

**Section sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)

## Core Components
- Order lifecycle states are defined in the model and enforced by transition logic.
- Quoting computes line items, promotions, and totals without persisting an order.
- Estimation counts pages and analyzes color modes without side effects.
- File endpoints support edit, preview, text extraction, and reupload during revision.
- Admin actions drive state transitions, printer submission, reprint, financial adjustments, and deletion.

Key responsibilities:
- URLs: route endpoints to views
- Views: orchestrate validation, storage, pricing, lifecycle, and printer integration
- Serializers: validate inputs and serialize outputs
- Models: define entities, constraints, and derived properties

**Section sources**
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)
- [views.py:212-447](file://backend/apps/orders/views.py#L212-L447)
- [serializers.py:19-48](file://backend/apps/orders/serializers.py#L19-L48)

## Architecture Overview
The API follows a layered approach:
- Routing layer maps HTTP paths to view classes
- View layer handles parsing, validation, authorization, and orchestration
- Service layer performs pricing, promotion evaluation, file processing, and printer submission
- Data layer persists orders, files, specs, and history

```mermaid
sequenceDiagram
participant C as "Client"
participant R as "Router (urls)"
participant V as "OrderCreateView"
participant S as "Services (pricing/promotions/storage/print_prep)"
participant DB as "Database"
C->>R : POST /orders/ (multipart/form-data + JSON)
R->>V : Dispatch post()
V->>V : Validate order_mode, product, guest/contact
V->>S : validate_upload_batch(files)
V->>DB : Create Order (DRAFT)
V->>DB : Create OrderFile(s) + PrintSpecification
V->>S : page_count_for / analyze_* / rebuild_print_file
V->>S : reprice_order / reserve_order_promotion
V->>DB : Transition to AWAITING_PAYMENT or PENDING_REVIEW
V-->>C : 201 {order, quote, processing}
```

**Diagram sources**
- [urls.py:30-43](file://backend/apps/orders/urls.py#L30-L43)
- [views.py:212-447](file://backend/apps/orders/views.py#L212-L447)
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)

## Detailed Component Analysis

### Endpoints Reference
All endpoints are relative to the orders app base path.

- Create order
  - Method: POST
  - Path: /orders/
  - Content-Type: multipart/form-data
  - Body fields:
    - files: multiple files
    - order_mode: "custom" | "catalogue"
    - spec: JSON object (see PrintSpecificationSerializer)
    - per_file_specs: array of per-file overrides
    - product_id, product_quantity: required when order_mode="catalogue"
    - promotion or promotion_id, promotion_code: optional
    - For unauthenticated: guest_name, guest_contact_method, guest_contact_value
  - Response: 201 Created with order, quote (if applicable), and processing flag

- Quote (no order created)
  - Method: POST
  - Path: /orders/quote/
  - Content-Type: application/json
  - Body:
    - order_mode: "custom" | "catalogue"
    - For catalogue: product_id, product_quantity, optional promotion
    - For custom: files[] with page_count and print options, or top-level page_count and print options
  - Response: 200 with lines, gross_subtotal, discount_total, subtotal, applied_promotions, min_partial_peso

- Estimate pages (no order created)
  - Method: POST
  - Path: /orders/estimate/
  - Content-Type: multipart/form-data
  - Body: files
  - Response: 200 with files[] (name, file_type, page_count, size, color_analysis, print_ready) and total_pages

- List my orders
  - Method: GET
  - Path: /orders/mine/
  - Auth: Required
  - Response: Paginated list of orders

- Get order detail
  - Method: GET
  - Path: /orders/{pk}/
  - Auth: Owner or verified guest via tracking cookie
  - Response: Full order payload with files, history, payments (owner)

- Track order (guest verification)
  - Method: POST
  - Path: /orders/track/
  - Body: tracking_id, contact
  - Response: 200 with order summary, files, history, and sets guest cookie

- Edit file (crop/split/resize/center)
  - Method: POST
  - Path: /orders/{order_pk}/files/{file_pk}/edit/
  - Body: action, params (JSON)
  - Response: Updated order

- Preview file
  - Method: GET
  - Path: /orders/{order_pk}/files/{file_pk}/preview/?variant={original|edited|final}&download=1
  - Response: Streamed file bytes

- Text preview (Office/text)
  - Method: GET
  - Path: /orders/{order_pk}/files/{file_pk}/contents/
  - Response: Extracted content metadata

- Reupload file (revision workflow)
  - Method: POST
  - Path: /orders/{order_pk}/files/{file_pk}/reupload/
  - Body: file
  - Response: Updated order

- Resubmit order (customer)
  - Method: POST
  - Path: /orders/{pk}/resubmit/
  - Behavior: Reopens and resubmits if eligible

- Admin order list
  - Method: GET
  - Path: /admin/orders/
  - Auth: Shop staff
  - Query params: status, search
  - Response: Paginated admin list

- Admin order detail
  - Method: GET
  - Path: /admin/orders/{pk}/
  - Auth: Shop staff
  - Response: Full admin order payload

- Admin order action
  - Method: POST
  - Path: /admin/orders/{pk}/actions/{action}/
  - Actions: approve, reject, request_revision, hold, resolve_hold, ready, complete, cancel, record_payment, reopen, complete_in_house, reprint
  - Body: note or reason (varies by action)
  - Response: Updated admin order payload

- Admin financial adjustment
  - Method: POST
  - Path: /admin/orders/{pk}/adjustments/
  - Auth: Shop admin
  - Body: delta, reason, collect_cash (optional)
  - Response: Updated admin order payload

- Admin notes
  - Method: POST
  - Path: /admin/orders/{pk}/notes/
  - Auth: Shop staff
  - Body: admin_notes

- Admin product snapshot
  - Method: POST
  - Path: /admin/orders/{pk}/product/
  - Auth: Shop staff
  - Body: product snapshots

- Admin spec update
  - Method: PATCH/POST
  - Path: /admin/orders/{order_pk}/specs/{spec_pk}/
  - Auth: Shop staff
  - Body: specification fields

- Admin file color/pages
  - Methods: GET/POST
  - Paths:
    - /admin/orders/{order_pk}/files/{file_pk}/color/
    - /admin/orders/{order_pk}/files/{file_pk}/pages/
  - Auth: Shop staff

- Admin file replace
  - Method: POST
  - Path: /admin/orders/{order_pk}/files/{file_pk}/replace/
  - Auth: Shop staff
  - Body: new file

- Admin resubmit
  - Method: POST
  - Path: /admin/orders/{pk}/resubmit/
  - Auth: Shop staff

**Section sources**
- [urls.py:30-67](file://backend/apps/orders/urls.py#L30-L67)
- [views.py:212-447](file://backend/apps/orders/views.py#L212-L447)
- [views.py:449-501](file://backend/apps/orders/views.py#L449-L501)
- [views.py:517-568](file://backend/apps/orders/views.py#L517-L568)
- [views.py:570-590](file://backend/apps/orders/views.py#L570-L590)
- [views.py:592-666](file://backend/apps/orders/views.py#L592-L666)
- [views.py:680-749](file://backend/apps/orders/views.py#L680-L749)
- [views.py:758-812](file://backend/apps/orders/views.py#L758-L812)
- [views.py:833-923](file://backend/apps/orders/views.py#L833-L923)
- [views.py:925-976](file://backend/apps/orders/views.py#L925-L976)
- [views.py:978-1549](file://backend/apps/orders/views.py#L978-L1549)

### Order Lifecycle States and Transitions
Supported statuses:
- draft
- awaiting_payment
- pending_review
- revision_requested
- approved_queued
- printing
- on_hold
- printed_ready
- print_cancelled
- rejected
- cancelled
- completed

Transitions are enforced by admin actions. Key flows:
- Create → awaiting_payment or pending_review (free promotional)
- Approve → approved_queued → printing → printed_ready → completed
- Reject → rejected
- Cancel → cancelled
- Request revision → revision_requested → back to editable states
- Hold/resolve_hold ↔ on_hold ↔ approved_queued
- Reprint → approved_queued (new run, retains history)

```mermaid
stateDiagram-v2
[*] --> Draft
Draft --> Awaiting_Payment : "submit"
Draft --> Pending_Review : "free promo submit"
Awaiting_Payment --> Pending_Review : "approve"
Pending_Review --> Revision_Requested : "request_revision"
Revision_Requested --> Awaiting_Payment : "resubmit"
Pending_Review --> Approved_Queued : "approve"
Approved_Queued --> Printing : "release"
Printing --> On_Hold : "printer issue"
On_Hold --> Approved_Queued : "resolve_hold"
Printing --> Printed_Ready : "ready"
Printed_Ready --> Completed : "complete"
Approved_Queued --> Printed_Ready : "ready"
Awaiting_Payment --> Rejected : "reject"
Pending_Review --> Rejected : "reject"
Printing --> Rejected : "reject"
On_Hold --> Rejected : "reject"
Awaiting_Payment --> Cancelled : "cancel"
Pending_Review --> Cancelled : "cancel"
Approved_Queued --> Cancelled : "cancel"
Printing --> Cancelled : "cancel"
On_Hold --> Cancelled : "cancel"
Printed_Ready --> Cancelled : "cancel"
Rejected --> Draft : "reopen"
Cancelled --> Draft : "reopen"
Completed --> Draft : "reopen"
```

**Diagram sources**
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)
- [views.py:978-1549](file://backend/apps/orders/views.py#L978-L1549)

**Section sources**
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)
- [views.py:978-1549](file://backend/apps/orders/views.py#L978-L1549)

### Request/Response Schemas

#### PrintSpecification
Fields validated by serializer:
- media_size: one of EPSON_PAPER_SIZES
- media_type: one of EPSON_PAPER_TYPES
- color_mode: "color" | "mono" | "auto"
- sides: one of EPSON_DOUBLE_SIDED
- print_quality: one of EPSON_PAPER_QUALITIES
- copies: integer 1–99
- borderless: boolean
- orientation: "portrait" | "landscape"
- source: one of EPSON_PAPER_SOURCES
- reverse_order: boolean
- collate: boolean
- free_text_instructions: string

**Section sources**
- [serializers.py:19-48](file://backend/apps/orders/serializers.py#L19-L48)

#### Order Creation Request
- files: multiple uploads
- order_mode: "custom" | "catalogue"
- spec: PrintSpecification
- per_file_specs: array of partial PrintSpecification overrides
- product_id, product_quantity: required when order_mode="catalogue"
- promotion or promotion_id, promotion_code: optional
- Unauthenticated: guest_name, guest_contact_method, guest_contact_value

Response:
- order: serialized order
- quote: null or quote object
- processing: boolean indicating async processing

**Section sources**
- [views.py:212-447](file://backend/apps/orders/views.py#L212-L447)
- [serializers.py:245-315](file://backend/apps/orders/serializers.py#L245-L315)

#### Quote Request
- order_mode: "custom" | "catalogue"
- Catalogue: product_id, product_quantity, optional promotion
- Custom: files[] with page_count and print options, or top-level page_count and print options

Response:
- lines: array of line items
- gross_subtotal, discount_total, subtotal
- applied_promotions
- min_partial_peso

**Section sources**
- [views.py:449-501](file://backend/apps/orders/views.py#L449-L501)

#### Estimate Request/Response
- Request: files
- Response:
  - files[].name, file_type, page_count, size, color_analysis, print_ready
  - total_pages

**Section sources**
- [views.py:517-568](file://backend/apps/orders/views.py#L517-L568)

#### Tracking Request/Response
- Request: tracking_id, contact
- Response:
  - id, tracking_id, status, status_display
  - client_name, subtotal_peso, amount_paid_peso, balance_due_peso
  - reprint_count
  - files[], history[], created_at, updated_at
  - Sets guest cookie for subsequent access

**Section sources**
- [views.py:758-812](file://backend/apps/orders/views.py#L758-L812)

### Validation Rules
- At least one file required for create and estimate
- order_mode must be "custom" or "catalogue"
- Catalogue requires exactly one source file
- Product fields only allowed with order_mode="catalogue"
- Promotion lookup by ID or slug; code lookup by PromotionCode
- PrintSpecification values must be from allowed enums; copies 1–99
- Uploads validated by extension/size limits; invalid payloads return structured errors
- File edits require order in editable statuses or shop admin
- Reupload allowed only in revision_requested
- Admin actions enforce role checks and current status transitions

**Section sources**
- [views.py:212-447](file://backend/apps/orders/views.py#L212-L447)
- [views.py:592-666](file://backend/apps/orders/views.py#L592-L666)
- [views.py:978-1549](file://backend/apps/orders/views.py#L978-L1549)
- [serializers.py:19-48](file://backend/apps/orders/serializers.py#L19-L48)

### Error Responses
Common error shapes include:
- {"detail": "...", "code": "..."}
- Codes include: invalid_request, invalid_file, invalid_variant, order_not_found, tracking_id_required, contact_required, invalid_transition, files_processing, files_not_printable, no_balance_due, admin_required, promotion_not_found, invalid_code, etc.

Status codes:
- 400: Bad request/validation
- 401/403: Unauthorized/forbidden
- 404: Not found
- 409: Conflict (e.g., pricing locked, invalid transition)
- 502: Printer submission failure

**Section sources**
- [views.py:193-209](file://backend/apps/orders/views.py#L193-L209)
- [views.py:592-666](file://backend/apps/orders/views.py#L592-L666)
- [views.py:978-1549](file://backend/apps/orders/views.py#L978-L1549)

### Complete Workflows

#### Workflow 1: Customer creates a custom order
```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "POST /orders/"
participant Proc as "Processing"
participant Pricing as "Pricing/Promotions"
participant DB as "Database"
Client->>API : multipart files + spec + per_file_specs
API->>Proc : validate_upload_batch
API->>DB : create Order(DRAFT) + OrderFile(s) + Spec
API->>Proc : page_count_for / analyze_* / rebuild_print_file
API->>Pricing : reprice_order / reserve_order_promotion
API->>DB : transition to AWAITING_PAYMENT or PENDING_REVIEW
API-->>Client : 201 {order, quote, processing}
```

**Diagram sources**
- [views.py:212-447](file://backend/apps/orders/views.py#L212-L447)

#### Workflow 2: Quote before ordering
```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "POST /orders/quote/"
participant Pricing as "compute_quote / evaluate_promotion"
Client->>API : JSON {order_mode, files/specs, promotion?}
API->>Pricing : compute_quote(specs)
API->>Pricing : evaluate_promotion(...)
API-->>Client : 200 {lines, gross_subtotal, discount_total, subtotal, applied_promotions, min_partial_peso}
```

**Diagram sources**
- [views.py:449-501](file://backend/apps/orders/views.py#L449-L501)

#### Workflow 3: Guest tracking
```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "POST /orders/track/"
participant Auth as "verified_guest_order"
participant Cookie as "Guest Cookie"
Client->>API : {tracking_id, contact}
API->>Auth : verify tracking + contact
Auth-->>API : Order or None
API-->>Client : 200 {summary, files, history} + Cookie
```

**Diagram sources**
- [views.py:758-812](file://backend/apps/orders/views.py#L758-L812)

#### Workflow 4: Admin approves and submits to printer
```mermaid
sequenceDiagram
participant Admin as "Admin"
participant API as "POST /admin/orders/{pk}/actions/approve/"
participant Lifecycle as "transition_order"
participant Printer as "submit_order_to_printer"
Admin->>API : {note}
API->>Lifecycle : DRAFT/PENDING_REVIEW -> APPROVED_QUEUED
API->>Printer : submit jobs
Printer-->>API : job results
API-->>Admin : 200 {order}
```

**Diagram sources**
- [views.py:978-1549](file://backend/apps/orders/views.py#L978-L1549)

#### Workflow 5: Reprint failed jobs
```mermaid
flowchart TD
Start(["Reprint Request"]) --> CheckStatus{"Order status allows reprint?"}
CheckStatus --> |No| ErrInvalid["Return invalid_transition"]
CheckStatus --> |Yes| CheckFiles{"All files printable?"}
CheckFiles --> |No| ErrPrintable["Return files_not_printable"]
CheckFiles --> |Yes| Claim["Claim reprint (atomic)"]
Claim --> Submit["Submit or resubmit jobs"]
Submit --> Result{"All succeeded?"}
Result --> |Yes| Success["Return success"]
Result --> |Partial| Partial["Return partial_failure"]
Result --> |No| Hold["Transition to ON_HOLD"]
Hold --> ReturnHold["Return failure with hold"]
```

**Diagram sources**
- [views.py:1323-1549](file://backend/apps/orders/views.py#L1323-L1549)

## Dependency Analysis
- URLs depend on views for endpoint mapping
- Views depend on serializers for validation and serialization
- Views depend on models for persistence and derived properties
- Views call external services for pricing, promotions, file processing, and printer integration

```mermaid
graph LR
U["urls.py"] --> V["views.py"]
V --> S["serializers.py"]
V --> M["models.py"]
V --> PS["Pricing Services"]
V --> PR["Promotions Services"]
V --> PP["Print Prep / Processing"]
V --> PT["Printing Services"]
```

**Diagram sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:1-800](file://backend/apps/orders/views.py#L1-L800)
- [serializers.py:1-414](file://backend/apps/orders/serializers.py#L1-L414)
- [models.py:1-531](file://backend/apps/orders/models.py#L1-L531)

**Section sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:1-800](file://backend/apps/orders/views.py#L1-L800)

## Performance Considerations
- Estimate endpoint is rate-limited to prevent abuse since it parses full uploads
- Async file processing can defer heavy work; when disabled, processing occurs synchronously
- Preview endpoints are throttled to protect resources
- Use pagination for list endpoints to limit payload sizes
- Prefer minimal fields in list responses; detailed payloads are available via detail endpoints

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid file or unsupported format: ensure extensions are within PREVIEWABLE_EXTENSIONS; convert Office/text to PDF if necessary
- Files not printable: convert .docx/.xlsx/.pptx to PDF or use Replace file endpoint
- Pricing locked: wait for processing to finish; avoid concurrent edits
- Promotion errors: verify promotion identifier or code; check eligibility
- Printer submission failures: order moves to on_hold; review logs and retry after resolving issues
- Tracking not found: confirm tracking_id and contact match; verify guest cookie establishment

**Section sources**
- [views.py:193-209](file://backend/apps/orders/views.py#L193-L209)
- [views.py:592-666](file://backend/apps/orders/views.py#L592-L666)
- [views.py:978-1549](file://backend/apps/orders/views.py#L978-L1549)

## Conclusion
The Orders API provides robust CRUD operations, lifecycle management, quoting, estimation, and file handling tailored for a printing service. Validation and error handling are explicit, and admin actions enforce a controlled state machine. Use the workflows and schemas above to integrate clients effectively.

[No sources needed since this section summarizes without analyzing specific files]