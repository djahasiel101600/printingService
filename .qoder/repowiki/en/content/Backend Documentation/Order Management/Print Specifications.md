# Print Specifications

<cite>
**Referenced Files in This Document**
- [Print_Service_PRD.md](file://Print_Service_PRD.md)
- [models.py](file://backend/apps/orders/models.py)
- [constants.py](file://backend/apps/printing/constants.py)
- [epson.py](file://backend/apps/printing/epson.py)
- [services.py](file://backend/apps/printing/services.py)
- [serializers.py](file://backend/apps/printing/serializers.py)
- [types.ts](file://frontend/src/lib/types.ts)
- [SpecFields.tsx](file://frontend/src/components/SpecFields.tsx)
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
This document explains the print specification system used by the on-demand printing service. It focuses on the `PrintSpecification` model, how its fields map to Epson Connect API v2 parameters, and how specifications flow through validation, default inheritance, segmentation, and the final print pipeline. It also covers orientation handling, borderless configuration, paper source selection, collation, reverse ordering, and integration points with the Epson client and order processing services.

The goal is to make the specification layer understandable for both technical readers who maintain the backend and non-technical readers who need to understand what each option means for the physical output.

## Project Structure
The print specification system spans several modules:

- Data model: `PrintSpecification` lives in the orders application because it belongs to an order or a specific order file.
- Printer vocabulary: Epson Connect constants are centralized so the model choices cannot drift from the official OpenAPI schema.
- Client mapping: The Epson HTTP client builds the exact `printSettings` object sent to the printer cloud.
- Pipeline integration: Services segment mixed-color PDFs, clamp copies, snapshot settings, and dispatch jobs.
- Frontend contract: TypeScript types and UI components expose guided options constrained by live printer capabilities.

```mermaid
graph TB
A["Frontend<br/>SpecFields.tsx"] --> B["Order / OrderFile<br/>models.py"]
B --> C["PrintSpecification<br/>models.py"]
C --> D["Epson constants<br/>constants.py"]
C --> E["Services<br/>services.py"]
E --> F["Epson client<br/>epson.py"]
F --> G["Epson Connect API v2"]
E --> H["PrintJob snapshots<br/>serializers.py"]
```

**Diagram sources**
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)
- [constants.py:8-68](file://backend/apps/printing/constants.py#L8-L68)
- [epson.py:418-441](file://backend/apps/printing/epson.py#L418-L441)
- [services.py:46-62](file://backend/apps/printing/services.py#L46-L62)
- [serializers.py:6-22](file://backend/apps/printing/serializers.py#L6-L22)

**Section sources**
- [Print_Service_PRD.md:194-212](file://Print_Service_PRD.md#L194-L212)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)
- [constants.py:8-68](file://backend/apps/printing/constants.py#L8-L68)

## Core Components
The central component is `PrintSpecification`. It stores the client-facing print options and is attached either to an entire order or to one `OrderFile`. Its fields are intentionally aligned with Epson Connect v2 vocabulary while adding a few application-only values such as `auto` color mode and `orientation`.

Key responsibilities:
- Store media size, media type, color mode, sides, quality, copies, borderless flag, paper source, orientation, advanced options, and free-text instructions.
- Provide defaults that match common expectations: A4, plain paper, black-and-white, normal quality, single-sided, one copy, no borderless, auto tray, collated, forward order.
- Support per-file customization while allowing an order-wide specification when `order_file` is null.

| Field | Type | Default | Epson Connect mapping | Notes |
|---|---|---|---|---|
| `media_size` | CharField | `ps_a4` | `paperSize` | Must be supported by the selected size/type combination. |
| `media_type` | CharField | `pt_plainpaper` | `paperType` | Plain paper, photo paper, and other Epson media types. |
| `color_mode` | CharField | `mono` | `colorMode` | Accepts `color`, `mono`, and application-only `auto`. |
| `sides` | CharField | `none` | `doubleSided` | `none`, `long`, or `short`. |
| `print_quality` | CharField | `normal` | `printQuality` | `draft`, `normal`, or `high`. |
| `copies` | PositiveSmallIntegerField | `1` | `copies` | Clamped to 1–99 before submission. |
| `borderless` | BooleanField | `False` | `borderless` | Only valid where the size/type supports it. |
| `orientation` | CharField | `portrait` | None | Applied by rotating image files; ignored by PDF layout. |
| `source` | CharField | `auto` | `paperSource` | Tray selection; `auto` is application-only. |
| `reverse_order` | BooleanField | `False` | `reverseOrder` | Advanced option controlling job submission order. |
| `collate` | BooleanField | `True` | `collate` | Advanced option controlling copy grouping. |
| `free_text_instructions` | TextField | empty | None | Human-readable fallback for ambiguous requests. |

**Section sources**
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)
- [constants.py:8-68](file://backend/apps/printing/constants.py#L8-L68)
- [Print_Service_PRD.md:194-212](file://Print_Service_PRD.md#L194-L212)

## Architecture Overview
The specification lifecycle has four stages:

1. **Collection** — The frontend renders guided fields constrained by printer capabilities returned from Epson Connect.
2. **Validation and inheritance** — Defaults are applied when unspecified; catalogue products can supply defaults; per-file overrides take precedence.
3. **Segmentation** — Mixed-color PDFs are split into contiguous segments based on page-mode analysis, duplex grouping, copies, collation, and reverse order.
4. **Submission** — Each segment becomes a `PrintJob` with a snapshot of the effective Epson settings, artifact signature, checksum, and pages.

```mermaid
sequenceDiagram
participant Client as "Client"
participant UI as "SpecFields.tsx"
participant Orders as "Order / OrderFile"
participant Spec as "PrintSpecification"
participant Service as "services.py"
participant Epson as "epson.py"
participant Printer as "Epson Connect API v2"
Client->>UI : "Select paper size, type, color, sides, quality, copies"
UI->>Orders : "Persist order and optional per-file spec"
Orders->>Spec : "Create or update PrintSpecification"
Client->>Service : "Approve and submit order"
Service->>Spec : "Read media_size, media_type, color_mode, sides, quality, copies, borderless, source, collate, reverse_order"
Service->>Service : "Segment mixed-color PDFs and compute copies"
Service->>Epson : "Create job with printSettings snapshot"
Epson->>Printer : "POST /printing/jobs"
Printer-->>Epson : "jobId and uploadUri"
Epson->>Printer : "Upload prepared file"
Epson->>Printer : "Execute job"
Epson-->>Service : "Job status"
Service-->>Orders : "Update order status from latest run"
```

**Diagram sources**
- [SpecFields.tsx:120-137](file://frontend/src/components/SpecFields.tsx#L120-L137)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)
- [services.py:46-62](file://backend/apps/printing/services.py#L46-L62)
- [services.py:243-309](file://backend/apps/printing/services.py#L243-L309)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [epson.py:418-441](file://backend/apps/printing/epson.py#L418-L441)
- [epson.py:515-559](file://backend/apps/printing/epson.py#L515-L559)

## Detailed Component Analysis

### PrintSpecification Model
`PrintSpecification` is defined in the orders application because it is owned by an order or a specific order file. It uses a one-to-one relationship to `OrderFile` when the setting applies to a single uploaded file, and a foreign key to `Order` when the same settings apply to all files.

Important behaviors:
- Defaults mirror common office and photo printing expectations.
- `color_mode` accepts `auto`, which is not an Epson value but drives per-page segmentation.
- `orientation` is stored but not sent to Epson; images are rotated before upload.
- `source` defaults to `auto`, which is removed before being sent to the printer.
- `reverse_order` and `collate` are advanced options preserved in the settings snapshot.

```mermaid
classDiagram
class Order {
+tracking_id
+status
+files()
+specifications()
}
class OrderFile {
+file_name
+file_type
+page_count
+selected_pages
+print_ready
+specification
}
class PrintSpecification {
+media_size
+media_type
+color_mode
+sides
+print_quality
+copies
+borderless
+orientation
+source
+reverse_order
+collate
+free_text_instructions
}
Order "1" --> "*" OrderFile : "has files"
Order "1" --> "*" PrintSpecification : "has specifications"
OrderFile "1" --> "0..1" PrintSpecification : "optional per-file spec"
```

**Diagram sources**
- [models.py:284-399](file://backend/apps/orders/models.py#L284-L399)
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)

**Section sources**
- [models.py:482-514](file://backend/apps/orders/models.py#L482-L514)

### Epson Connect Mapping
The mapping between `PrintSpecification` and Epson Connect v2 is implemented in the printing services layer. The function that performs the mapping receives a concrete job-wide color mode, so `auto` is resolved earlier during segmentation.

Mapping rules:
- `media_size` → `paperSize`
- `media_type` → `paperType`
- `borderless` → `borderless`
- `print_quality` → `printQuality`
- `source` → `paperSource`
- `sides` → `doubleSided`
- `reverse_order` → `reverseOrder`
- `collate` → `collate`
- `color_mode` → `colorMode` after resolving `auto`
- `copies` → `copies`, clamped to 1–99

Application-only values are filtered out:
- `auto` is replaced with `color` or `mono` depending on the segment.
- `auto` paper source is never sent to Epson.

```mermaid
flowchart TD
Start(["Specification"]) --> Mode{"color_mode"}
Mode --> |color| SetColor["Set colorMode = color"]
Mode --> |mono| SetMono["Set colorMode = mono"]
Mode --> |auto| Segment["Resolved by segmentation"]
SetColor --> Build["Build printSettings"]
SetMono --> Build
Segment --> Build
Build --> Filter["Remove application-only values"]
Filter --> Clamp["Clamp copies to 1-99"]
Clamp --> Send["Send to Epson create_job"]
```

**Diagram sources**
- [services.py:46-62](file://backend/apps/printing/services.py#L46-L62)
- [epson.py:433-441](file://backend/apps/printing/epson.py#L433-L441)

**Section sources**
- [services.py:46-62](file://backend/apps/printing/services.py#L46-L62)
- [epson.py:418-441](file://backend/apps/printing/epson.py#L418-L441)
- [constants.py:8-68](file://backend/apps/printing/constants.py#L8-L68)

### Media Size, Paper Type, Borderless, and Source Tray
Media size and paper type must come from the printer’s capability response for the chosen `print_mode`. The frontend reads `paperSizes`, selects the current size, then restricts paper types, qualities, sources, duplex support, and borderless availability accordingly.

Behavioral rules:
- If no matching size exists, the first available size is used.
- If no matching type exists for the selected size, the first available type is used.
- Borderless is only offered when the selected size/type reports `borderless: true`.
- Paper source defaults to `auto`; the service removes `auto` before sending to Epson.
- Duplex support is derived from the selected paper type.

```mermaid
flowchart TD
Capabilities["Epson capabilities"] --> Size["Select media_size"]
Size --> Types["Restrict media_type"]
Types --> Quality["Restrict print_quality"]
Types --> Sources["Restrict paper_source"]
Types --> Duplex["Enable sides only if supported"]
Types --> Borderless["Enable borderless only if supported"]
Borderless --> Form["Guided form"]
Duplex --> Form
Sources --> Form
Quality --> Form
```

**Diagram sources**
- [SpecFields.tsx:129-137](file://frontend/src/components/SpecFields.tsx#L129-L137)
- [epson.py:591-631](file://backend/apps/printing/epson.py#L591-L631)

**Section sources**
- [SpecFields.tsx:129-137](file://frontend/src/components/SpecFields.tsx#L129-L137)
- [epson.py:591-631](file://backend/apps/printing/epson.py#L591-L631)

### Color Mode and Segmentation
Color mode controls pricing and segmentation:

- Explicit `color` or `mono` produces one whole-file job per order file, using Epson’s native multi-copy behavior.
- Application-only `auto` triggers per-page color analysis. Contiguous pages with the same mode are grouped into segments.
- For duplex jobs, segments are grouped by physical sheet so a segment never ends mid-sheet.
- Collation determines whether copies are interleaved or grouped.
- Reverse order affects the order in which logical segments are submitted, not the internal page order.

```mermaid
flowchart TD
Input["Order file + specification"] --> Mode{"Explicit color or mono?"}
Mode --> |Yes| Whole["One whole-file segment"]
Mode --> |No| Analyze["Analyze page color modes"]
Analyze --> Single{"All pages same mode?"}
Single --> |Yes| Whole
Single --> |No| Group["Group contiguous modes"]
Group --> Duplex{"Duplex enabled?"}
Duplex --> |Yes| Sheet["Group by physical sheet"]
Duplex --> |No| Pages["Group by logical page"]
Sheet --> Copies["Expand copies and collation"]
Pages --> Copies
Copies --> Submit["Create one PrintJob per segment"]
```

**Diagram sources**
- [services.py:243-309](file://backend/apps/printing/services.py#L243-L309)
- [services.py:136-173](file://backend/apps/printing/services.py#L136-L173)

**Section sources**
- [services.py:136-173](file://backend/apps/printing/services.py#L136-L173)
- [services.py:243-309](file://backend/apps/printing/services.py#L243-L309)

### Orientation Handling
Orientation is a client-facing concept, not an Epson parameter:

- Picture files are rotated by the shop or preprocessing step so they fill the sheet in portrait or landscape.
- PDFs and Office documents already carry their own page layout, so orientation does not change their printed geometry.
- The specification still records orientation so the admin interface and history can explain the intended result.

```mermaid
flowchart TD
Spec["orientation = portrait or landscape"] --> Type{"File type"}
Type --> |Image| Rotate["Rotate image to fill sheet"]
Type --> |PDF or Document| Keep["Keep existing page layout"]
Rotate --> Upload["Upload to Epson"]
Keep --> Upload
```

**Diagram sources**
- [models.py:266-273](file://backend/apps/orders/models.py#L266-L273)
- [models.py:497-500](file://backend/apps/orders/models.py#L497-L500)

**Section sources**
- [models.py:266-273](file://backend/apps/orders/models.py#L266-L273)
- [models.py:497-500](file://backend/apps/orders/models.py#L497-L500)

### Duplex Printing and Sides
The `sides` field maps directly to Epson’s `doubleSided`:

- `none` means single-sided printing.
- `long` means double-sided with long-edge binding.
- `short` means double-sided with short-edge binding.

Duplex changes segmentation: segments are grouped by physical sheet so each segment contains complete front/back pairs.

**Section sources**
- [models.py:493-494](file://backend/apps/orders/models.py#L493-L494)
- [services.py:136-173](file://backend/apps/printing/services.py#L136-L173)

### Quality, Copies, Collation, and Reverse Ordering
- `print_quality` maps to `draft`, `normal`, or `high`.
- `copies` is clamped to 1–99 before submission.
- `collate` controls copy grouping:
  - Collated: one full document, then the next copy.
  - Uncollated: all copies of a segment together.
- `reverse_order` reverses the order in which logical segments are submitted.

These values are snapshotted into `print_settings_snapshot` so later changes do not alter historical submissions.

**Section sources**
- [services.py:46-62](file://backend/apps/printing/services.py#L46-L62)
- [services.py:274-309](file://backend/apps/printing/services.py#L274-L309)

### Specification Validation and Default Inheritance
Validation and defaults operate at multiple levels:

1. **Model defaults** provide safe baseline values.
2. **Frontend constraints** limit choices to printer capabilities.
3. **Catalogue defaults** can prefill fields, but finished-piece quantity remains separate from Epson copies.
4. **Per-file override** takes precedence over order-wide settings.
5. **Pipeline enforcement** clamps copies, resolves `auto` color mode, filters `auto` paper source, and rejects unsupported combinations at print time.

Example validation scenarios:
- A user leaves `media_size` unset → inherited default `ps_a4`.
- A user selects `borderless: true` for a size/type that does not support it → the capability-driven form should prevent this; if reached, Epson will reject the job.
- A user sets `color_mode: auto` → segmentation replaces it with concrete `color` or `mono` per segment.
- A user sets `copies: 150` → clamped to 99.
- A user sets `source: auto` → removed before sending to Epson.

**Section sources**
- [models.py:490-504](file://backend/apps/orders/models.py#L490-L504)
- [SpecFields.tsx:129-137](file://frontend/src/components/SpecFields.tsx#L129-L137)
- [services.py:46-62](file://backend/apps/printing/services.py#L46-L62)
- [Print_Service_PRD.md:289-296](file://Print_Service_PRD.md#L289-L296)

### Integration with the Printing Pipeline
When an order is approved, the printing service:

1. Prepares printable files.
2. Reads each order file’s specification.
3. Builds segments based on color mode, duplex, copies, collation, and reverse order.
4. Creates a `PrintJob` row with a snapshot of the effective Epson settings, artifact signature, checksum, and page selections.
5. Dispatches work to Celery tasks that create the remote job, upload the file, execute it, poll status, and reconcile failures.

```mermaid
sequenceDiagram
participant Admin as "Admin Approval"
participant Service as "submit_order_to_printer"
participant Job as "PrintJob"
participant Epson as "EpsonClient"
Admin->>Service : "Approve order"
Service->>Service : "Prepare files and build segments"
Service->>Job : "Create rows with print_settings_snapshot"
Service->>Epson : "Create remote job"
Epson-->>Service : "jobId and uploadUri"
Service->>Epson : "Upload file and execute"
Epson-->>Service : "Status updates"
Service->>Job : "Record stage, attempt count, retry schedule"
```

**Diagram sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:505-554](file://backend/apps/printing/services.py#L505-L554)
- [epson.py:433-441](file://backend/apps/printing/epson.py#L433-L441)
- [epson.py:515-559](file://backend/apps/printing/epson.py#L515-L559)

**Section sources**
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:505-554](file://backend/apps/printing/services.py#L505-L554)

### Frontend Contract
The frontend TypeScript type defines the shape of `PrintSpecification`, including `media_size`, `media_type`, `color_mode`, `sides`, `print_quality`, `copies`, `borderless`, `source`, `reverse_order`, and `collate`. The UI component reads printer capabilities and derives available sizes, types, qualities, sources, duplex support, and borderless availability.

This keeps the client-facing contract consistent with backend expectations and printer capabilities.

**Section sources**
- [types.ts:53-60](file://frontend/src/lib/types.ts#L53-L60)
- [SpecFields.tsx:120-137](file://frontend/src/components/SpecFields.tsx#L120-L137)

## Dependency Analysis
The specification layer depends on three main areas:

- **Data model dependencies**: `Order` and `OrderFile` provide ownership and context.
- **Printer vocabulary dependencies**: Epson constants define accepted values for modes, sizes, types, sources, qualities, duplex options, and job statuses.
- **Pipeline dependencies**: Services transform specifications into segmented jobs and persist snapshots.

```mermaid
graph LR
Spec["PrintSpecification"] --> EpsonConst["Epson constants"]
Spec --> Service["Printing services"]
Service --> EpsonClient["Epson client"]
Service --> PrintJob["PrintJob snapshots"]
EpsonClient --> OpenAPI["Epson Connect API v2"]
```

**Diagram sources**
- [constants.py:8-68](file://backend/apps/printing/constants.py#L8-L68)
- [services.py:46-62](file://backend/apps/printing/services.py#L46-L62)
- [epson.py:418-441](file://backend/apps/printing/epson.py#L418-L441)
- [serializers.py:6-22](file://backend/apps/printing/serializers.py#L6-L22)

**Section sources**
- [constants.py:8-68](file://backend/apps/printing/constants.py#L8-L68)
- [services.py:46-62](file://backend/apps/printing/services.py#L46-L62)
- [epson.py:418-441](file://backend/apps/printing/epson.py#L418-L441)
- [serializers.py:6-22](file://backend/apps/printing/serializers.py#L6-L22)

## Performance Considerations
- Avoid sending application-only values like `auto` to Epson; filter them early to reduce rejected jobs.
- Clamp `copies` to 1–99 to prevent oversized job creation.
- Use capability-driven forms so invalid combinations are rejected before submission.
- Snapshot settings and artifacts so retries do not recompute or mutate historical data.
- Segment mixed-color PDFs conservatively; large copy counts increase the number of jobs and may hit the per-order job limit.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common specification-related issues and their likely causes:

| Symptom | Likely cause | Recommended action |
|---|---|---|
| Epson returns `invalid_print_data` | File format mismatch or unsupported extension | Convert to PDF, JPG, or PNG and reprint. |
| Borderless prints with a white border | Selected size/type does not support borderless | Choose a supported size/type combination. |
| Output appears in wrong orientation | Orientation was set but PDF layout ignores it | Rotate image files or adjust page layout before upload. |
| Copies appear uncollated | `collate` disabled | Enable collation for interleaved copies. |
| Pages printed in unexpected order | `reverse_order` enabled | Disable reverse order unless explicitly required. |
| Job fails after reprint | Artifact signature or checksum changed | Reprepare the file and resubmit. |
| Too many Epson jobs | Large copies, many segments, or mixed-color pages | Reduce copies, split the order, or use explicit color mode. |

**Section sources**
- [epson.py:515-559](file://backend/apps/printing/epson.py#L515-L559)
- [services.py:404-502](file://backend/apps/printing/services.py#L404-L502)
- [services.py:505-554](file://backend/apps/printing/services.py#L505-L554)

## Conclusion
The print specification system bridges customer intent and printer reality. `PrintSpecification` captures guided options, while the printing pipeline enforces Epson-compatible values, segments mixed-color content, and persists durable snapshots. Capability-driven validation, sensible defaults, and clear separation between application-only and printer-specific fields keep the experience simple for clients while remaining robust for operators and automated workflows.

[No sources needed since this section summarizes without analyzing specific files]