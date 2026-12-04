# Pricing Engine

<cite>
**Referenced Files in This Document**
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [models.py](file://backend/apps/pricing/models.py)
- [views.py](file://backend/apps/pricing/views.py)
- [serializers.py](file://backend/apps/pricing/serializers.py)
- [color_analysis.py](file://backend/apps/orders/services/color_analysis.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
- [services.py](file://backend/apps/catalogue/services.py)
- [models.py](file://backend/apps/catalogue/models.py)
- [tests.py](file://backend/apps/pricing/tests.py)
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
This document explains the dynamic pricing engine that powers print quotations, order repricing, and catalogue product pricing. It covers:
- Rule-based pricing with wildcard matching and specificity ranking
- Color analysis for per-page cost calculation
- Duplex discount calculations
- Catalogue product pricing integration
- Quotation generation and its relationship to order management
- Configuration examples, custom strategies, and performance optimization techniques

The engine is designed so quoting never fails outright: it falls back to shop-wide settings when no rule matches, and treats uncertain pages conservatively as color to avoid undercharging.

## Project Structure
The pricing engine lives primarily in the `pricing` app and integrates with orders and catalogue apps:
- `apps/pricing`: price rules, global pricing settings, quotation computation, API endpoints, and serializers
- `apps/orders/services`: color analysis, effective page modes, and repricing orchestration
- `apps/catalogue/services`: fixed-price catalogue product quotes

```mermaid
graph TB
subgraph "Pricing App"
PR["PriceRule<br/>models.py"]
PS["PricingSettings<br/>models.py"]
QE["Quotation Engine<br/>quotation.py"]
PV["API Views<br/>views.py"]
PSerial["PriceRuleSerializer<br/>serializers.py"]
end
subgraph "Orders App"
CA["Color Analysis<br/>color_analysis.py"]
RP["Repricing Orchestration<br/>repricing.py"]
end
subgraph "Catalogue App"
CS["Catalogue Services<br/>services.py"]
CM["Product Model<br/>models.py"]
end
PV --> PSerial
PV --> PR
PV --> PS
QE --> PR
QE --> PS
RP --> QE
RP --> CA
RP --> CS
CS --> CM
```

**Diagram sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [quotation.py:23-45](file://backend/apps/pricing/quotation.py#L23-L45)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [views.py:33-95](file://backend/apps/pricing/views.py#L33-L95)
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [color_analysis.py:203-273](file://backend/apps/orders/services/color_analysis.py#L203-L273)
- [repricing.py:153-221](file://backend/apps/orders/services/repricing.py#L153-L221)
- [services.py:19-42](file://backend/apps/catalogue/services.py#L19-L42)
- [models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)

**Section sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [views.py:1-185](file://backend/apps/pricing/views.py#L1-L185)
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [color_analysis.py:1-274](file://backend/apps/orders/services/color_analysis.py#L1-L274)
- [repricing.py:1-221](file://backend/apps/orders/services/repricing.py#L1-L221)
- [services.py:1-81](file://backend/apps/catalogue/services.py#L1-L81)
- [models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)

## Core Components
- PriceRule: stores per-side prices keyed by media size, media type, color mode, and print quality; supports “any” wildcards and active/inactive flags.
- PricingSettings: singleton shop-wide knobs including duplex discount factor, minimum partial percent, and fallback price per side.
- Quotation Engine: computes itemised quotes in centavos, expands auto color into mono/color groups, applies duplex discounts, and falls back to settings when no rule matches.
- Color Analysis: classifies each page as mono or color using chroma metrics, with safe defaults and bounded processing.
- Repricing Orchestration: keeps order quote lines, subtotal, and promotions consistent while enforcing pricing locks.
- Catalogue Pricing: fixed unit price products produce a single-line quote without per-side logic.

Key responsibilities:
- Rule lookup prioritizes specificity and recency.
- Auto color splits jobs into mono and color groups based on analysis or explicit page modes.
- Duplex discount reduces per-side price by a configurable multiplier.
- Fallback pricing ensures quoting resilience.

**Section sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:23-45](file://backend/apps/pricing/quotation.py#L23-L45)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [color_analysis.py:203-273](file://backend/apps/orders/services/color_analysis.py#L203-L273)
- [repricing.py:153-221](file://backend/apps/orders/services/repricing.py#L153-L221)
- [services.py:19-42](file://backend/apps/catalogue/services.py#L19-L42)

## Architecture Overview
The pricing system composes rule evaluation, color analysis, and order state management:

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "Pricing API<br/>views.py"
participant QE as "Quotation Engine<br/>quotation.py"
participant DB as "PriceRule / PricingSettings"
participant Orders as "Order Repricing<br/>repricing.py"
participant CA as "Color Analysis<br/>color_analysis.py"
participant Cat as "Catalogue Services<br/>services.py"
Client->>API : GET /api/pricing/settings/
API-->>Client : Settings payload
Client->>Orders : PATCH order files/specs
Orders->>CA : ensure_order_file_analysis()
CA-->>Orders : page modes (mono/color)
Orders->>QE : compute_quote(specs)
QE->>DB : find_rule(...)
DB-->>QE : PriceRule or None
QE-->>Orders : Quote(lines, subtotal)
Orders->>Orders : apply_snapshotted_promotions()
Orders-->>Client : Updated order totals + breakdown
Client->>Cat : product_quote(name, unit_price, quantity)
Cat-->>Client : Catalogue Quote(line, subtotal)
```

**Diagram sources**
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [color_analysis.py:203-273](file://backend/apps/orders/services/color_analysis.py#L203-L273)
- [repricing.py:153-221](file://backend/apps/orders/services/repricing.py#L153-L221)
- [services.py:19-42](file://backend/apps/catalogue/services.py#L19-L42)

## Detailed Component Analysis

### Rule-Based Pricing System
- Wildcard fields: any field can be “any”, allowing broad catch-all rules.
- Specificity scoring: exact matches score higher than wildcards; ties broken by effective date and id.
- Active filtering: only active rules are considered.
- Fallback: if no rule matches, the shop’s fallback price per side is used.

```mermaid
flowchart TD
Start(["Lookup Rule"]) --> BuildQ["Build Q filter with 'any' OR exact match"]
BuildQ --> Annotate["Annotate specificity score"]
Annotate --> Order["Order by -specificity, -effective_date, id"]
Order --> Pick{"First rule exists?"}
Pick --> |Yes| UseRule["Use rule.price_per_page"]
Pick --> |No| Fallback["Use PricingSettings.fallback_price_per_side"]
UseRule --> End(["Return PriceRule or None"])
Fallback --> End
```

**Diagram sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)

Configuration example paths:
- Create/update rules via admin API guarded by shop admin permission.
- Validate Epson codes and prevent duplicate combinations.

**Section sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [views.py:33-95](file://backend/apps/pricing/views.py#L33-L95)

### Color Analysis Implementation for Cost Calculation
- Per-page classification uses chroma thresholds and pixel ratios.
- PDF and image analysis render pages at bounded DPI and pixel counts.
- Office/text documents are treated as mono.
- Missing or failed analysis defaults to color to avoid undercharging.
- Effective page modes combine detected modes with user overrides.

```mermaid
flowchart TD
Input(["Source bytes or document version"]) --> DetectType{"File type?"}
DetectType --> |Document| DocPages["analyze_document_pages(page_count)"]
DetectType --> |Image| ImgAnalyze["analyze_image(content)"]
DetectType --> |PDF| PdfAnalyze["analyze_pdf(content, page_count)"]
DocPages --> Merge["Merge with existing analysis/version check"]
ImgAnalyze --> Merge
PdfAnalyze --> Merge
Merge --> Save["Persist color_analysis and clear stale overrides"]
Save --> Modes["effective_page_modes(selected_pages, spec)"]
Modes --> Output(["List of (page, mode)"])
```

**Diagram sources**
- [color_analysis.py:90-177](file://backend/apps/orders/services/color_analysis.py#L90-L177)
- [color_analysis.py:180-191](file://backend/apps/orders/services/color_analysis.py#L180-L191)
- [color_analysis.py:203-273](file://backend/apps/orders/services/color_analysis.py#L203-L273)

Practical implications:
- Auto color mode expands into mono and color groups before quoting.
- Page selection and overrides affect which pages contribute to mono vs color pricing.

**Section sources**
- [color_analysis.py:90-177](file://backend/apps/orders/services/color_analysis.py#L90-L177)
- [color_analysis.py:180-191](file://backend/apps/orders/services/color_analysis.py#L180-L191)
- [color_analysis.py:203-273](file://backend/apps/orders/services/color_analysis.py#L203-L273)

### Duplex Discount Calculations
- Double-sided printing (“long” or “short”) applies the configured duplex discount factor to the per-side price.
- The factor is read from PricingSettings and rounded after multiplication.
- Tests verify that changing the factor changes the computed subtotal accordingly.

```mermaid
flowchart TD
Start(["Compute Line"]) --> CheckSides{"sides in ('long','short')?"}
CheckSides --> |Yes| ApplyFactor["unit_price = round(unit_price * duplex_discount_factor)"]
CheckSides --> |No| KeepUnit["Keep unit_price"]
ApplyFactor --> SidesCalc["sides = count * copies"]
KeepUnit --> SidesCalc
SidesCalc --> Amount["amount = sides * unit_price"]
Amount --> End(["Append LineQuote"])
```

**Diagram sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

**Section sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [tests.py:107-115](file://backend/apps/pricing/tests.py#L107-L115)

### Catalogue Product Pricing
- Catalogue products use a fixed unit price stored in centavos.
- A single line quote is produced with kind “catalogue”, carrying product metadata.
- Quantity validation enforces min/max bounds.

```mermaid
classDiagram
class Product {
+string name
+int price
+string unit_label
+int min_quantity
+int max_quantity
+bool is_active
}
class CatalogueServices {
+product_quote(name, unit_price, unit_label, quantity, product_id) Quote
+quote_active_product(product_id, quantity) Quote
}
class LineQuote {
+string label
+int unit_price
+int amount
+string kind
+int quantity
+string unit_label
+int product_id
}
CatalogueServices --> Product : "reads price and specs"
CatalogueServices --> LineQuote : "creates catalogue line"
```

**Diagram sources**
- [services.py:19-42](file://backend/apps/catalogue/services.py#L19-L42)
- [models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)
- [quotation.py:23-45](file://backend/apps/pricing/quotation.py#L23-L45)

**Section sources**
- [services.py:19-42](file://backend/apps/catalogue/services.py#L19-L42)
- [models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)

### Quotation Generation Process
- Inputs: list of specs with page_count, copies, media_size, media_type, color_mode, print_quality, sides, and optional page_modes or color_analysis.
- Auto expansion: color_mode “auto” is expanded into mono and color groups using page modes.
- Rule lookup: most specific active rule wins; fallback price used when none match.
- Duplex discount: applied to per-side price when double-sided.
- Aggregation: total amount summed across lines; subtotal returned in centavos.

```mermaid
flowchart TD
Start(["specs[]"]) --> Normalize["Normalize page_count, copies, requested mode"]
Normalize --> AutoExpand{"requested == 'auto'?"}
AutoExpand --> |Yes| Groups["Group pages by mono/color"]
AutoExpand --> |No| SingleMode["Single mode group"]
Groups --> ForEach["For each (mode, count)"]
SingleMode --> ForEach
ForEach --> FindRule["find_rule(media_size, media_type, mode, print_quality)"]
FindRule --> UnitPrice{"Rule found?"}
UnitPrice --> |Yes| UseRule["unit_price = rule.price_per_page"]
UnitPrice --> |No| Fallback["unit_price = fallback_price_per_side"]
UseRule --> Duplex{"double_sided?"}
Fallback --> Duplex
Duplex --> |Yes| Apply["unit_price = round(unit_price * duplex_factor)"]
Duplex --> |No| SkipApply["Keep unit_price"]
Apply --> Sides["sides = count * copies"]
SkipApply --> Sides
Sides --> Append["Append LineQuote(amount = sides * unit_price)"]
Append --> Sum["subtotal = sum(line.amount)"]
Sum --> End(["Quote(lines, subtotal)"])
```

**Diagram sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

**Section sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [tests.py:124-139](file://backend/apps/pricing/tests.py#L124-L139)

### Integration with Order Management
- Repricing orchestrates analysis, quoting, and promotion application while enforcing pricing locks.
- Editable statuses allow repricing; paid or locked orders require financial adjustments instead.
- File replacement checks ensure no active print jobs and preserve price integrity where required.

```mermaid
sequenceDiagram
participant UI as "Order UI"
participant Reprice as "reprice_order()"
participant Lock as "lock_pricing_order()"
participant Calc as "_calculate_quote()"
participant Promo as "apply_snapshotted_promotions()"
participant Store as "Order.save()"
UI->>Reprice : Request reprice
Reprice->>Lock : Select row lock + status checks
Lock-->>Reprice : Locked order
Reprice->>Calc : Compute quote (analysis + rules)
Calc-->>Reprice : Quote(lines, subtotal)
Reprice->>Promo : Apply promotions snapshot
Promo-->>Reprice : discount, promotion_lines
Reprice->>Store : Persist gross_subtotal, discount_total, subtotal, quote_breakdown
Store-->>UI : Updated order totals
```

**Diagram sources**
- [repricing.py:39-62](file://backend/apps/orders/services/repricing.py#L39-L62)
- [repricing.py:153-221](file://backend/apps/orders/services/repricing.py#L153-L221)

**Section sources**
- [repricing.py:39-62](file://backend/apps/orders/services/repricing.py#L39-L62)
- [repricing.py:153-221](file://backend/apps/orders/services/repricing.py#L153-L221)

### Custom Pricing Strategies
- Strategy extension points:
  - Add new rule dimensions by extending PriceRule and find_rule specificity logic.
  - Introduce custom auto-color heuristics by modifying _page_modes or effective_page_modes.
  - Implement additional discount layers by wrapping compute_quote or applying post-quote adjustments in repricing.
- Validation and safety:
  - Enforce Epson code constraints through serializers.
  - Preserve fallback behavior to avoid quoting failures.
  - Guard against undercharging by defaulting uncertain pages to color.

[No sources needed since this section provides general guidance]

## Dependency Analysis
- Pricing views depend on serializers and models for CRUD and audit logging.
- Quotation engine depends on PriceRule and PricingSettings.
- Repricing depends on color analysis, quotation engine, and catalogue services.
- Catalogue services depend on Product model and validators.

```mermaid
graph LR
Views["pricing.views"] --> Serializers["pricing.serializers"]
Views --> ModelsP["pricing.models"]
Quotation["pricing.quotation"] --> ModelsP
Repricing["orders.services.repricing"] --> Quotation
Repricing --> ColorAnalysis["orders.services.color_analysis"]
Repricing --> Catalogue["catalogue.services"]
Catalogue --> CatalogueModels["catalogue.models"]
```

**Diagram sources**
- [views.py:1-185](file://backend/apps/pricing/views.py#L1-L185)
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [repricing.py:1-221](file://backend/apps/orders/services/repricing.py#L1-L221)
- [color_analysis.py:1-274](file://backend/apps/orders/services/color_analysis.py#L1-L274)
- [services.py:1-81](file://backend/apps/catalogue/services.py#L1-L81)
- [models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)

**Section sources**
- [views.py:1-185](file://backend/apps/pricing/views.py#L1-L185)
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [repricing.py:1-221](file://backend/apps/orders/services/repricing.py#L1-L221)
- [color_analysis.py:1-274](file://backend/apps/orders/services/color_analysis.py#L1-L274)
- [services.py:1-81](file://backend/apps/catalogue/services.py#L1-L81)
- [models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)

## Performance Considerations
- Rule lookup efficiency:
  - Use “any” judiciously; overly broad rules reduce specificity and may increase query result sets.
  - Maintain active rules and keep effective dates current to minimize ambiguity.
- Color analysis limits:
  - Bounded DPI, maximum pages, and time caps prevent runaway processing.
  - Large images are scaled down to a maximum pixel budget.
- Safe defaults:
  - Treat unknown or failed analysis as color to avoid undercharging.
- Caching considerations:
  - Reuse persisted color_analysis when source content and version match.
  - Avoid recomputation unless forced or source changes.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- No rule matches:
  - Ensure Epson codes match actual specs; serializer validates known codes.
  - Verify active rules and correct combination of fields.
  - Confirm fallback price is set appropriately.
- Unexpected duplex discount:
  - Check PricingSettings.duplex_discount_factor and confirm sides value is “long” or “short”.
- Auto color results differ from expectations:
  - Inspect color_analysis.pages and color_page_overrides.
  - Remember missing or invalid modes default to color.
- Repricing blocked:
  - Paid or locked orders cannot be repriced; use financial adjustments.
  - Status must be editable; otherwise mutation is rejected.

**Section sources**
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [color_analysis.py:203-273](file://backend/apps/orders/services/color_analysis.py#L203-L273)
- [repricing.py:39-62](file://backend/apps/orders/services/repricing.py#L39-L62)

## Conclusion
The pricing engine combines flexible rule-based pricing, robust color analysis, and careful order integration to deliver accurate, resilient quotations. Wildcard rules with specificity ranking, duplex discounts, and safe fallbacks ensure quoting works across diverse inputs. Repricing safeguards protect financial integrity while enabling necessary corrections. Catalogue pricing complements custom print jobs with fixed-unit products. By following configuration best practices and leveraging analysis caching, the system remains performant and predictable.

[No sources needed since this section summarizes without analyzing specific files]