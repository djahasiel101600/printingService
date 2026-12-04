# Color Analysis

<cite>
**Referenced Files in This Document**
- [color_analysis.py](file://backend/apps/orders/services/color_analysis.py)
- [models.py](file://backend/apps/orders/models.py)
- [serializers.py](file://backend/apps/orders/serializers.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
- [test_auto_color.py](file://backend/apps/orders/test_auto_color.py)
- [PageColorReview.tsx](file://frontend/src/components/PageColorReview.tsx)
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
This document explains the color analysis system used to classify each page of an uploaded document as color or monochrome, and how those classifications influence pricing and printing. It covers:

- How pixel-based detection distinguishes color pages from black-and-white content.
- The structure of the `color_analysis` JSON field returned by the API.
- How `color_page_overrides` allow staff to adjust automatic results.
- How `effective_page_modes` combines automatic detection with overrides and specification settings.
- Practical examples of results, override workflows, and integration with pricing.
- Performance considerations for large documents and caching strategies.

## Project Structure
The color analysis feature spans backend services, models, serializers, tests, and a frontend review component:

```mermaid
graph TB
A["Frontend<br/>PageColorReview.tsx"] --> B["Order File Serializer<br/>serializers.py"]
B --> C["Effective Page Modes<br/>services/color_analysis.py"]
C --> D["PDF/Image Analysis<br/>services/color_analysis.py"]
C --> E["Model Fields<br/>models.py"]
F["Repricing Service<br/>services/repricing.py"] --> C
G["Auto Color Tests<br/>test_auto_color.py"] --> C
```

**Diagram sources**
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)
- [serializers.py:95-117](file://backend/apps/orders/serializers.py#L95-L117)
- [color_analysis.py:203-274](file://backend/apps/orders/services/color_analysis.py#L203-L274)
- [models.py:315-318](file://backend/apps/orders/models.py#L315-L318)
- [repricing.py:11-12](file://backend/apps/orders/services/repricing.py#L11-L12)
- [test_auto_color.py:29-54](file://backend/apps/orders/test_auto_color.py#L29-L54)

**Section sources**
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)
- [serializers.py:95-117](file://backend/apps/orders/serializers.py#L95-L117)
- [color_analysis.py:203-274](file://backend/apps/orders/services/color_analysis.py#L203-L274)
- [models.py:315-318](file://backend/apps/orders/models.py#L315-L318)
- [repricing.py:11-12](file://backend/apps/orders/services/repricing.py#L11-L12)
- [test_auto_color.py:29-54](file://backend/apps/orders/test_auto_color.py#L29-L54)

## Core Components
- Pixel-based color detection renders one page at a time and measures visible chroma without relying on PDF color-space metadata.
- Results are stored per file as `color_analysis`, including per-page mode, confidence, and ratios.
- Staff can set `color_page_overrides` keyed by page number to force color or monochrome.
- `effective_page_modes` computes the final print mode per selected page based on specification, detection, and overrides.
- Repricing uses effective modes so quotes reflect actual output.

Key responsibilities:
- Detection: render pages, compute chroma statistics, decide color vs mono.
- Persistence: store analysis and clear stale overrides when source changes.
- Resolution: combine spec, detected modes, and overrides into effective modes.
- Pricing: feed effective modes into quote computation.

**Section sources**
- [color_analysis.py:1-29](file://backend/apps/orders/services/color_analysis.py#L1-L29)
- [color_analysis.py:36-88](file://backend/apps/orders/services/color_analysis.py#L36-L88)
- [color_analysis.py:203-274](file://backend/apps/orders/services/color_analysis.py#L203-L274)
- [models.py:315-318](file://backend/apps/orders/models.py#L315-L318)
- [serializers.py:95-117](file://backend/apps/orders/serializers.py#L95-L117)
- [repricing.py:11-12](file://backend/apps/orders/services/repricing.py#L11-L12)

## Architecture Overview
The system integrates detection, storage, UI overrides, and pricing:

```mermaid
sequenceDiagram
participant Client as "Client"
participant Frontend as "PageColorReview.tsx"
participant API as "Order File Serializer"
participant Analyzer as "color_analysis.py"
participant Model as "OrderFile model"
participant Pricer as "repricing.py"
Client->>API : Upload / Estimate
API->>Analyzer : analyze_document_pages() or analyze_pdf()/analyze_image()
Analyzer-->>API : color_analysis (pages, complete, warning)
API-->>Client : color_analysis + summary fields
Client->>Frontend : Review detected pages
Frontend->>API : PATCH color_page_overrides
API->>Model : Persist overrides
API->>Analyzer : effective_page_modes()
Analyzer-->>API : [(page, mode), ...]
API->>Pricer : Reprice using effective modes
Pricer-->>API : Updated subtotal and breakdown
API-->>Client : Updated order totals and effective modes
```

**Diagram sources**
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)
- [serializers.py:95-117](file://backend/apps/orders/serializers.py#L95-L117)
- [color_analysis.py:90-177](file://backend/apps/orders/services/color_analysis.py#L90-L177)
- [color_analysis.py:203-274](file://backend/apps/orders/services/color_analysis.py#L203-L274)
- [repricing.py:116-185](file://backend/apps/orders/services/repricing.py#L116-L185)

## Detailed Component Analysis

### Pixel-Based Color Detection
Detection converts each rendered page to RGB, computes chroma differences between channels, and counts pixels above a threshold. Confidence is derived from both the ratio of colored pixels and maximum chroma.

Important behaviors:
- Transparent images are composited over white before analysis.
- Very large bitmaps are scaled down to avoid excessive memory use.
- Per-page results include mode, analyzed flag, color_ratio, max_chroma, and confidence.
- Failed pages are conservatively treated as color with low confidence.

```mermaid
flowchart TD
Start(["Render Page"]) --> Convert["Convert to RGB<br/>Handle Transparency"]
Convert --> SizeCheck{"Pixels > Limit?"}
SizeCheck --> |Yes| Scale["Scale Down Image"]
SizeCheck --> |No| Compute["Split Channels"]
Scale --> Compute
Compute --> Chroma["Compute Chroma Mask"]
Chroma --> Count["Count Colored Pixels"]
Count --> Ratio["Compute Color Ratio"]
Ratio --> Threshold{"Colored >= Minimum?"}
Threshold --> |Yes| ModeColor["Mode = color"]
Threshold --> |No| ModeMono["Mode = mono"]
ModeColor --> Confidence["Set Confidence by Ratio/Chroma"]
ModeMono --> Confidence
Confidence --> Result(["Return Page Result"])
```

**Diagram sources**
- [color_analysis.py:49-88](file://backend/apps/orders/services/color_analysis.py#L49-L88)
- [color_analysis.py:114-177](file://backend/apps/orders/services/color_analysis.py#L114-L177)

**Section sources**
- [color_analysis.py:49-88](file://backend/apps/orders/services/color_analysis.py#L49-L88)
- [color_analysis.py:114-177](file://backend/apps/orders/services/color_analysis.py#L114-L177)

### color_analysis JSON Field Structure
The `color_analysis` object contains versioning, DPI, source hash, per-page results, completion status, and warnings. Each page entry includes:

- page: 1-based page number
- mode: "color" or "mono"
- analyzed: whether analysis succeeded
- color_ratio: fraction of colored pixels
- max_chroma: highest chroma value
- confidence: "high", "medium", or "low"

Top-level fields:
- version: analysis algorithm version
- dpi: rendering DPI used for analysis
- source: content hash or document identifier
- pages: array of per-page results
- complete: true if all pages were analyzed
- warning: human-readable note when analysis was partial or failed

Example shape (described):
- version: integer
- dpi: integer
- source: string
- pages: array of objects with page, mode, analyzed, color_ratio, max_chroma, confidence
- complete: boolean
- warning: string

**Section sources**
- [color_analysis.py:36-46](file://backend/apps/orders/services/color_analysis.py#L36-L46)
- [color_analysis.py:90-111](file://backend/apps/orders/services/color_analysis.py#L90-L111)
- [color_analysis.py:114-177](file://backend/apps/orders/services/color_analysis.py#L114-L177)
- [serializers.py:95-100](file://backend/apps/orders/serializers.py#L95-L100)

### color_page_overrides for Manual Adjustments
Staff can override automatic classification per page. Overrides are stored as a dictionary keyed by page number. When the source file changes, previous overrides are cleared to prevent stale decisions.

Workflow:
- Set overrides via API to force "color" or "mono" for specific pages.
- Clear overrides automatically when reanalyzing after a source change.
- Invalid overrides are rejected without changing price.

Practical example:
- Mixed PDF has page 1 mono and page 2 color.
- Override page 1 to "color".
- Effective modes become ["color", "color"].
- Repricing updates subtotal accordingly.

**Section sources**
- [color_analysis.py:203-239](file://backend/apps/orders/services/color_analysis.py#L203-L239)
- [test_auto_color.py:65-89](file://backend/apps/orders/test_auto_color.py#L65-L89)

### effective_page_modes Calculation
`effective_page_modes` returns the final print mode for each selected page. Priority rules:

1. If specification color_mode is not "auto", use that mode for all selected pages.
2. Otherwise, look up detected mode from `color_analysis.pages`.
3. Apply `color_page_overrides` if present.
4. Fall back to "color" when detection is missing or invalid.

```mermaid
flowchart TD
Start(["Start"]) --> Spec{"Spec color_mode == 'auto'?"}
Spec --> |No| Force["Use Spec Mode for All Selected Pages"]
Spec --> |Yes| Detect["Build Detected Map from color_analysis.pages"]
Detect --> Loop["For Each Selected Page"]
Loop --> Override{"Override Present?"}
Override --> |Yes| UseOverride["Use Override Mode"]
Override --> |No| Detected{"Detected Mode Exists?"}
Detected --> |Yes| UseDetected["Use Detected Mode"]
Detected --> |No| Fallback["Fallback to 'color'"]
UseOverride --> Next["Append (page, mode)"]
UseDetected --> Next
Fallback --> Next
Next --> More{"More Pages?"}
More --> |Yes| Loop
More --> |No| End(["Return List of (page, mode)"])
```

**Diagram sources**
- [color_analysis.py:249-274](file://backend/apps/orders/services/color_analysis.py#L249-L274)

**Section sources**
- [color_analysis.py:249-274](file://backend/apps/orders/services/color_analysis.py#L249-L274)
- [models.py:212-231](file://backend/apps/orders/models.py#L212-L231)

### Integration With Pricing Calculations
Repricing ensures analysis is current and recomputes quotes using effective page modes. For catalog products, product quoting is used; for custom orders, line data is built from effective modes.

Key points:
- `ensure_order_file_analysis` guarantees fresh analysis unless cached and unchanged.
- `_calculate_quote` calls `quote_specs()` which includes `page_modes` derived from `effective_page_modes`.
- Missing analysis defaults to color to avoid undercharging.
- Paid or locked orders enforce repricing constraints.

**Section sources**
- [repricing.py:11-12](file://backend/apps/orders/services/repricing.py#L11-L12)
- [repricing.py:116-185](file://backend/apps/orders/services/repricing.py#L116-L185)
- [models.py:212-231](file://backend/apps/orders/models.py#L212-L231)

### Frontend Review Workflow
The frontend displays detected counts, allows toggling per-page modes, and supports reanalysis. It shows manual overrides and resets to auto.

Highlights:
- Displays detected color, mono, and unanalyzed counts.
- Shows effective color and mono counts after overrides.
- Provides per-page toggle buttons and reset-to-auto actions.
- Triggers reanalysis when requested.

**Section sources**
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)

## Dependency Analysis
The color analysis module depends on PDF/image rendering and PIL operations. Serializers expose analysis and effective modes. Models persist analysis and overrides. Repricing consumes effective modes.

```mermaid
graph LR
CA["color_analysis.py"] --> PIL["PIL / pypdfium2"]
SER["serializers.py"] --> CA
MOD["models.py"] --> CA
REP["repricing.py"] --> CA
FE["PageColorReview.tsx"] --> SER
```

**Diagram sources**
- [color_analysis.py:17-18](file://backend/apps/orders/services/color_analysis.py#L17-L18)
- [serializers.py:95-117](file://backend/apps/orders/serializers.py#L95-L117)
- [models.py:315-318](file://backend/apps/orders/models.py#L315-L318)
- [repricing.py:11-12](file://backend/apps/orders/services/repricing.py#L11-L12)
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)

**Section sources**
- [color_analysis.py:17-18](file://backend/apps/orders/services/color_analysis.py#L17-L18)
- [serializers.py:95-117](file://backend/apps/orders/serializers.py#L95-L117)
- [models.py:315-318](file://backend/apps/orders/models.py#L315-L318)
- [repricing.py:11-12](file://backend/apps/orders/services/repricing.py#L11-L12)
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)

## Performance Considerations
- Rendering limit: pages are scaled to keep total pixels within a safe bound.
- Time budget: PDF scanning stops after a configured number of seconds.
- Page cap: analysis halts after a maximum number of pages.
- Memory safety: bitmaps are closed promptly; large images are downscaled.
- Conservative fallbacks: failures mark pages as color with low confidence to avoid undercharging.

Recommendations:
- Prefer smaller source files or pre-rendered PDFs for faster analysis.
- Avoid extremely high-resolution uploads; let the system scale down.
- Use reanalysis only when necessary; cached results are reused when unchanged.
- Monitor warnings in `color_analysis.warning` for partial scans.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:

- Partial analysis:
  - Symptom: `complete` is false and `warning` mentions stopped early or failed pages.
  - Cause: time limit, page limit, or malformed/encrypted PDF.
  - Action: check warnings, reduce complexity, or reupload corrected files.

- Unexpected color classification:
  - Symptom: pages marked color despite mostly grayscale content.
  - Cause: chroma threshold or minimum colored pixels exceeded.
  - Action: use overrides to correct specific pages.

- Stale overrides after edit:
  - Symptom: overrides disappear after editing or replacing source.
  - Cause: source change clears overrides to prevent incorrect decisions.
  - Action: reapply overrides after reanalysis.

- Pricing mismatch:
  - Symptom: subtotal does not match expected after override.
  - Cause: invalid override or spec still forcing a different mode.
  - Action: validate overrides and ensure spec color_mode is "auto" when using detection.

**Section sources**
- [color_analysis.py:114-177](file://backend/apps/orders/services/color_analysis.py#L114-L177)
- [color_analysis.py:203-239](file://backend/apps/orders/services/color_analysis.py#L203-L239)
- [test_auto_color.py:91-99](file://backend/apps/orders/test_auto_color.py#L91-L99)

## Conclusion
The color analysis system provides robust, pixel-based detection for color versus monochrome pages, stores detailed results, and allows precise staff control through overrides. Effective page modes combine specification intent, automated detection, and manual adjustments to produce accurate pricing and reliable print output. Performance safeguards and conservative fallbacks ensure stability even with large or problematic documents.

[No sources needed since this section summarizes without analyzing specific files]