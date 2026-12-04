# Core Calculation Logic

<cite>
**Referenced Files in This Document**
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [models.py](file://backend/apps/pricing/models.py)
- [tests.py](file://backend/apps/pricing/tests.py)
- [serializers.py](file://backend/apps/pricing/serializers.py)
- [PageColorReview.tsx](file://frontend/src/components/PageColorReview.tsx)
- [constants.ts](file://frontend/src/lib/constants.ts)
- [auto-color-ui.test.tsx](file://frontend/src/test/auto-color-ui.test.tsx)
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
This document explains the core quotation calculation logic used to compute per-side print pricing. It focuses on:
- The compute_quote algorithm for processing print specifications
- Page mode expansion from "auto" into concrete color and mono modes
- Duplex discount application
- Per-side pricing calculations
- LineQuote and Quote data structures, their fields, and relationships
- The _page_modes helper for normalizing per-page color modes from various input formats
- Concrete examples, error handling, and performance considerations for large document sets

## Project Structure
The quotation engine lives in the pricing app under backend/apps/pricing. Key files:
- Backend logic: quotation.py (engine), models.py (PriceRule, PricingSettings), serializers.py (validation helpers)
- Frontend UI that consumes quote lines and displays auto color analysis: PageColorReview.tsx, constants.ts, auto-color-ui.test.tsx
- Tests demonstrating behavior: tests.py

```mermaid
graph TB
subgraph "Backend Pricing App"
Q["quotation.py<br/>compute_quote, _page_modes, find_rule"]
M["models.py<br/>PriceRule, PricingSettings"]
S["serializers.py<br/>PriceRuleSerializer validation"]
end
subgraph "Frontend"
FUI["PageColorReview.tsx<br/>Auto page colors UI"]
FC["constants.ts<br/>colorModeLabel, labels"]
FT["auto-color-ui.test.tsx<br/>UI assertions"]
end
Q --> M
S --> M
FUI --> FC
FT --> FUI
```

**Diagram sources**
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [models.py:1-78](file://backend/apps/pricing/models.py#L1-L78)
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)
- [constants.ts:284-399](file://frontend/src/lib/constants.ts#L284-L399)
- [auto-color-ui.test.tsx:111-145](file://frontend/src/test/auto-color-ui.test.tsx#L111-L145)

**Section sources**
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [models.py:1-78](file://backend/apps/pricing/models.py#L1-L78)
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)
- [constants.ts:284-399](file://frontend/src/lib/constants.ts#L284-L399)
- [auto-color-ui.test.tsx:111-145](file://frontend/src/test/auto-color-ui.test.tsx#L111-L145)

## Core Components
- compute_quote(specs): Main entry point that iterates over specs, expands "auto" into concrete modes, applies duplex discounts, looks up price rules, and returns a Quote with itemized LineQuote entries.
- _page_modes(spec, page_count): Normalizes per-page color modes from list, mapping, or analysis results; invalid or missing entries default to "color".
- find_rule(media_size, media_type, color_mode, print_quality): Selects the most specific active PriceRule using wildcard "any" matching and specificity scoring.
- Data structures:
  - LineQuote: Represents one line in the quote with label, pages, copies, unit_price, sides, amount, color_mode, kind, quantity, unit_label, product_id.
  - Quote: Aggregates lines and subtotal (in centavos), plus a convenience property for peso conversion.

Key behaviors:
- Total sides = pages × copies
- Double-sided printing applies PricingSettings.duplex_discount_factor to the per-side unit price
- If no rule matches, PricingSettings.fallback_price_per_side is used
- Auto mode splits pages into mono and color groups; missing analysis defaults to color

**Section sources**
- [quotation.py:23-45](file://backend/apps/pricing/quotation.py#L23-L45)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [quotation.py:94-107](file://backend/apps/pricing/quotation.py#L94-L107)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

## Architecture Overview
The quotation pipeline integrates frontend user inputs with backend pricing rules and settings.

```mermaid
sequenceDiagram
participant Client as "Client UI"
participant API as "Pricing API"
participant Engine as "compute_quote"
participant Modes as "_page_modes"
participant Rules as "find_rule"
participant DB as "PriceRule / PricingSettings"
Client->>API : POST /api/orders/quote/ {files : [...]}
API->>Engine : compute_quote(specs)
loop For each spec
Engine->>Modes : _page_modes(spec, page_count)
Modes-->>Engine : normalized modes list
Engine->>Rules : find_rule(media_size, media_type, mode, quality)
Rules->>DB : Query active rules with wildcard "any"
DB-->>Rules : Most specific rule or None
Rules-->>Engine : PriceRule or None
Engine->>Engine : Apply duplex discount if double-sided
Engine->>Engine : Compute sides and amount
end
Engine-->>API : Quote(lines, subtotal)
API-->>Client : JSON quote breakdown
```

**Diagram sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [quotation.py:94-107](file://backend/apps/pricing/quotation.py#L94-L107)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

## Detailed Component Analysis

### compute_quote Algorithm
- Input: list of spec dicts with keys like page_count, copies, color_mode, media_size, media_type, print_quality, sides, label, page_modes, color_analysis
- Processing:
  - Normalize page_count (min 1), copies (clamp 1..99), requested color_mode (default "mono"), media fields (default "any"), print_quality (default "any")
  - Detect double-sided when sides is "long" or "short"
  - If requested == "auto":
    - Call _page_modes to get per-page modes
    - Group by mode ("mono", "color") and count pages per group
  - Else:
    - Use requested mode if valid, else fallback to "color"
  - For each group:
    - Lookup rule via find_rule
    - Unit price = rule.price_per_page or fallback_price_per_side
    - If double-sided: round(unit_price * duplex_discount_factor)
    - sides = count × copies
    - Append LineQuote with label suffix for mixed auto quotes
  - Return Quote with lines and subtotal sum of amounts

```mermaid
flowchart TD
Start(["Start compute_quote"]) --> ReadSpec["Read spec fields<br/>page_count, copies, color_mode,<br/>media_size, media_type, print_quality, sides, label"]
ReadSpec --> Clamp["Clamp page_count >= 1<br/>copies in [1,99]"]
Clamp --> CheckAuto{"requested == 'auto'?"}
CheckAuto --> |Yes| GetModes["_page_modes(spec, page_count)"]
GetModes --> GroupModes["Group modes into ('mono', count) and ('color', count)"]
CheckAuto --> |No| SingleMode["Use requested mode or 'color'"]
SingleMode --> LoopGroups["Iterate groups"]
GroupModes --> LoopGroups
LoopGroups --> FindRule["find_rule(media_size, media_type, mode, print_quality)"]
FindRule --> PriceCalc["unit_price = rule.price_per_page or fallback"]
PriceCalc --> DuplexCheck{"double_sided?"}
DuplexCheck --> |Yes| ApplyDiscount["unit_price = round(unit_price * duplex_discount_factor)"]
DuplexCheck --> |No| CalcSides
ApplyDiscount --> CalcSides["sides = count * copies"]
CalcSides --> BuildLine["Build LineQuote with label suffix for mixed auto"]
BuildLine --> Accumulate["Accumulate lines"]
Accumulate --> MoreSpecs{"More specs?"}
MoreSpecs --> |Yes| ReadSpec
MoreSpecs --> |No| ReturnQuote["Return Quote(lines, subtotal)"]
```

**Diagram sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [quotation.py:94-107](file://backend/apps/pricing/quotation.py#L94-L107)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

**Section sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)

### _page_modes Helper
- Purpose: Normalize per-page color modes from multiple input formats safely
- Inputs:
  - spec.get("page_modes"): can be a list in page order or a mapping of page numbers to modes
  - If absent, falls back to spec.get("color_analysis", {}).get("pages") list of entries with "mode"
- Normalization steps:
  - If raw is dict: convert to list by looking up str(number) or number for each page 1..page_count
  - If not list/tuple: reset to empty list
  - Truncate to page_count and pad missing entries with "color"
  - Replace any invalid mode with "color"
- Result: A list of length page_count containing only "color" or "mono"

```mermaid
flowchart TD
Start(["_page_modes(spec, page_count)"]) --> Raw["raw = spec.get('page_modes')"]
Raw --> HasRaw{"raw is None?"}
HasRaw --> |Yes| FromAnalysis["analysis = spec.get('color_analysis') or {}<br/>raw = [entry['mode'] for entry in analysis.get('pages') or []]"]
HasRaw --> |No| TypeCheck
FromAnalysis --> TypeCheck{"isinstance(raw, dict)?"}
TypeCheck --> |Yes| DictToList["raw = [raw.get(str(n), raw.get(n)) for n in range(1, page_count+1)]"]
TypeCheck --> |No| ListCheck
DictToList --> ListCheck{"isinstance(raw, (list,tuple))?"}
ListCheck --> |No| Reset["raw = []"]
ListCheck --> |Yes| Normalize["Normalize modes:<br/>valid? keep, else 'color'<br/>truncate to page_count<br/>pad missing with 'color'"]
Reset --> Normalize
Normalize --> Return(["Return list[str] of modes"])
```

**Diagram sources**
- [quotation.py:94-107](file://backend/apps/pricing/quotation.py#L94-L107)

**Section sources**
- [quotation.py:94-107](file://backend/apps/pricing/quotation.py#L94-L107)

### Data Structures: LineQuote and Quote
- LineQuote fields:
  - label: string shown in UI; may include " — Color" or " — Black & white" suffix for mixed auto quotes
  - pages: int | None; pages counted for this line
  - copies: int | None; copies applied
  - unit_price: int; centavos per printed side or catalogue unit
  - sides: int | None; total printed sides (pages × copies)
  - amount: int; centavos total for this line
  - color_mode: str | None; concrete mode ("color" or "mono")
  - kind: str; default "custom"
  - quantity: int | None; optional catalogue quantity
  - unit_label: str | None; optional unit label
  - product_id: int | None; optional product reference
- Quote fields:
  - lines: list[LineQuote]
  - subtotal: int; centavos total across all lines
  - subtotal_peso: float; convenience property returning subtotal / 100

Relationships:
- Quote aggregates multiple LineQuote entries
- Each LineQuote represents a concrete pricing segment (e.g., mono vs color pages)

**Section sources**
- [quotation.py:23-45](file://backend/apps/pricing/quotation.py#L23-L45)

### Price Rule Lookup and Specificity
- find_rule filters active PriceRule rows where each field either exactly matches or uses wildcard "any"
- Annotates each match with a specificity score based on exact matches per field
- Orders by descending specificity, then descending effective_date, then id
- Returns the first match; if none, caller uses fallback_price_per_side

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
+subtotal_peso() float
}
Quote --> LineQuote : "contains"
PricingSettings --> PriceRule : "fallback price when no rule matches"
```

**Diagram sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [quotation.py:23-45](file://backend/apps/pricing/quotation.py#L23-L45)

**Section sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

### Concrete Examples
- Auto mode with explicit page_modes:
  - Spec: page_count=3, copies=2, color_mode="auto", page_modes=["mono","color","mono"]
  - Groups: mono=2 pages, color=1 page
  - With rules mono=300c, color=600c: subtotal = (2×300 + 1×600) × 2 = 1800c
  - Lines: ["mono", "color"], pages=[2,1]
- Missing or invalid modes:
  - Spec: page_count=2, color_mode="auto", page_modes=["invalid"]
  - Invalid modes default to "color"
  - With rule color=600c: subtotal = 2×600 = 1200c
- Duplex discount:
  - Spec: page_count=10, sides="long", rule mono=300c, duplex factor=0.5
  - unit_price = round(300 × 0.5) = 150c
  - subtotal = 150 × 10 = 1500c
- No matching rule:
  - Uses PricingSettings.fallback_price_per_side (default 500c)
  - Spec: page_count=4, copies=2 → subtotal = 4×2×500 = 4000c

These behaviors are validated in tests.

**Section sources**
- [tests.py:107-122](file://backend/apps/pricing/tests.py#L107-L122)
- [tests.py:124-148](file://backend/apps/pricing/tests.py#L124-L148)

### Error Handling for Invalid Inputs
- _page_modes:
  - Invalid modes replaced with "color"
  - Non-list/tuple raw values reset to empty list
  - Missing analysis defaults to empty list, padded with "color"
- compute_quote:
  - Copies clamped to [1,99]; page_count minimum 1
  - Unknown color_mode treated as "color"
  - No rule match falls back to PricingSettings.fallback_price_per_side
- Serializers validate PriceRule fields:
  - Reject unknown Epson codes unless "any"
  - Enforce price_per_page ≥ 1
  - Prevent duplicate combinations

**Section sources**
- [quotation.py:94-107](file://backend/apps/pricing/quotation.py#L94-L107)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [serializers.py:27-71](file://backend/apps/pricing/serializers.py#L27-L71)

### Performance Considerations for Large Document Sets
- Time complexity:
  - _page_modes: O(page_count) normalization and padding
  - compute_quote: O(S × G × R) where S is number of specs, G is groups per spec (mono/color), R is rule lookup cost
  - find_rule: single filtered query with annotation; ordering by specificity and effective_date
- Space complexity:
  - O(P) for normalized modes list per spec
  - O(L) for lines in Quote
- Optimizations:
  - Avoid repeated expensive operations by batching specs where possible
  - Cache PricingSettings singleton access (already via get_solo)
  - Ensure PriceRule indexes on active flags and effective_date for efficient queries
  - Limit page_count and copies to bounded ranges to prevent excessive allocations

[No sources needed since this section provides general guidance]

## Dependency Analysis
- compute_quote depends on:
  - PricingSettings.get_solo() for global knobs (duplex_discount_factor, fallback_price_per_side)
  - find_rule which queries PriceRule objects
- Frontend components consume LineQuote fields for display:
  - PageColorReview.tsx shows detected and effective modes, manual overrides, and counts
  - constants.ts provides labels for color modes and other UI text
  - auto-color-ui.test.tsx asserts UI rendering of mixed auto quotes

```mermaid
graph LR
CQ["compute_quote"] --> PS["PricingSettings"]
CQ --> FR["find_rule"]
FR --> PR["PriceRule"]
UI["PageColorReview.tsx"] --> LQ["LineQuote fields"]
UI --> CT["constants.ts labels"]
TEST["auto-color-ui.test.tsx"] --> UI
```

**Diagram sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)
- [constants.ts:284-399](file://frontend/src/lib/constants.ts#L284-L399)
- [auto-color-ui.test.tsx:111-145](file://frontend/src/test/auto-color-ui.test.tsx#L111-L145)

**Section sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [PageColorReview.tsx:63-177](file://frontend/src/components/PageColorReview.tsx#L63-L177)
- [constants.ts:284-399](file://frontend/src/lib/constants.ts#L284-L399)
- [auto-color-ui.test.tsx:111-145](file://frontend/src/test/auto-color-ui.test.tsx#L111-L145)

## Performance Considerations
- Keep page_count and copies within reasonable bounds; copies are clamped to 99 max
- Prefer explicit page_modes or color_analysis to avoid repeated analysis overhead
- Ensure PriceRule entries are well-indexed and active flags are set appropriately
- Batch multiple specs in a single compute_quote call to minimize repeated settings lookups

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Unexpected high costs:
  - Verify color_mode is not "auto" with many unanalyzed pages (defaults to color)
  - Check PricingSettings.fallback_price_per_side value
- Duplex discount not applied:
  - Ensure sides is "long" or "short"
  - Confirm PricingSettings.duplex_discount_factor is correct
- Mixed auto quotes labeling:
  - Labels include " — Color" or " — Black & white" only when both groups exist
- Validation errors on PriceRule creation:
  - Use known Epson codes or "any"
  - Ensure price_per_page ≥ 1
  - Avoid duplicate combinations

**Section sources**
- [quotation.py:94-107](file://backend/apps/pricing/quotation.py#L94-L107)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [serializers.py:27-71](file://backend/apps/pricing/serializers.py#L27-L71)
- [tests.py:107-122](file://backend/apps/pricing/tests.py#L107-L122)

## Conclusion
The quotation engine computes accurate, itemized quotes by expanding auto color modes, applying duplex discounts, and selecting the most specific price rules. The _page_modes helper ensures robust normalization of per-page modes, while LineQuote and Quote structures provide clear, consumable outputs. Proper validation and fallbacks ensure quoting never fails outright, even with incomplete or invalid inputs. For large document sets, bounding inputs and leveraging indexed rules keeps performance predictable.

[No sources needed since this section summarizes without analyzing specific files]