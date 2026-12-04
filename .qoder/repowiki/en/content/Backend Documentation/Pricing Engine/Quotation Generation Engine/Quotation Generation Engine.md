# Quotation Generation Engine

<cite>
**Referenced Files in This Document**
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [models.py](file://backend/apps/pricing/models.py)
- [views.py](file://backend/apps/pricing/views.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
- [color_analysis.py](file://backend/apps/orders/services/color_analysis.py)
- [tests.py](file://backend/apps/pricing/tests.py)
- [orders_tests.py](file://backend/apps/orders/tests.py)
- [quotes.ts](file://frontend/src/lib/quotes.ts)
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
10. [Appendices](#appendices)

## Introduction
This document explains the quotation generation engine used by the printing service. It focuses on how print specifications are transformed into itemised quotes, how pricing rules and global settings influence the final price, how duplex discounts are applied, and how color analysis results drive Auto-mode quoting. It also covers the end-to-end lifecycle from request to final price calculation, error handling and fallbacks, concrete examples for different scenarios, performance optimisation techniques, caching strategies, and debugging approaches.

## Project Structure
The quotation engine lives primarily under the pricing application and integrates with order services and color analysis:
- Pricing models define price rules and shop-wide pricing knobs.
- The quotation module computes per-side prices and expands Auto mode into mono/color groups.
- Order repricing orchestrates analysis, quoting, promotions, and persistence.
- Color analysis classifies pages as color or mono and caches results.
- Frontend passes server-side color analysis into quote requests.

```mermaid
graph TB
subgraph "Pricing"
PR["PriceRule"]
PS["PricingSettings"]
QM["compute_quote()"]
FR["find_rule()"]
end
subgraph "Orders"
RP["_calculate_quote()"]
RA["ensure_order_file_analysis()"]
EPM["effective_page_modes()"]
end
subgraph "Color Analysis"
CA["analyze_pdf()/analyze_image()"]
end
subgraph "Frontend"
FE["quoteFilesFromEstimate()"]
end
FE --> RP
RP --> RA
RA --> CA
RP --> QM
QM --> FR
QM --> PS
FR --> PR
```

**Diagram sources**
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [repricing.py:116-185](file://backend/apps/orders/services/repricing.py#L116-L185)
- [color_analysis.py:114-191](file://backend/apps/orders/services/color_analysis.py#L114-L191)
- [quotes.ts:21-36](file://frontend/src/lib/quotes.ts#L21-L36)

**Section sources**
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [models.py:1-78](file://backend/apps/pricing/models.py#L1-L78)
- [repricing.py:1-221](file://backend/apps/orders/services/repricing.py#L1-L221)
- [color_analysis.py:1-274](file://backend/apps/orders/services/color_analysis.py#L1-L274)
- [quotes.ts:1-36](file://frontend/src/lib/quotes.ts#L1-L36)

## Core Components
- PriceRule: Stores per-side pricing for combinations of media size, media type, color mode, and print quality. Wildcard “any” is supported; exact matches win over wildcards.
- PricingSettings: Singleton shop-wide configuration including duplex discount factor, minimum partial percent, and fallback price per side when no rule matches.
- LineQuote and Quote: Data structures representing individual line items and their subtotal in centavos.
- compute_quote(): Main entry point that normalises inputs, expands Auto mode, applies rule lookup, duplex discount, and aggregates totals.
- find_rule(): Database query that selects the most specific active rule using specificity scoring and effective date ordering.
- Color analysis helpers: Classify pages as color or mono, cache results, and provide effective page modes for Auto mode.
- Repricing orchestration: Ensures analysis is available, builds specs, calls compute_quote(), applies promotions, and persists results safely.

**Section sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:23-154](file://backend/apps/pricing/quotation.py#L23-L154)
- [color_analysis.py:249-274](file://backend/apps/orders/services/color_analysis.py#L249-L274)
- [repricing.py:153-221](file://backend/apps/orders/services/repricing.py#L153-L221)

## Architecture Overview
The quotation pipeline connects frontend input, order services, color analysis, pricing rules, and global settings to produce a stable, auditable quote.

```mermaid
sequenceDiagram
participant Client as "Client App"
participant API as "Order Quote Endpoint"
participant Reprice as "_calculate_quote()"
participant Analysis as "ensure_order_file_analysis()"
participant Engine as "compute_quote()"
participant Rules as "find_rule()"
participant Settings as "PricingSettings"
Client->>API : "POST /api/orders/quote/"
API->>Reprice : "Build specs from files"
Reprice->>Analysis : "Ensure analysis exists"
Analysis-->>Reprice : "Page modes (auto)"
Reprice->>Engine : "specs list"
Engine->>Settings : "Read duplex/fallback"
loop For each spec
Engine->>Rules : "Find most specific rule"
Rules-->>Engine : "PriceRule or None"
Engine->>Engine : "Apply duplex discount if sides=long/short"
Engine->>Engine : "Aggregate lines and subtotal"
end
Engine-->>Reprice : "Quote(lines, subtotal)"
Reprice-->>API : "Quote + promotion breakdown"
API-->>Client : "Final quote response"
```

**Diagram sources**
- [repricing.py:116-185](file://backend/apps/orders/services/repricing.py#L116-L185)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [models.py:48-90](file://backend/apps/pricing/models.py#L48-L90)

## Detailed Component Analysis

### compute_quote Function
Purpose:
- Normalise page counts, copies, labels, and print parameters.
- Expand Auto mode into mono and color groups based on explicit page_modes or color analysis.
- Look up the best matching PriceRule for each group.
- Apply duplex discount when double-sided printing is requested.
- Build LineQuote entries and compute the subtotal in centavos.

Key behaviours:
- Missing or invalid color_mode defaults to mono unless overridden by Auto expansion.
- Copies are clamped between 1 and 99.
- Double-sided detection uses sides values “long” or “short”.
- Fallback price per side is used when no rule matches.
- Auto mode charges missing or invalid modes conservatively as color.

Complexity:
- Per spec: O(P) to build page modes where P is page_count; then O(R) for rule lookup per group. Rule lookup is a single annotated database query.

Error handling:
- No exceptions raised inside compute_quote; it always returns a valid Quote.
- Invalid modes default to color to avoid undercharging.

Optimisations:
- Grouping mono and color pages reduces repeated rule lookups.
- Duplex discount is applied once per group before computing amount.

**Section sources**
- [quotation.py:94-154](file://backend/apps/pricing/quotation.py#L94-L154)

### Pricing Calculation Algorithms
Rule selection:
- Filters active rules matching media_size, media_type, color_mode, and print_quality, allowing “any” wildcard.
- Annotates specificity score counting exact field matches.
- Orders by highest specificity first, then most recent effective_date, then id.
- Returns the first match; if none, fallback_price_per_side is used.

Duplex discount:
- When sides is “long” or “short”, unit_price is multiplied by duplex_discount_factor and rounded to integer centavos.

Aggregation:
- Sides = pages × copies.
- Amount = sides × unit_price.
- Subtotal = sum of all line amounts.

Edge cases:
- If color_mode is not “color” or “mono” and not Auto, treated as color.
- If page_count is missing or zero, defaults to 1.
- If copies is missing or out of range, clamped to [1, 99].

**Section sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)

### Duplex Discount Application
- Duplex discount factor comes from PricingSettings.duplex_discount_factor.
- Applied only when sides is “long” or “short”.
- Unit price is rounded after multiplication to maintain integer centavo precision.

Validation and exposure:
- PricingSettingsView validates duplex_discount_factor must be a number between 0.0 and 1.0.
- GET is public; PUT requires shop admin.

**Section sources**
- [quotation.py:140-145](file://backend/apps/pricing/quotation.py#L140-L145)
- [views.py:123-184](file://backend/apps/pricing/views.py#L123-L184)
- [models.py:53-65](file://backend/apps/pricing/models.py#L53-L65)

### Integration with Color Analysis Results
Auto mode expansion:
- _page_modes reads explicit page_modes or falls back to color_analysis.pages[].mode.
- Supports both list and mapping formats keyed by page number.
- Invalid or missing modes default to color.

Effective page modes:
- effective_page_modes merges detected modes from analysis with user overrides.
- If requested color_mode is not Auto, uses the requested mode for selected pages.

Caching:
- ensure_order_file_analysis caches results by version/source hash and page count.
- Avoids reanalysis when content and metadata are unchanged.

Fallback safety:
- If analysis fails or times out, pages are treated as color with warnings.
- Missing analysis is conservatively charged as color.

**Section sources**
- [quotation.py:94-108](file://backend/apps/pricing/quotation.py#L94-L108)
- [color_analysis.py:114-191](file://backend/apps/orders/services/color_analysis.py#L114-L191)
- [color_analysis.py:203-239](file://backend/apps/orders/services/color_analysis.py#L203-L239)
- [color_analysis.py:249-274](file://backend/apps/orders/services/color_analysis.py#L249-L274)

### Quotation Lifecycle from Request to Final Price
End-to-end flow:
- Frontend builds QuoteFileInput carrying page_count, label, media parameters, color_mode, color_analysis, print_quality, sides, and copies.
- Order repricing ensures analysis exists and builds specs for each file.
- compute_quote expands Auto mode, looks up rules, applies duplex discount, and aggregates lines.
- Promotions are applied to the subtotal and persisted alongside quote_breakdown.
- Paid orders are protected via lock_pricing_order and recalculate_locked_quote to prevent unintended price changes.

```mermaid
flowchart TD
Start(["Request Received"]) --> BuildSpecs["Build specs from files"]
BuildSpecs --> EnsureAnalysis["Ensure analysis exists"]
EnsureAnalysis --> ComputeQuote["compute_quote(specs)"]
ComputeQuote --> ExpandAuto{"color_mode == 'auto'?"}
ExpandAuto --> |Yes| PageModes["Use page_modes or color_analysis"]
ExpandAuto --> |No| SingleMode["Use requested mode"]
PageModes --> FindRule["find_rule(media, type, mode, quality)"]
SingleMode --> FindRule
FindRule --> ApplyDuplex{"sides in ('long','short')?"}
ApplyDuplex --> |Yes| Discount["unit_price *= duplex_discount_factor"]
ApplyDuplex --> |No| SkipDiscount["Keep unit_price"]
Discount --> Aggregate["Compute sides and amount"]
SkipDiscount --> Aggregate
Aggregate --> Promotions["Apply snapshotted promotions"]
Promotions --> Persist["Persist quote_breakdown and totals"]
Persist --> End(["Return Quote"])
```

**Diagram sources**
- [repricing.py:116-185](file://backend/apps/orders/services/repricing.py#L116-L185)
- [repricing.py:188-221](file://backend/apps/orders/services/repricing.py#L188-L221)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)

**Section sources**
- [quotes.ts:21-36](file://frontend/src/lib/quotes.ts#L21-L36)
- [repricing.py:116-221](file://backend/apps/orders/services/repricing.py#L116-L221)

### Concrete Examples of Quote Calculations
- Monochrome A4 plain paper, normal quality, single-sided:
  - Pages × copies × price_per_page.
  - Example test path: simple quote with mono mode.
- Color vs monochrome mixed pages in Auto mode:
  - Mono pages priced at mono rate; color pages priced at color rate.
  - Example test path: auto quote itemises color and mono pages.
- Duplex printing:
  - Unit price multiplied by duplex_discount_factor and rounded.
  - Example test path: duplex discount applied to total.
- Fallback pricing when no rule matches:
  - Uses fallback_price_per_side from PricingSettings.
  - Example test path: fallback price from DB when no rule matches.
- Large quantities and copy limits:
  - Copies clamped to [1, 99]; page_count defaults to at least 1.

These scenarios are validated by tests covering rule matching, wildcard fallbacks, Auto mode expansion, duplex discount, and fallback pricing.

**Section sources**
- [tests.py:107-149](file://backend/apps/pricing/tests.py#L107-L149)
- [tests.py:150-160](file://backend/apps/pricing/tests.py#L150-L160)
- [tests.py:253-263](file://backend/apps/pricing/tests.py#L253-L263)
- [orders_tests.py:40-59](file://backend/apps/orders/tests.py#L40-L59)

## Dependency Analysis
Component relationships:
- compute_quote depends on PricingSettings and PriceRule.
- find_rule performs an annotated query on PriceRule with wildcard support and specificity scoring.
- Repricing orchestrates color analysis, quoting, promotions, and persistence.
- Color analysis provides effective page modes and caches results.
- Frontend supplies color_analysis to enable accurate Auto-mode quoting.

Potential coupling:
- Repricing imports compute_quote and line_quote_data tightly; changes to Quote structure affect downstream serialization.
- Color analysis is decoupled but referenced by repricing; failures are logged and handled conservatively.

Circular dependencies:
- Avoided by keeping OrderFileTypes constants separate from models.

External integrations:
- PDF/image rendering libraries used by color analysis.
- Django ORM for rule lookup and settings retrieval.

```mermaid
classDiagram
class PricingSettings {
+duplex_discount_factor
+min_partial_percent
+fallback_price_per_side
+get_solo()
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
class Quote {
+lines
+subtotal
+subtotal_peso
}
class LineQuote {
+label
+pages
+copies
+unit_price
+sides
+amount
+color_mode
+kind
+quantity
+unit_label
+product_id
}
class QuotationEngine {
+compute_quote(specs)
+find_rule(media_size, media_type, color_mode, print_quality)
+_page_modes(spec, page_count)
+line_quote_data(line)
}
class RepricingService {
+_calculate_quote(order, force_analysis)
+reprice_order(order, force_analysis)
+recalculate_locked_quote(order)
+quote_after_file_replacement(order, order_file, page_count, analysis)
}
class ColorAnalysis {
+ensure_order_file_analysis(order_file, force)
+effective_page_modes(order_file, spec)
+analyze_pdf(content, source, page_count)
+analyze_image(content, source)
}
QuotationEngine --> PricingSettings : "reads knobs"
QuotationEngine --> PriceRule : "looks up rules"
RepricingService --> QuotationEngine : "calls compute_quote"
RepricingService --> ColorAnalysis : "ensures analysis"
Quote o-- LineQuote : "contains"
```

**Diagram sources**
- [quotation.py:23-154](file://backend/apps/pricing/quotation.py#L23-L154)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [repricing.py:116-221](file://backend/apps/orders/services/repricing.py#L116-L221)
- [color_analysis.py:114-274](file://backend/apps/orders/services/color_analysis.py#L114-L274)

**Section sources**
- [quotation.py:23-154](file://backend/apps/pricing/quotation.py#L23-L154)
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [repricing.py:116-221](file://backend/apps/orders/services/repricing.py#L116-L221)
- [color_analysis.py:114-274](file://backend/apps/orders/services/color_analysis.py#L114-L274)

## Performance Considerations
- Rule lookup efficiency:
  - Single annotated query with specificity scoring avoids multiple round-trips.
  - Indexing strategy should cover (media_size, media_type, color_mode, print_quality, is_active).
- Duplex discount rounding:
  - Integer arithmetic prevents float drift; rounding occurs once per group.
- Auto mode grouping:
  - Grouping mono and color pages minimizes repeated rule lookups.
- Color analysis caching:
  - Version/source hash and page count checks skip redundant analysis.
  - Time and pixel limits protect against large or slow PDFs.
- Copy clamping:
  - Prevents extreme values from inflating computation.

Recommendations:
- Add database indexes on frequently filtered fields.
- Cache PricingSettings singleton in application memory if read frequency is high.
- Batch analysis for multi-file orders to reduce I/O overhead.
- Monitor analysis timeouts and log warnings for pages treated as color.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unexpected high subtotal:
  - Check whether Auto mode defaulted pages to color due to missing or invalid page_modes or failed analysis.
  - Verify color_analysis.pages and confidence levels.
- Duplex discount not applied:
  - Confirm sides is “long” or “short”; verify PricingSettings.duplex_discount_factor is within [0.0, 1.0].
- Fallback pricing triggered:
  - Inspect PriceRule coverage for the given combination; ensure at least one active rule or set fallback_price_per_side.
- Paid order repricing blocked:
  - Use financial adjustments instead of repricing; check lock_pricing_order and recalculate_locked_quote behavior.
- Analysis failures:
  - Review logs for PDF/image analysis errors; confirm MAX_ANALYSIS_SECONDS and MAX_RENDER_PIXELS thresholds.

Debugging steps:
- Validate PricingSettings via the public GET endpoint and admin PUT endpoint.
- Inspect computed quote_breakdown for line-level details.
- Force reanalysis with force_analysis=True to refresh stale results.
- Use tests to reproduce scenarios like duplex discount, Auto mode expansion, and fallback pricing.

**Section sources**
- [views.py:97-184](file://backend/apps/pricing/views.py#L97-L184)
- [repricing.py:39-113](file://backend/apps/orders/services/repricing.py#L39-L113)
- [color_analysis.py:114-191](file://backend/apps/orders/services/color_analysis.py#L114-L191)
- [tests.py:107-149](file://backend/apps/pricing/tests.py#L107-L149)

## Conclusion
The quotation engine delivers precise, auditable pricing by combining configurable rules, robust Auto mode expansion, and safe fallbacks. Duplex discounts are consistently applied, and color analysis integration ensures customers are never undercharged. The system balances performance through efficient rule lookup, grouping, and caching while providing clear error handling and diagnostics for complex pricing scenarios.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Appendix A: Key Data Structures
- LineQuote: Represents a single quoted line with label, pages, copies, unit_price, sides, amount, color_mode, kind, quantity, unit_label, product_id.
- Quote: Aggregates lines and subtotal in centavos; exposes subtotal_peso.

**Section sources**
- [quotation.py:23-46](file://backend/apps/pricing/quotation.py#L23-L46)

### Appendix B: Configuration Options
- PricingSettings:
  - duplex_discount_factor: Multiplier for double-sided jobs (0.0–1.0).
  - min_partial_percent: Minimum down payment percentage.
  - fallback_price_per_side: Centavos per printed side when no rule matches.

**Section sources**
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [views.py:123-184](file://backend/apps/pricing/views.py#L123-L184)

### Appendix C: API and Frontend Integration
- Public GET and admin-only PUT for PricingSettings.
- Frontend carries color_analysis into quote requests to enable accurate Auto-mode pricing.

**Section sources**
- [views.py:97-184](file://backend/apps/pricing/views.py#L97-L184)
- [quotes.ts:21-36](file://frontend/src/lib/quotes.ts#L21-L36)