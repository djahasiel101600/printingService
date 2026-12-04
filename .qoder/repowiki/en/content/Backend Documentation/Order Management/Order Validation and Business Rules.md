# Order Validation and Business Rules

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/orders/views.py)
- [serializers.py](file://backend/apps/orders/serializers.py)
- [models.py](file://backend/apps/orders/models.py)
- [validation.py](file://backend/apps/orders/services/validation.py)
- [validators.py](file://backend/apps/catalogue/validators.py)
- [settings.py](file://backend/print_service/settings.py)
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
This document explains how order validation and business rules are enforced across the printing service. It covers validation for order creation, modification, and submission; file requirements; pricing constraints; user permissions; the validation pipeline; custom validators; error message formatting; quantity limits; file size and format rules; and integration with the API layer for consistent error responses. The goal is to make the validation behavior predictable, auditable, and safe for both customers and shop staff.

## Project Structure
Order validation spans several layers:
- API views handle request parsing, permission checks, and orchestration.
- Serializers validate print specifications and financial adjustments.
- A dedicated synchronous validation module inspects uploaded files before they become payable.
- Catalogue validators enforce product-level quantity and default specification rules.
- Models define extension sets, printable formats, and derived properties used by validation logic.
- Settings define upload limits that drive validation thresholds.

```mermaid
graph TB
Client["Client"] --> Views["Order API Views"]
Views --> SpecSer["PrintSpecificationSerializer"]
Views --> ValSvc["Upload Validation Service"]
ValSvc --> Storage["Staged Uploads"]
Views --> CatalogueVal["Catalogue Quantity Validator"]
Views --> Pricing["Pricing & Quotation"]
Views --> Lifecycle["Order Lifecycle"]
Views --> Response["Consistent Error Responses"]
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [validation.py:69-158](file://backend/apps/orders/services/validation.py#L69-L158)
- [validators.py:95-108](file://backend/apps/catalogue/validators.py#L95-L108)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [validation.py:69-158](file://backend/apps/orders/services/validation.py#L69-L158)
- [validators.py:95-108](file://backend/apps/catalogue/validators.py#L95-L108)
- [models.py:260-277](file://backend/apps/orders/models.py#L260-L277)
- [settings.py:353-374](file://backend/print_service/settings.py#L353-L374)

## Core Components
- Print specification validation enforces Epson-compatible values and copy ranges.
- Upload validation stages files, checks counts, sizes, duplicates, extensions, and content integrity.
- Catalogue quantity validation enforces minimum and maximum product quantities.
- Order views integrate these validations into creation, estimation, editing, reupload, and submission flows.
- Error handling uses stable codes and messages for consistent API responses.

Key responsibilities:
- `PrintSpecificationSerializer`: validates copies and Epson parameter choices.
- `validate_upload_batch` / `validate_staged_upload`: stage, size-check, duplicate-check, signature/content validation.
- `validate_quantity`: enforce product min/max quantity bounds.
- `OrderCreateView`, `OrderEstimateView`, `OrderFileEditView`, `OrderFileReuploadView`: orchestrate validation and return structured errors.

**Section sources**
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [validation.py:37-158](file://backend/apps/orders/services/validation.py#L37-L158)
- [validators.py:95-108](file://backend/apps/catalogue/validators.py#L95-L108)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)

## Architecture Overview
The validation pipeline runs early and consistently across endpoints that accept uploads or modify orders.

```mermaid
sequenceDiagram
participant C as "Client"
participant V as "OrderCreateView"
participant S as "PrintSpecificationSerializer"
participant U as "validate_upload_batch"
participant P as "Pricing & Quotation"
participant L as "Lifecycle"
C->>V : POST /orders (files + spec + optional promotion)
V->>S : Validate per-file specs
S-->>V : Validated spec defaults
V->>U : Stage and validate all files
U-->>V : ValidatedUpload list or UploadValidationError
V->>P : Compute quote / reserve promotions
P-->>V : Quote or PromotionError
V->>L : Transition order to awaiting payment or pending review
L-->>V : Updated order state
V-->>C : 201 Created with order + quote or error response
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [validation.py:69-158](file://backend/apps/orders/services/validation.py#L69-L158)

## Detailed Component Analysis

### Upload Validation Pipeline
The upload validation pipeline ensures only safe, supported, and within-limit files enter an order. It performs:
- Count and aggregate size checks against settings.
- Extension allowlist and legacy rejection.
- Per-file staging and size enforcement.
- Duplicate detection via checksum.
- Content-type signature verification and structural validation per type (PDF, image, Office, text).
- Stable error codes and messages for client handling.

```mermaid
flowchart TD
Start(["Start validate_upload_batch"]) --> CheckCount["Check file count <= MAX_ORDER_FILES"]
CheckCount --> |Fail| TooMany["Return 'too_many_files'"]
CheckCount --> Aggregate["Compute declared total vs MAX_ORDER_UPLOAD_MB"]
Aggregate --> |Fail| AggExceeded["Return 'aggregate_size_exceeded'"]
Aggregate --> LoopFiles["For each uploaded file"]
LoopFiles --> ExtCheck{"Extension allowed?"}
ExtCheck --> |No| Unsupported["Return 'unsupported_file_type'"]
ExtCheck --> Legacy{"Legacy extension?"}
Legacy --> |Yes| LegacyErr["Return 'legacy_file_type'"]
Legacy --> Stage["Stage upload"]
Stage --> SizeOK{"Within per-file limit?"}
SizeOK --> |No| FileTooLarge["Return 'file_too_large'"]
SizeOK --> DupCheck{"Checksum duplicate?"}
DupCheck --> |Yes| DupErr["Return 'duplicate_file'"]
DupCheck --> Content["Validate content by extension"]
Content --> PDF{"PDF?"}
PDF --> |Yes| PdfValid["Signature + pages + mediabox OK"]
PDF --> |No| Image{"Image?"}
Image --> |Yes| ImgValid["Signature + verify + dimensions OK"]
Image --> |No| Office{"Office ZIP?"}
Office --> |Yes| OffValid["ZIP + main XML + CRC OK"]
Office --> |No| Text{"Text?"}
Text --> |Yes| TxtValid["UTF-8 + no control chars"]
Text --> |No| Unsupported2["Return 'unsupported_file_type'"]
PdfValid --> Next["Collect ValidatedUpload"]
ImgValid --> Next
OffValid --> Next
TxtValid --> Next
Next --> More{"More files?"}
More --> |Yes| LoopFiles
More --> |No| FinalAgg["Recheck actual total vs limit"]
FinalAgg --> |Fail| AggExceeded
FinalAgg --> Done(["Return validated list"])
```

**Diagram sources**
- [validation.py:69-158](file://backend/apps/orders/services/validation.py#L69-L158)
- [validation.py:169-251](file://backend/apps/orders/services/validation.py#L169-L251)
- [settings.py:353-374](file://backend/print_service/settings.py#L353-L374)

**Section sources**
- [validation.py:37-158](file://backend/apps/orders/services/validation.py#L37-L158)
- [validation.py:169-251](file://backend/apps/orders/services/validation.py#L169-L251)
- [settings.py:353-374](file://backend/print_service/settings.py#L353-L374)

### Print Specification Validation
Print specifications must map to Epson Connect v2 parameters. The serializer enforces:
- Copies range 1–99.
- Allowed values for media size, media type, color mode, sides, print quality, source, and orientation.
- Catalogue products may override or constrain defaults through effective product spec logic.

```mermaid
classDiagram
class PrintSpecificationSerializer {
+validate_copies(value) int
+validate(attrs) dict
}
class EPSON_CONSTANTS {
+EPSON_PAPER_SIZES
+EPSON_PAPER_TYPES
+EPSON_COLOR_MODES
+EPSON_DOUBLE_SIDED
+EPSON_PAPER_QUALITIES
+EPSON_PAPER_SOURCES
}
PrintSpecificationSerializer --> EPSON_CONSTANTS : "validates against"
```

**Diagram sources**
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)

**Section sources**
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)

### Catalogue Quantity Validation
When creating catalogue orders, product quantity must satisfy product-defined bounds:
- Whole number requirement.
- Minimum quantity enforcement.
- Optional maximum quantity enforcement.

```mermaid
flowchart TD
QStart(["validate_quantity(product, value)"]) --> BoolCheck{"Is boolean?"}
BoolCheck --> |Yes| ErrBool["Raise ValidationError: whole number"]
BoolCheck --> |No| TryInt["Try int(value)"]
TryInt --> IntOk{"Parsed?"}
IntOk --> |No| ErrInt["Raise ValidationError: whole number"]
IntOk --> FloatCheck{"Float but not integer?"}
FloatCheck --> |Yes| ErrFloat["Raise ValidationError: whole number"]
FloatCheck --> MinCheck{"value >= min_quantity?"}
MinCheck --> |No| ErrMin["Raise ValidationError: at least min_quantity"]
MinCheck --> MaxCheck{"max_quantity set and value > max?"}
MaxCheck --> |Yes| ErrMax["Raise ValidationError: at most max_quantity"]
MaxCheck --> Return(["Return int(value)"])
```

**Diagram sources**
- [validators.py:95-108](file://backend/apps/catalogue/validators.py#L95-L108)

**Section sources**
- [validators.py:95-108](file://backend/apps/catalogue/validators.py#L95-L108)

### Order Creation Flow and Integration Points
Order creation integrates multiple validations:
- Request parsing and permission checks.
- Catalogue product lookup and quantity validation.
- Guest contact snapshot validation for unauthenticated users.
- Promotion identifier/code resolution.
- Specification validation and per-file spec merging.
- Upload batch validation.
- Atomic order and file creation, processing queueing or synchronous processing.
- Repricing and promotion reservation.
- Status transition to awaiting payment or pending review.

```mermaid
sequenceDiagram
participant Client as "Client"
participant View as "OrderCreateView"
participant Cat as "Catalogue Validators"
participant Spec as "PrintSpecificationSerializer"
participant Up as "validate_upload_batch"
participant Price as "Pricing & Promotions"
participant Life as "Lifecycle"
Client->>View : POST /orders
View->>Cat : validate_quantity(product, qty)
Cat-->>View : quantity or ValidationError
View->>Spec : Validate spec + per_file_specs
Spec-->>View : valid defaults
View->>Up : Stage and validate files
Up-->>View : ValidatedUpload or UploadValidationError
View->>Price : Reserve promotion / compute quote
Price-->>View : Quote or PromotionError
View->>Life : Transition order status
Life-->>View : Updated order
View-->>Client : 201 Created with order + quote
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [validation.py:69-158](file://backend/apps/orders/services/validation.py#L69-L158)
- [validators.py:95-108](file://backend/apps/catalogue/validators.py#L95-L108)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)

### Modification and Submission Rules
- File edits are gated by editable statuses and ownership checks.
- Edits trigger analysis, repricing, and optional async processing.
- Reupload is restricted to revision-requested orders and requires ownership proof.
- Admin actions enforce transitions, printable file requirements, and printer submission outcomes.

Key behaviors:
- `OrderFileEditView`: validates edit action, applies changes, updates analysis and pricing.
- `OrderFileReuploadView`: snapshots previous version, validates replacement, recomputes page counts and analysis.
- `AdminOrderActionView`: enforces allowed transitions, printable file checks, and printer submission results.

**Section sources**
- [views.py:592-665](file://backend/apps/orders/views.py#L592-L665)
- [views.py:1555-1600](file://backend/apps/orders/views.py#L1555-L1600)
- [views.py:978-1321](file://backend/apps/orders/views.py#L978-L1321)

### File Requirements, Supported Formats, and Limits
Supported previewable extensions include PDF, images, Office documents, and text. Printable extensions are narrower (PDF and images). Legacy binary Office formats are rejected with guidance to use modern equivalents.

Limits:
- Per-file size limit from settings.
- Aggregate order size limit from settings.
- Maximum number of files per order from settings.
- Duplicate content detection via checksum.

Content validation:
- PDF: signature check, encryption and empty-page rejection, mediabox dimension checks.
- Images: signature check, decode verification, non-zero dimensions.
- Office: ZIP container, required main part XML, optional content types XML, CRC verification.
- Text: UTF-8 decoding, no unsupported control characters, active HTML/XML rejection.

**Section sources**
- [models.py:260-277](file://backend/apps/orders/models.py#L260-L277)
- [validation.py:69-158](file://backend/apps/orders/services/validation.py#L69-L158)
- [validation.py:169-251](file://backend/apps/orders/services/validation.py#L169-L251)
- [settings.py:353-374](file://backend/print_service/settings.py#L353-L374)

### Pricing Constraints and Calculations
Pricing is computed after successful validation and file processing:
- Subtotal, gross subtotal, discount totals, and promotion lines are included in quotes.
- Minimum partial payment percentage is derived from pricing settings.
- Promotion evaluation can fail with a stable code and detail.

Integration points:
- `OrderCreateView` computes quote and reserves promotions atomically.
- `QuoteView` provides live previews without persisting orders.
- Serializer exposes peso conversions and breakdown fields.

**Section sources**
- [views.py:84-128](file://backend/apps/orders/views.py#L84-L128)
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [serializers.py:245-290](file://backend/apps/orders/serializers.py#L245-L290)

### User Permissions and Access Control
- Order creation accepts anonymous clients with guest contact validation.
- Admin-only operations require shop admin role.
- Staff approvers can review and approve orders without changing pricing or credentials.
- Ownership checks ensure guests can only access their own orders via tracking ID and contact.

Permission classes:
- `IsShopAdmin`: configuration and sensitive operations.
- `IsShopStaff`: order review and approval.

**Section sources**
- [views.py:212-264](file://backend/apps/orders/views.py#L212-L264)
- [views.py:833-860](file://backend/apps/orders/views.py#L833-L860)
- [views.py:925-975](file://backend/apps/orders/views.py#L925-L975)

### Custom Validators and Error Message Formatting
Custom validation exceptions provide stable codes:
- `UploadValidationError` carries `code` and `detail`.
- API views convert these into consistent JSON responses with HTTP 400.
- Catalogue validators raise Django `ValidationError` with human-readable messages.
- Financial adjustment serializers reject zero deltas and log audit details on failure.

Error patterns:
- Validation failures return `{ "detail": "...", "code": "..." }`.
- Promotion errors return `{ "detail": "...", "code": "..." }` with HTTP 409 when appropriate.
- Safe file errors avoid leaking internal details while guiding clients.

**Section sources**
- [validation.py:37-47](file://backend/apps/orders/services/validation.py#L37-L47)
- [views.py:166-169](file://backend/apps/orders/views.py#L166-L169)
- [serializers.py:336-344](file://backend/apps/orders/serializers.py#L336-L344)
- [validators.py:39-68](file://backend/apps/catalogue/validators.py#L39-L68)

## Dependency Analysis
Validation depends on:
- Settings for upload limits.
- Printing constants for Epson parameter validation.
- Catalogue product definitions for quantity bounds.
- Pricing settings for minimum partial calculations.
- Lifecycle services for order transitions.

```mermaid
graph LR
Settings["Settings (MAX_UPLOAD_MB, MAX_ORDER_FILES, MAX_ORDER_UPLOAD_MB)"] --> UploadVal["validate_upload_batch"]
EpsonConst["Epson Constants"] --> SpecSer["PrintSpecificationSerializer"]
Product["Catalogue Product"] --> QtyVal["validate_quantity"]
PricingSet["PricingSettings"] --> Quote["compute_quote / _quote_response"]
UploadVal --> Views["OrderCreateView"]
SpecSer --> Views
QtyVal --> Views
Quote --> Views
```

**Diagram sources**
- [settings.py:353-374](file://backend/print_service/settings.py#L353-L374)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [validators.py:95-108](file://backend/apps/catalogue/validators.py#L95-L108)
- [views.py:84-128](file://backend/apps/orders/views.py#L84-L128)

**Section sources**
- [settings.py:353-374](file://backend/print_service/settings.py#L353-L374)
- [serializers.py:19-47](file://backend/apps/orders/serializers.py#L19-L47)
- [validators.py:95-108](file://backend/apps/catalogue/validators.py#L95-L108)
- [views.py:84-128](file://backend/apps/orders/views.py#L84-L128)

## Performance Considerations
- Estimate endpoint rate-limits page counting to prevent abuse.
- Upload validation avoids database writes until necessary and cleans up staged uploads on failure.
- Asynchronous file processing reduces request latency during creation; synchronous path processes immediately for small jobs.
- Duplicate detection uses checksums to avoid redundant processing.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common validation failures and resolutions:
- Missing files: Ensure at least one file is attached.
- Too many files: Reduce the number of attachments to meet the configured maximum.
- Aggregate size exceeded: Split large orders or reduce total bytes.
- Unsupported file type: Use PDF, JPEG/PNG/WebP, modern Office formats, or plain text.
- Legacy file type: Convert legacy Office binaries to modern equivalents.
- File too large: Compress or split content to meet per-file limits.
- Duplicate file content: Remove repeated files; the system detects identical checksums.
- Invalid PDF: Ensure the PDF is not encrypted, has pages, and valid mediabox dimensions.
- Invalid image: Verify the image decodes correctly and has positive dimensions.
- Invalid Office document: Confirm ZIP structure, main XML parts, and CRC integrity.
- Invalid text document: Use UTF-8 encoding and avoid control characters.
- Quantity out of range: Adjust product quantity to meet min/max bounds.
- Promotion not found or invalid code: Verify promotion identifier or code.
- Pricing locked: Wait for pricing to settle or retry after processing completes.

Error response shape:
- `{ "detail": "Human-readable message", "code": "stable_code" }`
- HTTP status varies by context (400 for validation, 409 for conflicts, 404 for missing resources).

**Section sources**
- [validation.py:37-47](file://backend/apps/orders/services/validation.py#L37-L47)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [validators.py:95-108](file://backend/apps/catalogue/validators.py#L95-L108)

## Conclusion
Order validation and business rule enforcement are implemented through a layered pipeline that validates inputs early, enforces file safety, respects pricing and quantity constraints, and returns consistent, actionable errors. The design separates concerns between API orchestration, specification validation, upload inspection, catalogue rules, and lifecycle transitions, making the system robust, auditable, and maintainable.

[No sources needed since this section summarizes without analyzing specific files]