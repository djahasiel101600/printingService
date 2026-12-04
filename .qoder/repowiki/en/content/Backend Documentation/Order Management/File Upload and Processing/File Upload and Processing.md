# File Upload and Processing

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/orders/models.py)
- [views.py](file://backend/apps/orders/views.py)
- [urls.py](file://backend/apps/orders/urls.py)
- [tasks.py](file://backend/apps/orders/tasks.py)
- [color_analysis.py](file://backend/apps/orders/services/color_analysis.py)
- [serializers.py](file://backend/apps/orders/serializers.py)
- [test_revision_reupload.py](file://backend/apps/orders/test_revision_reupload.py)
- [test_estimate.py](file://backend/apps/orders/test_estimate.py)
- [media.py](file://backend/apps/common/media.py)
- [criteria.py](file://backend/apps/common/criteria.py)
- [print_service_urls.py](file://backend/print_service/urls.py)
- [test_criteria.py](file://backend/apps/orders/test_criteria.py)
</cite>

## Update Summary
**Changes Made**
- Added comprehensive documentation for the merged validation criteria system that enforces minimum/maximum file sizes, required file types (MIME restrictions), and minimum resolution requirements.
- Updated file type validation section to document the new MIME-based validation system with closed allow-lists.
- Enhanced size limits documentation to include both minimum and maximum file size constraints through the criteria engine.
- Added detailed coverage of the resolution validation system for images with dimension checking.
- Updated error handling examples to include criteria validation failures and structured rejection responses.
- Added new sections covering the criteria merging logic between products and promotions.

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Validation Criteria System](#validation-criteria-system)
7. [Security Model and Media Serving](#security-model-and-media-serving)
8. [Dependency Analysis](#dependency-analysis)
9. [Performance Considerations](#performance-considerations)
10. [Troubleshooting Guide](#troubleshooting-guide)
11. [Conclusion](#conclusion)

## Introduction
This document explains the file upload and processing pipeline for print orders. It covers how files are validated, analyzed, previewed, converted, and printed; how revisions are versioned and archived; and how errors are handled. The system now implements a strict security model where only the catalogue subtree is publicly accessible while all other uploaded documents remain private through ownership-checked API endpoints. Additionally, the system enforces comprehensive validation criteria including minimum/maximum file sizes, required file types (MIME restrictions), and minimum resolution requirements through a unified criteria validation system.

## Project Structure
The upload and processing logic lives primarily in the Orders application:
- Models define order entities, uploaded files, versions, and print specifications.
- Views implement REST endpoints for creating orders, estimating pages, editing files, previewing content, reuploading during revisions, and administrative actions.
- Services perform color analysis, page counting, document rendering, print preparation, and queueing.
- Celery tasks schedule background processing and maintenance jobs.
- URL routing wires endpoints to view classes with secure media serving.
- Shared criteria validation engine provides reusable validation rules for products and promotions.

```mermaid
graph TB
Client["Client"] --> API["REST API<br/>OrderCreateView / OrderEstimateView / Reupload"]
API --> Validation["Upload Validation<br/>validate_upload_batch"]
API --> Criteria["Criteria Validation<br/>evaluate_rules / merge_rules"]
API --> Storage["Storage Helpers<br/>stage_bytes / activate_staged_upload"]
API --> Processing["Processing Pipeline<br/>page_count_for / analyze_* / render_document / rebuild_print_file"]
Processing --> Color["Color Analysis<br/>analyze_image / analyze_pdf / analyze_document_pages"]
Processing --> Preview["Preview Generation<br/>build_preview"]
Processing --> PrintPrep["Print Preparation<br/>prepare_order_for_print / print_area_label"]
API --> Queue["Celery Queue<br/>process_order_task"]
Queue --> Processing
API --> Response["Response<br/>Order + Quote + Processing Status"]
Media["Secure Media Serving<br/>private_file_response / public_catalogue_media"]
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:517-567](file://backend/apps/orders/views.py#L517-L567)
- [views.py:1555-1700](file://backend/apps/orders/views.py#L1555-L1700)
- [tasks.py:1-25](file://backend/apps/orders/tasks.py#L1-L25)
- [color_analysis.py:73-234](file://backend/apps/orders/services/color_analysis.py#L73-L234)
- [media.py:58-82](file://backend/apps/common/media.py#L58-L82)
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)

**Section sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [tasks.py:1-25](file://backend/apps/orders/tasks.py#L1-L25)

## Core Components
- OrderFile: Represents an uploaded file with metadata such as type, size, checksum, page count, color analysis, edit history, and print readiness.
- OrderFileVersion: Immutable snapshot of a superseded upload used for audit and archival.
- PrintSpecification: Per-order or per-file print options mapped to printer parameters.
- OrderStatusHistory: Audit trail for order state transitions.
- CriterionUpload: Data structure representing uploads evaluated against validation criteria.
- CriterionFailure: Structured failure response for validation criterion violations.

Key behaviors:
- Extension validation restricts uploads to previewable formats.
- Page counting supports PDFs, images, and documents.
- Color analysis determines mono vs color per page with confidence levels.
- Edit actions (crop/split/resize/center) are recorded and applied to produce edited artifacts.
- Print-ready selection prefers final or edited artifacts when valid.
- Validation criteria enforce minimum/maximum file sizes, required MIME types, and minimum image resolutions.

**Section sources**
- [models.py:284-463](file://backend/apps/orders/models.py#L284-L463)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [criteria.py:60-84](file://backend/apps/common/criteria.py#L60-L84)

## Architecture Overview
The pipeline has two modes:
- Synchronous mode: Immediate processing during order creation or edits.
- Asynchronous mode: Background processing via Celery tasks.

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "OrderCreateView"
participant Validator as "validate_upload_batch"
participant Criteria as "Criteria Validation"
participant Storage as "Storage Helpers"
participant Model as "Order / OrderFile"
participant Pipeline as "Processing Pipeline"
participant Color as "Color Analysis"
participant Preview as "Document Preview"
participant PrintPrep as "Print Prep"
participant Queue as "Celery Task"
Client->>API : POST /api/orders/ (multipart)
API->>Validator : Validate files
Validator-->>API : Validated items
API->>Criteria : evaluate_rules(merged_criteria, uploads)
Criteria-->>API : Failures or success
alt Criteria failed
API-->>Client : 400 criteria_not_met
else Criteria passed
API->>Storage : stage_bytes / activate_staged_upload
API->>Model : Create Order + OrderFile rows
alt Async enabled
API->>Queue : queue_order_processing(order, files)
Queue->>Pipeline : process_order(order_id, key, file_ids)
else Sync
API->>Pipeline : page_count_for / ensure_order_file_analysis / rebuild_print_file
Pipeline->>Color : analyze_image / analyze_pdf / analyze_document_pages
Pipeline->>Preview : build_preview (documents)
Pipeline->>PrintPrep : prepare_order_for_print / print_area_label
end
API-->>Client : 201 Created + order + quote + processing status
end
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [tasks.py:1-25](file://backend/apps/orders/tasks.py#L1-L25)
- [color_analysis.py:73-234](file://backend/apps/orders/services/color_analysis.py#L73-L234)
- [criteria.py:353-362](file://backend/apps/common/criteria.py#L353-L362)

## Detailed Component Analysis

### OrderFile Model Implementation
OrderFile stores the original upload plus optional edited and final artifacts. It tracks:
- File type classification (PDF, image, document).
- Content type, size, checksum.
- Page count and selected pages.
- Color analysis results and per-page overrides.
- Edit action history and admin flags indicating conversion/rendering.
- Current version counter for revision workflows.

Properties provide safe accessors:
- extension: derived from file name.
- print_ready: requires ready processing status and, for documents, an edited or final artifact.
- selected_pages and selected_page_count: normalized page lists and billing counts.
- print_file and print_content_type: resolve the best artifact for printing.

```mermaid
classDiagram
class OrderFile {
+string file_name
+string file_type
+string content_type
+int size
+string checksum
+int page_count
+dict color_analysis
+dict color_page_overrides
+list edit_actions
+list page_selection
+bool replaced_by_admin
+bool rendered_by_admin
+int current_version
+extension() string
+print_ready() bool
+selected_pages() list[int]
+selected_page_count() int
+print_file() Field
+print_file_name() string
+print_content_type() string
}
class OrderFileVersion {
+int version_number
+string file_name
+string file_type
+string content_type
+int size
+int page_count
+list edit_actions
+uploaded_by
+created_at
}
class PrintSpecification {
+string media_size
+string media_type
+string color_mode
+string sides
+string print_quality
+int copies
+bool borderless
+string orientation
+string source
+bool reverse_order
+bool collate
+string free_text_instructions
}
OrderFile "1" o-- "*" OrderFileVersion : "versions"
PrintSpecification "1" o-- "1" OrderFile : "order_file"
```

**Diagram sources**
- [models.py:284-463](file://backend/apps/orders/models.py#L284-L463)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)

**Section sources**
- [models.py:284-463](file://backend/apps/orders/models.py#L284-L463)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)

### File Type Validation, Size Limits, and Security Checks
Validation occurs early in the pipeline with enhanced criteria-based enforcement:
- Allowed extensions are enforced by a validator on the file field and by batch validation utilities.
- Legacy Office formats (doc/xls/ppt) are rejected at upload time with guidance to use modern equivalents.
- Size limits are enforced through throttling and validation helpers; oversized files return structured errors.
- Unsupported types and corrupted files result in safe error responses without persisting data.
- **Updated**: Validation criteria now enforce minimum/maximum file sizes, required MIME types, and minimum image resolutions through a unified criteria system.

Endpoints involved:
- Order creation validates all files before creating records.
- Estimate endpoint applies the same extension/size rules without writing to disk or DB.
- Reupload endpoint validates replacement files against existing order constraints.

Practical examples:
- Unsupported extension returns a 400 with a descriptive detail and code.
- Legacy format returns a 400 hinting the modern alternative.
- Oversized file returns a 400 with an "exceeds" message.
- **Updated**: Minimum file size violation returns structured failure with required bytes and actual sizes.
- **Updated**: Maximum file size violation returns structured failure with upper bound exceeded.
- **Updated**: Resolution requirement violation returns structured failure with required dimensions and actual measurements.

**Section sources**
- [models.py:256-278](file://backend/apps/orders/models.py#L256-L278)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:517-567](file://backend/apps/orders/views.py#L517-L567)
- [test_estimate.py:62-95](file://backend/apps/orders/test_estimate.py#L62-L95)
- [criteria.py:292-327](file://backend/apps/common/criteria.py#L292-L327)

### Multi-Stage Processing Workflow
Processing stages include:
- Page detection: Count pages for PDFs, images, and documents using dedicated helpers.
- Color analysis: Analyze each page's color presence and confidence; cache results keyed by source digest or document version.
- Preview generation: Extract text/structure from Office/text documents for UI display.
- Format conversion: Render documents into printable artifacts when needed; mark them as rendered or replaced by admin.
- Print preparation: Compute print area labels, select the correct artifact, and validate print readiness.

Synchronous path:
- During order creation or edits, the pipeline runs immediately if async processing is disabled or pricing is locked.

Asynchronous path:
- When async processing is enabled, the order is queued; a Celery task executes processing and updates statuses.

```mermaid
flowchart TD
Start(["Start"]) --> Validate["Validate extension and size"]
Validate --> |Valid| CriteriaCheck["Evaluate validation criteria"]
Validate --> |Invalid| Error["Return 400 with code"]
CriteriaCheck --> |Failed| CriteriaError["Return 400 criteria_not_met"]
CriteriaCheck --> |Passed| CountPages["Count pages"]
CountPages --> AnalyzeColor["Analyze color per page"]
AnalyzeColor --> PreviewDoc{"Is document?"}
PreviewDoc --> |Yes| BuildPreview["Build text preview"]
PreviewDoc --> |No| SkipPreview["Skip preview"]
BuildPreview --> PreparePrint["Prepare print artifact"]
SkipPreview --> PreparePrint
PreparePrint --> Ready{"Print ready?"}
Ready --> |Yes| Success["Mark ready and update quote"]
Ready --> |No| Failed["Mark failed and log error"]
Success --> End(["End"])
Failed --> End
Error --> End
CriteriaError --> End
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:517-567](file://backend/apps/orders/views.py#L517-L567)
- [color_analysis.py:73-234](file://backend/apps/orders/services/color_analysis.py#L73-L234)
- [criteria.py:353-362](file://backend/apps/common/criteria.py#L353-L362)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:517-567](file://backend/apps/orders/views.py#L517-L567)
- [color_analysis.py:73-234](file://backend/apps/orders/services/color_analysis.py#L73-L234)

### Versioning System and Archival Strategies
Revisions preserve history:
- On reupload, the previous OrderFile bytes are archived into OrderFileVersion with a unique version number.
- The live OrderFile row is updated with new metadata and cleared derived artifacts.
- current_version increments; versions are ordered and constrained to be unique per order file.
- Audit notes record client uploads without changing order status unless resubmission occurs.

Archival strategy:
- Archived files are stored under a per-order, per-version path that includes the order tracking ID and version index.
- Derived artifacts (edited/final) are discarded with the old version since they derive from the superseded bytes.

Resubmission behavior:
- After reupload, clients may resubmit to move the order back to pending review; ownership proof is required.
- Resubmission outside revision_requested is rejected with a conflict response.

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "OrderFileReuploadView"
participant Storage as "Storage Helpers"
participant Model as "OrderFile / OrderFileVersion"
participant Audit as "Order History"
Client->>API : POST /orders/{id}/files/{fid}/reupload/
API->>API : Check order.status == REVISION_REQUESTED
API->>Storage : Archive old bytes -> versions path
API->>Model : Create OrderFileVersion(version_number=current_version)
API->>Model : Update OrderFile (new file, metadata, clear derived)
API->>Audit : Log note "Client uploaded vN of 'name'"
API-->>Client : 200 OK (status remains REVISION_REQUESTED)
```

**Diagram sources**
- [views.py:1555-1700](file://backend/apps/orders/views.py#L1555-L1700)
- [models.py:421-463](file://backend/apps/orders/models.py#L421-L463)
- [test_revision_reupload.py:125-167](file://backend/apps/orders/test_revision_reupload.py#L125-L167)

**Section sources**
- [views.py:1555-1700](file://backend/apps/orders/views.py#L1555-L1700)
- [models.py:421-463](file://backend/apps/orders/models.py#L421-L463)
- [test_revision_reupload.py:125-167](file://backend/apps/orders/test_revision_reupload.py#L125-L167)

### Practical Examples of Endpoints, Callbacks, and Errors

#### Upload Endpoints
- Create order: POST /api/orders/ accepts multipart files, per-file specs, and optional promotion data. Returns created order, quote, and processing status.
- Estimate pages: POST /api/orders/estimate/ validates and analyzes without persisting; returns per-file estimates including color analysis and print readiness.
- Reupload during revision: POST /api/orders/{order_pk}/files/{file_pk}/reupload/ archives previous version and updates live file.

#### Processing Callbacks
- Synchronous mode: Order creation calls page counting, color analysis, and print preparation directly.
- Asynchronous mode: Order creation queues a Celery task; tasks execute processing and update order/file statuses.

#### Error Handling
- Unsupported extension: 400 with "unsupported file type".
- Legacy Office format: 400 with hint to use .docx/.xlsx/.pptx.
- Oversized file: 400 with "exceeds" message.
- Corrupted/unreadable file: 400 with generic invalid_file detail.
- Reupload outside revision_requested: 409 conflict.
- Missing file field: 400 with attachment requirement.
- **Updated**: Criteria validation failure: 400 with "criteria_not_met" code and structured failures array containing type, required, actual, and hint fields.

```mermaid
flowchart TD
A["POST /api/orders/"] --> B["validate_upload_batch"]
B --> C{"Extension allowed?"}
C --> |No| E1["400 unsupported file type"]
C --> |Yes| D["Create Order + OrderFile"]
D --> F{"Async enabled?"}
F --> |Yes| G["queue_order_processing"]
F --> |No| H["Sync processing"]
H --> I["page_count_for / analyze_* / rebuild_print_file"]
G --> J["Celery process_order_task"]
J --> I
I --> K["Update processing_status + quote"]
K --> L["201 Created"]
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [tasks.py:1-25](file://backend/apps/orders/tasks.py#L1-L25)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:517-567](file://backend/apps/orders/views.py#L517-L567)
- [views.py:1555-1700](file://backend/apps/orders/views.py#L1555-L1700)
- [test_estimate.py:62-95](file://backend/apps/orders/test_estimate.py#L62-L95)

## Validation Criteria System

**Updated** Added comprehensive documentation for the merged validation criteria system that enforces minimum/maximum file sizes, required file types (MIME restrictions), and minimum resolution requirements.

### Criteria Engine Architecture

The validation criteria system provides a unified approach to enforcing business rules across products and promotions:

- **Closed MIME Allow-list**: Only predefined MIME types are accepted (JPEG, PNG, WebP, GIF, PDF, Office formats, plain text, Markdown, CSV).
- **Rule Types**: Supports minimum_files, required_file_type, minimum_file_size, maximum_file_size, min_resolution, and required_fields.
- **Strictest-Wins Merging**: Product and promotion rules are merged with the most restrictive bounds taking precedence.
- **Structured Failures**: Each validation failure includes type, required values, actual values, and human-readable hints.

```mermaid
flowchart TD
ProductRules["Product Rules"] --> Merge["merge_rules()"]
PromotionRules["Promotion Rules"] --> Merge
Merge --> StrictestWins["Strictest Bounds Win"]
StrictestWins --> Evaluate["evaluate_rules()"]
Evaluate --> Uploads["CriterionUpload[]"]
Evaluate --> FieldValues["Field Values"]
Evaluate --> Failures["CriterionFailure[]"]
Failures --> Rejection["_criteria_rejection()"]
```

**Diagram sources**
- [criteria.py:173-223](file://backend/apps/common/criteria.py#L173-L223)
- [criteria.py:353-362](file://backend/apps/common/criteria.py#L353-L362)
- [views.py:242-264](file://backend/apps/orders/views.py#L242-L264)

### Supported Validation Rules

#### File Type Restrictions (required_file_type)
- Enforces specific MIME types through a closed allow-list.
- Accepts multiple MIME types in a single rule.
- Provides detailed error messages with expected vs actual types.
- Example: `{"type": "required_file_type", "accept": ["image/jpeg", "image/png"]}`

#### File Size Constraints (minimum_file_size / maximum_file_size)
- Enforces minimum and maximum file size bounds in bytes.
- Supports large files up to 1GB maximum.
- Returns structured failures with required bytes and actual file sizes.
- Examples: 
  - `{"type": "minimum_file_size", "bytes": 1024}` (minimum 1KB)
  - `{"type": "maximum_file_size", "bytes": 10485760}` (maximum 10MB)

#### Image Resolution Requirements (min_resolution)
- Enforces minimum width and height dimensions for images.
- Automatically detects image dimensions using PIL when needed.
- Skips dimension checks for non-image files or unknown dimensions.
- Example: `{"type": "min_resolution", "width": 600, "height": 600}`

#### Order-Level Fields (required_fields)
- Validates customer-provided fields like guest_name, instructions, contact details.
- Automatically satisfies fields from registered accounts.
- Supports custom field names from a predefined allow-list.
- Example: `{"type": "required_fields", "fields": ["guest_name", "instructions"]}`

### Criteria Merging Logic

When both product and promotion rules exist, the system merges them intelligently:

- **Numeric Bounds**: For minimum values, takes the maximum; for maximum values, takes the minimum.
- **MIME Types**: Takes the intersection of allowed types; raises conflict if no overlap exists.
- **Required Fields**: Takes the union of required fields.
- **Custom Messages**: Preserves the first custom message (product's preference).

```mermaid
sequenceDiagram
participant Product as "Product Rules"
participant Promotion as "Promotion Rules"
participant Merger as "merge_rules()"
participant Validator as "evaluate_rules()"
Product->>Merger : validation_criteria
Promotion->>Merger : validation_criteria
Merger->>Merger : Apply strictest-wins logic
Merger-->>Validator : Merged rules
Validator->>Validator : Check uploads against rules
Validator-->>Client : Failures or success
```

**Diagram sources**
- [criteria.py:173-223](file://backend/apps/common/criteria.py#L173-L223)
- [views.py:392-410](file://backend/apps/orders/views.py#L392-L410)

### Integration Points

The criteria system integrates at multiple points in the upload workflow:

- **Order Creation**: Validates staged uploads against merged product + promotion criteria.
- **Quote Endpoint**: Exposes merged criteria hints for customer feedback.
- **Reupload Flow**: Revalidates replacement files against existing criteria.
- **Admin Interfaces**: Provides CRUD operations for managing validation criteria.

**Section sources**
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)
- [views.py:242-264](file://backend/apps/orders/views.py#L242-L264)
- [views.py:392-410](file://backend/apps/orders/views.py#L392-L410)
- [test_criteria.py:1-260](file://backend/apps/orders/test_criteria.py#L1-L260)

## Security Model and Media Serving

**Updated** Added comprehensive security model documentation covering the new secure media serving implementation that prevents path traversal attacks and maintains proper access controls.

### Secure Media Serving Architecture

The system implements a dual-tier media serving strategy:

- **Private Media**: All uploaded order documents remain strictly private and are only accessible through ownership-checked API endpoints using `private_file_response`.
- **Public Catalogue**: Only the catalogue subtree (`MEDIA_ROOT/catalogue/`) is publicly accessible for marketing materials like product cover photos.

### Path Traversal Protection

The secure media serving implementation provides multiple layers of protection:

```mermaid
flowchart TD
Request["Media Request"] --> RouteCheck{"Path starts with<br/>media/catalogue/?"}
RouteCheck --> |Yes| CatalogueServe["public_catalogue_media()<br/>document_root = MEDIA_ROOT/catalogue"]
RouteCheck --> |No| PrivateAccess["Ownership Check Required<br/>private_file_response()"]
CatalogueServe --> SafeServe["static_serve with pinned root"]
SafeServe --> Response["Safe Response"]
PrivateAccess --> AuthCheck{"User owns order?"}
AuthCheck --> |Yes| SafeServe
AuthCheck --> |No| Deny["404 Not Found"]
```

**Diagram sources**
- [media.py:74-82](file://backend/apps/common/media.py#L74-L82)
- [media.py:58-71](file://backend/apps/common/media.py#L58-L71)
- [print_service_urls.py:37-40](file://backend/print_service/urls.py#L37-L40)

### Content Type Validation and Safety

The media serving system includes robust content type validation:

- **Binary Signature Detection**: Files are inspected using magic byte signatures to determine actual content type rather than trusting file extensions.
- **Unsafe Type Blocking**: Potentially dangerous content types (HTML, SVG, XML, JavaScript) are blocked or converted to safe binary types.
- **Content-Disposition Security**: Proper filename sanitization prevents path traversal and XSS attacks.
- **Security Headers**: Responses include `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and restrictive CSP headers.

### Access Control Implementation

```mermaid
sequenceDiagram
participant Client as "Client"
participant Router as "URL Router"
participant Catalogue as "public_catalogue_media"
participant Private as "private_file_response"
participant Auth as "Ownership Check"
Client->>Router : GET /media/catalogue/product.jpg
Router->>Catalogue : Serve from MEDIA_ROOT/catalogue
Catalogue-->>Client : Public catalogue asset
Client->>Router : GET /api/orders/{id}/files/{fid}/contents/
Router->>Auth : Verify ownership
Auth->>Private : Serve private file
Private-->>Client : Protected document
```

**Diagram sources**
- [print_service_urls.py:37-40](file://backend/print_service/urls.py#L37-L40)
- [views.py:719-725](file://backend/apps/orders/views.py#L719-L725)

### Security Benefits

The new security model provides:

- **Isolation**: Order uploads cannot be accessed through direct URL manipulation due to ownership checks.
- **Traversal Prevention**: Pinned document roots prevent directory traversal attacks.
- **Type Safety**: Binary signature inspection prevents malicious file execution.
- **Audit Trail**: All private file access goes through authenticated endpoints with proper logging.
- **Test Compatibility**: The design works correctly with `override_settings(MEDIA_ROOT=...)` for testing environments.

**Section sources**
- [media.py:1-83](file://backend/apps/common/media.py#L1-L83)
- [print_service_urls.py:33-40](file://backend/print_service/urls.py#L33-L40)
- [views.py:719-725](file://backend/apps/orders/views.py#L719-L725)

## Dependency Analysis
The upload and processing components depend on:
- Validators and storage helpers for safe ingestion.
- Color analysis services for per-page mode detection.
- Document preview utilities for text extraction.
- Print preparation services for artifact resolution and print area labeling.
- Celery tasks for background processing.
- Serializers expose computed properties like selected pages and effective page modes.
- Secure media serving utilities for protected file access.
- **Updated**: Shared criteria validation engine for unified business rule enforcement across products and promotions.

```mermaid
graph LR
Views["views.py"] --> Validation["validation.py"]
Views --> Storage["storage.py"]
Views --> ColorAnalysis["services/color_analysis.py"]
Views --> Preview["document_preview.py"]
Views --> PrintPrep["print_prep.py"]
Views --> Tasks["tasks.py"]
Views --> Media["common/media.py"]
Views --> Criteria["common/criteria.py"]
Models["models.py"] --> Serializers["serializers.py"]
```

**Diagram sources**
- [views.py:1-75](file://backend/apps/orders/views.py#L1-L75)
- [tasks.py:1-25](file://backend/apps/orders/tasks.py#L1-L25)
- [models.py:284-463](file://backend/apps/orders/models.py#L284-L463)
- [serializers.py:82-120](file://backend/apps/orders/serializers.py#L82-L120)
- [media.py:1-83](file://backend/apps/common/media.py#L1-L83)
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)

**Section sources**
- [views.py:1-75](file://backend/apps/orders/views.py#L1-L75)
- [tasks.py:1-25](file://backend/apps/orders/tasks.py#L1-L25)
- [models.py:284-463](file://backend/apps/orders/models.py#L284-L463)
- [serializers.py:82-120](file://backend/apps/orders/serializers.py#L82-L120)

## Performance Considerations
- Page counting and color analysis can be expensive; estimate endpoint is rate-limited to prevent abuse.
- Large PDFs are rendered at bounded DPI and pixel limits to avoid memory spikes.
- Asynchronous processing offloads heavy work from request threads.
- Caching of color analysis avoids recomputation when source bytes or document version are unchanged.
- Print preparation selects optimal artifacts to minimize redundant conversions.
- Secure media serving adds minimal overhead through binary signature inspection but ensures safety.
- **Updated**: Criteria validation uses lazy dimension detection - PIL only decodes images when min_resolution rules require it, keeping the hot path efficient.
- **Updated**: Criteria evaluation short-circuits on first failure for performance optimization.

## Troubleshooting Guide
Common issues and resolutions:
- Unsupported file type: Ensure the extension is in the allowed set; convert legacy Office formats to modern equivalents.
- Oversized file: Reduce file size or adjust server limits; the estimate endpoint will reject oversized uploads consistently.
- Corrupted file: Verify integrity; the pipeline returns a safe invalid_file error and does not persist partial data.
- Reupload rejected: Confirm the order is in revision_requested; otherwise, the workflow blocks replacement.
- Ownership verification: Use the tracking endpoint to establish guest access before reupload or resubmit.
- Media access denied: For private files, ensure proper authentication and ownership; catalogue assets are publicly accessible.
- **Updated**: Criteria validation failures: Review the structured failures array in the response to identify specific rule violations (minimum_files, required_file_type, minimum_file_size, maximum_file_size, min_resolution, required_fields).
- **Updated**: Conflicting criteria: If product and promotion require incompatible file types, the system returns a criteria_conflict error requiring rule adjustment.

**Section sources**
- [test_estimate.py:62-95](file://backend/apps/orders/test_estimate.py#L62-L95)
- [test_revision_reupload.py:153-180](file://backend/apps/orders/test_revision_reupload.py#L153-180)
- [test_criteria.py:108-260](file://backend/apps/orders/test_criteria.py#L108-L260)

## Conclusion
The file upload and processing pipeline enforces strict validation, performs robust multi-stage processing, and maintains a clear versioning and archival strategy. The enhanced security model ensures that only catalogue materials are publicly accessible while all order documents remain private through ownership-checked endpoints. The system balances synchronous responsiveness with asynchronous scalability, provides rich previews and color analysis, surfaces actionable errors, and implements comprehensive path traversal protection with content type validation. The integrated validation criteria system now provides unified enforcement of minimum/maximum file sizes, required MIME types, and minimum image resolutions across products and promotions, ensuring consistent business rule compliance throughout the order lifecycle. The design ensures auditability, safety, and security across customer revisions and administrative workflows.