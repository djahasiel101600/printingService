# File Upload & Validation

<cite>
**Referenced Files in This Document**
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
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
This document explains the file upload and validation system implemented in the NewOrderPage component. It covers drag-and-drop handling, accepted file types, duplicate detection, image versus document handling, total size calculation, validation rules for custom and catalogue order modes, error feedback, toast notifications, and integration with the estimate API for page count calculation.

## Project Structure
The upload logic lives inside a single React page component:
- The component defines constants for accepted and printable extensions.
- It manages local file state, preview state, and form errors.
- It wires both the native file picker and drag-and-drop to a shared addFiles function.
- It triggers an estimate request when files change for custom orders.
- It computes totals, validates inputs, and submits the order.

```mermaid
flowchart TD
Start["User interacts with upload area"] --> DropOrPick{"Dragged or picked?"}
DropOrPick --> |Drop| OnDrop["onDrop handler"]
DropOrPick --> |Pick| OnFileChange["onFileChange handler"]
OnDrop --> AddFiles["addFiles(incoming)"]
OnFileChange --> AddFiles
AddFiles --> ValidateTypes["Filter by ACCEPTED_EXTENSIONS"]
ValidateTypes --> DetectDuplicates["Detect duplicates via fileKey"]
DetectDuplicates --> ModeCheck{"Catalogue mode?"}
ModeCheck --> |Yes| KeepOne["Keep only first accepted file"]
ModeCheck --> |No| AppendFiles["Append accepted files"]
KeepOne --> UpdateState["Update files state and clear file errors"]
AppendFiles --> UpdateState
UpdateState --> EstimateTrigger{"Custom mode and files > 0?"}
EstimateTrigger --> |Yes| CallEstimate["POST /orders/estimate/"]
EstimateTrigger --> |No| SkipEstimate["Do not call estimate"]
CallEstimate --> QuoteFlow["Use estimate.files for quote"]
SkipEstimate --> End["Ready for further steps"]
QuoteFlow --> End
```

**Diagram sources**
- [NewOrderPage.tsx:78-84](file://frontend/src/pages/NewOrderPage.tsx#L78-L84)
- [NewOrderPage.tsx:104-107](file://frontend/src/pages/NewOrderPage.tsx#L104-L107)
- [NewOrderPage.tsx:558-601](file://frontend/src/pages/NewOrderPage.tsx#L558-L601)
- [NewOrderPage.tsx:603-613](file://frontend/src/pages/NewOrderPage.tsx#L603-L613)
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)

**Section sources**
- [NewOrderPage.tsx:78-84](file://frontend/src/pages/NewOrderPage.tsx#L78-L84)
- [NewOrderPage.tsx:104-107](file://frontend/src/pages/NewOrderPage.tsx#L104-L107)
- [NewOrderPage.tsx:558-601](file://frontend/src/pages/NewOrderPage.tsx#L558-L601)
- [NewOrderPage.tsx:603-613](file://frontend/src/pages/NewOrderPage.tsx#L603-L613)
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)

## Core Components
- ACCEPTED_TYPES: Comma-separated list of allowed file extensions used by the native input accept attribute.
- ACCEPTED_EXTENSIONS: Same list without dots, used for programmatic extension checks.
- PRINTABLE_TYPES: Extensions that can be locally previewed as images or PDFs.
- IMAGE_TYPES: Subset of printable types treated as images.
- fileKey: Stable identity for a file based on name, size, and lastModified; used for duplicate detection.
- addFiles: Shared function invoked by both the file picker and drag-and-drop handlers.
- onFileChange and onDrop: Event handlers that normalize incoming files and delegate to addFiles.
- estimateMutation: Triggers POST /orders/estimate/ when files change for custom orders.
- totalBytes: Sum of all selected file sizes shown in the UI.

These pieces together enforce type filtering, prevent duplicates, adapt behavior per order mode, and integrate with backend estimation.

**Section sources**
- [NewOrderPage.tsx:78-84](file://frontend/src/pages/NewOrderPage.tsx#L78-L84)
- [NewOrderPage.tsx:104-107](file://frontend/src/pages/NewOrderPage.tsx#L104-L107)
- [NewOrderPage.tsx:558-601](file://frontend/src/pages/NewOrderPage.tsx#L558-L601)
- [NewOrderPage.tsx:603-613](file://frontend/src/pages/NewOrderPage.tsx#L603-L613)
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)
- [NewOrderPage.tsx:702](file://frontend/src/pages/NewOrderPage.tsx#L702)

## Architecture Overview
The upload flow is event-driven and centralized around addFiles. Drag-and-drop and the file input both funnel into this function, which performs validation and updates state consistently. For custom orders, changes to the file list trigger an estimate request that returns per-file page counts. Those counts are then used to compute quotes and display page information next to each file.

```mermaid
sequenceDiagram
participant User as "User"
participant UI as "Upload Area"
participant Handler as "onDrop/onFileChange"
participant Validator as "addFiles"
participant State as "files state"
participant Estimate as "estimateMutation"
participant API as "/orders/estimate/"
User->>UI : Drag files or click picker
UI->>Handler : Dispatch event
Handler->>Validator : Normalize and pass File[]
Validator->>Validator : Filter by ACCEPTED_EXTENSIONS
Validator->>Validator : Deduplicate via fileKey
Validator->>State : Set files (mode-aware)
State-->>Estimate : Effect watches files
Estimate->>API : POST FormData(files)
API-->>Estimate : { files : [{name, page_count}] }
Estimate-->>State : setEstimate(data)
```

**Diagram sources**
- [NewOrderPage.tsx:603-613](file://frontend/src/pages/NewOrderPage.tsx#L603-L613)
- [NewOrderPage.tsx:558-601](file://frontend/src/pages/NewOrderPage.tsx#L558-L601)
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)

## Detailed Component Analysis

### Constants and Type Filtering
- ACCEPTED_TYPES restricts the native file picker and documents supported formats.
- ACCEPTED_EXTENSIONS is used programmatically to validate dropped files.
- Supported formats include PDF, JPG, JPEG, PNG, WEBP, DOCX, XLSX, PPTX, TXT, MD, CSV.
- Extension extraction uses a simple helper that lowercases the final segment of the filename.

Validation outcomes:
- Rejected files trigger an error toast listing the count and acceptable formats.
- Accepted files proceed to duplicate detection and mode-specific handling.

**Section sources**
- [NewOrderPage.tsx:78-84](file://frontend/src/pages/NewOrderPage.tsx#L78-L84)
- [NewOrderPage.tsx:104-107](file://frontend/src/pages/NewOrderPage.tsx#L104-L107)
- [NewOrderPage.tsx:558-601](file://frontend/src/pages/NewOrderPage.tsx#L558-L601)

### Duplicate Detection with fileKey
- fileKey combines name, size, and lastModified to identify identical files regardless of selection order.
- A Set tracks known keys during processing to avoid adding duplicates.
- Duplicates increment a counter and produce an informational toast instead of being added.

This approach prevents accidental re-uploads from inflating the file list and keeps the user informed.

**Section sources**
- [NewOrderPage.tsx:104-107](file://frontend/src/pages/NewOrderPage.tsx#L104-L107)
- [NewOrderPage.tsx:558-601](file://frontend/src/pages/NewOrderPage.tsx#L558-L601)

### addFiles Function Behavior
The addFiles function:
- Returns early if no incoming files.
- Builds a Set of existing file keys.
- Iterates incoming files:
  - Rejects unsupported extensions.
  - Counts duplicates.
  - Accepts new files.
- Applies mode-specific rules:
  - Catalogue mode keeps only the first accepted file and shows an info toast if more were provided or if files already existed.
  - Custom mode appends accepted files.
- Clears the files error after successful acceptance.
- Shows error and info toasts for rejected and duplicate cases.

```mermaid
flowchart TD
Entry(["addFiles(incoming)"]) --> Empty{"incoming.length === 0?"}
Empty --> |Yes| Exit(["Return"])
Empty --> |No| Known["Build Set of existing fileKeys"]
Known --> Loop["For each incoming file"]
Loop --> Ext{"Extension in ACCEPTED_EXTENSIONS?"}
Ext --> |No| Reject["Add to rejected list"]
Ext --> |Yes| Dup{"fileKey in known?"}
Dup --> |Yes| CountDup["Increment duplicates"]
Dup --> |No| Accept["Add to accepted"]
Reject --> Next["Next file"]
CountDup --> Next
Accept --> Next
Next --> More{"More files?"}
More --> |Yes| Loop
More --> |No| Mode{"isCatalogue?"}
Mode --> |Yes| Slice["Set files = accepted.slice(0,1)"]
Mode --> |No| Push["Set files = prev + accepted"]
Slice --> Toasts["Show toasts for rejected/duplicates"]
Push --> Toasts
Toasts --> ClearErr["Clear files error"]
ClearErr --> Exit
```

**Diagram sources**
- [NewOrderPage.tsx:558-601](file://frontend/src/pages/NewOrderPage.tsx#L558-L601)

**Section sources**
- [NewOrderPage.tsx:558-601](file://frontend/src/pages/NewOrderPage.tsx#L558-L601)

### Drag-and-Drop Integration
- The label element handles dragover, dragleave, and drop events.
- dragover sets a dragging flag for visual feedback.
- dragleave resets the flag only when leaving the label itself.
- onDrop calls addFiles with e.dataTransfer.files and clears dragging state.
- The native input remains accessible for keyboard users and mirrors the same validation path through onFileChange.

**Section sources**
- [NewOrderPage.tsx:865-917](file://frontend/src/pages/NewOrderPage.tsx#L865-L917)
- [NewOrderPage.tsx:603-613](file://frontend/src/pages/NewOrderPage.tsx#L603-L613)

### Image vs Document Handling
- IMAGE_TYPES determines whether a file icon represents an image or a generic document.
- PRINTABLE_TYPES controls whether a Preview button appears for a file.
- PDFs and images are previewable; other documents are marked as convertible by the service.
- Orientation settings are conditionally shown only when images are present.

**Section sources**
- [NewOrderPage.tsx:83-84](file://frontend/src/pages/NewOrderPage.tsx#L83-L84)
- [NewOrderPage.tsx:947-1027](file://frontend/src/pages/NewOrderPage.tsx#L947-L1027)
- [NewOrderPage.tsx:1173-1185](file://frontend/src/pages/NewOrderPage.tsx#L1173-L1185)

### Total Size Calculation and Display
- totalBytes sums f.size across all selected files.
- The UI displays the number of files and formatted total bytes.
- The summary panel also reflects total bytes alongside file count.

**Section sources**
- [NewOrderPage.tsx:702](file://frontend/src/pages/NewOrderPage.tsx#L702)
- [NewOrderPage.tsx:927-945](file://frontend/src/pages/NewOrderPage.tsx#L927-L945)
- [NewOrderPage.tsx:1336-1344](file://frontend/src/pages/NewOrderPage.tsx#L1336-L1344)

### Validation Rules by Order Mode
Custom mode:
- Requires at least one file.
- Uses real page counts from the estimate to compute quotes.
- Allows multiple files.

Catalogue mode:
- Requires exactly one source file.
- Disables multi-select on the input.
- Keeps only the first accepted file when multiple are chosen.
- Uses fixed pricing; page counts do not affect price.

Additional validations:
- Product selection and quantity constraints for catalogue mode.
- Guest details required for non-authenticated users or admin walk-in entries.
- Promotion-related quote availability before submission.

**Section sources**
- [NewOrderPage.tsx:441-459](file://frontend/src/pages/NewOrderPage.tsx#L441-L459)
- [NewOrderPage.tsx:621-668](file://frontend/src/pages/NewOrderPage.tsx#L621-L668)
- [NewOrderPage.tsx:907-917](file://frontend/src/pages/NewOrderPage.tsx#L907-L917)

### Error Handling and Toast Notifications
- Unsupported files produce an error toast with a count and a list of accepted formats.
- Duplicate files produce an info toast indicating they were already present.
- Catalogue mode with multiple accepted files produces an info toast explaining only the first is kept.
- Submission errors use apiErrorMessage to show user-friendly messages.
- Form validation errors are displayed inline and focus is moved to the first invalid field.

**Section sources**
- [NewOrderPage.tsx:588-600](file://frontend/src/pages/NewOrderPage.tsx#L588-L600)
- [NewOrderPage.tsx:670-698](file://frontend/src/pages/NewOrderPage.tsx#L670-L698)
- [NewOrderPage.tsx:536-540](file://frontend/src/pages/NewOrderPage.tsx#L536-L540)

### Estimate API Integration for Page Count
- When files change in custom mode, estimateMutation posts FormData containing all files to /orders/estimate/.
- On success, setEstimate stores the response including per-file page counts.
- The effect clears the estimate for catalogue mode or empty file lists.
- Per-file page counts are displayed next to each file when the estimate matches the current file list length and names.
- Quotes depend on the returned estimate.files for custom orders.

```mermaid
sequenceDiagram
participant Files as "files state"
participant Effect as "useEffect watching files"
participant Mutate as "estimateMutation.mutate"
participant Backend as "/orders/estimate/"
participant Store as "setEstimate"
Files-->>Effect : Change detected
Effect->>Mutate : mutate()
Mutate->>Backend : POST FormData(files)
Backend-->>Mutate : { files : [{name, page_count}, ...] }
Mutate->>Store : setEstimate(data)
Store-->>Files : Estimate available for quote and display
```

**Diagram sources**
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)
- [NewOrderPage.tsx:953-959](file://frontend/src/pages/NewOrderPage.tsx#L953-L959)

**Section sources**
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)
- [NewOrderPage.tsx:953-959](file://frontend/src/pages/NewOrderPage.tsx#L953-L959)

### Examples of File Processing Workflows

Common scenarios:
- Dropping three PDFs in custom mode:
  - All three are accepted.
  - Estimate is requested.
  - Each file’s page count is shown once the estimate resolves.
- Picking two images plus a DOCX in custom mode:
  - All are accepted.
  - Images get a Preview button; DOCX is marked for conversion.
  - Estimate runs and pages are shown for PDFs; images have no page count.
- Dropping the same image twice:
  - Second instance is counted as a duplicate.
  - Info toast informs the user; only one copy is added.
- Selecting four files in catalogue mode:
  - Only the first accepted file is kept.
  - Info toast explains the rule.
  - Validation requires exactly one file.
- Uploading a ZIP file:
  - Extension is not in ACCEPTED_EXTENSIONS.
  - Error toast lists accepted formats.
  - No files are added.

**Section sources**
- [NewOrderPage.tsx:558-601](file://frontend/src/pages/NewOrderPage.tsx#L558-L601)
- [NewOrderPage.tsx:621-668](file://frontend/src/pages/NewOrderPage.tsx#L621-L668)
- [NewOrderPage.tsx:947-1027](file://frontend/src/pages/NewOrderPage.tsx#L947-L1027)

## Dependency Analysis
The upload subsystem depends on:
- React hooks for state and side effects.
- TanStack Query for mutation and query management.
- Sonner for toast notifications.
- Local helpers for formatting and constants.
- Backend endpoints:
  - /printing/capabilities/ for print options.
  - /orders/estimate/ for page counts.
  - /orders/quote/ for pricing.
  - /orders/ for submission.

```mermaid
graph TB
Page["NewOrderPage"] --> Hooks["React hooks"]
Page --> Query["@tanstack/react-query"]
Page --> Toast["sonner"]
Page --> Helpers["formatBytes, constants"]
Page --> Estimate["/orders/estimate/"]
Page --> Quote["/orders/quote/"]
Page --> Submit["/orders/"]
Page --> Capabilities["/printing/capabilities/"]
```

**Diagram sources**
- [NewOrderPage.tsx:1-73](file://frontend/src/pages/NewOrderPage.tsx#L1-L73)
- [NewOrderPage.tsx:313-326](file://frontend/src/pages/NewOrderPage.tsx#L313-L326)
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)
- [NewOrderPage.tsx:406-438](file://frontend/src/pages/NewOrderPage.tsx#L406-L438)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)

**Section sources**
- [NewOrderPage.tsx:1-73](file://frontend/src/pages/NewOrderPage.tsx#L1-L73)
- [NewOrderPage.tsx:313-326](file://frontend/src/pages/NewOrderPage.tsx#L313-L326)
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)
- [NewOrderPage.tsx:406-438](file://frontend/src/pages/NewOrderPage.tsx#L406-L438)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)

## Performance Considerations
- addFiles processes files in a single pass using a Set for O(1) duplicate lookups.
- The estimate request is triggered by a useEffect that watches files; it is skipped in catalogue mode or when there are no files.
- Object URLs for previews are created lazily and revoked when the preview changes or the component unmounts.
- The submit mutation includes an upload progress callback to keep large uploads responsive.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Files not appearing:
  - Check that the extension is in ACCEPTED_EXTENSIONS.
  - Look for an error toast listing accepted formats.
- Duplicate files:
  - If a file does not appear again, it may be a duplicate; an info toast will indicate this.
- Catalogue mode rejects extra files:
  - Only one source file is allowed; remove extras or select a different file.
- Page count missing:
  - Ensure the estimate has resolved; per-file page counts are shown only when the estimate matches the current file list.
- Price not updating:
  - Confirm files are present and the estimate is available for custom orders.
  - For catalogue orders, ensure product and quantity are valid.

**Section sources**
- [NewOrderPage.tsx:588-600](file://frontend/src/pages/NewOrderPage.tsx#L588-L600)
- [NewOrderPage.tsx:621-668](file://frontend/src/pages/NewOrderPage.tsx#L621-L668)
- [NewOrderPage.tsx:953-959](file://frontend/src/pages/NewOrderPage.tsx#L953-L959)

## Conclusion
The NewOrderPage upload system centralizes validation, deduplication, and mode-specific behavior in a single addFiles function. It integrates cleanly with drag-and-drop and the native file picker, enforces strict type filtering, and connects to the estimate API to provide accurate page counts for custom orders. Users receive clear feedback through inline errors and toast notifications, while the UI adapts to image and document workflows and maintains performance through efficient data structures and careful resource management.