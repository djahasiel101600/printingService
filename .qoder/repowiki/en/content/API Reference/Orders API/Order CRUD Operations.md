# Order CRUD Operations

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/orders/views.py)
- [serializers.py](file://backend/apps/orders/serializers.py)
- [models.py](file://backend/apps/orders/models.py)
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
This document provides detailed API documentation for order creation, retrieval, and listing operations in the printing service. It focuses on:
- Creating orders with files and print specifications (OrderCreateView).
- Retrieving a single order by primary key (OrderDetailView).
- Listing the authenticated user’s orders with pagination (OrderListView).

It includes request/response schemas, validation rules, error handling, authentication requirements, and practical examples for customer information, file uploads, and print specifications.

## Project Structure
The order endpoints are implemented as Django REST Framework views under the orders app. URL routing maps logical paths to view classes. Serializers define input/output structures and validation. Models define persistent data such as orders, files, and print specifications.

```mermaid
graph TB
Client["Client"] --> Router["Django URL Router<br/>orders/urls.py"]
Router --> Create["OrderCreateView<br/>POST /api/orders/"]
Router --> List["OrderListView<br/>GET /api/orders/mine/"]
Router --> Detail["OrderDetailView<br/>GET /api/orders/<pk>/"]
Create --> S1["PrintSpecificationSerializer"]
Create --> M1["Order + OrderFile + PrintSpecification"]
List --> S2["CustomerOrderListSerializer"]
Detail --> S3["OrderOwnerSerializer"]
M1 --> DB["Database"]
```

**Diagram sources**
- [urls.py:30-43](file://backend/apps/orders/urls.py#L30-L43)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:570-589](file://backend/apps/orders/views.py#L570-L589)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [serializers.py:245-315](file://backend/apps/orders/serializers.py#L245-L315)
- [models.py:27-140](file://backend/apps/orders/models.py#L27-L140)

**Section sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:570-589](file://backend/apps/orders/views.py#L570-L589)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [serializers.py:245-315](file://backend/apps/orders/serializers.py#L245-L315)
- [models.py:27-140](file://backend/apps/orders/models.py#L27-L140)

## Core Components
- OrderCreateView: Accepts multipart/form-data or JSON payloads containing one or more files, optional catalogue fields, guest contact details, promotion identifiers/codes, and print specifications. Creates an order, persists files and per-file specs, computes quotes, applies promotions, and transitions the order to awaiting payment or pending review.
- OrderDetailView: Returns order details for owners, staff, or verified guests using a scoped cookie.
- OrderListView: Lists the authenticated user’s orders with pagination via a bounded serializer.

Key serializers:
- PrintSpecificationSerializer: Validates Epson-compatible print options.
- OrderOwnerSerializer: Full order payload including payments and public file metadata.
- CustomerOrderListSerializer: Compact list payload without nested detail queries.

Key models:
- Order: Tracks lifecycle, pricing snapshots, processing state, and guest/contact info.
- OrderFile: Stores uploaded files, versions, page selection, color analysis, and print readiness.
- PrintSpecification: Maps client-facing print options to Epson parameters.

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:570-589](file://backend/apps/orders/views.py#L570-L589)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [serializers.py:245-315](file://backend/apps/orders/serializers.py#L245-L315)
- [models.py:27-140](file://backend/apps/orders/models.py#L27-L140)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)

## Architecture Overview
The order creation flow validates inputs, stages files, creates order records, computes quotes, applies promotions, and transitions the order status. The list and detail flows return serialized order data with appropriate access control.

```mermaid
sequenceDiagram
participant C as "Client"
participant V as "OrderCreateView"
participant S as "Serializers"
participant M as "Models"
participant Q as "Pricing/Promotions"
participant L as "Lifecycle"
C->>V : POST /api/orders/ (files + spec + promo + guest)
V->>S : Validate PrintSpecificationSerializer
V->>V : validate_upload_batch(files)
V->>M : Create Order + OrderFile + PrintSpecification
V->>Q : compute_quote / reserve_order_promotion
V->>L : transition_order(AWAITING_PAYMENT or PENDING_REVIEW)
V-->>C : 201 {order, quote?, processing}
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [models.py:27-140](file://backend/apps/orders/models.py#L27-L140)

## Detailed Component Analysis

### OrderCreateView
Endpoint: POST /api/orders/
Authentication: AllowAny (guest orders supported; authenticated users can place orders on their own behalf or admins on behalf of customers).
Content types: multipart/form-data or application/json.
Throttling: UploadThrottle.

Request schema (multipart/form-data):
- files: array of binary files (required).
- order_mode: string, "custom" or "catalogue". Default "custom".
- product_id: integer or slug (only when order_mode="catalogue").
- product_quantity: integer (only when order_mode="catalogue").
- promotion or promotion_id: identifier for a promotion (optional).
- promotion_code: string code (optional).
- spec: object with print specification fields (optional; see below).
- per_file_specs: array of per-file overrides (optional).
- guest_name: string (required for unauthenticated guest orders).
- guest_contact_method: choice field (email|phone|facebook).
- guest_contact_value: string (contact value).
- utm_source, utm_medium, utm_campaign, utm_content: strings (optional attribution).

Print specification fields (spec and per_file_specs):
- media_size: string from Epson paper sizes.
- media_type: string from Epson paper types.
- color_mode: "color", "mono", or "auto".
- sides: "none", "long", or "short".
- print_quality: "draft", "normal", or "high".
- copies: integer 1–99.
- borderless: boolean.
- orientation: "portrait" or "landscape".
- source: Epson paper source.
- reverse_order: boolean.
- collate: boolean.
- free_text_instructions: string.

Validation rules:
- At least one file is required.
- order_mode must be "custom" or "catalogue".
- Catalogue mode requires exactly one file and valid product_id/product_quantity.
- Promotion lookup by id/slug or code; invalid code returns 400.
- Print specification validated against Epson enums; copies range enforced.
- File upload batch validated for type, size, and legacy format hints.

Error handling:
- Missing files: 400.
- Invalid order_mode: 400.
- Catalogue mismatch: 400.
- Promotion not found: 404.
- Invalid promotion code: 400.
- Invalid spec JSON or per_file_specs not array: 400.
- Upload validation errors: 400 with structured detail.
- Promotion conflicts: 409.
- File processing errors: 400 with safe message.

Response (201 Created):
- order: serialized order (OrderOwnerSerializer).
- quote: optional quote breakdown if computed.
- processing: boolean indicating whether processing is still running.

Example successful request (multipart):
- files: [image.pdf]
- order_mode: "custom"
- spec: {media_size: "ps_a4", media_type: "pt_plainpaper", color_mode: "auto", copies: 2, borderless: false}
- per_file_specs: [{copies: 1}]
- guest_name: "Jane Doe"
- guest_contact_method: "email"
- guest_contact_value: "jane@example.com"

Example successful response (summary):
- order: {tracking_id, status, status_display, client_name, subtotal_peso, amount_paid_peso, balance_due_peso, files: [...], history: [...], created_at, ...}
- quote: {lines, gross_subtotal_peso, discount_total_peso, applied_promotions, subtotal_peso, min_partial_peso}
- processing: true/false

Example validation error:
- {"detail": "At least one file is required."}
- {"detail": "per_file_specs must be an array."}
- {"detail": "That promotion code is not valid.", "code": "invalid_code"}

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [models.py:27-140](file://backend/apps/orders/models.py#L27-L140)

### OrderDetailView
Endpoint: GET /api/orders/{pk}/
Authentication: AllowAny; access controlled by ownership or verified guest cookie.
Response: Serialized order (OrderOwnerSerializer) including files, history, and monetary fields.

Access control:
- Authenticated owner or shop staff can read.
- Verified guests use a scoped cookie established through tracking.

Example success response (summary):
- order: {tracking_id, status, status_display, client_name, subtotal_peso, amount_paid_peso, balance_due_peso, files: [...], history: [...], created_at, updated_at}

Example not found:
- 404 when the order does not exist or the requester lacks access.

**Section sources**
- [views.py:583-589](file://backend/apps/orders/views.py#L583-L589)
- [serializers.py:245-315](file://backend/apps/orders/serializers.py#L245-L315)

### OrderListView
Endpoint: GET /api/orders/mine/
Authentication: IsAuthenticated.
Pagination: Uses a shared paginator utility.
Filtering: Returns only the authenticated user’s orders; no additional query filters are exposed here.

Response: Paginated list of orders using CustomerOrderListSerializer (compact fields without nested detail queries).

Example success response (summary):
- results: [{id, tracking_id, status, status_display, client_name, subtotal_peso, amount_paid_peso, balance_due_peso, file_count, created_at, approved_at, completed_at}, ...]
- count, next, previous, num_pages (from paginator)

Example authentication failure:
- 401 when not authenticated.

**Section sources**
- [views.py:570-580](file://backend/apps/orders/views.py#L570-L580)
- [serializers.py:293-308](file://backend/apps/orders/serializers.py#L293-L308)

## Dependency Analysis
The order endpoints depend on:
- Serializers for validation and serialization.
- Models for persistence and derived properties.
- Pricing and promotion services for quoting and discounts.
- Lifecycle services for status transitions.
- Printing services for file processing and print job submission.

```mermaid
classDiagram
class OrderCreateView {
+post(request) Response
}
class OrderDetailView {
+get(request, pk) Response
}
class OrderListView {
+get(request) Response
}
class PrintSpecificationSerializer {
+validate_copies(value) int
+validate(attrs) dict
}
class OrderOwnerSerializer
class CustomerOrderListSerializer
class Order
class OrderFile
class PrintSpecification
OrderCreateView --> PrintSpecificationSerializer : "validates spec"
OrderCreateView --> Order : "creates"
OrderCreateView --> OrderFile : "persists"
OrderCreateView --> PrintSpecification : "persists"
OrderDetailView --> OrderOwnerSerializer : "serializes"
OrderListView --> CustomerOrderListSerializer : "serializes"
OrderOwnerSerializer --> Order : "reads"
CustomerOrderListSerializer --> Order : "reads"
OrderFile --> Order : "belongs_to"
PrintSpecification --> Order : "belongs_to"
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:570-589](file://backend/apps/orders/views.py#L570-L589)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [serializers.py:245-315](file://backend/apps/orders/serializers.py#L245-L315)
- [models.py:27-140](file://backend/apps/orders/models.py#L27-L140)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:570-589](file://backend/apps/orders/views.py#L570-L589)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [serializers.py:245-315](file://backend/apps/orders/serializers.py#L245-L315)
- [models.py:27-140](file://backend/apps/orders/models.py#L27-L140)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)

## Performance Considerations
- Upload throttling protects against abuse during order creation and estimate endpoints.
- Page counting and color analysis may be CPU-intensive; estimates avoid database writes and discard staged uploads promptly.
- Pagination reduces payload size for order listings.
- Asynchronous file processing can offload heavy work; synchronous path performs rendering and analysis inline before transitioning order status.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing files: Ensure at least one file is attached under the "files" field.
- Invalid order_mode: Use "custom" or "catalogue"; catalogue requires exactly one file and valid product fields.
- Promotion errors: Verify promotion id/slug or code; invalid codes return 400 with code "invalid_code".
- Spec validation: Check Epson enum values and copies range (1–99).
- File processing failures: If the file cannot be processed, correct the file format or size and retry.
- Authentication: Order list requires authentication; order detail supports guest access via tracking cookie.

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:570-589](file://backend/apps/orders/views.py#L570-L589)

## Conclusion
The order CRUD endpoints provide robust creation, retrieval, and listing capabilities with strong validation, flexible authentication (including guest orders), and comprehensive error handling. Print specifications are validated against Epson-compatible options, and quotes/promotions are integrated into the creation flow. Use the provided schemas and examples to implement reliable clients.

[No sources needed since this section summarizes without analyzing specific files]