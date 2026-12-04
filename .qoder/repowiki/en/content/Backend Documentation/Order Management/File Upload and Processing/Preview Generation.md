# Preview Generation

<cite>
**Referenced Files in This Document**
- [document_preview.py](file://backend/apps/orders/services/document_preview.py)
- [document_render.py](file://backend/apps/orders/services/document_render.py)
- [color_analysis.py](file://backend/apps/orders/services/color_analysis.py)
- [file_edits.py](file://backend/apps/orders/services/file_edits.py)
- [FilePreviewDialog.tsx](file://frontend/src/components/FilePreviewDialog.tsx)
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
This document explains the preview generation system for a printing service. It covers how different file types are converted into previewable formats, how page counts are determined for multi-page documents, image processing capabilities such as thumbnail generation and metadata handling, error handling for unprocessable files, performance optimization strategies, and the relationship between preview generation and the color analysis pipeline.

The system supports:
- PDFs and images, which can be previewed natively by browsers or processed further.
- Office documents (Word, Excel, PowerPoint) and plain text, which are parsed into structured blocks that can be rendered as printable pages or displayed as a text-based preview.
- Color analysis per page to inform print pricing and mode selection.

## Project Structure
The preview-related logic lives primarily under the orders application services layer, with a frontend component responsible for displaying previews.

```mermaid
graph TB
subgraph "Backend Services"
DP["document_preview.py<br/>Office/text parsing"]
DR["document_render.py<br/>Layout + PDF render"]
CA["color_analysis.py<br/>Per-page color detection"]
FE["file_edits.py<br/>Image crop/resize/compose"]
end
subgraph "Frontend"
FPD["FilePreviewDialog.tsx<br/>Browser preview UI"]
end
FPD --> |"Requests preview/PDF"| DR
DR --> |"Uses structured blocks"| DP
DR --> |"Generates printable PDF"| DR
CA --> |"Receives page_count"| DR
CA --> |"Analyzes images/PDFs"| CA
FE --> |"Thumbnail/editing"| FE
```

**Diagram sources**
- [document_preview.py:1-265](file://backend/apps/orders/services/document_preview.py#L1-L265)
- [document_render.py:1-331](file://backend/apps/orders/services/document_render.py#L1-L331)
- [color_analysis.py:1-274](file://backend/apps/orders/services/color_analysis.py#L1-L274)
- [file_edits.py:130-158](file://backend/apps/orders/services/file_edits.py#L130-L158)
- [FilePreviewDialog.tsx:110-152](file://frontend/src/components/FilePreviewDialog.tsx#L110-L152)

**Section sources**
- [document_preview.py:1-265](file://backend/apps/orders/services/document_preview.py#L1-L265)
- [document_render.py:1-331](file://backend/apps/orders/services/document_render.py#L1-L331)
- [color_analysis.py:1-274](file://backend/apps/orders/services/color_analysis.py#L1-L274)
- [file_edits.py:130-158](file://backend/apps/orders/services/file_edits.py#L130-L158)
- [FilePreviewDialog.tsx:110-152](file://frontend/src/components/FilePreviewDialog.tsx#L110-L152)

## Core Components
- Document preview parser: Converts Office and plain-text uploads into structured blocks suitable for display and layout.
- Document renderer: Lays out blocks into pages and produces a multi-page PDF using Pillow and pypdf.
- Color analysis: Determines per-page color vs monochrome for PDFs and images; provides defaults for office/text documents.
- Image editing utilities: Crop, resize, and compose images onto paper-sized canvases.
- Frontend preview dialog: Displays previews, handles downloads, and shows errors.

Key responsibilities:
- Page detection: The renderer computes page count via pagination of structured blocks.
- Format conversion: Office/text → structured blocks → rasterized pages → PDF.
- Image processing: Resize, crop, and compose images; extract basic metadata implicitly through PIL operations.
- Error handling: Structured exceptions and safe fallbacks ensure robust behavior for malformed inputs.

**Section sources**
- [document_preview.py:37-58](file://backend/apps/orders/services/document_preview.py#L37-L58)
- [document_render.py:51-53](file://backend/apps/orders/services/document_render.py#L51-L53)
- [color_analysis.py:22-30](file://backend/apps/orders/services/color_analysis.py#L22-L30)
- [file_edits.py:139-158](file://backend/apps/orders/services/file_edits.py#L139-L158)
- [FilePreviewDialog.tsx:110-152](file://frontend/src/components/FilePreviewDialog.tsx#L110-L152)

## Architecture Overview
The preview pipeline has two main branches:
- Text/Office branch: Parse content into blocks, paginate them, and optionally render a multi-page PDF.
- Image/PDF branch: Analyze per-page color and provide thumbnails or edited images.

```mermaid
sequenceDiagram
participant Client as "Client App"
participant API as "Orders API"
participant Render as "document_render.py"
participant Preview as "document_preview.py"
participant Color as "color_analysis.py"
participant Image as "file_edits.py"
Client->>API : "Upload document/image"
API->>Render : "page_count(filename, content)"
Render->>Preview : "build_preview(filename, content)"
Preview-->>Render : "blocks"
Render->>Render : "_paginate(blocks, layout)"
Render-->>API : "page_count"
API->>Color : "ensure_order_file_analysis(order_file)"
alt "Document type"
Color->>Color : "analyze_document_pages(page_count)"
else "Image or PDF"
Color->>Color : "analyze_image / analyze_pdf"
end
Color-->>API : "per-page modes"
Client->>API : "Request preview/PDF"
API->>Render : "render_pdf(filename, content)"
Render->>Render : "rasterize each page"
Render-->>Client : "PDF bytes"
Client->>API : "Edit image (crop/resize)"
API->>Image : "edit_image(content, action, params)"
Image-->>Client : "Edited image bytes"
```

**Diagram sources**
- [document_render.py:280-331](file://backend/apps/orders/services/document_render.py#L280-L331)
- [document_preview.py:243-265](file://backend/apps/orders/services/document_preview.py#L243-L265)
- [color_analysis.py:114-191](file://backend/apps/orders/services/color_analysis.py#L114-L191)
- [file_edits.py:139-158](file://backend/apps/orders/services/file_edits.py#L139-L158)

## Detailed Component Analysis

### Document Preview Parser
The parser extracts structured blocks from Office and plain-text files without external dependencies beyond the standard library. Supported formats include DOCX, XLSX, PPTX, TXT, MD, and CSV. It enforces safety limits on characters, blocks, table rows/columns, and slides to prevent abuse.

Key behaviors:
- DOCX: Walks body elements in order, preserving headings, paragraphs, and tables. Tables become grid blocks.
- XLSX: Resolves shared strings and reads up to 20 sheets, converting cells into table blocks.
- PPTX: Extracts slide titles and bullet items, limiting slides.
- Plain text/CSV: Decodes text safely and splits into paragraphs or CSV rows.

Error handling:
- Raises a dedicated exception when a file is unsupported, corrupted, password-protected, or contains no readable content.

```mermaid
flowchart TD
Start(["build_preview(filename, content)"]) --> Detect["Detect format from extension"]
Detect --> Supported{"Format supported?"}
Supported --> |No| ErrUnsupported["Raise PreviewError"]
Supported --> |Yes| Branch{"Format"}
Branch --> |docx| ReadDocx["_read_docx()"]
Branch --> |xlsx| ReadXlsx["_read_xlsx()"]
Branch --> |pptx| ReadPptx["_read_pptx()"]
Branch --> |txt/md/csv| ReadPlain["_read_plain()"]
ReadDocx --> Blocks["Structured blocks"]
ReadXlsx --> Blocks
ReadPptx --> Blocks
ReadPlain --> Blocks
Blocks --> End(["DocumentPreview object"])
```

**Diagram sources**
- [document_preview.py:243-265](file://backend/apps/orders/services/document_preview.py#L243-L265)
- [document_preview.py:95-143](file://backend/apps/orders/services/document_preview.py#L95-L143)
- [document_preview.py:154-191](file://backend/apps/orders/services/document_preview.py#L154-L191)
- [document_preview.py:197-221](file://backend/apps/orders/services/document_preview.py#L197-L221)
- [document_preview.py:225-240](file://backend/apps/orders/services/document_preview.py#L225-L240)

**Section sources**
- [document_preview.py:23-34](file://backend/apps/orders/services/document_preview.py#L23-L34)
- [document_preview.py:37-58](file://backend/apps/orders/services/document_preview.py#L37-L58)
- [document_preview.py:95-143](file://backend/apps/orders/services/document_preview.py#L95-L143)
- [document_preview.py:154-191](file://backend/apps/orders/services/document_preview.py#L154-L191)
- [document_preview.py:197-221](file://backend/apps/orders/services/document_preview.py#L197-L221)
- [document_preview.py:225-240](file://backend/apps/orders/services/document_preview.py#L225-L240)
- [document_preview.py:243-265](file://backend/apps/orders/services/document_preview.py#L243-L265)

### Document Renderer and Page Detection
The renderer converts structured blocks into laid-out pages and can produce a multi-page PDF. Pagination is computed once and shared between page counting and rendering to ensure consistency.

Page detection algorithm:
- Layout geometry is derived from media size and DPI.
- Atoms (headings, paragraphs, tables, slides) are generated with measured heights.
- A greedy paginator places atoms onto pages until the usable height is exceeded, then starts a new page.
- Page count is the number of resulting pages, clamped to at least one.

Rendering:
- Each page is rasterized into an image and added to a PDF writer.
- Memory stays flat by writing pages incrementally.

```mermaid
flowchart TD
Prepare["_prepare(filename, content, media_size)"] --> Layout["Create _Layout(media_size)"]
Layout --> BuildAtoms["_atoms(blocks, layout)"]
BuildAtoms --> Paginate["_paginate(atoms, layout)"]
Paginate --> Pages["List of pages"]
Pages --> Count["page_count = max(1, len(pages))"]
Pages --> Render["render_pdf(): rasterize each page"]
Render --> PDF["Multi-page PDF bytes"]
```

**Diagram sources**
- [document_render.py:56-77](file://backend/apps/orders/services/document_render.py#L56-L77)
- [document_render.py:239-276](file://backend/apps/orders/services/document_render.py#L239-L276)
- [document_render.py:280-331](file://backend/apps/orders/services/document_render.py#L280-L331)

**Section sources**
- [document_render.py:33-44](file://backend/apps/orders/services/document_render.py#L33-L44)
- [document_render.py:56-77](file://backend/apps/orders/services/document_render.py#L56-L77)
- [document_render.py:239-276](file://backend/apps/orders/services/document_render.py#L239-L276)
- [document_render.py:280-331](file://backend/apps/orders/services/document_render.py#L280-L331)

### Color Analysis Pipeline
Color analysis determines whether each page should be printed in color or monochrome. For images, it measures chroma and color ratio. For PDFs, it renders pages at a controlled scale and analyzes pixel data. For office/text documents, it assumes monochrome output.

Key behaviors:
- Image analysis: Loads image, computes RGB stats, and classifies mode with confidence levels.
- PDF analysis: Renders pages within time and pixel limits, appending results or fallback entries.
- Document pages: Returns monochrome entries based on page count.
- Caching: Reuses previous analysis if version, source digest, and page count match.

```mermaid
classDiagram
class ColorAnalysis {
+analyze_image(content, source) dict
+analyze_pdf(content, source, page_count) dict
+analyze_document_pages(page_count, source) dict
+ensure_order_file_analysis(order_file, force) dict
+effective_page_modes(order_file, spec) list
}
class OrderFileTypes {
+PDF string
+IMAGE string
+DOCUMENT string
}
ColorAnalysis --> OrderFileTypes : "uses constants"
```

**Diagram sources**
- [color_analysis.py:22-30](file://backend/apps/orders/services/color_analysis.py#L22-L30)
- [color_analysis.py:90-111](file://backend/apps/orders/services/color_analysis.py#L90-L111)
- [color_analysis.py:114-191](file://backend/apps/orders/services/color_analysis.py#L114-L191)
- [color_analysis.py:203-239](file://backend/apps/orders/services/color_analysis.py#L203-L239)
- [color_analysis.py:242-274](file://backend/apps/orders/services/color_analysis.py#L242-L274)

**Section sources**
- [color_analysis.py:22-30](file://backend/apps/orders/services/color_analysis.py#L22-L30)
- [color_analysis.py:49-87](file://backend/apps/orders/services/color_analysis.py#L49-L87)
- [color_analysis.py:90-111](file://backend/apps/orders/services/color_analysis.py#L90-L111)
- [color_analysis.py:114-191](file://backend/apps/orders/services/color_analysis.py#L114-L191)
- [color_analysis.py:203-239](file://backend/apps/orders/services/color_analysis.py#L203-L239)
- [color_analysis.py:242-274](file://backend/apps/orders/services/color_analysis.py#L242-L274)

### Image Processing Capabilities
Image editing utilities support cropping, resizing, and composing images onto paper-sized canvases. These operations are used for generating thumbnails and preparing images for print.

Capabilities:
- Crop: Validates box coordinates and minimum dimensions.
- Resize: Scales images proportionally using high-quality resampling.
- Compose: Centers or aligns resized images on a white canvas sized to paper dimensions.

Metadata extraction:
- Metadata is handled implicitly through PIL operations (e.g., width, height, mode). Explicit EXIF/IPTC extraction is not implemented in these utilities.

```mermaid
flowchart TD
EditStart["edit_image(content, action, params)"] --> Open["Open image with PIL"]
Open --> Mode{"Mode RGB/L?"}
Mode --> |No| Convert["Convert to RGB"]
Mode --> |Yes| Action{"Action"}
Convert --> Action
Action --> |crop| Crop["_image_crop(img, params)"]
Action --> |resize| Resize["Resize with LANCZOS"]
Action --> |compose| Compose["_image_compose(img, paper_size, center)"]
Crop --> Output["Return edited bytes"]
Resize --> Output
Compose --> Output
```

**Diagram sources**
- [file_edits.py:130-158](file://backend/apps/orders/services/file_edits.py#L130-L158)

**Section sources**
- [file_edits.py:130-158](file://backend/apps/orders/services/file_edits.py#L130-L158)

### Frontend Preview Dialog
The frontend component displays previews, manages zoom/rotation, and handles downloads. It integrates with backend endpoints to fetch previews or PDFs and surfaces errors gracefully.

Responsibilities:
- Determine default variant based on file type.
- Manage page navigation and zoom controls.
- Download PDF blobs and revoke object URLs after use.
- Show loading states and error messages.

**Section sources**
- [FilePreviewDialog.tsx:110-152](file://frontend/src/components/FilePreviewDialog.tsx#L110-L152)

## Dependency Analysis
The preview system has clear separation of concerns:
- document_preview.py depends only on the standard library and XML parsing.
- document_render.py depends on Pillow and pypdf for layout and PDF generation.
- color_analysis.py depends on PIL and pdfium for per-page analysis.
- file_edits.py depends on PIL for image manipulation.
- Frontend depends on browser APIs and backend endpoints.

```mermaid
graph LR
DP["document_preview.py"] --> DR["document_render.py"]
DR --> CA["color_analysis.py"]
DR --> FE["file_edits.py"]
FPD["FilePreviewDialog.tsx"] --> DR
FPD --> CA
```

**Diagram sources**
- [document_preview.py:1-265](file://backend/apps/orders/services/document_preview.py#L1-L265)
- [document_render.py:1-331](file://backend/apps/orders/services/document_render.py#L1-L331)
- [color_analysis.py:1-274](file://backend/apps/orders/services/color_analysis.py#L1-L274)
- [file_edits.py:130-158](file://backend/apps/orders/services/file_edits.py#L130-L158)
- [FilePreviewDialog.tsx:110-152](file://frontend/src/components/FilePreviewDialog.tsx#L110-L152)

**Section sources**
- [document_preview.py:1-265](file://backend/apps/orders/services/document_preview.py#L1-L265)
- [document_render.py:1-331](file://backend/apps/orders/services/document_render.py#L1-L331)
- [color_analysis.py:1-274](file://backend/apps/orders/services/color_analysis.py#L1-L274)
- [file_edits.py:130-158](file://backend/apps/orders/services/file_edits.py#L130-L158)
- [FilePreviewDialog.tsx:110-152](file://frontend/src/components/FilePreviewDialog.tsx#L110-L152)

## Performance Considerations
- Safety limits: The preview parser enforces maximum characters, blocks, table rows/columns, and slides to prevent resource exhaustion.
- Pagination guardrails: The renderer caps page count to avoid memory bombs during inline rendering.
- Controlled analysis: Color analysis limits total pages and seconds spent analyzing PDFs, scaling down large images to stay within pixel budgets.
- Incremental rendering: PDF rendering writes pages one at a time to keep memory usage flat.
- Font caching: The renderer caches fonts by point size to reduce repeated loads.

Recommendations:
- Use background jobs for very large documents or high-resolution images.
- Cache analysis results keyed by content hash and page count.
- Limit client-side zoom and rotation to reasonable ranges to avoid excessive reflows.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unsupported format: The preview parser raises a specific error for unsupported extensions. Ensure files are PDF, image, or supported Office/text formats.
- Corrupted Office files: ZIP parsing failures result in a user-friendly error indicating invalid Office documents.
- Too many pages: The renderer raises an error when page count exceeds the limit; convert to PDF or split the document.
- Image analysis failure: Color analysis falls back to treating pages as color with a warning; check image integrity and size.
- PDF analysis timeout: Analysis stops after a time limit and marks remaining pages as color; consider reducing complexity or splitting the PDF.

Error handling patterns:
- Dedicated exceptions for preview and render failures.
- Safe fallbacks for malformed or encrypted PDFs.
- Logging warnings for non-fatal analysis issues.

**Section sources**
- [document_preview.py:37-58](file://backend/apps/orders/services/document_preview.py#L37-L58)
- [document_preview.py:243-265](file://backend/apps/orders/services/document_preview.py#L243-L265)
- [document_render.py:51-53](file://backend/apps/orders/services/document_render.py#L51-L53)
- [document_render.py:280-331](file://backend/apps/orders/services/document_render.py#L280-L331)
- [color_analysis.py:90-111](file://backend/apps/orders/services/color_analysis.py#L90-L111)
- [color_analysis.py:114-191](file://backend/apps/orders/services/color_analysis.py#L114-L191)

## Conclusion
The preview generation system provides a robust pipeline for converting diverse file types into previewable and printable outputs. It balances usability, safety, and performance through structured parsing, controlled pagination, and efficient rendering. The color analysis pipeline complements preview generation by informing print mode decisions per page. Together, these components enable reliable previews and accurate print preparation across PDFs, images, and Office/text documents.

[No sources needed since this section summarizes without analyzing specific files]