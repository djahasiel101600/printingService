# Order Quoting and Pricing

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/orders/views.py)
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [models.py](file://backend/apps/pricing/models.py)
- [services.py](file://backend/apps/catalogue/services.py)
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
This document explains the order quoting and pricing calculation endpoints, focusing on the QuoteView endpoint that generates price estimates without creating an order. It details how print specifications, color analysis results, and pricing rules are combined by the pricing engine to compute line items, apply double-sided discounts, and produce a final subtotal. It also covers catalogue-based quoting, promotion evaluation integration, and the page-count estimate endpoint used during configuration.

## Project Structure
The quoting functionality spans three main areas:
- Orders API layer: request handling, validation, promotion evaluation, and response formatting.
- Pricing engine: rule lookup, auto color/mono expansion, duplex discounting, and centavo arithmetic.
- Catalogue services: product-based quoting for catalogue orders.

```mermaid
graph TB
Client["Client"] --> QuoteView["QuoteView (orders/views.py)"]
QuoteView --> ComputeQuote["compute_quote (pricing/quotation.py)"]
ComputeQuote --> FindRule["find_rule (pricing/quotation.py)"]
FindRule --> PriceRule["PriceRule (pricing/models.py)"]
ComputeQuote --> PricingSettings["PricingSettings (pricing/models.py)"]
QuoteView --> PromotionEval["evaluate_promotion (promotions)"]
QuoteView --> QuoteResponse["_quote_response (orders/views.py)"]
QuoteView --> CatalogueQuote["quote_active_product (catalogue/services.py)"]
```

**Diagram sources**
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [services.py:45-57](file://backend/apps/catalogue/services.py#L45-L57)

**Section sources**
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [models.py:1-78](file://backend/apps/pricing/models.py#L1-L78)
- [services.py:35-81](file://backend/apps/catalogue/services.py#L35-L81)

## Core Components
- QuoteView: Accepts custom or catalogue quote requests, computes quotes, evaluates promotions, and returns a structured cost breakdown.
- compute_quote: Transforms specs into itemised lines, expands auto color/mono modes, applies duplex discounts, and sums amounts in centavos.
- find_rule: Selects the most specific active PriceRule using exact and wildcard matching with specificity scoring.
- PricingSettings: Singleton shop-wide knobs controlling duplex discount factor, minimum partial percent, and fallback price per side.
- Catalogue quoting: Converts product and quantity into a LineQuote and Quote for catalogue mode.

Key responsibilities:
- Request parsing and validation in the view layer.
- Rule resolution and pricing math in the pricing engine.
- Promotion evaluation and response assembly in the view layer.

**Section sources**
- [views.py:84-128](file://backend/apps/orders/views.py#L84-L128)
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [quotation.py:23-166](file://backend/apps/pricing/quotation.py#L23-L166)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [services.py:45-57](file://backend/apps/catalogue/services.py#L45-L57)

## Architecture Overview
The QuoteView endpoint orchestrates quoting through these steps:
- Determine order_mode (custom vs catalogue).
- For catalogue mode, resolve product and compute product-based quote.
- For custom mode, normalize specs and call compute_quote.
- Evaluate promotions against gross subtotal.
- Format response with lines, totals, applied promotions, and minimum partial amount.

```mermaid
sequenceDiagram
participant C as "Client"
participant QV as "QuoteView"
participant PQ as "compute_quote"
participant PR as "find_rule / PriceRule"
participant PS as "PricingSettings"
participant PE as "evaluate_promotion"
participant QR as "_quote_response"
C->>QV : POST /api/orders/quote/ {order_mode, files/specs, promotion info}
alt order_mode == "catalogue"
QV->>QV : validate product_id/product_quantity
QV->>QR : quote_active_product(...)
else order_mode == "custom"
QV->>PQ : compute_quote(specs)
PQ->>PS : get_solo()
loop per spec
PQ->>PR : find_rule(media_size, media_type, color_mode, print_quality)
PR-->>PQ : PriceRule or None
PQ->>PQ : apply duplex discount if sides in long/short
end
PQ-->>QV : Quote(lines, subtotal)
end
QV->>PE : evaluate_promotion(identifier/code, user, gross_subtotal, ...)
PE-->>QV : Evaluation(discount_amount)
QV->>QR : _quote_response(quote, evaluation)
QR-->>C : {lines, gross_subtotal, discount_total, subtotal, min_partial_peso, applied_promotions}
```

**Diagram sources**
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [services.py:45-57](file://backend/apps/catalogue/services.py#L45-L57)

## Detailed Component Analysis

### QuoteView Endpoint
Responsibilities:
- Accepts JSON body with either custom specs or catalogue fields.
- Validates order_mode and rejects invalid combinations.
- Computes quote via compute_quote or catalogue service.
- Evaluates promotions and formats response including minimum partial peso.

Request examples:
- Custom quote with explicit specs:
  - Body includes order_mode="custom", files array with page_count, media_size, media_type, color_mode, print_quality, sides, copies.
- Auto color/mono expansion:
  - Provide color_mode="auto" and page_modes list or rely on color_analysis.pages from EstimateThrottle/Estimate flow.
- Catalogue quote:
  - Body includes order_mode="catalogue", product_id, product_quantity.

Response schema highlights:
- lines: array of line objects with label, pages, copies, color_mode, unit_price, unit_price_peso, sides, amount, amount_peso, kind, quantity, unit_label, product_id.
- gross_subtotal, gross_subtotal_peso: pre-discount totals.
- discount_total, discount_total_peso: total promotion discount.
- subtotal, subtotal_peso: post-promotion totals.
- min_partial_peso: ceil(subtotal * min_partial_percent / 100) / 100.
- applied_promotions: promotion metadata when applicable.

Error handling:
- Invalid order_mode returns 400.
- Catalogue fields with non-catalogue mode return 400.
- Promotion errors return 409 with detail and code.
- Invalid payload logs warning and returns 400 with code "invalid_request".

Integration points:
- Uses evaluate_promotion for both custom and catalogue flows.
- Uses _quote_response to assemble final output and compute min_partial_peso from PricingSettings.

**Section sources**
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [views.py:84-128](file://backend/apps/orders/views.py#L84-L128)

### Pricing Engine: compute_quote and find_rule
Algorithm overview:
- Normalize inputs: page_count defaults to at least 1; copies clamped between 1 and 99; color_mode defaults to mono unless specified.
- Expand auto color/mono:
  - If color_mode is "auto", derive per-page modes from page_modes or color_analysis.pages; missing or invalid entries default to "color".
  - Group pages by mode and process each group separately.
- Rule lookup:
  - find_rule filters active PriceRule rows where each field matches exactly or via "any" wildcard.
  - Specificity score counts exact matches across media_size, media_type, color_mode, print_quality.
  - Ordering prioritizes higher specificity, then effective_date descending, then id ascending.
- Unit price computation:
  - Use rule.price_per_page if found; otherwise use PricingSettings.fallback_price_per_side.
  - Apply duplex discount factor when sides is "long" or "short": round(unit_price * duplex_discount_factor).
- Sides calculation:
  - sides = count * copies for each group.
- Amount aggregation:
  - amount = sides * unit_price per line; subtotal is sum of all line amounts.

Complexity:
- Rule lookup uses a single filtered query with annotated specificity; ordering ensures deterministic selection.
- Auto expansion iterates over page modes once; grouping is linear in page_count.

Edge cases:
- Missing color_analysis or invalid page_modes safely fall back to "color".
- No matching rule falls back to configured fallback price.
- Double-sided discount is rounded to integer centavos.

**Section sources**
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)
- [quotation.py:94-107](file://backend/apps/pricing/quotation.py#L94-L107)

### Data Models: PriceRule and PricingSettings
PriceRule:
- Fields: media_size, media_type, color_mode, print_quality, price_per_page (centavos), effective_date, is_active.
- Constraints: unique combination of fields; ordering by effective_date desc and id.
- Helper: price_per_page_peso converts to pesos.

PricingSettings:
- Singleton row (pk=1) accessed via get_solo().
- Fields: duplex_discount_factor (default 0.90), min_partial_percent (default 50), fallback_price_per_side (default 500), updated_at.
- Documentation notes migration seeding from env vars; DB is source of truth after deploy.

Impact on quoting:
- Duplex discount factor multiplies per-side price for long/short sides.
- Fallback price per side is used when no rule matches.
- Minimum partial percent determines min_partial_peso in responses.

**Section sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

### Catalogue Quoting Services
Catalogue flow:
- quote_active_product resolves an active product and validates quantity.
- product_quote builds a LineQuote with kind="catalogue", quantity, unit_label, and product_id.
- Returns a Quote with a single line and subtotal equal to amount.

Integration:
- QuoteView calls quote_active_product when order_mode is "catalogue".
- The resulting Quote feeds into _quote_response and promotion evaluation.

**Section sources**
- [services.py:35-57](file://backend/apps/catalogue/services.py#L35-L57)
- [views.py:459-477](file://backend/apps/orders/views.py#L459-L477)

### Page Count Estimate Endpoint
Purpose:
- Counts pages and performs color analysis without persisting data.
- Used by quick-print wizards to provide accurate page counts before quoting.

Behavior:
- Requires at least one file; validates uploads.
- For PDFs, analyzes content and returns color_analysis; images and documents handled accordingly.
- Applies a fixed rate limit class EstimateThrottle (60/min) scoped to "estimate".
- Returns per-file estimates plus total_pages.

Note:
- This endpoint does not create orders or write to disk; staged uploads are discarded after processing.

**Section sources**
- [views.py:503-567](file://backend/apps/orders/views.py#L503-L567)

## Dependency Analysis
Component relationships:
- QuoteView depends on compute_quote, evaluate_promotion, and _quote_response.
- compute_quote depends on PricingSettings.get_solo() and find_rule.
- find_rule queries PriceRule with wildcard and specificity logic.
- Catalogue quoting depends on active product resolution and quantity validation.

Potential coupling:
- View layer tightly couples promotion evaluation and response formatting; this centralizes quoting UX concerns.
- Pricing engine remains stateless except for singleton settings access.

External integrations:
- Promotion evaluation is external to pricing but integrated into the quote flow.
- File estimation integrates with PDF/image/document analyzers.

```mermaid
classDiagram
class QuoteView {
+post(request) Response
}
class compute_quote {
+compute_quote(specs) Quote
}
class find_rule {
+find_rule(media_size, media_type, color_mode, print_quality) PriceRule?
}
class PriceRule {
+media_size
+media_type
+color_mode
+print_quality
+price_per_page
+effective_date
+is_active
}
class PricingSettings {
+duplex_discount_factor
+min_partial_percent
+fallback_price_per_side
+get_solo()
}
class CatalogueServices {
+quote_active_product(product_id, quantity) Quote
}
QuoteView --> compute_quote : "uses"
compute_quote --> find_rule : "uses"
find_rule --> PriceRule : "queries"
compute_quote --> PricingSettings : "reads"
QuoteView --> CatalogueServices : "uses"
```

**Diagram sources**
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [services.py:45-57](file://backend/apps/catalogue/services.py#L45-L57)

**Section sources**
- [views.py:449-500](file://backend/apps/orders/views.py#L449-L500)
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [services.py:45-57](file://backend/apps/catalogue/services.py#L45-L57)

## Performance Considerations
- Rule lookup efficiency:
  - Single filtered query with annotated specificity avoids multiple passes.
  - Ordering by effective_date desc and id ensures deterministic selection without extra sorting.
- Duplex discount rounding:
  - Rounding occurs per-unit before multiplication, keeping centavo precision consistent.
- Rate limiting:
  - EstimateThrottle protects the page-count endpoint from abuse while allowing frequent UI interactions.
- Memory usage:
  - compute_quote processes specs sequentially; avoid excessively large page_counts or copies beyond bounds.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid quote payload:
  - Symptom: 400 with code "invalid_request".
  - Cause: TypeError or ValueError during compute_quote due to malformed specs.
  - Resolution: Ensure page_count, copies, media_size, media_type, color_mode, print_quality, and sides are valid.
- Promotion conflicts:
  - Symptom: 409 with detail and code from PromotionError.
  - Cause: Promotion identifier/code invalid or incompatible with subtotal/product.
  - Resolution: Verify promotion identifier or code and eligibility.
- Catalogue field misuse:
  - Symptom: 400 indicating catalogue fields require order_mode='catalogue'.
  - Cause: product_id or product_quantity provided with non-catalogue mode.
  - Resolution: Set order_mode='catalogue' when using catalogue fields.
- Missing price rules:
  - Symptom: Higher-than-expected subtotal.
  - Cause: No matching PriceRule; fallback_price_per_side applies.
  - Resolution: Add appropriate PriceRule entries or adjust fallback price.

Validation references:
- Tests demonstrate duplex discount factor application, fallback price behavior, auto color/mono expansion, and min_partial_peso calculation.

**Section sources**
- [views.py:485-500](file://backend/apps/orders/views.py#L485-L500)
- [tests.py:107-159](file://backend/apps/pricing/tests.py#L107-L159)

## Conclusion
The QuoteView endpoint provides a robust, extensible quoting mechanism that integrates print specifications, color analysis, pricing rules, and promotions into a clear cost breakdown. The pricing engine ensures precise centavo arithmetic, supports wildcard rule matching with specificity, and applies configurable duplex discounts. Catalogue quoting and page estimation complete the workflow, enabling dynamic, real-time pricing for both custom and product-based orders.

[No sources needed since this section summarizes without analyzing specific files]