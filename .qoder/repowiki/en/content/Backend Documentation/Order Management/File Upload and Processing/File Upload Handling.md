# File Upload Handling

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/orders/models.py)
- [views.py](file://backend/apps/orders/views.py)
- [validation.py](file://backend/apps/orders/services/validation.py)
- [storage.py](file://backend/apps/orders/services/storage.py)
- [test_estimate.py](file://backend/apps/orders/test_estimate.py)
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
This document explains the file upload handling system for print orders. It covers how uploaded files are validated, stored, and organized by order tracking ID; how supported formats are determined; how legacy formats are rejected; and how processing status moves from pending to ready or failed. It also documents the OrderFile model, extension validation, size limits, security checks, and practical error scenarios.

## Project Structure
The upload pipeline spans models, views, and services:
- Models define storage paths, allowed extensions, and per-file metadata.
- Views orchestrate uploads, validation, staging, persistence, and response formatting.
- Services perform secure staging, content detection, and cleanup.

```mermaid
graph TB
Client["Client"] --> CreateView["OrderCreateView<br/>POST /orders/"]
EstimateView["OrderEstimateView<br/>POST /orders/estimate/"] --> ValidateBatch["validate_upload_batch()"]
CreateView --> ValidateBatch
ValidateBatch --> Storage["StagedUpload lifecycle"]
Storage --> Activate["activate_staged_upload()"]
Activate --> Persist["Order + OrderFile rows"]
Persist --> Processing["Sync or async processing"]
Processing --> Ready["processing_status = ready"]
Processing --> Failed["processing_status = failed"]
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [storage.py:60-128](file://backend/apps/orders/services/storage.py#L60-L128)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [storage.py:60-128](file://backend/apps/orders/services/storage.py#L60-L128)

## Core Components
- OrderFile model stores the original, edited, and final artifacts with type, content type, size, checksum, page count, and processing status.
- Extension constants define previewable vs printable sets and legacy rejection rules.
- Upload path helpers organize files under each order’s tracking ID.
- Validation service stages files, enforces size and duplicate checks, detects content signatures, and rejects unsupported or malformed files.
- Storage service provides secure staging, activation into private media, and transaction-safe cleanup.

Key responsibilities:
- Type safety via FileExtensionValidator and explicit extension lists.
- Security via signature checks, encryption/malformed PDF rejection, image decode verification, and Office package integrity checks.
- Size enforcement at both per-file and aggregate levels.
- Organized storage layout keyed by tracking ID.

**Section sources**
- [models.py:243-277](file://backend/apps/orders/models.py#L243-L277)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)
- [validation.py:69-260](file://backend/apps/orders/services/validation.py#L69-L260)
- [storage.py:60-128](file://backend/apps/orders/services/storage.py#L60-L128)

## Architecture Overview
The upload flow validates before persisting, then persists only after successful staging and validation. In synchronous mode, processing runs immediately; in asynchronous mode, a queue is used.

```mermaid
sequenceDiagram
participant C as "Client"
participant V as "OrderCreateView"
participant VAL as "validate_upload_batch()"
participant STG as "Storage Service"
participant DB as "Database"
participant PROC as "Processing (sync/async)"
C->>V : POST multipart {files, spec}
V->>VAL : validate_upload_batch(files)
VAL->>STG : stage_upload(file)
STG-->>VAL : StagedUpload(size, checksum)
VAL->>VAL : _validate_content(extension, bytes)
VAL-->>V : ValidatedUpload list
V->>DB : Create Order (processing_status=pending)
loop per file
V->>STG : activate_staged_upload(relative_path)
STG-->>V : saved name
V->>DB : Create OrderFile (processing_status=pending)
end
alt SYNC processing
V->>PROC : analyze + rebuild print file
PROC-->>V : ready or failed
else ASYNC processing
V->>PROC : queue_order_processing(order, files)
end
V-->>C : 201 Created + quote + processing flag
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [storage.py:114-128](file://backend/apps/orders/services/storage.py#L114-L128)

## Detailed Component Analysis

### OrderFile Model and Path Helpers
- Storage paths:
  - Original files: orders/{tracking_id}/original/{filename}
  - Edited files: orders/{tracking_id}/edited/{filename}
  - Final files: orders/{tracking_id}/final/{filename}
- Allowed extensions:
  - PREVIEWABLE_EXTENSIONS includes PDF, images, and Office/text types.
  - PRINTABLE_EXTENSIONS is limited to PDF and images for direct Epson upload.
  - Legacy binary Office formats (.doc, .xls, .ppt) are explicitly rejected.
- Metadata:
  - file_type categorizes pdf, image, or document.
  - content_type is detected during validation.
  - size and checksum enable deduplication and integrity.
  - processing_status tracks pending/processing/ready/failed.
  - page_count and selected pages drive quoting and printing.
- Print readiness:
  - Documents require an edited or final artifact to be considered print-ready.
  - Images and PDFs are print-ready when processing_status is ready.

```mermaid
classDiagram
class OrderFile {
+string file_name
+string file_type
+string content_type
+int size
+string checksum
+int page_count
+bool replaced_by_admin
+bool rendered_by_admin
+int current_version
+string processing_status
+print_ready() bool
+selected_pages() list[int]
+print_file() FileField
+print_content_type() string
}
class Order {
+string tracking_id
+string status
+string processing_status
}
OrderFile --> Order : "belongs to"
```

**Diagram sources**
- [models.py:243-277](file://backend/apps/orders/models.py#L243-L277)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)

**Section sources**
- [models.py:243-277](file://backend/apps/orders/models.py#L243-L277)
- [models.py:284-419](file://backend/apps/orders/models.py#L284-L419)

### Upload Validation and Content Detection
Validation enforces:
- Minimum one file and maximum order file count.
- Per-file size limit and aggregate order size limit.
- Legacy format rejection with guidance to modern equivalents.
- Extension allowlist check against PREVIEWABLE_EXTENSIONS.
- Secure staging with SHA-256 checksum and size accounting.
- Duplicate content rejection within a single order.
- Content signature verification:
  - PDF must start with %PDF and pass strict parsing; encrypted or empty PDFs are rejected.
  - Images must match expected signatures and decode successfully with valid dimensions.
  - Office packages must be valid ZIP archives containing required XML parts and pass CRC checks.
  - Text documents must be UTF-8 without control characters and not HTML/XML masquerading as text.

```mermaid
flowchart TD
Start(["validate_upload_batch"]) --> CheckFiles["At least one file?"]
CheckFiles --> |No| ErrFiles["files_required"]
CheckFiles --> |Yes| CountCheck{"Count <= MAX_ORDER_FILES?"}
CountCheck --> |No| ErrTooMany["too_many_files"]
CountCheck --> |Yes| SizeCheck{"Declared total <= aggregate limit?"}
SizeCheck --> |No| ErrAggregate["aggregate_size_exceeded"]
SizeCheck --> Loop["For each file"]
Loop --> LegacyCheck{"Legacy extension?"}
LegacyCheck --> |Yes| ErrLegacy["legacy_file_type"]
LegacyCheck --> |No| ExtCheck{"Extension in PREVIEWABLE?"}
ExtCheck --> |No| ErrUnsupported["unsupported_file_type"]
ExtCheck --> |Yes| Stage["stage_upload()"]
Stage --> SizeLimit{"Within per-file limit?"}
SizeLimit --> |No| ErrLarge["file_too_large"]
SizeLimit --> |Yes| Dedup{"Duplicate checksum?"}
Dedup --> |Yes| ErrDup["duplicate_file"]
Dedup --> |No| Content["_validate_content()"]
Content --> Result["ValidatedUpload"]
Result --> Next["Next file or finalize"]
```

**Diagram sources**
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [validation.py:169-260](file://backend/apps/orders/services/validation.py#L169-L260)

**Section sources**
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [validation.py:169-260](file://backend/apps/orders/services/validation.py#L169-L260)

### Storage Lifecycle and Cleanup
- Staging:
  - Files are streamed to a time-based staging directory with sanitized names.
  - SHA-256 checksum and size are computed while streaming.
  - Per-file size limit enforced during streaming.
- Activation:
  - Validated bytes are copied into private storage under a safe relative path.
  - Staging files are discarded after activation.
- Cleanup:
  - On validation failure, all staged uploads are discarded.
  - On transaction rollback, newly activated files are deleted immediately.
  - Orphan cleanup handles hard crashes where references were lost.

```mermaid
flowchart TD
SStart(["stage_upload"]) --> Sanitize["sanitize_filename()"]
Sanitize --> Dir["_staging_directory()"]
Dir --> Stream["Stream chunks"]
Stream --> Limit{"size > MAX_UPLOAD_MB?"}
Limit --> |Yes| Raise["ValueError('file_too_large')"]
Limit --> |No| Digest["Update SHA-256"]
Digest --> Done(["StagedUpload"])
Done --> AStart(["activate_staged_upload"])
AStart --> SafePath["Build safe directory + filename"]
SafePath --> Save["default_storage.save()"]
Save --> Discard["discard_staged_upload()"]
Discard --> AEnd(["saved name"])
```

**Diagram sources**
- [storage.py:60-128](file://backend/apps/orders/services/storage.py#L60-L128)

**Section sources**
- [storage.py:60-128](file://backend/apps/orders/services/storage.py#L60-L128)

### Endpoints and Practical Examples
- Create order endpoint:
  - Accepts multipart form data with multiple files and a JSON spec.
  - Validates batch, stages, persists Order and OrderFile rows, and either processes synchronously or queues asynchronously.
  - Returns 201 with order, optional quote, and a processing flag indicating whether processing completed.
- Estimate endpoint:
  - Counts pages and performs color analysis without creating an order.
  - Applies the same extension and size limits as creation.
  - Cleans up staged files in a finally block.

Example error responses:
- Unsupported extension: returns code unsupported_file_type.
- Legacy Office format: returns code legacy_file_type with hint to use .docx/.xlsx/.pptx.
- Oversized file: returns code file_too_large or aggregate_size_exceeded depending on scope.
- Corrupted PDF/image/Office: returns codes invalid_pdf, invalid_image, or invalid_office_document.

These behaviors are verified by tests that assert status codes and detail messages.

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:517-567](file://backend/apps/orders/views.py#L517-L567)
- [test_estimate.py:63-93](file://backend/apps/orders/test_estimate.py#L63-L93)

### Processing Status Workflow
- Initial state:
  - Order.processing_status starts as pending.
  - Each OrderFile.processing_status starts as pending.
- Synchronous processing:
  - Page counting, analysis, and print file preparation run immediately.
  - On success, Order and files transition to ready; errors set failed with an error code.
- Asynchronous processing:
  - Order and files remain pending; a background job processes them.
  - The create response indicates processing is still in progress.

```mermaid
stateDiagram-v2
[*] --> Pending
Pending --> Processing : "start processing"
Processing --> Ready : "success"
Processing --> Failed : "error"
Ready --> [*]
Failed --> [*]
```

**Diagram sources**
- [models.py:115-125](file://backend/apps/orders/models.py#L115-L125)
- [models.py:306-313](file://backend/apps/orders/models.py#L306-L313)
- [views.py:375-403](file://backend/apps/orders/views.py#L375-L403)

**Section sources**
- [models.py:115-125](file://backend/apps/orders/models.py#L115-L125)
- [models.py:306-313](file://backend/apps/orders/models.py#L306-L313)
- [views.py:375-403](file://backend/apps/orders/views.py#L375-L403)

## Dependency Analysis
- OrderCreateView depends on:
  - validate_upload_batch for validation and staging.
  - storage.activate_staged_upload for persistence.
  - page_count_for and analysis/rebuild services for processing.
  - reprice_order and promotion services for quoting.
- Validation depends on:
  - storage.stage_upload for secure staging.
  - PIL, pypdf, zipfile, and xml for content verification.
- Storage depends on:
  - Django default_storage for private media.
  - settings.STAGING_ROOT and MAX_UPLOAD_MB for configuration.

```mermaid
graph LR
Views["views.py"] --> Val["services/validation.py"]
Views --> Stor["services/storage.py"]
Val --> Stor
Val --> PIL["PIL"]
Val --> PyPDF["pypdf"]
Val --> Zip["zipfile"]
Stor --> FS["Django default_storage"]
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [validation.py:69-260](file://backend/apps/orders/services/validation.py#L69-L260)
- [storage.py:60-128](file://backend/apps/orders/services/storage.py#L60-L128)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [validation.py:69-260](file://backend/apps/orders/services/validation.py#L69-L260)
- [storage.py:60-128](file://backend/apps/orders/services/storage.py#L60-L128)

## Performance Considerations
- Streaming staging avoids loading entire files into memory.
- SHA-256 computation occurs during streaming, minimizing extra I/O.
- Aggregate size checks prevent large multi-file bursts.
- Duplicate checksum detection prevents redundant processing.
- Async processing decouples heavy work from request latency.
- Preview endpoints are throttled to protect expensive operations.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common failures and their causes:
- Unsupported file type:
  - Cause: Extension not in PREVIEWABLE_EXTENSIONS.
  - Action: Convert to PDF or image, or use a supported Office/text format.
- Legacy Office format:
  - Cause: .doc, .xls, or .ppt uploaded.
  - Action: Use .docx, .xlsx, or .pptx instead.
- File too large:
  - Cause: Exceeds per-file limit or aggregate order limit.
  - Action: Split files or reduce size.
- Malformed or encrypted PDF:
  - Cause: Invalid header, encryption, empty pages, or bad mediabox values.
  - Action: Re-export a clean, unencrypted PDF.
- Invalid image:
  - Cause: Signature mismatch or decode failure.
  - Action: Ensure correct format and valid dimensions.
- Corrupt Office package:
  - Cause: Missing main part, invalid XML, or failing ZIP CRC.
  - Action: Re-save the document in a modern Office format.
- Empty file:
  - Cause: Zero-byte upload.
  - Action: Provide a non-empty file.

Cleanup guarantees:
- Staged files are discarded on any validation failure.
- Newly activated files are removed if the transaction rolls back.
- Orphan cleanup recovers files left by hard crashes.

**Section sources**
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [validation.py:169-260](file://backend/apps/orders/services/validation.py#L169-L260)
- [storage.py:99-128](file://backend/apps/orders/services/storage.py#L99-L128)

## Conclusion
The upload system enforces strict type, size, and content validation while organizing files securely by order tracking ID. It supports previewable formats broadly but restricts direct printable formats to PDF and images. Legacy Office formats are rejected with clear guidance. Processing transitions from pending to ready or failed, with robust cleanup ensuring no orphaned or unsafe files remain.