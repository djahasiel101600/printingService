# Pricing API

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/pricing/views.py)
- [serializers.py](file://backend/apps/pricing/serializers.py)
- [models.py](file://backend/apps/pricing/models.py)
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [urls.py](file://backend/apps/pricing/urls.py)
- [tests.py](file://backend/apps/pricing/tests.py)
- [services.py](file://backend/apps/catalogue/services.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
- [views.py](file://backend/apps/orders/views.py)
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
This document provides comprehensive API documentation for the pricing calculation subsystem. It covers:
- Price estimation endpoints (page count and color analysis, live quotation preview).
- Quotation generation logic and rule-based calculations.
- Color analysis results integration.
- Discount calculations via global pricing knobs.
- Request/response schemas for price calculations and parameter validation for print specifications.
- Integration with catalogue products.

The pricing engine computes per-side prices using configurable rules and shop-wide settings, returning an itemised quote breakdown suitable for display and downstream order processing.

## Project Structure
The pricing feature is implemented as a Django app under backend/apps/pricing with supporting integrations in orders and catalogue apps.

```mermaid
graph TB
subgraph "Pricing App"
V["views.py<br/>PriceRuleViewSet, PricingSettingsView"]
S["serializers.py<br/>PriceRuleSerializer"]
M["models.py<br/>PriceRule, PricingSettings"]
Q["quotation.py<br/>compute_quote, find_rule"]
U["urls.py<br/>router + settings route"]
end
subgraph "Orders App"
OV["apps/orders/views.py<br/>QuoteView, OrderEstimateView"]
OR["apps/orders/services/repricing.py<br/>_calculate_quote, reprice_order"]
end
subgraph "Catalogue App"
CS["apps/catalogue/services.py<br/>quote_active_product"]
end
OV --> Q
OR --> Q
CS --> Q
V --> M
V --> S
U --> V
```

**Diagram sources**
- [views.py:33-185](file://backend/apps/pricing/views.py#L33-L185)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:48-166](file://backend/apps/pricing/quotation.py#L48-L166)
- [urls.py:1-15](file://backend/apps/pricing/urls.py#L1-L15)
- [views.py:449-567](file://backend/apps/orders/views.py#L449-L567)
- [repricing.py:140-221](file://backend/apps/orders/services/repricing.py#L140-L221)
- [services.py:19-57](file://backend/apps/catalogue/services.py#L19-L57)

**Section sources**
- [views.py:33-185](file://backend/apps/pricing/views.py#L33-L185)
- [urls.py:1-15](file://backend/apps/pricing/urls.py#L1-L15)

## Core Components
- PriceRule: Stores per-side price in centavos keyed by media_size, media_type, color_mode, print_quality with wildcard support ("any") and effective_date ordering.
- PricingSettings: Singleton row holding duplex discount factor, minimum partial percent, and fallback price per side.
- PriceRuleViewSet: Admin-only CRUD for price rules with validation against Epson codes and uniqueness constraints.
- PricingSettingsView: Public GET / admin-only PUT for global pricing knobs.
- Quotation Engine: compute_quote() resolves rules, expands auto color modes, applies double-sided discounts, and returns a structured Quote with lines and subtotal.
- Orders Integration: QuoteView and OrderEstimateView expose public endpoints for live quotes and page-count estimates; repricing recalculates order quotes safely.
- Catalogue Integration: product_quote builds catalogue lines that integrate into the same Quote structure.

**Section sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [views.py:33-185](file://backend/apps/pricing/views.py#L33-L185)
- [quotation.py:48-166](file://backend/apps/pricing/quotation.py#L48-L166)
- [views.py:449-567](file://backend/apps/orders/views.py#L449-L567)
- [repricing.py:140-221](file://backend/apps/orders/services/repricing.py#L140-L221)
- [services.py:19-57](file://backend/apps/catalogue/services.py#L19-L57)

## Architecture Overview
The pricing architecture separates configuration (rules and settings), computation (quotation engine), and exposure (APIs).

```mermaid
sequenceDiagram
participant Client as "Client"
participant Orders as "orders.views.QuoteView"
participant Est as "orders.views.OrderEstimateView"
participant Engine as "pricing.quotation.compute_quote"
participant Rules as "pricing.models.PriceRule"
participant Settings as "pricing.models.PricingSettings"
participant Catalogue as "catalogue.services.quote_active_product"
Client->>Est : POST /api/estimate (files)
Est-->>Client : { files : [...], total_pages }
Client->>Orders : POST /api/quote (custom or catalogue)
alt order_mode = catalogue
Orders->>Catalogue : quote_active_product(product_id, quantity)
Catalogue-->>Orders : Quote(catalogue line)
else order_mode = custom
Orders->>Engine : compute_quote(specs)
Engine->>Rules : find_rule(...)
Rules-->>Engine : PriceRule or None
Engine->>Settings : get_solo()
Settings-->>Engine : PricingSettings
Engine-->>Orders : Quote(lines, subtotal)
end
Orders-->>Client : { lines : [...], subtotal, subtotal_peso }
```

**Diagram sources**
- [views.py:449-567](file://backend/apps/orders/views.py#L449-L567)
- [quotation.py:48-166](file://backend/apps/pricing/quotation.py#L48-L166)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [services.py:19-57](file://backend/apps/catalogue/services.py#L19-L57)

## Detailed Component Analysis

### Endpoints

#### Estimate Page Counts and Color Analysis
- Endpoint: POST /api/estimate
- Purpose: Count pages and analyze colors without creating an order.
- Input: multipart/form-data with one or more files.
- Output: Array of file estimates including name, file_type, page_count, size, color_analysis, print_ready, plus total_pages.
- Validation: Enforces upload limits and supported types; rate-limited to prevent abuse.

Request schema (multipart):
- files: array of binary files.

Response schema:
- files: array of objects with fields:
  - name: string
  - file_type: string
  - page_count: integer
  - size: integer
  - color_analysis: object (per-page mode hints)
  - print_ready: boolean
- total_pages: integer

Error responses:
- 400: Missing files, unsupported type, payload too large, or file parsing error.

**Section sources**
- [views.py:503-567](file://backend/apps/orders/views.py#L503-L567)

#### Live Quotation Preview
- Endpoint: POST /api/quote
- Purpose: Compute a live quote without creating an order. Supports both custom print specs and catalogue products.
- Input: JSON body with order_mode and either custom spec fields or catalogue product fields.
- Output: Quote with lines and subtotal, plus optional promotion evaluation.

Request schema (JSON):
- order_mode: "custom" | "catalogue"
- For custom:
  - page_count: integer
  - copies: integer (1..99)
  - media_size: string (Epson code or "any")
  - media_type: string (Epson code or "any")
  - color_mode: "color" | "mono" | "auto"
  - print_quality: string (Epson code or "any")
  - sides: "none" | "long" | "short"
  - label: string (optional)
  - files: array of spec objects (optional override)
- For catalogue:
  - product_id: integer
  - product_quantity: integer

Response schema:
- lines: array of line objects with fields:
  - label: string
  - pages: integer | null
  - copies: integer | null
  - color_mode: "color" | "mono"
  - unit_price: integer (centavos)
  - unit_price_peso: float
  - sides: integer | null
  - amount: integer (centavos)
  - amount_peso: float
  - kind: "custom" | "catalogue"
  - quantity: integer | null
  - unit_label: string | null
  - product_id: integer | null
- subtotal: integer (centavos)
- subtotal_peso: float

Promotions:
- If provided, promotion evaluation may be included in the response.

Error responses:
- 400: Invalid request payload or invalid order_mode.
- 409: Promotion conflict.

**Section sources**
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)

#### Global Pricing Settings
- Endpoint: GET /api/pricing/settings/
- Purpose: Read shop-wide pricing knobs.
- Response fields:
  - duplex_discount_factor: float (0.0–1.0)
  - min_partial_percent: integer (0–100)
  - fallback_price_per_side: integer (centavos)
  - fallback_price_per_side_peso: float
  - updated_at: datetime

- Endpoint: PUT /api/pricing/settings/
- Purpose: Update pricing knobs (admin only).
- Allowed fields:
  - duplex_discount_factor: float between 0.0 and 1.0
  - min_partial_percent: integer between 0 and 100
  - fallback_price_per_side: integer ≥ 1 (centavos)
- Response: Updated settings payload.

Validation errors return field-level messages and 400 status.

**Section sources**
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)

#### Price Rule Management (Admin)
- Endpoint: /api/admin/pricing-rules/
- Purpose: Create, list, update, delete price rules.
- Permissions: Authenticated shop admin required.
- Fields:
  - id: integer
  - media_size: string (Epson code or "any")
  - media_type: string (Epson code or "any")
  - color_mode: "color" | "mono" | "any"
  - print_quality: string (Epson code or "any")
  - price_per_page: integer (centavos)
  - price_per_page_peso: float (read-only)
  - effective_date: date
  - is_active: boolean

Validation:
- price_per_page must be at least 1 centavo.
- Each field must be a known Epson code or "any".
- Unique constraint on (media_size, media_type, color_mode, print_quality).

**Section sources**
- [views.py:33-96](file://backend/apps/pricing/views.py#L33-L96)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)

### Pricing Engine Logic

#### Rule Matching and Wildcards
- find_rule() matches active PriceRule rows where each field equals the requested value or "any".
- Specificity scoring counts exact matches across fields; ties broken by most recent effective_date and then id.
- If no rule matches, PricingSettings.fallback_price_per_side is used.

```mermaid
flowchart TD
Start(["find_rule(media_size, media_type, color_mode, print_quality)"]) --> Filter["Filter active rules matching exact or 'any' per field"]
Filter --> Score["Annotate specificity score (exact match = 1, else 0)"]
Score --> Sort["Order by -specificity, -effective_date, id"]
Sort --> Pick{"First rule exists?"}
Pick --> |Yes| ReturnRule["Return PriceRule"]
Pick --> |No| ReturnNone["Return None"]
```

**Diagram sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)

#### Quote Computation
- compute_quote() processes each spec:
  - Normalizes page_count (min 1) and copies (1..99).
  - Expands color_mode "auto" into mono/color groups based on page_modes or color_analysis.
  - Resolves unit price via find_rule(); applies double-sided discount when sides is long/short.
  - Computes sides = pages * copies and amount = sides * unit_price.
  - Aggregates lines and subtotal.

```mermaid
flowchart TD
Start(["compute_quote(specs)"]) --> Loop["For each spec"]
Loop --> Normalize["Normalize page_count, copies, media fields, sides"]
Normalize --> AutoCheck{"color_mode == 'auto'?"}
AutoCheck --> |Yes| Expand["Expand into mono/color groups from page_modes or color_analysis"]
AutoCheck --> |No| GroupOne["Single group (mode, count)"]
Expand --> Resolve["Resolve rule per group"]
GroupOne --> Resolve
Resolve --> ApplyDiscount{"double-sided?"}
ApplyDiscount --> |Yes| Discount["unit_price *= duplex_discount_factor"]
ApplyDiscount --> |No| Keep["Keep unit_price"]
Discount --> Sum["Compute sides, amount, append line"]
Keep --> Sum
Sum --> Next{"More specs?"}
Next --> |Yes| Loop
Next --> |No| Return["Return Quote(lines, subtotal)"]
```

**Diagram sources**
- [quotation.py:94-154](file://backend/apps/pricing/quotation.py#L94-L154)

### Data Models

```mermaid
classDiagram
class PriceRule {
+string media_size
+string media_type
+string color_mode
+string print_quality
+int price_per_page
+date effective_date
+bool is_active
+float price_per_page_peso
}
class PricingSettings {
+float duplex_discount_factor
+int min_partial_percent
+int fallback_price_per_side
+datetime updated_at
+get_solo() PricingSettings
}
class LineQuote {
+string label
+int pages
+int copies
+int unit_price
+int sides
+int amount
+string color_mode
+string kind
+int quantity
+string unit_label
+int product_id
}
class Quote {
+LineQuote[] lines
+int subtotal
+float subtotal_peso
}
PricingSettings --> Quote : "provides defaults"
PriceRule --> Quote : "supplies unit_price"
Quote --> LineQuote : "contains"
```

**Diagram sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:23-45](file://backend/apps/pricing/quotation.py#L23-L45)

### Parameter Validation for Print Specifications
- Epson codes are validated against known constants for paper sizes, types, qualities, and color modes.
- Wildcard "any" is accepted on any field.
- Duplicates on the unique combination are rejected with a clear message.
- price_per_page must be at least 1 centavo.

**Section sources**
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)

### Integration with Catalogue Products
- Catalogue quoting uses product_quote() to build a LineQuote with kind="catalogue", quantity, unit_label, and product_id.
- The resulting Quote integrates seamlessly with custom lines.

**Section sources**
- [services.py:19-57](file://backend/apps/catalogue/services.py#L19-L57)

### Examples of Pricing Calculations

- Example 1: Single-sided A4 plain paper, mono, normal quality, 10 pages, 1 copy.
  - Lookup finds a matching PriceRule; unit_price = rule.price_per_page; amount = 10 * unit_price.
- Example 2: Double-sided A4 plain paper, mono, normal quality, 10 pages, 1 copy.
  - Unit price multiplied by duplex_discount_factor; amount = 10 * discounted_unit_price.
- Example 3: Auto color mode with mixed pages.
  - Pages grouped into mono and color; each group resolved independently; labels annotated accordingly.
- Example 4: No matching rule.
  - Fallback price per side from PricingSettings is used.

These scenarios are exercised in tests and repricing flows.

**Section sources**
- [tests.py:39-195](file://backend/apps/pricing/tests.py#L39-L195)
- [repricing.py:140-221](file://backend/apps/orders/services/repricing.py#L140-L221)

## Dependency Analysis

```mermaid
graph LR
OrdersViews["apps/orders/views.py"] --> Quotation["apps/pricing/quotation.py"]
Repricing["apps/orders/services/repricing.py"] --> Quotation
CatalogueServices["apps/catalogue/services.py"] --> Quotation
Quotation --> Models["apps/pricing/models.py"]
PricingViews["apps/pricing/views.py"] --> Models
PricingSerializers["apps/pricing/serializers.py"] --> Models
PricingURLs["apps/pricing/urls.py"] --> PricingViews
```

**Diagram sources**
- [views.py:449-567](file://backend/apps/orders/views.py#L449-L567)
- [repricing.py:140-221](file://backend/apps/orders/services/repricing.py#L140-L221)
- [services.py:19-57](file://backend/apps/catalogue/services.py#L19-L57)
- [quotation.py:48-166](file://backend/apps/pricing/quotation.py#L48-L166)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [views.py:33-185](file://backend/apps/pricing/views.py#L33-L185)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [urls.py:1-15](file://backend/apps/pricing/urls.py#L1-L15)

**Section sources**
- [views.py:33-185](file://backend/apps/pricing/views.py#L33-L185)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:48-166](file://backend/apps/pricing/quotation.py#L48-L166)
- [urls.py:1-15](file://backend/apps/pricing/urls.py#L1-L15)
- [views.py:449-567](file://backend/apps/orders/views.py#L449-L567)
- [repricing.py:140-221](file://backend/apps/orders/services/repricing.py#L140-L221)
- [services.py:19-57](file://backend/apps/catalogue/services.py#L19-L57)

## Performance Considerations
- Rule lookup uses a single annotated query with specificity scoring and ordering; ensure indexes on (is_active, effective_date) and relevant filter fields if datasets grow large.
- The estimate endpoint is rate-limited to mitigate abuse since it parses uploads.
- Avoid excessive repeated quoting in tight loops; cache results where appropriate in client code.
- Use minimal fields in requests/responses to reduce payload size.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unknown Epson codes: Ensure media_size, media_type, print_quality use documented codes or "any".
- Duplicate rule combinations: Remove or update existing rules before creating duplicates.
- Invalid numeric ranges: duplex_discount_factor must be 0.0–1.0; min_partial_percent 0–100; fallback_price_per_side ≥ 1 centavo.
- Promotion conflicts: Check promotion eligibility and identifiers; resolve conflicts returned with 409.
- File parsing errors: Verify supported file types and sizes; check error details from the estimate endpoint.

**Section sources**
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)
- [views.py:449-567](file://backend/apps/orders/views.py#L449-L567)

## Conclusion
The pricing API provides robust, configurable, and auditable price estimation and quotation capabilities. Rule-based matching with wildcards, global pricing knobs, and seamless integration with catalogue products ensure accurate and transparent pricing across print scenarios. The endpoints support both quick estimates and full quotations, with clear validation and error handling to guide clients.

[No sources needed since this section summarizes without analyzing specific files]