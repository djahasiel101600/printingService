# Order File Management

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/orders/views.py)
- [urls.py](file://backend/apps/orders/urls.py)
- [models.py](file://backend/apps/orders/models.py)
- [validation.py](file://backend/apps/orders/services/validation.py)
- [document_preview.py](file://backend/apps/orders/services/document_preview.py)
- [color_analysis.py](file://backend/apps/orders/services/color_analysis.py)
- [print_prep.py](file://backend/apps/orders/services/print_prep.py)
- [FilePreviewDialog.tsx](file://frontend/src/components/FilePreviewDialog.tsx)
- [FileReviewCard.tsx](file://frontend/src/components/FileReviewCard.tsx)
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
This document explains the order file upload and management endpoints for the printing service. It covers supported formats, size limits, validation, preview generation, text extraction, version control, editing, reupload, replacement workflows, and error handling. The goal is to help developers integrate with the API safely and understand how files flow from upload through preview, editing, print preparation, and final delivery.

## Project Structure
The relevant backend code lives under `backend/apps/orders`. Key responsibilities:
- URL routing maps REST paths to view classes.
- Views handle request parsing, validation, storage activation, processing orchestration, previews, edits, and admin operations.
- Services implement validation, preview extraction, color analysis, and print preparation.
- Models define orders, files, versions, and extension sets that govern behavior.
- Frontend components call preview and replace endpoints and build variant-aware URLs.

```mermaid
graph TB
subgraph "Frontend"
FE_Preview["FilePreviewDialog.tsx"]
FE_Review["FileReviewCard.tsx"]
end
subgraph "Backend - Orders App"
URLS["urls.py"]
VIEWS["views.py"]
MODELS["models.py"]
VALIDATION["services/validation.py"]
PREVIEW["services/document_preview.py"]
COLOR["services/color_analysis.py"]
PREP["services/print_prep.py"]
end
FE_Preview --> URLS
FE_Review --> URLS
URLS --> VIEWS
VIEWS --> MODELS
VIEWS --> VALIDATION
VIEWS --> PREVIEW
VIEWS --> COLOR
VIEWS --> PREP
```

**Diagram sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [models.py:256-334](file://backend/apps/orders/models.py#L256-L334)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [document_preview.py:243-265](file://backend/apps/orders/services/document_preview.py#L243-L265)
- [color_analysis.py:180-204](file://backend/apps/orders/services/color_analysis.py#L180-L204)
- [print_prep.py:202-272](file://backend/apps/orders/services/print_prep.py#L202-L272)
- [FilePreviewDialog.tsx:48-81](file://frontend/src/components/FilePreviewDialog.tsx#L48-L81)
- [FileReviewCard.tsx:32-66](file://frontend/src/components/FileReviewCard.tsx#L32-L66)

**Section sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [models.py:256-334](file://backend/apps/orders/models.py#L256-L334)

## Core Components
- Upload and creation: `OrderCreateView` accepts multipart uploads, validates them, stages bytes, creates an order and files, then processes synchronously or queues work.
- Estimate: `OrderEstimateView` counts pages and analyzes colors without creating an order.
- Preview: `OrderFilePreviewView` streams original/edited/final variants; `OrderFileTextPreviewView` extracts structured text for Office/text files.
- Edit: `OrderFileEditView` applies crop/split/resize/center edits and triggers reprocessing.
- Reupload: `OrderFileReuploadView` replaces a file after revision while preserving history.
- Admin replace: `AdminOrderFileReplaceView` allows shop staff to replace unprintable uploads with prepared PDFs.

Supported formats and roles:
- Previewable extensions include PDF, images (jpg/jpeg/png/webp), and Office/text (docx/xlsx/pptx/txt/md/csv).
- Printable extensions for the printer are PDF and images only.

Size limits and counts:
- Per-file limit: `MAX_UPLOAD_MB`.
- Aggregate per order: `MAX_ORDER_UPLOAD_MB`.
- Max files per order: `MAX_ORDER_FILES`.

Processing modes:
- Synchronous mode computes page count, runs color analysis, and rebuilds print files immediately.
- Asynchronous mode queues processing via `queue_order_processing`.

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [views.py:517-567](file://backend/apps/orders/views.py#L517-L567)
- [views.py:592-665](file://backend/apps/orders/views.py#L592-L665)
- [views.py:680-748](file://backend/apps/orders/views.py#L680-L748)
- [models.py:256-334](file://backend/apps/orders/models.py#L256-L334)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)

## Architecture Overview
The upload pipeline validates, stages, and persists files, then either processes immediately or enqueues work. Previews stream stored artifacts or extract text. Edits mutate edit actions and trigger reprocessing. Replacements preserve previous versions and reset shop artefacts.

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "OrderCreateView"
participant Val as "validate_upload_batch"
participant Store as "Storage"
participant Proc as "Processing Pipeline"
participant DB as "Database"
Client->>API : POST /orders/ (multipart files + spec)
API->>Val : validate_upload_batch(files)
Val-->>API : ValidatedUpload[]
API->>Store : stage_bytes + activate_staged_upload
Store-->>API : active storage names
API->>DB : create Order + OrderFile(s) + PrintSpecification
alt Async enabled
API->>Proc : queue_order_processing(order, files)
Proc-->>API : queued
else Sync
API->>Proc : render_document / ensure_order_file_analysis / rebuild_print_file
Proc-->>API : ready
end
API-->>Client : 201 {order, quote?, processing}
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [print_prep.py:265-272](file://backend/apps/orders/services/print_prep.py#L265-L272)

## Detailed Component Analysis

### Upload and Creation Endpoint
- Path: `POST /api/orders/`
- Purpose: Create an order, attach one or more files, apply print specifications, and start processing.
- Inputs:
  - Multipart form fields: `files`, `spec`, optional `per_file_specs`, promotion fields, guest contact fields, catalogue fields when `order_mode=catalogue`.
  - Catalogue mode requires exactly one source file and product metadata.
- Validation:
  - Extension allowlist, legacy rejection, empty content checks, signature verification, encrypted PDF rejection, image dimension checks, Office package integrity, UTF-8 text constraints.
  - Limits enforced: per-file, aggregate, and max file count.
- Processing:
  - Synchronous: compute page count, run color analysis, rebuild print file, transition order status, compute quote, reserve promotions.
  - Asynchronous: enqueue processing, return early with `processing=true`.
- Responses:
  - 201 with order and optional quote; includes `processing` flag.
  - 400 for validation failures; 409 for promotion conflicts.

```mermaid
flowchart TD
Start(["POST /orders/"]) --> Parse["Parse multipart + JSON spec"]
Parse --> Validate["validate_upload_batch()"]
Validate --> |Valid| Stage["Stage bytes + activate storage"]
Validate --> |Invalid| Err400["Return 400 with code/detail"]
Stage --> Persist["Create Order + OrderFile(s) + Spec"]
Persist --> Mode{"Async enabled?"}
Mode --> |Yes| Queue["queue_order_processing()"]
Mode --> |No| Sync["render/analyze/rebuild"]
Queue --> Done(["201 {order, quote?, processing:true}"])
Sync --> Ready["Set processing_status=ready"]
Ready --> Quote["Compute quote + reserve promo"]
Quote --> Done
```

**Diagram sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)

**Section sources**
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)

### Estimate Endpoint
- Path: `POST /api/orders/estimate/`
- Purpose: Count pages and analyze colors without persisting an order.
- Behavior:
  - Validates uploads using the same rules as creation.
  - Returns per-file estimates including page count, size, color analysis, and print-ready flags.
  - Cleans up staged uploads in all cases.

**Section sources**
- [views.py:517-567](file://backend/apps/orders/views.py#L517-L567)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)

### File Preview Endpoints
- Binary preview: `GET /api/orders/{order_pk}/files/{file_pk}/preview/?variant={original|edited|final}&download={0|1}`
  - Streams the selected variant. Final variant requires staff access.
  - Returns 404 if the requested variant does not exist.
- Text preview: `GET /api/orders/{order_pk}/files/{file_pk}/contents/`
  - Extracts structured blocks for Office/text files.
  - Returns 415 when preview is unavailable.

```mermaid
sequenceDiagram
participant UI as "Frontend"
participant API as "OrderFilePreviewView"
participant FS as "Storage"
UI->>API : GET .../preview?variant=edited
API->>API : Resolve variant + permissions
API->>FS : Stream field bytes
FS-->>API : bytes
API-->>UI : 200 binary stream
```

**Diagram sources**
- [views.py:680-723](file://backend/apps/orders/views.py#L680-L723)

**Section sources**
- [views.py:680-723](file://backend/apps/orders/views.py#L680-L723)
- [views.py:726-748](file://backend/apps/orders/views.py#L726-L748)

### Text Content Extraction
- Supported formats: docx, xlsx, pptx, txt, md, csv.
- Output: Structured blocks (paragraphs, headings, tables, slides) with truncation guards.
- Error handling: Raises `PreviewError` for unsupported or corrupt documents; surfaced as 415.

```mermaid
flowchart TD
In(["GET .../contents/"]) --> Read["Read file bytes"]
Read --> Detect["Detect format"]
Detect --> |Office ZIP| Parse["Parse XML parts safely"]
Detect --> |Plain text| Decode["Decode UTF-8-sig/UTF-8/Latin-1"]
Parse --> Blocks["Build blocks with limits"]
Decode --> Blocks
Blocks --> Out(["{kind, format, blocks, truncated}"])
```

**Diagram sources**
- [document_preview.py:243-265](file://backend/apps/orders/services/document_preview.py#L243-L265)

**Section sources**
- [document_preview.py:1-265](file://backend/apps/orders/services/document_preview.py#L1-L265)
- [views.py:726-748](file://backend/apps/orders/views.py#L726-L748)

### File Editing Workflow
- Path: `POST /api/orders/{order_pk}/files/{file_pk}/edit/`
- Actions: crop, split, resize, center.
- Guardrails:
  - Only editable statuses unless staff overrides.
  - Locks pricing during edit.
  - Applies edit action, updates audit state, and triggers reprocessing.
- Response: Updated order object.

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "OrderFileEditView"
participant Edit as "apply_edit"
participant Proc as "Processing"
Client->>API : POST edit(action, params)
API->>API : Check editable status + lock pricing
API->>Edit : apply_edit(order_file, action, params)
Edit-->>API : updated order_file
API->>Proc : queue or sync reprocess
API-->>Client : 200 updated order
```

**Diagram sources**
- [views.py:592-665](file://backend/apps/orders/views.py#L592-L665)

**Section sources**
- [views.py:592-665](file://backend/apps/orders/views.py#L592-L665)

### Version Control and Reupload
- Versioning:
  - `current_version` increments on each client reupload.
  - Superseded bytes are preserved via `OrderFileVersion` rows.
- Reupload endpoint: `POST /api/orders/{order_pk}/files/{file_pk}/reupload/`
  - Validates new file against the same rules as initial upload.
  - Replaces current source, resets shop-prepared artefacts, bumps version, and triggers reprocessing.
- Admin replacement: `POST /admin/orders/{order_pk}/files/{file_pk}/replace/`
  - Allows shop staff to replace unprintable uploads with prepared PDFs.
  - Sets `replaced_by_admin` and clears stale edited/final artefacts.

```mermaid
stateDiagram-v2
[*] --> Original
Original --> Edited : "client edit"
Edited --> Edited : "more edits"
Edited --> Replaced : "client reupload"
Original --> Replaced : "client reupload"
Replaced --> Edited : "post-reupload edits"
Edited --> Final : "admin page selection"
Final --> Final : "reprint"
```

**Diagram sources**
- [models.py:284-334](file://backend/apps/orders/models.py#L284-L334)
- [print_prep.py:202-272](file://backend/apps/orders/services/print_prep.py#L202-L272)

**Section sources**
- [models.py:284-334](file://backend/apps/orders/models.py#L284-L334)
- [print_prep.py:202-272](file://backend/apps/orders/services/print_prep.py#L202-L272)

### Color Analysis and Page Selection
- Color analysis:
  - PDFs and images are analyzed for color vs monochrome per page.
  - Office/text documents are treated as monochrome by default.
  - Stale overrides are cleared on reanalysis.
- Page selection:
  - Admin can select pages to keep; empty selection means “all”.
  - Selected pages influence charge and print output.

**Section sources**
- [color_analysis.py:166-204](file://backend/apps/orders/services/color_analysis.py#L166-L204)
- [models.py:362-375](file://backend/apps/orders/models.py#L362-L375)

### Print Preparation and Final Artifacts
- Preparation fingerprint ensures final artifacts match the exact customer bytes, edits, and version.
- Rebuild logic:
  - For images: fit to media size/orientation/borderless.
  - For PDFs: fit and optionally select pages.
  - Documents require rendered or converted source before final artifact exists.

**Section sources**
- [print_prep.py:202-272](file://backend/apps/orders/services/print_prep.py#L202-L272)

## Dependency Analysis
- Routing depends on `urls.py` mapping to view classes.
- Views depend on:
  - Validation service for upload safety and type detection.
  - Storage helpers for staging and activation.
  - Preview service for Office/text extraction.
  - Color analysis for page mode decisions.
  - Print prep for final artifact construction.
- Frontend builds variant-aware preview URLs and calls replace endpoints.

```mermaid
graph LR
URLS["urls.py"] --> VIEWS["views.py"]
VIEWS --> VALID["validation.py"]
VIEWS --> PREV["document_preview.py"]
VIEWS --> COLOR["color_analysis.py"]
VIEWS --> PREP["print_prep.py"]
FE1["FilePreviewDialog.tsx"] --> URLS
FE2["FileReviewCard.tsx"] --> URLS
```

**Diagram sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [FilePreviewDialog.tsx:48-81](file://frontend/src/components/FilePreviewDialog.tsx#L48-L81)
- [FileReviewCard.tsx:32-66](file://frontend/src/components/FileReviewCard.tsx#L32-L66)

**Section sources**
- [urls.py:1-67](file://backend/apps/orders/urls.py#L1-L67)
- [views.py:212-446](file://backend/apps/orders/views.py#L212-L446)
- [FilePreviewDialog.tsx:48-81](file://frontend/src/components/FilePreviewDialog.tsx#L48-L81)
- [FileReviewCard.tsx:32-66](file://frontend/src/components/FileReviewCard.tsx#L32-L66)

## Performance Considerations
- Throttling:
  - Upload throttle on creation and edit endpoints.
  - Preview throttle on preview and contents endpoints.
  - Dedicated estimate throttle protects page counting.
- Limits:
  - Enforce per-file and aggregate size limits before processing.
  - Cap number of files per order.
- Processing:
  - Prefer asynchronous processing for large batches to avoid blocking requests.
  - Use preparation fingerprints to avoid redundant rebuilds.
- Preview safeguards:
  - Character, block, table row/column, and slide limits prevent abuse.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common errors and resolutions:
- Unsupported file type:
  - Cause: Extension not in allowed list or legacy format.
  - Action: Convert to PDF or use supported image/Office/text formats.
- File too large:
  - Cause: Exceeds per-file or aggregate limits.
  - Action: Split into multiple orders or reduce file sizes.
- Empty or malformed file:
  - Cause: Empty payload, corrupted PDF/image, invalid Office package, non-UTF-8 text.
  - Action: Re-export or repair the file; ensure valid signatures and encodings.
- Preview unavailable:
  - Cause: Format not supported by text extractor or document is corrupt.
  - Action: Provide a PDF or image for direct preview; otherwise supply a converted PDF.
- Duplicate file content:
  - Cause: Same checksum uploaded twice in one order.
  - Action: Remove duplicates or rename to different content.
- Order not editable:
  - Cause: Order left editable statuses.
  - Action: Request revision or have staff perform replacements.

**Section sources**
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [validation.py:169-251](file://backend/apps/orders/services/validation.py#L169-L251)
- [document_preview.py:243-265](file://backend/apps/orders/services/document_preview.py#L243-L265)
- [views.py:592-665](file://backend/apps/orders/views.py#L592-L665)

## Conclusion
The order file management system provides robust upload validation, safe preview and text extraction, controlled editing, versioned reuploads, and reliable print preparation. By following the supported formats, respecting size limits, and handling error codes, clients can integrate confidently. Staff tools enable replacement workflows for unprintable content while preserving audit trails and ensuring correct billing based on selected pages and color analysis.