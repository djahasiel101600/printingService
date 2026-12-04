# Pricing & Quote Calculation

<cite>
**Referenced Files in This Document**
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
- [quotes.ts](file://frontend/src/lib/quotes.ts)
- [api.ts](file://frontend/src/lib/api.ts)
- [QuickPrintPage.tsx](file://frontend/src/pages/QuickPrintPage.tsx)
- [views.py](file://backend/apps/orders/views.py)
- [quotation.py](file://backend/apps/pricing/quotation.py)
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
This document explains the pricing and quote calculation system used by the NewOrderPage component. It covers:
- Page count estimation through `estimateMutation`.
- Real-time price calculation through `quoteQuery` for custom orders.
- Fixed-price quotation through `catalogueQuoteQuery` for catalogue services.
- The debounced quote input mechanism that combines print specifications and uploaded files.
- Promotion code handling and its effect on live quotes.
- The `quotePending` state that controls real-time updates and order submission.
- How file uploads, page analysis, specifications, and promotions combine into a final price.

The goal is to make the end-to-end flow understandable for both developers and non-developers while remaining grounded in the actual implementation.

## Project Structure
The pricing and quoting logic spans the frontend React pages, a small helper module for transforming estimate data into quote inputs, the shared HTTP client, and backend order and pricing endpoints.

```mermaid
graph TB
subgraph "Frontend"
N["NewOrderPage.tsx"]
QP["QuickPrintPage.tsx"]
QL["quotes.ts"]
API["api.ts"]
end
subgraph "Backend"
OV["orders views.py"]
PQ["pricing quotation.py"]
end
N --> API
QP --> API
N --> QL
QL --> API
API --> OV
OV --> PQ
```

**Diagram sources**
- [NewOrderPage.tsx:367-439](file://frontend/src/pages/NewOrderPage.tsx#L367-L439)
- [QuickPrintPage.tsx:134-164](file://frontend/src/pages/QuickPrintPage.tsx#L134-L164)
- [quotes.ts:20-36](file://frontend/src/lib/quotes.ts#L20-L36)
- [api.ts:138-150](file://frontend/src/lib/api.ts#L138-L150)
- [views.py:212-242](file://backend/apps/orders/views.py#L212-L242)
- [quotation.py:138-154](file://backend/apps/pricing/quotation.py#L138-L154)

**Section sources**
- [NewOrderPage.tsx:362-439](file://frontend/src/pages/NewOrderPage.tsx#L362-L439)
- [QuickPrintPage.tsx:134-164](file://frontend/src/pages/QuickPrintPage.tsx#L134-L164)
- [quotes.ts:1-37](file://frontend/src/lib/quotes.ts#L1-L37)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [views.py:212-242](file://backend/apps/orders/views.py#L212-L242)
- [quotation.py:138-154](file://backend/apps/pricing/quotation.py#L138-L154)

## Core Components
- **Estimate mutation**: Calls `/orders/estimate/` with uploaded files to obtain accurate page counts and color analysis.
- **Debounced quote input**: Combines the current print specification with server-side page analysis into a stable object that triggers a quote request.
- **Custom quote query**: Calls `/orders/quote/` with transformed file specs and optional promotion parameters.
- **Catalogue quote query**: Calls `/orders/quote/` with fixed-price service parameters such as product ID and quantity.
- **Promotion handling**: Debounces promotion text and code, includes them in quote requests, and validates that a valid quote exists before allowing submission.
- **Quote pending state**: Tracks whether estimates or quotes are loading so the UI can show progress and disable ordering until prices are ready.

**Section sources**
- [NewOrderPage.tsx:367-439](file://frontend/src/pages/NewOrderPage.tsx#L367-L439)
- [NewOrderPage.tsx:756-761](file://frontend/src/pages/NewOrderPage.tsx#L756-L761)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [quotes.ts:20-36](file://frontend/src/lib/quotes.ts#L20-L36)
- [QuickPrintPage.tsx:134-164](file://frontend/src/pages/QuickPrintPage.tsx#L134-L164)

## Architecture Overview
The pricing flow has two modes:

- **Custom orders**: Upload files → estimate page counts → transform into quote inputs → compute price based on specifications and page analysis.
- **Catalogue orders**: Select product and quantity → call fixed-price quote endpoint → display fixed total.

Promotions can be applied to either mode. The UI disables ordering while any estimate or quote is in flight.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "NewOrderPage"
participant Estimate as "POST /orders/estimate/"
participant Transform as "quoteFilesFromEstimate"
participant Quote as "POST /orders/quote/"
participant Pricing as "Pricing Engine"
User->>Page : "Upload files"
Page->>Estimate : "Send files"
Estimate-->>Page : "Page counts and color analysis"
Page->>Transform : "Combine spec + estimate files"
Transform-->>Page : "QuoteFileInput[]"
Page->>Quote : "Send specs + promotion (optional)"
Quote->>Pricing : "Calculate lines and totals"
Pricing-->>Quote : "Quote with subtotal and discount"
Quote-->>Page : "Live price"
Page-->>User : "Updated estimated total"
```

**Diagram sources**
- [NewOrderPage.tsx:367-439](file://frontend/src/pages/NewOrderPage.tsx#L367-L439)
- [quotes.ts:20-36](file://frontend/src/lib/quotes.ts#L20-L36)
- [views.py:212-242](file://backend/apps/orders/views.py#L212-L242)
- [quotation.py:138-154](file://backend/apps/pricing/quotation.py#L138-L154)

## Detailed Component Analysis

### Estimate Mutation and Page Count Estimation
The estimate mutation sends all uploaded files to `/orders/estimate/`. On success, it stores the response; on error, it clears the estimate so downstream quote logic does not use stale data. A side effect calls the mutation whenever the file list changes for custom orders. Catalogue orders do not rely on page counts.

Key behaviors:
- Uses `FormData` to send multiple files.
- Updates local estimate state on success.
- Clears estimate on failure.
- Skips estimation for catalogue mode or when no files exist.

```mermaid
flowchart TD
Start(["Files changed"]) --> Mode{"Is catalogue mode?"}
Mode --> |Yes| Clear["Clear estimate"]
Mode --> |No| HasFiles{"Any files?"}
HasFiles --> |No| Clear
HasFiles --> |Yes| CallEstimate["POST /orders/estimate/"]
CallEstimate --> Success{"Success?"}
Success --> |Yes| SetEstimate["Set estimate"]
Success --> |No| Clear
SetEstimate --> End(["Ready for quote transformation"])
Clear --> End
```

**Diagram sources**
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)

**Section sources**
- [NewOrderPage.tsx:367-385](file://frontend/src/pages/NewOrderPage.tsx#L367-L385)

### Debounced Quote Input and Quote Transformation
A local `QuoteInput` interface holds the current print specification and the estimate’s file analysis. A side effect builds this object only when an estimate exists and the order is not a catalogue order. It uses a short delay to avoid triggering too many quote requests while the user edits settings.

The transformation helper maps each estimate file into a `QuoteFileInput`, attaching:
- Server-provided page count and color analysis.
- Current specification values such as media size, media type, color mode, quality, sides, and copies.

```mermaid
flowchart TD
SpecChange["Specification or estimate changes"] --> Build["Build QuoteInput { spec, files }"]
Build --> Delay["Debounce 350ms"]
Delay --> Transform["quoteFilesFromEstimate(spec, files)"]
Transform --> QuoteRequest["Trigger quoteQuery if enabled"]
```

**Diagram sources**
- [NewOrderPage.tsx:387-404](file://frontend/src/pages/NewOrderPage.tsx#L387-L404)
- [quotes.ts:20-36](file://frontend/src/lib/quotes.ts#L20-L36)

**Section sources**
- [NewOrderPage.tsx:387-404](file://frontend/src/pages/NewOrderPage.tsx#L387-L404)
- [quotes.ts:1-37](file://frontend/src/lib/quotes.ts#L1-L37)

### Custom Quote Query
For custom orders, `quoteQuery` transforms the estimate into quote inputs and posts them to `/orders/quote/`. It also includes optional promotion fields when present. The query is disabled unless:
- The order is not a catalogue order.
- A valid `quoteInput` exists.
- At least one file is present.

On success, the resulting quote provides line items, subtotal, and optional discount information. On error, the UI shows a fallback message and allows retrying later.

```mermaid
sequenceDiagram
participant Page as "NewOrderPage"
participant Helper as "quotes.ts"
participant API as "api.ts"
participant Backend as "POST /orders/quote/"
Page->>Helper : "quoteFilesFromEstimate(spec, estimate.files)"
Helper-->>Page : "QuoteFileInput[]"
Page->>API : "POST /orders/quote/ { files, promotion?, promotion_code? }"
API->>Backend : "HTTP request"
Backend-->>API : "Quote { lines, subtotal_peso, discount_total_peso }"
API-->>Page : "Quote data"
Page-->>Page : "Update UI and quotePending"
```

**Diagram sources**
- [NewOrderPage.tsx:406-420](file://frontend/src/pages/NewOrderPage.tsx#L406-L420)
- [quotes.ts:20-36](file://frontend/src/lib/quotes.ts#L20-L36)
- [api.ts:138-150](file://frontend/src/lib/api.ts#L138-L150)

**Section sources**
- [NewOrderPage.tsx:406-420](file://frontend/src/pages/NewOrderPage.tsx#L406-L420)

### Catalogue Quote Query for Fixed-Price Services
For catalogue orders, `catalogueQuoteQuery` posts to `/orders/quote/` with `order_mode: "catalogue"`, the selected product ID, and the validated quantity. Optional promotion fields are included when present. The query is enabled only when:
- The order is in catalogue mode.
- A product is selected.
- The quantity is valid.

This path returns a fixed price rather than a per-page calculation.

```mermaid
flowchart TD
SelectProduct["Select catalogue product"] --> ValidateQty["Validate quantity"]
ValidateQty --> Enabled{"Enabled?"}
Enabled --> |Yes| PostQuote["POST /orders/quote/ { order_mode: 'catalogue', product_id, product_quantity, promotion?, promotion_code? }"]
PostQuote --> FixedPrice["Return fixed Quote"]
Enabled --> |No| Wait["Wait for product and quantity"]
```

**Diagram sources**
- [NewOrderPage.tsx:421-438](file://frontend/src/pages/NewOrderPage.tsx#L421-L438)

**Section sources**
- [NewOrderPage.tsx:421-438](file://frontend/src/pages/NewOrderPage.tsx#L421-L438)

### Promotion Code Handling
Promotion inputs are debounced independently. When either the promotion text or code changes, the relevant quote queries re-run with the new promotion parameters. Validation ensures that:
- If a promotion is set, a successful quote must exist before submitting.
- If the active quote query fails, the user is guided to fix the promotion error.

Promotion discounts appear in the summary when the backend returns a positive discount total.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "NewOrderPage"
participant Quote as "quoteQuery or catalogueQuoteQuery"
participant Backend as "POST /orders/quote/"
User->>Page : "Type promotion or code"
Page->>Page : "Debounce inputs"
Page->>Quote : "Re-run with promotion fields"
Quote->>Backend : "Include promotion and promotion_code"
Backend-->>Quote : "Quote with possible discount"
Quote-->>Page : "Updated quote"
Page->>Page : "Enable submit only if quote is valid"
```

**Diagram sources**
- [NewOrderPage.tsx:276-279](file://frontend/src/pages/NewOrderPage.tsx#L276-L279)
- [NewOrderPage.tsx:406-420](file://frontend/src/pages/NewOrderPage.tsx#L406-L420)
- [NewOrderPage.tsx:421-438](file://frontend/src/pages/NewOrderPage.tsx#L421-L438)
- [NewOrderPage.tsx:646-653](file://frontend/src/pages/NewOrderPage.tsx#L646-L653)

**Section sources**
- [NewOrderPage.tsx:276-279](file://frontend/src/pages/NewOrderPage.tsx#L276-L279)
- [NewOrderPage.tsx:406-420](file://frontend/src/pages/NewOrderPage.tsx#L406-L420)
- [NewOrderPage.tsx:421-438](file://frontend/src/pages/NewOrderPage.tsx#L421-L438)
- [NewOrderPage.tsx:646-653](file://frontend/src/pages/NewOrderPage.tsx#L646-L653)

### Quote Pending State Management
`quotePending` reflects whether:
- Promotion inputs are still settling.
- The catalogue quote is fetching.
- The estimate or custom quote is fetching.

While `quotePending` is true, the summary shows a spinner and the submit button remains disabled. Once a valid quote is available, the UI displays the total, line breakdown, and optional minimum partial payment.

```mermaid
stateDiagram-v2
[*] --> Idle
Idle --> Estimating : "Files added"
Estimating --> Quoting : "Estimate succeeds"
Quoting --> Ready : "Quote succeeds"
Quoting --> Error : "Quote fails"
Ready --> Quoting : "Spec or promotion changes"
Error --> Quoting : "Retry"
Ready --> Idle : "Files cleared"
```

**Diagram sources**
- [NewOrderPage.tsx:756-761](file://frontend/src/pages/NewOrderPage.tsx#L756-L761)
- [NewOrderPage.tsx:1367-1432](file://frontend/src/pages/NewOrderPage.tsx#L1367-L1432)

**Section sources**
- [NewOrderPage.tsx:756-761](file://frontend/src/pages/NewOrderPage.tsx#L756-L761)
- [NewOrderPage.tsx:1367-1432](file://frontend/src/pages/NewOrderPage.tsx#L1367-L1432)

### Integration with Pricing Engine API Endpoints
- `/orders/estimate/`: Returns page counts and color analysis used to build accurate quote inputs.
- `/orders/quote/`: Computes line items and totals from file specs and specifications. For catalogue mode, it returns a fixed price based on product and quantity.
- Order creation uses `/orders/` and includes the same promotion fields used during quoting.

The backend order view enforces catalogue constraints, including requiring exactly one source file for catalogue orders and validating product quantities.

```mermaid
graph LR
FE["Frontend"] --> EST["POST /orders/estimate/"]
FE --> QUO["POST /orders/quote/"]
FE --> ORD["POST /orders/"]
QUO --> PRICING["Pricing engine rules"]
ORD --> BACKEND["Orders view"]
```

**Diagram sources**
- [NewOrderPage.tsx:367-439](file://frontend/src/pages/NewOrderPage.tsx#L367-L439)
- [views.py:212-242](file://backend/apps/orders/views.py#L212-L242)
- [quotation.py:138-154](file://backend/apps/pricing/quotation.py#L138-L154)

**Section sources**
- [NewOrderPage.tsx:367-439](file://frontend/src/pages/NewOrderPage.tsx#L367-L439)
- [views.py:212-242](file://backend/apps/orders/views.py#L212-L242)
- [quotation.py:138-154](file://backend/apps/pricing/quotation.py#L138-L154)

### Relationship Between File Uploads, Specifications, and Final Pricing
Final pricing depends on:
- Uploaded files and their server-side page analysis.
- Print specifications such as color mode, media type, quality, sides, and copies.
- Catalogue product selection and quantity for fixed-price services.
- Promotions that reduce the subtotal.

The estimate mutation supplies accurate page counts, which the transformation helper attaches to each file. The quote query then computes per-line amounts and aggregates them into a subtotal. Discounts are shown separately when present.

```mermaid
flowchart TD
Files["Uploaded files"] --> Estimate["Page count estimate"]
Spec["Print specification"] --> Transform["QuoteFileInput[]"]
Estimate --> Transform
Transform --> Quote["Quote calculation"]
Promo["Promotion text/code"] --> Quote
Quote --> Total["Subtotal and discount"]
```

**Diagram sources**
- [NewOrderPage.tsx:367-439](file://frontend/src/pages/NewOrderPage.tsx#L367-L439)
- [quotes.ts:20-36](file://frontend/src/lib/quotes.ts#L20-L36)

**Section sources**
- [NewOrderPage.tsx:367-439](file://frontend/src/pages/NewOrderPage.tsx#L367-L439)
- [quotes.ts:20-36](file://frontend/src/lib/quotes.ts#L20-L36)

## Dependency Analysis
The following diagram shows how components depend on each other during pricing and quoting.

```mermaid
graph TB
N["NewOrderPage.tsx"] --> QL["quotes.ts"]
N --> API["api.ts"]
QP["QuickPrintPage.tsx"] --> API
QL --> API
API --> V["orders views.py"]
V --> P["pricing quotation.py"]
```

**Diagram sources**
- [NewOrderPage.tsx:367-439](file://frontend/src/pages/NewOrderPage.tsx#L367-L439)
- [QuickPrintPage.tsx:134-164](file://frontend/src/pages/QuickPrintPage.tsx#L134-L164)
- [quotes.ts:20-36](file://frontend/src/lib/quotes.ts#L20-L36)
- [api.ts:138-150](file://frontend/src/lib/api.ts#L138-L150)
- [views.py:212-242](file://backend/apps/orders/views.py#L212-L242)
- [quotation.py:138-154](file://backend/apps/pricing/quotation.py#L138-L154)

**Section sources**
- [NewOrderPage.tsx:367-439](file://frontend/src/pages/NewOrderPage.tsx#L367-L439)
- [QuickPrintPage.tsx:134-164](file://frontend/src/pages/QuickPrintPage.tsx#L134-L164)
- [quotes.ts:20-36](file://frontend/src/lib/quotes.ts#L20-L36)
- [api.ts:138-150](file://frontend/src/lib/api.ts#L138-L150)
- [views.py:212-242](file://backend/apps/orders/views.py#L212-L242)
- [quotation.py:138-154](file://backend/apps/pricing/quotation.py#L138-L154)

## Performance Considerations
- Debouncing prevents excessive quote requests while users adjust settings or type promotion codes.
- The estimate mutation runs only for custom orders and only when files change.
- Catalogue quotes skip page counting entirely because they use fixed pricing.
- The UI avoids blocking the user by showing spinners and disabling the submit button while prices are being calculated.
- Large file uploads show upload progress without freezing the form.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and how the system handles them:

- **Failed estimate**: The estimate state is cleared, preventing stale page counts from affecting quotes.
- **Failed custom quote**: The UI shows a fallback message and allows retrying after fixing inputs or promotions.
- **Failed catalogue quote**: The service card exposes a retry action and the validation message guides the user to reload the fixed price.
- **Promotion errors**: Validation blocks submission until a successful quote is available with the applied promotion.
- **Network or authentication errors**: The shared API client normalizes messages and refreshes tokens when needed.

Recommended steps:
- Verify that at least one file is uploaded for custom orders.
- Ensure the catalogue product and quantity are valid.
- Re-enter or clear promotion text/code if the quote fails.
- Retry the quote using the provided actions in the UI.

**Section sources**
- [NewOrderPage.tsx:374-376](file://frontend/src/pages/NewOrderPage.tsx#L374-L376)
- [NewOrderPage.tsx:638-653](file://frontend/src/pages/NewOrderPage.tsx#L638-L653)
- [NewOrderPage.tsx:1417-1432](file://frontend/src/pages/NewOrderPage.tsx#L1417-L1432)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)

## Conclusion
The NewOrderPage pricing system combines accurate page estimation, flexible print specifications, and optional promotions to deliver real-time quotes. Custom orders use server-side page analysis to compute per-line costs, while catalogue orders use fixed pricing based on product and quantity. The debounced quote input mechanism reduces network load, and the `quotePending` state ensures users never submit before a valid price is available. Robust error handling and clear UI feedback help users recover from failures without losing their work.

[No sources needed since this section summarizes without analyzing specific files]