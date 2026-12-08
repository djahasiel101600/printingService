# Orders API

<cite>
**Referenced Files in This Document**
- [urls.py](file://backend/apps/orders/urls.py)
- [views.py](file://backend/apps/orders/views.py)
- [models.py](file://backend/apps/orders/models.py)
- [serializers.py](file://backend/apps/orders/serializers.py)
- [notifications.py](file://backend/apps/orders/services/notifications.py)
- [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- [notification_views.py](file://backend/apps/notifications/views.py)
- [notification_models.py](file://backend/apps/notifications/models.py)
- [notification_serializers.py](file://backend/apps/notifications/serializers.py)
</cite>

## Update Summary
**Changes Made**
- Added new Staff Notification Endpoints section documenting the bell feed API
- Updated Order Creation Request schema to include product_paid_quantity field
- Enhanced Quote Response schema with paid_quantity, bonus_quantity, and delivered_quantity fields
- Added Buy 1 Take 1 promotion tracking details throughout order lifecycle
- Updated validation rules to account for paid vs delivered quantities
- Added new workflow examples for staff notifications and promotional order handling

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Staff Notification Endpoints](#staff-notification-endpoints)
7. [Promotional Order Quantity Tracking](#promotional-order-quantity-tracking)
8. [Dependency Analysis](#dependency-analysis)
9. [Performance Considerations](#performance-considerations)
10. [Troubleshooting Guide](#troubleshooting-guide)
11. [Conclusion](#conclusion)

## Introduction
This document provides comprehensive API documentation for the order management endpoints. It covers:
- Order creation, listing, retrieval, and tracking
- File upload and preview endpoints for order documents
- Quote generation without creating an order
- Page-count estimation for uploaded files
- Admin actions that drive order lifecycle transitions (draft → pending review → approved/queued → printing → ready → completed; plus reject/cancel/reopen/reprint)
- **New**: Staff notification endpoints for real-time order alerts
- **Enhanced**: Paid quantity tracking for promotional orders (Buy 1 Take 1)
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
N["services/notifications.py"]
L["services/lifecycle.py"]
end
subgraph "Notifications App"
NU["urls.py"]
NV["views.py"]
NM["models.py"]
NS["serializers.py"]
end
Client["Client / Frontend"] --> U
AdminClient["Admin Dashboard"] --> NU
U --> V
V --> S
V --> M
V --> N
V --> L
V --> |"Calls"| P["Pricing / Catalogue / Printing services"]
NU --> NV
NV --> NM
NV --> NS
```

**Diagram sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:1-800](file://backend/apps/orders/views.py#L1-L800)
- [serializers.py:1-414](file://backend/apps/orders/serializers.py#L1-L414)
- [models.py:1-544](file://backend/apps/orders/models.py#L1-L544)
- [notification_views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [notification_models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)

**Section sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)

## Core Components
- Order lifecycle states are defined in the model and enforced by transition logic.
- Quoting computes line items, promotions, and totals without persisting an order.
- Estimation counts pages and analyzes color modes without side effects.
- File endpoints support edit, preview, text extraction, and reupload during revision.
- Admin actions drive state transitions, printer submission, reprint, financial adjustments, and deletion.
- **New**: Staff notification system provides real-time alerts for new orders via bell feed API.
- **Enhanced**: Promotional orders track both paid and delivered quantities for Buy 1 Take 1 offers.

Key responsibilities:
- URLs: route endpoints to views
- Views: orchestrate validation, storage, pricing, lifecycle, and printer integration
- Serializers: validate inputs and serialize outputs
- Models: define entities, constraints, and derived properties
- **New**: Notifications service handles staff alerting and email delivery

**Section sources**
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)
- [views.py:212-447](file://backend/apps/orders/views.py#L212-L447)
- [serializers.py:19-48](file://backend/apps/orders/serializers.py#L19-L48)
- [notifications.py:136-215](file://backend/apps/orders/services/notifications.py#L136-L215)

## Architecture Overview
The API follows a layered approach:
- Routing layer maps HTTP paths to view classes
- View layer handles parsing, validation, authorization, and orchestration
- Service layer performs pricing, promotion evaluation, file processing, and printer submission
- Data layer persists orders, files, specs, and history
- **New**: Notification layer provides staff alerting through dedicated endpoints

```mermaid
sequenceDiagram
participant C as "Client"
participant R as "Router (urls)"
participant V as "OrderCreateView"
participant N as "NotificationService"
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
V->>N : notify_staff_of_placement()
N->>DB : Create Notification rows
N->>DB : Enqueue staff emails
V-->>C : 201 {order, quote, processing}
```

**Diagram sources**
- [urls.py:30-43](file://backend/apps/orders/urls.py#L30-L43)
- [views.py:212-447](file://backend/apps/orders/views.py#L212-L447)
- [models.py:27-145](file://backend/apps/orders/models.py#L27-L145)
- [notifications.py:136-215](file://backend/apps/orders/services/notifications.py#L136-L215)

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
  - Response: 200 with lines, gross_subtotal, discount_total, subtotal, applied_promotions, min_partial_peso, **and paid_quantity/bonus_quantity/delivered_quantity for Buy 1 Take 1**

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

**Updated** The order response now includes `product_paid_quantity` for catalogue orders with promotions, tracking the actual number of pieces the customer paid for versus the delivered quantity.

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
- **New**: For Buy 1 Take 1 promotions: paid_quantity, bonus_quantity, delivered_quantity

**Updated** The quote response now includes detailed quantity breakdown for promotional orders, showing how many pieces were paid for versus delivered.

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
- **New**: Buy 1 Take 1 promotions validate paid_quantity against product limits and per-customer allowances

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
participant Notif as "Notification Service"
participant DB as "Database"
Client->>API : multipart files + spec + per_file_specs
API->>Proc : validate_upload_batch
API->>DB : create Order(DRAFT) + OrderFile(s) + Spec
API->>Proc : page_count_for / analyze_* / rebuild_print_file
API->>Pricing : reprice_order / reserve_order_promotion
API->>DB : transition to AWAITING_PAYMENT or PENDING_REVIEW
API->>Notif : notify_staff_of_placement()
Notif->>DB : Create Notification rows
Notif->>DB : Enqueue staff emails
API-->>Client : 201 {order, quote, processing}
```

**Diagram sources**
- [views.py:212-447](file://backend/apps/orders/views.py#L212-L447)
- [notifications.py:136-215](file://backend/apps/orders/services/notifications.py#L136-L215)

#### Workflow 2: Quote before ordering
```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "POST /orders/quote/"
participant Pricing as "compute_quote / evaluate_promotion"
participant B1T1 as "Buy 1 Take 1 Logic"
Client->>API : JSON {order_mode, files/specs, promotion?}
API->>Pricing : compute_quote(specs)
API->>B1T1 : resolve_b1t1_delivered_quantity()
B1T1-->>API : paid_quantity, bonus_quantity, delivered_quantity
API->>Pricing : evaluate_promotion(...)
API-->>Client : 200 {lines, gross_subtotal, discount_total, subtotal, applied_promotions, min_partial_peso, paid_quantity?, bonus_quantity?, delivered_quantity?}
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

## Staff Notification Endpoints

The staff notification system provides real-time alerts to shop staff when new orders are placed. These endpoints are separate from the main orders API and live in the notifications app.

### Staff Bell Feed API

- **Get notification feed**
  - Method: GET
  - Path: /api/notifications/
  - Auth: Shop staff required
  - Query params:
    - unread_only: "1" | "true" | "yes" | "on" (filter to unread only)
    - limit: integer 1-50 (default 20, clamped to max)
  - Response: 200 with {results: [...], unread_count: number}

- **Mark notifications as read**
  - Method: POST
  - Path: /api/notifications/read/
  - Auth: Shop staff required
  - Body: {ids: [number]} OR {all: true}
  - Response: 200 with {updated: number}

### Notification Model Fields
- id: unique identifier
- kind: "new_order" (currently only staff kinds)
- title: human-readable title
- body: notification body with order facts
- payload: deep-link data {order_id, tracking_id, amount, href}
- order: foreign key to Order (nullable)
- created_at: timestamp
- read_at: timestamp when dismissed

### Staff Notification Behavior
- **Idempotent**: Each order generates at most one notification per staff member
- **Best-effort**: Notification failures never break order processing
- **Dual channel**: Creates both in-app notifications and emails
- **Filtered recipients**: Only active admins and approvers receive alerts
- **Placement detection**: Only notifies on first exit from draft status

### Notification Payload Structure
```json
{
  "id": 123,
  "kind": "new_order",
  "title": "New order from Ana Reyes",
  "body": "PSP-STAFF-0001 · A4 Document Printing · 20 · PHP 350.00",
  "payload": {
    "order_id": 456,
    "tracking_id": "PSP-STAFF-0001",
    "amount": "350.00",
    "href": "/admin/orders/456"
  },
  "order": 456,
  "created_at": "2024-01-01T10:30:00Z",
  "read_at": null
}
```

**Section sources**
- [notification_views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [notification_models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [notification_serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [notifications.py:136-215](file://backend/apps/orders/services/notifications.py#L136-L215)

## Promotional Order Quantity Tracking

For promotional orders using Buy 1 Take 1 offers, the system tracks both the quantity the customer paid for and the total quantity delivered. This distinction is crucial because promotional orders may print more than what was paid for.

### Key Fields
- **product_quantity**: Total pieces the shop must print (paid + free)
- **product_paid_quantity**: Pieces the customer actually paid for
- **product_bonus_quantity**: Free pieces given away (calculated as product_quantity - product_paid_quantity)

### Quote Response Enhancement
When a Buy 1 Take 1 promotion applies, the quote response includes:
- paid_quantity: Number of pieces the customer pays for
- bonus_quantity: Number of free pieces added
- delivered_quantity: Total pieces to be printed (paid + bonus)

### Validation Rules
- product_paid_quantity must be ≤ product_quantity
- Bonus quantity cannot exceed per-customer allowance limits
- Buy 1 Take 1 thresholds must be met (e.g., "buy 2 get 2 free")
- Historical orders without product_paid_quantity are treated as custom orders

### Admin Updates
When administrators modify order quantities, the system automatically recalculates product_paid_quantity to maintain the promotional gift integrity while adjusting the paid count accordingly.

**Section sources**
- [models.py:101-106](file://backend/apps/orders/models.py#L101-L106)
- [models.py:161-166](file://backend/apps/orders/models.py#L161-L166)
- [views.py:378-395](file://backend/apps/orders/views.py#L378-L395)
- [views.py:2253-2264](file://backend/apps/orders/views.py#L2253-L2264)

## Dependency Analysis
- URLs depend on views for endpoint mapping
- Views depend on serializers for validation and serialization
- Views depend on models for persistence and derived properties
- Views call external services for pricing, promotions, file processing, and printer integration
- **New**: Views integrate with notification services for staff alerting
- **New**: Notifications app provides dedicated endpoints independent of orders app

```mermaid
graph LR
U["urls.py"] --> V["views.py"]
V --> S["serializers.py"]
V --> M["models.py"]
V --> PS["Pricing Services"]
V --> PR["Promotions Services"]
V --> PP["Print Prep / Processing"]
V --> PT["Printing Services"]
V --> NS["Notification Services"]
NU["notifications/urls.py"] --> NV["notifications/views.py"]
NV --> NM["notifications/models.py"]
NV --> NS
```

**Diagram sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:1-800](file://backend/apps/orders/views.py#L1-L800)
- [serializers.py:1-414](file://backend/apps/orders/serializers.py#L1-L414)
- [models.py:1-544](file://backend/apps/orders/models.py#L1-L544)
- [notification_views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [notification_models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)

**Section sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:1-800](file://backend/apps/orders/views.py#L1-L800)

## Performance Considerations
- Estimate endpoint is rate-limited to prevent abuse since it parses full uploads
- Async file processing can defer heavy work; when disabled, processing occurs synchronously
- Preview endpoints are throttled to protect resources
- Use pagination for list endpoints to limit payload sizes
- Prefer minimal fields in list responses; detailed payloads are available via detail endpoints
- **New**: Notification feed is limited to 50 entries maximum to prevent large payloads
- **New**: Staff notifications use database-level deduplication to avoid duplicate alerts

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid file or unsupported format: ensure extensions are within PREVIEWABLE_EXTENSIONS; convert Office/text to PDF if necessary
- Files not printable: convert .docx/.xlsx/.pptx to PDF or use Replace file endpoint
- Pricing locked: wait for processing to finish; avoid concurrent edits
- Promotion errors: verify promotion identifier or code; check eligibility
- Printer submission failures: order moves to on_hold; review logs and retry after resolving issues
- Tracking not found: confirm tracking_id and contact match; verify guest cookie establishment
- **New**: Missing staff notifications: verify user has admin/approver role and is active; check notification feed permissions
- **New**: Incorrect promotional quantities: verify product_paid_quantity vs product_quantity relationship; check Buy 1 Take 1 thresholds

**Section sources**
- [views.py:193-209](file://backend/apps/orders/views.py#L193-L209)
- [views.py:592-666](file://backend/apps/orders/views.py#L592-L666)
- [views.py:978-1549](file://backend/apps/orders/views.py#L978-L1549)

## Conclusion
The Orders API provides robust CRUD operations, lifecycle management, quoting, estimation, and file handling tailored for a printing service. With the addition of staff notification endpoints and enhanced promotional order quantity tracking, the system now offers real-time alerting capabilities and precise control over promotional order fulfillment. Validation and error handling are explicit, and admin actions enforce a controlled state machine. Use the workflows and schemas above to integrate clients effectively.

[No sources needed since this section summarizes without analyzing specific files]