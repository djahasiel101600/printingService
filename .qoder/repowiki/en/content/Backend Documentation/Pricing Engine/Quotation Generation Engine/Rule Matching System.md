# Rule Matching System

<cite>
**Referenced Files in This Document**
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [models.py](file://backend/apps/pricing/models.py)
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
This document explains the price rule matching system used to compute printing quotes. The core is a specificity-based matching algorithm implemented by the find_rule function, which selects the most specific active PriceRule for a given print specification. Wildcard support uses the literal value "any" on any field. Rules are queried with Django ORM using Q objects, annotated with a computed specificity score, and ordered first by specificity (most specific first), then by effective date (most recent first), and finally by primary key for deterministic tie-breaking. If no rule matches, quoting falls back to a configurable fallback price from PricingSettings.

## Project Structure
The pricing logic lives under backend/apps/pricing:
- models.py defines PriceRule and PricingSettings.
- quotation.py implements the quote engine and the find_rule matching algorithm.
- tests.py validates behavior including wildcard rules, active filtering, fallback pricing, and auto color/mono expansion.

```mermaid
graph TB
subgraph "Pricing App"
M["models.py<br/>PriceRule, PricingSettings"]
Q["quotation.py<br/>find_rule, compute_quote"]
T["tests.py<br/>Behavioral validation"]
end
Q --> M
T --> Q
T --> M
```

**Diagram sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [tests.py:117-123](file://backend/apps/pricing/tests.py#L117-L123)

**Section sources**
- [models.py:1-78](file://backend/apps/pricing/models.py#L1-L78)
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [tests.py:1-263](file://backend/apps/pricing/tests.py#L1-L263)

## Core Components
- PriceRule: Stores per-side prices for combinations of media_size, media_type, color_mode, and print_quality. Supports "any" wildcards, an effective_date timestamp, and an is_active flag. A unique constraint prevents duplicate combinations.
- PricingSettings: Singleton configuration holding duplex discount factor, minimum partial percent, and fallback price per side when no rule matches.
- find_rule(media_size, media_type, color_mode, print_quality): Returns the most specific active PriceRule or None if none match.
- compute_quote(specs): Expands auto color modes, groups pages, calls find_rule per group, applies duplex discounts, and aggregates line items into a Quote.

Key responsibilities:
- Specificity scoring via annotated CASE expressions.
- Effective date precedence among equally specific rules.
- Active-only filtering.
- Fallback to PricingSettings when no rule matches.

**Section sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)

## Architecture Overview
The matching pipeline is a single database query that filters candidate rules, annotates each row with a specificity score, orders by specificity and effectiveness, and returns the top result.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Quotation as "quotation.find_rule"
participant DB as "Django ORM / Database"
Caller->>Quotation : find_rule(media_size, media_type, color_mode, print_quality)
Quotation->>DB : Filter active rules with Q(...) OR "any" per field
Quotation->>DB : Annotate specificity = sum(Case(...))
Quotation->>DB : Order by -specificity, -effective_date, id
DB-->>Quotation : First matching rule or None
Quotation-->>Caller : PriceRule or None
```

**Diagram sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)

## Detailed Component Analysis

### find_rule: Specificity-Based Matching Algorithm
- Wildcard support: Each field accepts either an exact value or the literal "any". The filter combines exact-match Q objects with OR "any" conditions per field.
- Field-specificity scoring: For each field, annotate 1 point if the rule’s value equals the requested value; otherwise 0. Sum across all four fields to get a total specificity score between 0 and 4.
- Effective date precedence: Among rules with equal specificity, prefer the most recent effective_date. Primary key id is used as a final tie-breaker for determinism.
- Active status filtering: Only rules with is_active=True are considered.
- Return semantics: Returns the first rule after ordering, or None if no active rule matches.

```mermaid
flowchart TD
Start(["Start find_rule"]) --> BuildQ["Build Q filters:<br/>exact OR 'any' per field<br/>+ is_active=True"]
BuildQ --> Annotate["Annotate specificity:<br/>sum(Case(field==value ? 1 : 0))"]
Annotate --> Order["Order by:<br/>-specificity, -effective_date, id"]
Order --> Pick{"Any rows?"}
Pick --> |Yes| ReturnFirst["Return first rule"]
Pick --> |No| ReturnNone["Return None"]
ReturnFirst --> End(["End"])
ReturnNone --> End
```

**Diagram sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)

**Section sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)

### PriceRule Model and Constraints
- Fields: media_size, media_type, color_mode, print_quality, price_per_page (centavos), effective_date (auto_now_add), is_active (default True).
- Ordering: Default model Meta ordering is by -effective_date, id.
- Uniqueness: UniqueConstraint on the combination of the four matching fields ensures one rule per exact combination.
- Validation: price_per_page must be at least 1 centavo.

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
PriceRule --> PricingSettings : "fallback pricing"
```

**Diagram sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

**Section sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

### compute_quote: Auto Mode Expansion and Fallback
- Auto mode expansion: When color_mode is "auto", page_modes are normalized and grouped into mono and color segments. Missing or invalid modes default to color.
- Per-group lookup: For each group, find_rule is called with the concrete color_mode.
- Duplex discount: If sides is long or short, unit_price is multiplied by the configured duplex_discount_factor and rounded.
- Fallback: If find_rule returns None, use PricingSettings.fallback_price_per_side.

```mermaid
flowchart TD
CStart(["compute_quote(specs)"]) --> LoopSpec["For each spec"]
LoopSpec --> Normalize["Normalize page_count, copies,<br/>color_mode, media fields"]
Normalize --> AutoCheck{"color_mode == 'auto'?"}
AutoCheck --> |Yes| Expand["Expand page_modes into mono/color groups"]
AutoCheck --> |No| SingleGroup["Single group based on requested mode"]
Expand --> GroupLoop["For each (mode, count)"]
SingleGroup --> GroupLoop
GroupLoop --> Lookup["rule = find_rule(...)"]
Lookup --> UsePrice{"rule found?"}
UsePrice --> |Yes| ApplyDuplex["Apply duplex discount if applicable"]
UsePrice --> |No| Fallback["Use fallback_price_per_side"]
ApplyDuplex --> AddLine["Append LineQuote"]
Fallback --> AddLine
AddLine --> NextSpec{"More specs?"}
NextSpec --> |Yes| LoopSpec
NextSpec --> |No| CEnd(["Return Quote"])
```

**Diagram sources**
- [quotation.py:94-154](file://backend/apps/pricing/quotation.py#L94-L154)

**Section sources**
- [quotation.py:94-154](file://backend/apps/pricing/quotation.py#L94-L154)

### Rule Hierarchies and Fallback Mechanisms
- Exact match preferred: A rule with all four fields set to exact values scores highest (specificity 4).
- Progressive relaxation: Rules with fewer exact fields still match but score lower. Example hierarchies:
  - Most specific: ps_a4 / pt_plainpaper / mono / normal
  - Less specific: ps_a4 / pt_plainpaper / mono / any
  - Least specific: any / any / any / any
- Effective date precedence: Among equally specific rules, the newest effective_date wins.
- Fallback: If no active rule matches, compute_quote uses PricingSettings.fallback_price_per_side. Tests confirm this behavior when rules are deactivated or absent.

**Section sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [tests.py:117-123](file://backend/apps/pricing/tests.py#L117-L123)
- [tests.py:253-263](file://backend/apps/pricing/tests.py#L253-L263)

## Dependency Analysis
- quotation.find_rule depends on:
  - PriceRule model fields and constraints.
  - Django ORM Q objects for flexible filtering.
  - Case/When annotations for specificity scoring.
  - Ordering by annotated specificity, effective_date, and id.
- compute_quote depends on:
  - PricingSettings singleton for duplex discount and fallback price.
  - find_rule for per-mode pricing.

```mermaid
graph LR
FR["find_rule"] --> PR["PriceRule"]
FR --> ORM["Django ORM<br/>Q, Case, When"]
CQ["compute_quote"] --> FR
CQ --> PS["PricingSettings"]
```

**Diagram sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

**Section sources**
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

## Performance Considerations
- Single-query matching: find_rule builds one filtered queryset with Q conditions and performs annotation and ordering in the database, minimizing Python-side processing.
- Indexing recommendations:
  - Consider indexes on is_active plus the four matching fields to accelerate filtering.
  - Indexes on effective_date can improve ordering performance.
- Annotation cost: The CASE-based specificity annotation is lightweight and executed in SQL.
- Avoid N+1 queries: find_rule returns a single object; ensure callers do not trigger additional queries unnecessarily.
- Cache PricingSettings: PricingSettings.get_solo() uses get_or_create(pk=1); consider application-level caching if accessed frequently.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and how to diagnose them:
- No rule matches:
  - Verify is_active=True for intended rules.
  - Confirm exact values or "any" wildcards align with input fields.
  - Check effective_date ordering; newer rules win ties.
  - If none match, compute_quote will use fallback_price_per_side from PricingSettings.
- Unexpected specificity:
  - Ensure all four fields are present in inputs; missing values default to "any" in compute_quote, lowering specificity.
  - Validate vocabulary: tests enforce allowed values for media_size, media_type, color_mode, print_quality.
- Duplex discount not applied:
  - Ensure sides is "long" or "short" in the spec.
  - Confirm PricingSettings.duplex_discount_factor is set correctly.
- Duplicate rule errors:
  - UniqueConstraint on the four matching fields rejects duplicates; update existing rules instead of creating new ones.

Validation and test references:
- Wildcard rules accepted and matched.
- Deactivating a rule causes fallback pricing.
- Auto mode expands into mono and color lines and charges missing modes as color.

**Section sources**
- [tests.py:117-123](file://backend/apps/pricing/tests.py#L117-L123)
- [tests.py:124-149](file://backend/apps/pricing/tests.py#L124-L149)
- [tests.py:242-246](file://backend/apps/pricing/tests.py#L242-L246)
- [tests.py:253-263](file://backend/apps/pricing/tests.py#L253-L263)

## Conclusion
The price rule matching system uses a clear, database-driven specificity algorithm to select the best active rule for a print job. Wildcard "any" values enable broad coverage, while exact matches take precedence. Effective date ensures the latest rule wins among equals, and a robust fallback guarantees quoting never fails. The design keeps complexity in SQL through Q filters and CASE annotations, making it efficient and predictable. Tests validate wildcard support, active filtering, auto mode expansion, and fallback behavior, providing confidence in real-world usage.

[No sources needed since this section summarizes without analyzing specific files]