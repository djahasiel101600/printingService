# New Order Page Component

<cite>
**Referenced Files in This Document**
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
- [SpecFields.tsx](file://frontend/src/components/SpecFields.tsx)
- [CatalogueOrderFields.tsx](file://frontend/src/components/CatalogueOrderFields.tsx)
- [types.ts](file://frontend/src/lib/types.ts)
- [api.ts](file://frontend/src/lib/api.ts)
- [views.py](file://backend/apps/orders/views.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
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
The NewOrderPage component implements the complete order creation workflow for a printing service. It supports two modes:
- Custom print: users upload files, configure print specifications (color mode, paper type, size, quality, copies, orientation), and receive a live estimated price before submitting.
- Catalogue service: users choose a fixed-price product, set quantity, upload one source file, add optional notes, and submit with a confirmed fixed total.

The page provides drag-and-drop file uploads, real-time pricing through backend estimate and quote endpoints, validation rules, guest or admin customer selection, progress tracking during submission, and navigation to the order confirmation flow after successful creation.

## Project Structure
The feature is implemented primarily in the frontend React application with supporting types and API utilities, and integrates with backend order, pricing, and catalogue services.

```mermaid
graph TB
subgraph "Frontend"
NOP["NewOrderPage.tsx"]
SF["SpecFields.tsx"]
COF["CatalogueOrderFields.tsx"]
TYPES["types.ts"]
API["api.ts"]
end
subgraph "Backend"
VIEWS["orders/views.py"]
REPRICING["orders/services/repricing.py"]
end
NOP --> SF
NOP --> COF
NOP --> TYPES
NOP --> API
API --> VIEWS
VIEWS --> REPRICING
```

**Diagram sources**
- [NewOrderPage.tsx:1-1555](file://frontend/src/pages/NewOrderPage.tsx#L1-L1555)
- [SpecFields.tsx:1-422](file://frontend/src/components/SpecFields.tsx#L1-L422)
- [CatalogueOrderFields.tsx:1-261](file://frontend/src/components/CatalogueOrderFields.tsx#L1-L261)
- [types.ts:1-703](file://frontend/src/lib/types.ts#L1-L703)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [views.py:33-69](file://backend/apps/orders/views.py#L33-L69)
- [repricing.py:1-33](file://backend/apps/orders/services/repricing.py#L1-L33)

**Section sources**
- [NewOrderPage.tsx:1-1555](file://frontend/src/pages/NewOrderPage.tsx#L1-L1555)
- [SpecFields.tsx:1-422](file://frontend/src/components/SpecFields.tsx#L1-L422)
- [CatalogueOrderFields.tsx:1-261](file://frontend/src/components/CatalogueOrderFields.tsx#L1-L261)
- [types.ts:1-703](file://frontend/src/lib/types.ts#L1-L703)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [views.py:33-69](file://backend/apps/orders/views.py#L33-L69)
- [repricing.py:1-33](file://backend/apps/orders/services/repricing.py#L1-L33)

## Core Components
- NewOrderPage: orchestrates multi-step form state, file handling, print specification configuration, quotation, validation, submission, and post-submission navigation.
- SpecFields: renders color mode, paper type, special instructions, and advanced settings (size, sides, quality, copies, orientation, borderless, paper source, collation, reverse order).
- CatalogueOrderFields: renders fixed-price product selection, quantity input, shop notes, and fixed price breakdown.
- Types: defines shared data models such as PrintSpecification, Quote, EstimateResponse, Capabilities, and Order.
- API: Axios client with CSRF handling, token refresh, and error formatting used by the page for all backend calls.

Key responsibilities:
- File upload handling with drag-and-drop, extension filtering, duplicate detection, and local preview for supported formats.
- Real-time price calculation via /orders/estimate/ and /orders/quote/, debounced to avoid excessive requests.
- Validation for files, product selection, quantity ranges, promotion status, and guest details.
- Submission with FormData including files, spec, promotions, attribution, and guest/customer fields; upload progress tracking; success navigation to order detail.

**Section sources**
- [NewOrderPage.tsx:266-1555](file://frontend/src/pages/NewOrderPage.tsx#L266-L1555)
- [SpecFields.tsx:24-422](file://frontend/src/components/SpecFields.tsx#L24-L422)
- [CatalogueOrderFields.tsx:29-261](file://frontend/src/components/CatalogueOrderFields.tsx#L29-L261)
- [types.ts:53-69](file://frontend/src/lib/types.ts#L53-L69)
- [types.ts:348-358](file://frontend/src/lib/types.ts#L348-L358)
- [types.ts:586-599](file://frontend/src/lib/types.ts#L586-L599)
- [api.ts:138-252](file://frontend/src/lib/api.ts#L138-L252)

## Architecture Overview
The page coordinates user interactions with three main flows:
- Estimate and quote pipeline for custom orders.
- Fixed-price quote pipeline for catalogue orders.
- Order submission with upload progress and redirection to order confirmation.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "NewOrderPage"
participant Est as "POST /orders/estimate/"
participant Q as "POST /orders/quote/"
participant Sub as "POST /orders/"
participant Nav as "Router"
User->>Page : Upload files / change specs
Page->>Est : Send files for page count
Est-->>Page : EstimateResponse {files,total_pages}
Page->>Q : Send spec + estimate files (+promotion if any)
Q-->>Page : Quote {lines,subtotal_peso,...}
User->>Page : Submit order
Page->>Sub : FormData(files,spec,promotion,attribution,guest/customer)
Sub-->>Page : {order,quote}
Page->>Nav : Navigate to order detail
```

**Diagram sources**
- [NewOrderPage.tsx:362-439](file://frontend/src/pages/NewOrderPage.tsx#L362-L439)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)

## Detailed Component Analysis

### NewOrderPage: Multi-step Form and Workflow
- Mode selection: toggles between custom and catalogue via URL search params; resets errors and enforces single-file rule for catalogue.
- File upload:
  - Drag-and-drop zone with visual feedback.
  - Accepts PDF, JPG, PNG, WEBP, DOCX, XLSX, PPTX, TXT, MD, CSV.
  - Filters duplicates using name:size:lastModified key.
  - For catalogue, only one file is allowed; extra files are ignored with an info toast.
  - Local preview for printable images/PDFs via object URLs; revokes on unmount or close.
- Print specifications:
  - Basic fields: color mode, paper type, special instructions.
  - Advanced fields: media size, sides, print quality, copies, orientation (for images), borderless, paper source, collate, reverse order.
  - Uses capabilities endpoint to populate available sizes, types, qualities, and duplex support.
- Live pricing:
  - Custom orders call /orders/estimate/ when files change, then debounce spec changes and call /orders/quote/.
  - Catalogue orders call /orders/quote/ with order_mode=catalogue, product_id, and product_quantity.
  - Promotion inputs are debounced and included in quote requests.
- Validation:
  - Catalogue: exactly one file, valid product selected, quantity within min/max, quote loaded without error.
  - Custom: at least one file; promotion must be settled if provided.
  - Guest details: name and contact value required; email format validated.
- Submission:
  - Builds FormData with files, spec (or catalogue-only instructions), promotions, attribution, and guest/customer fields.
  - Tracks upload progress via onUploadProgress and shows percentage bar.
  - On success, navigates to order detail; for guests, persists order reference locally.
  - On error, displays normalized API error message.

```mermaid
flowchart TD
Start(["Form Entry"]) --> Mode{"Custom or Catalogue?"}
Mode --> |Custom| UploadFiles["Upload files"]
Mode --> |Catalogue| SelectProduct["Select product + quantity"]
UploadFiles --> Estimate["POST /orders/estimate/"]
Estimate --> Quote["POST /orders/quote/ (debounced)"]
SelectProduct --> CatalogueQuote["POST /orders/quote/ (catalogue)"]
Quote --> Validate["Validate fields"]
CatalogueQuote --> Validate
Validate --> |Invalid| ShowErrors["Show field errors"]
Validate --> |Valid| Submit["POST /orders/ with FormData"]
Submit --> Progress["Track upload %"]
Progress --> Success{"Success?"}
Success --> |Yes| Navigate["Navigate to order detail"]
Success --> |No| ErrorToast["Show API error toast"]
```

**Diagram sources**
- [NewOrderPage.tsx:362-439](file://frontend/src/pages/NewOrderPage.tsx#L362-L439)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [NewOrderPage.tsx:559-601](file://frontend/src/pages/NewOrderPage.tsx#L559-L601)
- [NewOrderPage.tsx:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)

**Section sources**
- [NewOrderPage.tsx:266-1555](file://frontend/src/pages/NewOrderPage.tsx#L266-L1555)

### SpecFields: Print Specification Controls
- Provides basic controls that directly affect price: color mode, paper type, and special instructions.
- Advanced controls include paper size, sides (with duplex support), print quality, copies, orientation (conditional for images), borderless toggle, paper source, collation, and reverse order.
- Derives available options from capabilities:
  - Paper sizes and their supported paper types.
  - Per paper type: borderless support, paper sources, print qualities, double-sided capability.
- Default specification values are defined centrally and can be reset for advanced keys.

```mermaid
classDiagram
class SpecFields {
+capabilities : Capabilities | null
+value : PrintSpecification
+onChange(spec) : void
+section : "basic" | "advanced" | "all"
+showOrientation : boolean
}
class DEFAULT_SPEC {
+media_size : string
+media_type : string
+color_mode : string
+sides : string
+print_quality : string
+copies : number
+borderless : boolean
+orientation : string
+source : string
+reverse_order : boolean
+collate : boolean
+free_text_instructions : string
}
SpecFields --> DEFAULT_SPEC : "uses defaults"
```

**Diagram sources**
- [SpecFields.tsx:38-64](file://frontend/src/components/SpecFields.tsx#L38-L64)
- [SpecFields.tsx:120-422](file://frontend/src/components/SpecFields.tsx#L120-L422)

**Section sources**
- [SpecFields.tsx:1-422](file://frontend/src/components/SpecFields.tsx#L1-L422)

### CatalogueOrderFields: Fixed-Price Service Selection
- Renders product selector with price per unit and unit label.
- Displays product description, cover image, and instructions when available.
- Quantity input constrained by product min/max with inline hints.
- Optional notes for the shop.
- Shows loading, error, and retry states for both product list and fixed price quote.
- Integrates QuoteBreakdown to display line items and totals.

**Section sources**
- [CatalogueOrderFields.tsx:1-261](file://frontend/src/components/CatalogueOrderFields.tsx#L1-L261)

### Data Models and Integration Points
- PrintSpecification: captures all print-related choices sent to the backend.
- EstimateResponse and EstimateFile: returned by /orders/estimate/ to provide accurate page counts and metadata for quoting.
- Quote: itemized lines, subtotal, discount, and minimum partial payment used to display live pricing.
- Capabilities: printer capabilities dictating available options in SpecFields.
- api.ts: Axios instance with CSRF token management, access token refresh, and error normalization.

**Section sources**
- [types.ts:53-69](file://frontend/src/lib/types.ts#L53-L69)
- [types.ts:348-358](file://frontend/src/lib/types.ts#L348-L358)
- [types.ts:444-458](file://frontend/src/lib/types.ts#L444-L458)
- [types.ts:586-599](file://frontend/src/lib/types.ts#L586-L599)
- [api.ts:138-252](file://frontend/src/lib/api.ts#L138-L252)

## Dependency Analysis
- NewOrderPage depends on:
  - SpecFields for print specification UI.
  - CatalogueOrderFields for fixed-price product selection.
  - types.ts for shared interfaces.
  - api.ts for authenticated HTTP requests and error handling.
- Backend integration points:
  - /printing/capabilities/ to populate available print options.
  - /orders/estimate/ to compute page counts and analysis for quotes.
  - /orders/quote/ to calculate prices based on spec and files (custom) or product and quantity (catalogue).
  - /orders/ to create orders with uploaded files and metadata.
  - Repricing logic ensures quote consistency and protects paid or locked orders.

```mermaid
graph LR
A["NewOrderPage.tsx"] --> B["SpecFields.tsx"]
A --> C["CatalogueOrderFields.tsx"]
A --> D["types.ts"]
A --> E["api.ts"]
E --> F["backend/orders/views.py"]
F --> G["backend/orders/services/repricing.py"]
```

**Diagram sources**
- [NewOrderPage.tsx:1-1555](file://frontend/src/pages/NewOrderPage.tsx#L1-L1555)
- [SpecFields.tsx:1-422](file://frontend/src/components/SpecFields.tsx#L1-L422)
- [CatalogueOrderFields.tsx:1-261](file://frontend/src/components/CatalogueOrderFields.tsx#L1-L261)
- [types.ts:1-703](file://frontend/src/lib/types.ts#L1-L703)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [views.py:33-69](file://backend/apps/orders/views.py#L33-L69)
- [repricing.py:1-33](file://backend/apps/orders/services/repricing.py#L1-L33)

**Section sources**
- [NewOrderPage.tsx:1-1555](file://frontend/src/pages/NewOrderPage.tsx#L1-L1555)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [views.py:33-69](file://backend/apps/orders/views.py#L33-L69)
- [repricing.py:1-33](file://backend/apps/orders/services/repricing.py#L1-L33)

## Performance Considerations
- Debouncing:
  - Customer search uses a debounce hook to reduce API calls.
  - Promotion inputs are debounced before inclusion in quote requests.
  - Quote input is debounced to avoid hammering /orders/quote/ on every spec change.
- Efficient updates:
  - Only recompute estimate when files change; skip for catalogue mode.
  - Use memoized query keys to prevent unnecessary refetches.
- Memory management:
  - Object URLs for previews are revoked on unmount or dialog close.
  - Beforeunload guard warns users if they have unsaved files.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Upload issues:
  - Unsupported file types show a toast explaining accepted formats.
  - Duplicate files are detected and reported without adding them again.
  - Catalogue mode restricts to one file; extra files trigger an info toast.
- Pricing not updating:
  - Ensure files are uploaded and estimate succeeded; otherwise quote will not run.
  - Check promotion inputs; unsettled promotions block submission until resolved.
- Validation errors:
  - Catalogue requires exactly one file, a selected product, and a valid quantity within min/max.
  - Guest details require name and contact value; email format is validated.
- Submission errors:
  - Normalized API error messages are shown via apiErrorMessage.
  - Upload progress bar indicates ongoing transfer; ensure network connectivity.

**Section sources**
- [NewOrderPage.tsx:559-601](file://frontend/src/pages/NewOrderPage.tsx#L559-L601)
- [NewOrderPage.tsx:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)
- [api.ts:239-252](file://frontend/src/lib/api.ts#L239-L252)

## Conclusion
The NewOrderPage component delivers a robust, user-friendly order creation experience with clear steps, real-time pricing, and strong validation. It integrates seamlessly with backend estimate, quote, and order endpoints while managing complex form state, file uploads, and progress tracking. The design separates concerns across components, making it maintainable and extensible for future enhancements such as additional print options or expanded catalogue features.

[No sources needed since this section summarizes without analyzing specific files]