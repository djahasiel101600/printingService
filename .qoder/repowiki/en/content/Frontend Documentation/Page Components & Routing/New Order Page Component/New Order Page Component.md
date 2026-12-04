# New Order Page Component

<cite>
**Referenced Files in This Document**
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
- [SpecFields.tsx](file://frontend/src/components/SpecFields.tsx)
- [CatalogueOrderFields.tsx](file://frontend/src/components/CatalogueOrderFields.tsx)
- [types.ts](file://frontend/src/lib/types.ts)
- [api.ts](file://frontend/src/lib/api.ts)
- [criteria.ts](file://frontend/src/lib/criteria.ts)
- [views.py](file://backend/apps/orders/views.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
- [criteria.py](file://backend/apps/common/criteria.py)
- [index.css](file://frontend/src/index.css)
- [tailwind.config.js](file://frontend/tailwind.config.js)
</cite>

## Update Summary
**Changes Made**
- Updated styling section to document new brand color system and visual language
- Added information about brand gradients, wash effects, and shadow systems
- Enhanced component styling documentation to reflect new visual consistency
- Maintained all existing functionality documentation for file upload, print specifications, pricing calculation, guest/customer management, and order submission workflows

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Criteria Validation System](#criteria-validation-system)
7. [Styling and Brand Integration](#styling-and-brand-integration)
8. [Dependency Analysis](#dependency-analysis)
9. [Performance Considerations](#performance-considerations)
10. [Troubleshooting Guide](#troubleshooting-guide)
11. [Conclusion](#conclusion)

## Introduction
The NewOrderPage component implements the complete order creation workflow for a printing service. It supports two modes:
- Custom print: users upload files, configure print specifications (color mode, paper type, size, quality, copies, orientation), and receive a live estimated price before submitting.
- Catalogue service: users choose a fixed-price product, set quantity, upload one source file, add optional notes, and submit with a confirmed fixed total.

The page provides drag-and-drop file uploads, real-time pricing through backend estimate and quote endpoints, comprehensive validation including client-side criteria checks, guest or admin customer selection, progress tracking during submission, and navigation to the order confirmation flow after successful creation.

**Updated** The component now features an enhanced visual design with new brand colors, gradient effects, and consistent styling throughout the interface while maintaining all existing functionality.

## Project Structure
The feature is implemented primarily in the frontend React application with supporting types and API utilities, and integrates with backend order, pricing, catalogue services, and the shared criteria validation engine.

```mermaid
graph TB
subgraph "Frontend"
NOP["NewOrderPage.tsx"]
SF["SpecFields.tsx"]
COF["CatalogueOrderFields.tsx"]
CRIT["criteria.ts"]
TYPES["types.ts"]
API["api.ts"]
CSS["index.css"]
TW["tailwind.config.js"]
end
subgraph "Backend"
VIEWS["orders/views.py"]
REPRICING["orders/services/repricing.py"]
CRITPY["common/criteria.py"]
end
NOP --> SF
NOP --> COF
NOP --> CRIT
NOP --> TYPES
NOP --> API
NOP --> CSS
NOP --> TW
API --> VIEWS
VIEWS --> REPRICING
CRITPY --> VIEWS
```

**Diagram sources**
- [NewOrderPage.tsx:1-1619](file://frontend/src/pages/NewOrderPage.tsx#L1-L1619)
- [SpecFields.tsx:1-422](file://frontend/src/components/SpecFields.tsx#L1-L422)
- [CatalogueOrderFields.tsx:1-303](file://frontend/src/components/CatalogueOrderFields.tsx#L1-L303)
- [criteria.ts:1-293](file://frontend/src/lib/criteria.ts#L1-L293)
- [types.ts:1-757](file://frontend/src/lib/types.ts#L1-L757)
- [api.ts:1-269](file://frontend/src/lib/api.ts#L1-L269)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [views.py:33-69](file://backend/apps/orders/views.py#L33-L69)
- [repricing.py:1-33](file://backend/apps/orders/services/repricing.py#L1-L33)
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)

**Section sources**
- [NewOrderPage.tsx:1-1619](file://frontend/src/pages/NewOrderPage.tsx#L1-L1619)
- [SpecFields.tsx:1-422](file://frontend/src/components/SpecFields.tsx#L1-L422)
- [CatalogueOrderFields.tsx:1-303](file://frontend/src/components/CatalogueOrderFields.tsx#L1-L303)
- [criteria.ts:1-293](file://frontend/src/lib/criteria.ts#L1-L293)
- [types.ts:1-757](file://frontend/src/lib/types.ts#L1-L757)
- [api.ts:1-269](file://frontend/src/lib/api.ts#L1-L269)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [views.py:33-69](file://backend/apps/orders/views.py#L33-L69)
- [repricing.py:1-33](file://backend/apps/orders/services/repricing.py#L1-L33)
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)

## Core Components
- NewOrderPage: orchestrates multi-step form state, file handling, print specification configuration, quotation, validation including criteria checks, submission, and post-submission navigation.
- SpecFields: renders color mode, paper type, special instructions, and advanced settings (size, sides, quality, copies, orientation, borderless, paper source, collation, reverse order).
- CatalogueOrderFields: renders fixed-price product selection, quantity input, shop notes, and fixed price breakdown with criteria validation support.
- Criteria Engine: provides client-side validation mirroring backend criteria logic with real-time feedback and dimension measurement for image resolution checks.
- Types: defines shared data models such as PrintSpecification, Quote, EstimateResponse, Capabilities, Order, and ValidationCriterion.
- API: Axios client with CSRF handling, token refresh, error formatting, and criteria failure extraction used by the page for all backend calls.

Key responsibilities:
- File upload handling with drag-and-drop, extension filtering, duplicate detection, and local preview for supported formats.
- Real-time price calculation via /orders/estimate/ and /orders/quote/, debounced to avoid excessive requests.
- Comprehensive validation for files, product selection, quantity ranges, promotion status, guest details, and criteria compliance.
- Submission with FormData including files, spec, promotions, attribution, and guest/customer fields; upload progress tracking; success navigation to order detail.

**Section sources**
- [NewOrderPage.tsx:273-1619](file://frontend/src/pages/NewOrderPage.tsx#L273-L1619)
- [SpecFields.tsx:24-422](file://frontend/src/components/SpecFields.tsx#L24-L422)
- [CatalogueOrderFields.tsx:29-303](file://frontend/src/components/CatalogueOrderFields.tsx#L29-L303)
- [criteria.ts:1-293](file://frontend/src/lib/criteria.ts#L1-L293)
- [types.ts:53-69](file://frontend/src/lib/types.ts#L53-L69)
- [types.ts:348-358](file://frontend/src/lib/types.ts#L348-L358)
- [types.ts:586-599](file://frontend/src/lib/types.ts#L586-L599)
- [api.ts:138-269](file://frontend/src/lib/api.ts#L138-L269)

## Architecture Overview
The page coordinates user interactions with three main flows:
- Estimate and quote pipeline for custom orders with integrated criteria validation.
- Fixed-price quote pipeline for catalogue orders with real-time criteria checking.
- Order submission with upload progress, criteria enforcement, and redirection to order confirmation.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "NewOrderPage"
participant Crit as "Criteria Engine"
participant Est as "POST /orders/estimate/"
participant Q as "POST /orders/quote/"
participant Sub as "POST /orders/"
participant Nav as "Router"
User->>Page : Upload files / change specs
Page->>Crit : checkCriteria(rules, files)
Crit-->>Page : {failures, pending}
Page->>Est : Send files for page count
Est-->>Page : EstimateResponse {files,total_pages}
Page->>Q : Send spec + estimate files (+promotion if any)
Q-->>Page : Quote {lines,subtotal_peso,criteria}
User->>Page : Submit order
Page->>Sub : FormData(files,spec,promotion,attribution,guest/customer)
Sub-->>Page : {order,quote} or criteria_not_met
Page->>Nav : Navigate to order detail
```

**Diagram sources**
- [NewOrderPage.tsx:362-439](file://frontend/src/pages/NewOrderPage.tsx#L362-L439)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [criteria.ts:241-292](file://frontend/src/lib/criteria.ts#L241-L292)

## Detailed Component Analysis

### NewOrderPage: Multi-step Form and Workflow
- Mode selection: toggles between custom and catalogue via URL search params; resets errors and enforces single-file rule for catalogue.
- File upload:
  - Drag-and-drop zone with visual feedback using brand gradient styling.
  - Accepts PDF, JPG, PNG, WEBP, DOCX, XLSX, PPTX, TXT, MD, CSV.
  - Filters duplicates using name:size:lastModified key.
  - For catalogue, only one file is allowed; extra files are ignored with an info toast.
  - Local preview for printable images/PDFs via object URLs; revokes on unmount or close.
  - Triggers async image dimension measurement for min_resolution criteria checks.
- Print specifications:
  - Basic fields: color mode, paper type, special instructions.
  - Advanced fields: media size, sides, print quality, copies, orientation (for images), borderless, paper source, collate, reverse order.
  - Uses capabilities endpoint to populate available sizes, types, qualities, and duplex support.
- Live pricing:
  - Custom orders call /orders/estimate/ when files change, then debounce spec changes and call /orders/quote/.
  - Catalogue orders call /orders/quote/ with order_mode=catalogue, product_id, and product_quantity.
  - Promotion inputs are debounced and included in quote requests.
- **Enhanced Validation**:
  - Catalogue: exactly one file, valid product selected, quantity within min/max, quote loaded without error, and criteria compliance checked.
  - Custom: at least one file; promotion must be settled if provided.
  - Guest details: name and contact value required; email format validated.
  - **Client-side criteria validation** using merged rules from quote response or product validation_criteria.
  - **Real-time feedback** showing validation hints when files don't meet requirements.
- Submission:
  - Builds FormData with files, spec (or catalogue-only instructions), promotions, attribution, and guest/customer fields.
  - Tracks upload progress via onUploadProgress and shows percentage bar.
  - On success, navigates to order detail; for guests, persists order reference locally.
  - On error, displays normalized API error message or structured criteria failures.

```mermaid
flowchart TD
Start(["Form Entry"]) --> Mode{"Custom or Catalogue?"}
Mode --> |Custom| UploadFiles["Upload files"]
Mode --> |Catalogue| SelectProduct["Select product + quantity"]
UploadFiles --> Estimate["POST /orders/estimate/"]
Estimate --> Quote["POST /orders/quote/ (debounced)"]
SelectProduct --> CatalogueQuote["POST /orders/quote/ (catalogue)"]
Quote --> Validate["Validate fields + criteria"]
CatalogueQuote --> Validate
Validate --> |Invalid| ShowErrors["Show field errors + criteria hints"]
Validate --> |Valid| Submit["POST /orders/ with FormData"]
Submit --> Progress["Track upload %"]
Progress --> Success{"Success?"}
Success --> |Yes| Navigate["Navigate to order detail"]
Success --> |No| ErrorToast["Show API error or criteria failures"]
```

**Diagram sources**
- [NewOrderPage.tsx:362-439](file://frontend/src/pages/NewOrderPage.tsx#L362-L439)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [NewOrderPage.tsx:559-601](file://frontend/src/pages/NewOrderPage.tsx#L559-L601)
- [NewOrderPage.tsx:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)
- [NewOrderPage.tsx:640-706](file://frontend/src/pages/NewOrderPage.tsx#L640-L706)

**Section sources**
- [NewOrderPage.tsx:273-1619](file://frontend/src/pages/NewOrderPage.tsx#L273-L1619)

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
- **Enhanced** with criteria validation error display and integration with the parent component's criteria checking.

**Section sources**
- [CatalogueOrderFields.tsx:1-303](file://frontend/src/components/CatalogueOrderFields.tsx#L1-L303)

### Data Models and Integration Points
- PrintSpecification: captures all print-related choices sent to the backend.
- EstimateResponse and EstimateFile: returned by /orders/estimate/ to provide accurate page counts and metadata for quoting.
- Quote: itemized lines, subtotal, discount, minimum partial payment, and **merged criteria rules** used to display live pricing and validation hints.
- Capabilities: printer capabilities dictating available options in SpecFields.
- ValidationCriterion: typed rules defining file requirements, resolution constraints, and field validations.
- CriterionFailure: structured error information from backend criteria validation.
- api.ts: Axios instance with CSRF token management, access token refresh, error normalization, and **criteria failure extraction**.

**Section sources**
- [types.ts:53-69](file://frontend/src/lib/types.ts#L53-L69)
- [types.ts:348-358](file://frontend/src/lib/types.ts#L348-L358)
- [types.ts:444-458](file://frontend/src/lib/types.ts#L444-L458)
- [types.ts:586-599](file://frontend/src/lib/types.ts#L586-L599)
- [types.ts:202-224](file://frontend/src/lib/types.ts#L202-L224)
- [api.ts:138-269](file://frontend/src/lib/api.ts#L138-L269)

## Criteria Validation System

### Client-Side Validation Engine
The criteria validation system provides real-time feedback by mirroring backend validation logic on the client side. This ensures users receive immediate guidance about file requirements before attempting submission.

**Key Features:**
- **Rule Merging**: Combines product and promotion criteria using strictest-wins logic
- **Image Dimension Measurement**: Async measurement of image dimensions for resolution checks
- **Human-Readable Hints**: Generates user-friendly messages for each validation rule
- **Pending State Handling**: Distinguishes between definite failures and pending dimension measurements

```mermaid
flowchart TD
A["Upload Files"] --> B["Measure Image Dimensions"]
B --> C["Check Criteria Rules"]
C --> D{"Failures Found?"}
D --> |Yes| E["Display Validation Hints"]
D --> |No| F["Allow Submission"]
E --> G["Block Submit Until Fixed"]
F --> H["Proceed to Quote"]
```

**Diagram sources**
- [criteria.ts:187-292](file://frontend/src/lib/criteria.ts#L187-L292)
- [NewOrderPage.tsx:675-680](file://frontend/src/pages/NewOrderPage.tsx#L675-L680)

### Integration with Quote Response
The system integrates seamlessly with the quote response, which includes merged criteria rules from both product and promotion sources. This allows for real-time validation as users interact with the form.

**Validation Flow:**
1. Product selection triggers criteria rule retrieval
2. Quote response includes merged criteria rules
3. Client-side validation runs against uploaded files
4. Validation hints are displayed immediately
5. Submission is blocked until all criteria are met

**Section sources**
- [criteria.ts:1-293](file://frontend/src/lib/criteria.ts#L1-L293)
- [NewOrderPage.tsx:640-706](file://frontend/src/pages/NewOrderPage.tsx#L640-L706)
- [NewOrderPage.tsx:971-980](file://frontend/src/pages/NewOrderPage.tsx#L971-L980)

### Backend Integration
The backend criteria engine provides server-side validation that mirrors the client-side logic, ensuring consistent validation across the entire application.

**Backend Features:**
- **Schema Validation**: Validates criterion definitions at save time
- **Rule Evaluation**: Evaluates criteria against uploads and field values
- **Structured Failures**: Returns detailed failure information with human-readable hints
- **Dimension Decoding**: Lazily decodes image dimensions only when needed

**Section sources**
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)
- [api.ts:258-268](file://frontend/src/lib/api.ts#L258-L268)

## Styling and Brand Integration

### Brand Color System
The NewOrderPage component now utilizes a comprehensive brand color system that establishes visual consistency across the entire application. The color palette is centered around royal blue as the primary action color, gold as the highlight accent, and navy ink on a pale blue background.

**Core Brand Colors:**
- **Primary**: Royal blue (#2563EB equivalent) used for main actions and interactive elements
- **Gold**: Highlight color (#F59E0B equivalent) for accents and premium features
- **Background**: Pale blue (#F0F4F8 equivalent) providing subtle contrast
- **Foreground**: Navy ink (#1E293B equivalent) for text and content

### Visual Design Elements

#### Brand Gradients
The component uses brand gradients for headers, step indicators, and promotional sections:
- **Gradient Bands**: Linear gradients transitioning from deep brand blue to bright brand blue
- **Step Indicators**: Circular badges with brand gradient backgrounds for numbered steps
- **Header Gradients**: Card headers use brand gradients for visual hierarchy

#### Wash Effects
Light brand washes create subtle depth and separation:
- **Panel Washes**: Light blue-tinted backgrounds for informational panels
- **Card Accents**: Subtle gradient overlays for emphasis areas
- **Interactive States**: Hover and focus states use brand washes for consistency

#### Shadow System
Blue-tinted shadows replace neutral grays for brand consistency:
- **Card Shadows**: Blue-tinted elevation shadows for card components
- **Brand Shadows**: Deeper blue shadows for prominent elements
- **Layered Depth**: Multiple shadow levels for complex layouts

### Component Styling Updates

#### Upload Zone Styling
The file upload area now features:
- **Brand Border**: Primary color borders with dashed patterns
- **Hover States**: Brand wash backgrounds on hover
- **Drag States**: Enhanced visual feedback with brand gradient highlights
- **Error States**: Destructive color borders with appropriate spacing

#### Card and Section Styling
All cards and sections follow consistent branding:
- **Consistent Spacing**: Uniform padding and margins across components
- **Border Radius**: Consistent rounded corners using brand radius tokens
- **Typography**: Unified font weights and sizes following brand guidelines
- **Color Usage**: Semantic color usage for status and feedback

#### Interactive Element Styling
Buttons and interactive elements maintain brand consistency:
- **Primary Buttons**: Gold variant for main actions
- **Secondary Buttons**: Outline variants with brand colors
- **Focus States**: Ring styles using brand ring colors
- **Disabled States**: Appropriate opacity and cursor styling

**Section sources**
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [NewOrderPage.tsx:130-144](file://frontend/src/pages/NewOrderPage.tsx#L130-L144)
- [NewOrderPage.tsx:928-935](file://frontend/src/pages/NewOrderPage.tsx#L928-L935)
- [NewOrderPage.tsx:1394-1397](file://frontend/src/pages/NewOrderPage.tsx#L1394-L1397)

## Dependency Analysis
- NewOrderPage depends on:
  - SpecFields for print specification UI.
  - CatalogueOrderFields for fixed-price product selection.
  - Criteria engine for client-side validation.
  - types.ts for shared interfaces.
  - api.ts for authenticated HTTP requests, error handling, and criteria failure extraction.
  - index.css for brand styling and visual language.
  - tailwind.config.js for brand color tokens and component styling.
- Backend integration points:
  - /printing/capabilities/ to populate available print options.
  - /orders/estimate/ to compute page counts and analysis for quotes.
  - /orders/quote/ to calculate prices based on spec and files (custom) or product and quantity (catalogue), returning merged criteria rules.
  - /orders/ to create orders with uploaded files and metadata, enforcing criteria validation.
  - Repricing logic ensures quote consistency and protects paid or locked orders.
  - Shared criteria engine provides consistent validation across catalogue and promotion systems.

```mermaid
graph LR
A["NewOrderPage.tsx"] --> B["SpecFields.tsx"]
A --> C["CatalogueOrderFields.tsx"]
A --> D["criteria.ts"]
A --> E["types.ts"]
A --> F["api.ts"]
A --> G["index.css"]
A --> H["tailwind.config.js"]
F --> I["backend/orders/views.py"]
I --> J["backend/orders/services/repricing.py"]
I --> K["backend/common/criteria.py"]
D --> L["Client-side criteria validation"]
K --> M["Server-side criteria validation"]
```

**Diagram sources**
- [NewOrderPage.tsx:1-1619](file://frontend/src/pages/NewOrderPage.tsx#L1-L1619)
- [SpecFields.tsx:1-422](file://frontend/src/components/SpecFields.tsx#L1-L422)
- [CatalogueOrderFields.tsx:1-303](file://frontend/src/components/CatalogueOrderFields.tsx#L1-L303)
- [criteria.ts:1-293](file://frontend/src/lib/criteria.ts#L1-L293)
- [types.ts:1-757](file://frontend/src/lib/types.ts#L1-L757)
- [api.ts:1-269](file://frontend/src/lib/api.ts#L1-L269)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [views.py:33-69](file://backend/apps/orders/views.py#L33-L69)
- [repricing.py:1-33](file://backend/apps/orders/services/repricing.py#L1-L33)
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)

**Section sources**
- [NewOrderPage.tsx:1-1619](file://frontend/src/pages/NewOrderPage.tsx#L1-L1619)
- [api.ts:1-269](file://frontend/src/lib/api.ts#L1-L269)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [views.py:33-69](file://backend/apps/orders/views.py#L33-L69)
- [repricing.py:1-33](file://backend/apps/orders/services/repricing.py#L1-L33)
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)

## Performance Considerations
- Debouncing:
  - Customer search uses a debounce hook to reduce API calls.
  - Promotion inputs are debounced before inclusion in quote requests.
  - Quote input is debounced to avoid hammering /orders/quote/ on every spec change.
- Efficient updates:
  - Only recompute estimate when files change; skip for catalogue mode.
  - Use memoized query keys to prevent unnecessary refetches.
  - **Lazy dimension measurement** for image resolution checks to avoid blocking initial validation.
- Memory management:
  - Object URLs for previews are revoked on unmount or dialog close.
  - Beforeunload guard warns users if they have unsaved files.
  - **WeakMap storage** for image dimensions to allow garbage collection.
- **Criteria validation optimization**:
  - Client-side validation runs asynchronously to avoid blocking UI.
  - Pending dimension measurements don't block submission but provide early warnings.
  - Rule merging is cached to avoid recomputation on every change.
- **Styling performance**:
  - CSS custom properties enable efficient theme switching.
  - Tailwind classes minimize runtime style computation.
  - Brand gradients use optimized CSS transforms.

## Troubleshooting Guide
- Upload issues:
  - Unsupported file types show a toast explaining accepted formats.
  - Duplicate files are detected and reported without adding them again.
  - Catalogue mode restricts to one file; extra files trigger an info toast.
- Pricing not updating:
  - Ensure files are uploaded and estimate succeeded; otherwise quote will not run.
  - Check promotion inputs; unsettled promotions block submission until resolved.
- **Criteria validation issues**:
  - Validation hints appear when files don't meet product requirements.
  - Image resolution checks may show pending status while dimensions are being measured.
  - Backend criteria failures are displayed with specific hints for each violated rule.
  - **Client-side validation blocks submission** until all criteria are satisfied.
- Validation errors:
  - Catalogue requires exactly one file, a selected product, and a valid quantity within min/max.
  - Guest details require name and contact value; email format is validated.
  - **Criteria validation errors** provide specific guidance on how to fix file requirements.
- Submission errors:
  - Normalized API error messages are shown via apiErrorMessage.
  - **Structured criteria failures** are extracted and displayed with individual hints.
  - Upload progress bar indicates ongoing transfer; ensure network connectivity.
- **Styling issues**:
  - Brand colors should remain consistent across all components.
  - Gradient effects may vary slightly between browsers but maintain visual intent.
  - Responsive breakpoints ensure proper layout on all screen sizes.

**Section sources**
- [NewOrderPage.tsx:559-601](file://frontend/src/pages/NewOrderPage.tsx#L559-L601)
- [NewOrderPage.tsx:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)
- [NewOrderPage.tsx:640-706](file://frontend/src/pages/NewOrderPage.tsx#L640-L706)
- [NewOrderPage.tsx:971-980](file://frontend/src/pages/NewOrderPage.tsx#L971-L980)
- [api.ts:239-269](file://frontend/src/lib/api.ts#L239-L269)
- [criteria.ts:241-292](file://frontend/src/lib/criteria.ts#L241-L292)

## Conclusion
The NewOrderPage component delivers a robust, user-friendly order creation experience with clear steps, real-time pricing, comprehensive validation including criteria checks, and strong error handling. It integrates seamlessly with backend estimate, quote, and order endpoints while managing complex form state, file uploads, progress tracking, and real-time criteria validation. The design separates concerns across components, making it maintainable and extensible for future enhancements such as additional print options or expanded catalogue features.

**Updated** The enhanced visual design with new brand colors, gradient effects, and consistent styling creates a cohesive user experience while maintaining all existing functionality. The brand integration ensures visual consistency across the application and provides a professional, modern interface that aligns with the printing service's identity.