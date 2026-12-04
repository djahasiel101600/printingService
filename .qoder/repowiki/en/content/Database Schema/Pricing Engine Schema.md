# Pricing Engine Schema

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/pricing/models.py)
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [serializers.py](file://backend/apps/pricing/serializers.py)
- [views.py](file://backend/apps/pricing/views.py)
- [urls.py](file://backend/apps/pricing/urls.py)
- [admin.py](file://backend/apps/pricing/admin.py)
- [tests.py](file://backend/apps/pricing/tests.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
- [orders_models.py](file://backend/apps/orders/models.py)
- [catalogue_models.py](file://backend/apps/catalogue/models.py)
- [AdminPricingPage.tsx](file://frontend/src/pages/AdminPricingPage.tsx)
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
This document describes the pricing engine database schema and its integration with quotation generation, color analysis, catalogue product pricing, duplex printing discounts, and dynamic pricing strategies. It explains how PriceRule-based pricing works, how orders consume quotations, and how promotional adjustments are applied. The goal is to provide a clear, code-grounded reference for developers and operators who need to understand or extend real-time pricing behavior.

## Project Structure
The pricing engine lives under the backend pricing app and integrates with orders, catalogue, promotions, and the frontend admin UI:
- Data models: PriceRule and PricingSettings define rule-based pricing and shop-wide knobs.
- Quotation engine: compute_quote builds itemised quotes from specs and rules.
- Serializers and views: validate inputs, expose endpoints, and enforce permissions.
- Order repricing: keeps order quote breakdowns and subtotals consistent with live rules and analysis.
- Catalogue products: fixed unit prices that flow into order snapshots and quotes.
- Frontend: admin pages manage rules and settings; color review UI adjusts effective page modes.

```mermaid
graph TB
subgraph "Pricing App"
PR["PriceRule"]
PS["PricingSettings"]
QE["Quotation Engine<br/>compute_quote()"]
SER["PriceRuleSerializer"]
VU["Views & URLs"]
end
subgraph "Orders App"
ORD["Order"]
OF["OrderFile"]
RP["Repricing Service"]
end
subgraph "Catalogue App"
PROD["Product"]
end
subgraph "Frontend"
ADMIN["Admin Pricing Page"]
COLOR["Page Color Review"]
end
ADMIN --> VU
COLOR --> RP
RP --> QE
QE --> PR
QE --> PS
RP --> ORD
RP --> OF
RP --> PROD
VU --> PR
VU --> PS
```

**Diagram sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:23-166](file://backend/apps/pricing/quotation.py#L23-L166)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [views.py:33-185](file://backend/apps/pricing/views.py#L33-L185)
- [urls.py:1-14](file://backend/apps/pricing/urls.py#L1-L14)
- [repricing.py:1-221](file://backend/apps/orders/services/repricing.py#L1-L221)
- [orders_models.py:27-231](file://backend/apps/orders/models.py#L27-L231)
- [catalogue_models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)
- [AdminPricingPage.tsx:259-411](file://frontend/src/pages/AdminPricingPage.tsx#L259-L411)
- [PageColorReview.tsx:22-177](file://frontend/src/components/PageColorReview.tsx#L22-L177)

**Section sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [views.py:1-185](file://backend/apps/pricing/views.py#L1-L185)
- [urls.py:1-14](file://backend/apps/pricing/urls.py#L1-L14)
- [repricing.py:1-221](file://backend/apps/orders/services/repricing.py#L1-L221)
- [orders_models.py:27-231](file://backend/apps/orders/models.py#L27-L231)
- [catalogue_models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)
- [AdminPricingPage.tsx:259-411](file://frontend/src/pages/AdminPricingPage.tsx#L259-L411)
- [PageColorReview.tsx:22-177](file://frontend/src/components/PageColorReview.tsx#L22-L177)

## Core Components
- PriceRule: per-side price keyed by media_size, media_type, color_mode, print_quality with wildcard support and specificity ranking.
- PricingSettings: singleton shop-wide knobs including duplex discount factor, minimum partial percent, and fallback price per side.
- Quotation Engine: computes itemised quotes from specs, expands auto color modes, applies duplex discounts, and falls back to configured defaults.
- Order Integration: orders snapshot catalogue pricing and store quote breakdowns; repricing recalculates totals while enforcing locks.
- Catalogue Product: fixed unit price items whose snapshots travel with orders.

Key responsibilities:
- Rule lookup uses exact matches first, then progressively relaxed matches via wildcards, preferring more specific rules and most recent effective dates.
- Duplex printing multiplies per-side price by the configured factor.
- Missing analysis or invalid modes default conservatively to color to avoid undercharging.
- Orders persist subtotal, gross subtotal, discount total, and line-level quote breakdowns.

**Section sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:23-166](file://backend/apps/pricing/quotation.py#L23-L166)
- [orders_models.py:81-109](file://backend/apps/orders/models.py#L81-L109)
- [catalogue_models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)

## Architecture Overview
The pricing architecture connects rule configuration, quotation computation, and order state management.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant API as "Pricing API"
participant Rules as "PriceRule DB"
participant Settings as "PricingSettings DB"
participant Quote as "Quotation Engine"
participant Order as "Order Repricing"
Admin->>API : Create/Update PriceRule
API->>Rules : Validate & Persist
Admin->>API : Update PricingSettings
API->>Settings : Validate & Persist
Order->>Quote : compute_quote(specs)
Quote->>Rules : find_rule(...)
Rules-->>Quote : PriceRule or None
Quote->>Settings : get_solo()
Settings-->>Quote : duplex_discount_factor, fallback_price_per_side
Quote-->>Order : Quote(lines, subtotal)
Order->>Order : apply_promotions & save breakdown
```

**Diagram sources**
- [views.py:33-185](file://backend/apps/pricing/views.py#L33-L185)
- [quotation.py:48-166](file://backend/apps/pricing/quotation.py#L48-L166)
- [repricing.py:153-221](file://backend/apps/orders/services/repricing.py#L153-L221)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)

## Detailed Component Analysis

### PriceRule Model
PriceRule stores centavos per printed side for combinations of paper size, type, color mode, and print quality. Wildcard values allow flexible matching; uniqueness constraints prevent duplicate combinations.

Field definitions:
- media_size: CharField(max_length=32), Epson ps_* code or "any".
- media_type: CharField(max_length=32), Epson pt_* code or "any".
- color_mode: CharField(max_length=16), one of color | mono | any.
- print_quality: CharField(max_length=16), high | normal | draft | any.
- price_per_page: IntegerField with MinValueValidator(1), stored in centavos.
- effective_date: DateField(auto_now_add=True).
- is_active: BooleanField(default=True).

Validation and constraints:
- UniqueConstraint on (media_size, media_type, color_mode, print_quality).
- Serializer validates Epson codes against known constants and rejects unknown values.
- Duplicate detection returns a clean validation error rather than an IntegrityError.

Complexity and performance:
- Lookup filters active rules and annotates specificity based on exact field matches.
- Ordering prioritizes higher specificity, then newer effective_date, then id.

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
+price_per_page_peso() float
}
```

**Diagram sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)

**Section sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)

### PricingSettings Model
PricingSettings is a singleton row (pk=1) holding shop-wide pricing knobs.

Field definitions:
- duplex_discount_factor: FloatField(default=0.90), multiplier for double-sided jobs.
- min_partial_percent: PositiveSmallIntegerField(default=50), smallest allowed down payment percentage.
- fallback_price_per_side: PositiveIntegerField(default=500), centavos when no rule matches.
- updated_at: DateTimeField(auto_now=True).

Behavior:
- get_solo() ensures a singleton instance exists.
- Views validate ranges and types for PUT updates and log failures.

**Section sources**
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)

### Quotation Engine
The quotation engine converts print specifications into itemised lines and a subtotal in centavos.

Key behaviors:
- find_rule selects the most specific matching PriceRule using wildcard logic and specificity scoring.
- _page_modes normalises per-page color modes from page_modes or color_analysis, defaulting missing entries to color.
- compute_quote expands auto color modes into mono and color groups, applies duplex discount, and sums amounts.
- line_quote_data serialises each line for persistence in order.quote_breakdown.

Algorithm overview:
```mermaid
flowchart TD
Start(["Start compute_quote"]) --> LoadKnobs["Load PricingSettings.get_solo()"]
LoadKnobs --> LoopSpecs["For each spec"]
LoopSpecs --> ParseSpec["Parse page_count, copies, color_mode, media fields, sides, label"]
ParseSpec --> AutoCheck{"color_mode == 'auto'?"}
AutoCheck --> |Yes| ExpandModes["Expand page_modes into mono/color groups"]
AutoCheck --> |No| SingleMode["Use requested mode (default color)"]
ExpandModes --> FindRule["find_rule(media_size, media_type, mode, print_quality)"]
SingleMode --> FindRule
FindRule --> ApplyDuplex{"double_sided?"}
ApplyDuplex --> |Yes| Discount["unit_price = round(unit_price * duplex_discount_factor)"]
ApplyDuplex --> |No| KeepUnit["Keep unit_price"]
Discount --> BuildLine["Build LineQuote(pages, copies, unit_price, sides, amount)"]
KeepUnit --> BuildLine
BuildLine --> SumSubtotal["Accumulate subtotal"]
SumSubtotal --> NextSpec{"More specs?"}
NextSpec --> |Yes| LoopSpecs
NextSpec --> |No| End(["Return Quote(lines, subtotal)"])
```

**Diagram sources**
- [quotation.py:48-166](file://backend/apps/pricing/quotation.py#L48-L166)

**Section sources**
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)

### Order Integration and Repricing
Orders capture catalogue snapshots and store quote breakdowns. Repricing ensures consistency between analysis, rules, and totals.

Important fields:
- subtotal, gross_subtotal, discount_total, quote_breakdown (JSON).
- catalogue_product and related snapshots for historical fidelity.
- pricing_locked_at prevents post-payment changes without audited adjustments.

Repricing service:
- lock_pricing_order enforces editable status and paid-state checks.
- _calculate_quote handles catalogue vs custom paths, ensuring analysis and computing quotes.
- reprice_order recomputes totals, applies promotions, and persists breakdowns atomically.

```mermaid
sequenceDiagram
participant UI as "Admin / Staff UI"
participant Repricer as "Repricing Service"
participant Order as "Order"
participant Quote as "Quotation Engine"
participant Promos as "Promotions"
UI->>Repricer : Trigger repricing
Repricer->>Order : lock_pricing_order()
Repricer->>Quote : compute_quote(order.quote_specs())
Quote-->>Repricer : Quote(lines, subtotal)
Repricer->>Promos : apply_snapshotted_promotions(subtotal)
Promos-->>Repricer : discount, promotion_lines
Repricer->>Order : Save gross_subtotal, discount_total, subtotal, quote_breakdown
```

**Diagram sources**
- [repricing.py:39-221](file://backend/apps/orders/services/repricing.py#L39-L221)
- [orders_models.py:81-109](file://backend/apps/orders/models.py#L81-L109)

**Section sources**
- [repricing.py:1-221](file://backend/apps/orders/services/repricing.py#L1-L221)
- [orders_models.py:27-231](file://backend/apps/orders/models.py#L27-L231)

### Catalogue Product Pricing
Catalogue products have fixed unit prices in centavos and quantity bounds. Orders snapshot product details to preserve historical pricing even if the product changes later.

Key fields:
- price: PositiveIntegerField with MinValueValidator(1).
- unit_label, min_quantity, max_quantity, is_active, display_order.
- default_spec JSON validated by validators.

Integration:
- Repricing uses product_quote for catalogue orders, validating snapshotted quantities and applying unit price.

**Section sources**
- [catalogue_models.py:21-88](file://backend/apps/catalogue/models.py#L21-L88)
- [repricing.py:153-173](file://backend/apps/orders/services/repricing.py#L153-L173)

### Color Analysis Integration
Auto color mode relies on per-page color analysis. If analysis is missing or invalid, pages are charged as color to avoid undercharging.

Frontend controls:
- PageColorReview displays detected and effective modes, supports overrides, and triggers reanalysis.
- Overrides influence effective_page_modes used during repricing.

Backend usage:
- _page_modes reads page_modes or color_analysis.pages and normalises to a list of modes.
- effective_page_modes feeds into order.quote_specs() and repricing flows.

**Section sources**
- [PageColorReview.tsx:22-177](file://frontend/src/components/PageColorReview.tsx#L22-L177)
- [quotation.py:94-108](file://backend/apps/pricing/quotation.py#L94-L108)
- [orders_models.py:212-231](file://backend/apps/orders/models.py#L212-L231)

### API Endpoints and Validation
Endpoints:
- GET/PUT /api/pricing/settings/: public read, admin-only write for PricingSettings.
- CRUD /api/admin/pricing-rules/: authenticated shop admin only for PriceRule.

Validation highlights:
- PriceRuleSerializer enforces Epson codes and unique combination constraints.
- PricingSettingsView validates ranges and types, logs failures, and persists atomically.

Permissions:
- IsShopAdmin guards configuration writes.
- IsShopStaff guards order-review access (not pricing config).

**Section sources**
- [urls.py:1-14](file://backend/apps/pricing/urls.py#L1-L14)
- [views.py:11-185](file://backend/apps/pricing/views.py#L11-L185)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)

## Dependency Analysis
The pricing engine depends on:
- Django ORM for rule lookups and settings retrieval.
- Printing constants for Epson codes validation.
- Orders services for repricing and analysis integration.
- Promotions service for applying discounts after quote computation.
- Frontend components for managing rules, settings, and color overrides.

```mermaid
graph LR
PR["PriceRule"] --> QE["Quotation Engine"]
PS["PricingSettings"] --> QE
QE --> ORD["Order"]
ORD --> RP["Repricing Service"]
RP --> QE
RP --> PROM["Promotions"]
SER["PriceRuleSerializer"] --> PR
VU["Views & URLs"] --> PR
VU --> PS
ADMIN["Admin Pricing Page"] --> VU
COLOR["Page Color Review"] --> RP
```

**Diagram sources**
- [quotation.py:48-166](file://backend/apps/pricing/quotation.py#L48-L166)
- [repricing.py:1-221](file://backend/apps/orders/services/repricing.py#L1-L221)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [views.py:33-185](file://backend/apps/pricing/views.py#L33-L185)
- [AdminPricingPage.tsx:259-411](file://frontend/src/pages/AdminPricingPage.tsx#L259-L411)
- [PageColorReview.tsx:22-177](file://frontend/src/components/PageColorReview.tsx#L22-L177)

**Section sources**
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [repricing.py:1-221](file://backend/apps/orders/services/repricing.py#L1-L221)
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [views.py:1-185](file://backend/apps/pricing/views.py#L1-L185)
- [AdminPricingPage.tsx:259-411](file://frontend/src/pages/AdminPricingPage.tsx#L259-L411)
- [PageColorReview.tsx:22-177](file://frontend/src/components/PageColorReview.tsx#L22-L177)

## Performance Considerations
- Rule lookup complexity: Filtering active rules and annotating specificity occurs per spec; ensure indexes on frequently filtered fields (e.g., is_active, effective_date) to keep queries fast.
- Wildcard matching: Using "any" increases match sets; prefer specific rules to reduce result sets and improve specificity scoring.
- Duplex discount rounding: Applied per line; batch operations should minimize repeated calculations where possible.
- Fallback pricing: When no rule matches, fallback_price_per_side is used; maintain comprehensive rules to avoid frequent fallbacks.
- Repricing locking: Uses select_for_update to prevent concurrent modifications; keep transactions short and avoid heavy I/O inside locked sections.
- Frontend caching: Admin pages invalidate relevant query keys after mutations to reflect new rules and settings promptly.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unknown Epson codes: Ensure media_size, media_type, color_mode, and print_quality use valid codes or "any". Serializer validation will reject unknown values.
- Duplicate rule combinations: A unique constraint prevents duplicates; update existing rules instead of creating conflicts.
- Out-of-range settings: duplex_discount_factor must be between 0.0 and 1.0; min_partial_percent between 0 and 100; fallback_price_per_side at least 1 centavo.
- Paid order repricing: Once pricing is locked or payments exist, repricing raises PricingLocked; use audited financial adjustments instead.
- Missing color analysis: Auto mode treats missing or invalid modes as color; verify analysis results and consider reanalysis.

Operational tips:
- Use the admin pricing page to toggle rule activation and edit parameters.
- Monitor activity logs for failed validations and setting updates.
- Test quote computations with representative specs to confirm rule specificity and duplex discounts.

**Section sources**
- [serializers.py:27-71](file://backend/apps/pricing/serializers.py#L27-L71)
- [views.py:135-185](file://backend/apps/pricing/views.py#L135-L185)
- [repricing.py:30-52](file://backend/apps/orders/services/repricing.py#L30-L52)
- [tests.py:90-139](file://backend/apps/pricing/tests.py#L90-L139)

## Conclusion
The pricing engine combines rule-based pricing, configurable global knobs, and robust quotation computation to deliver accurate, auditable quotes. PriceRule specificity and wildcard matching ensure flexibility, while PricingSettings centralise dynamic factors like duplex discounts and fallbacks. Order integration preserves historical fidelity through snapshots and maintains consistency via repricing locks and promotion application. Proper validation, logging, and frontend controls complete the system, enabling safe, real-time pricing operations.

[No sources needed since this section summarizes without analyzing specific files]