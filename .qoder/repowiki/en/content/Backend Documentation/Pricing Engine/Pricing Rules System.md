# Pricing Rules System

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/pricing/models.py)
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [serializers.py](file://backend/apps/pricing/serializers.py)
- [views.py](file://backend/apps/pricing/views.py)
- [constants.py](file://backend/apps/printing/constants.py)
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
This document explains the pricing rules system used to compute print quotes. It covers the PriceRule model, field definitions, effective date handling, centavos-based pricing storage, unique constraints, and the progressive relaxation lookup algorithm that guarantees a price even when an exact match is missing. It also documents validation, API access control, and best practices for maintaining consistent pricing.

## Project Structure
The pricing subsystem lives under the pricing application and integrates with printing constants:

- Data model and settings: `backend/apps/pricing/models.py`
- Quotation engine and rule lookup: `backend/apps/pricing/quotation.py`
- Serializer validation and allowed codes: `backend/apps/pricing/serializers.py`
- REST endpoints and permissions: `backend/apps/pricing/views.py`
- Epson code reference used by serializers: `backend/apps/printing/constants.py`

```mermaid
graph TB
subgraph "Pricing App"
M["PriceRule / PricingSettings<br/>models.py"]
Q["Quotation Engine<br/>quotation.py"]
S["Serializer Validation<br/>serializers.py"]
V["REST Views<br/>views.py"]
end
subgraph "Printing App"
C["Epson Codes<br/>constants.py"]
end
V --> S
S --> C
Q --> M
V --> M
```

**Diagram sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:48-90](file://backend/apps/pricing/quotation.py#L48-L90)
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [views.py:33-96](file://backend/apps/pricing/views.py#L33-L96)
- [constants.py:13-68](file://backend/apps/printing/constants.py#L13-L68)

**Section sources**
- [models.py:1-78](file://backend/apps/pricing/models.py#L1-L78)
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [views.py:1-185](file://backend/apps/pricing/views.py#L1-L185)
- [constants.py:1-111](file://backend/apps/printing/constants.py#L1-L111)

## Core Components
- PriceRule: stores per-side prices for combinations of media size, media type, color mode, and print quality. Prices are stored as integers in centavos to avoid floating-point rounding issues.
- PricingSettings: shop-wide knobs such as duplex discount factor, minimum partial payment percentage, and fallback price per side when no rule matches.
- Quotation engine: computes quotes using active rules, applies wildcard matching, specificity ranking, and fallback pricing.
- Serializers: validate input values against known Epson codes and enforce uniqueness of rule combinations.
- Views: expose read/write APIs with appropriate permissions and audit logging.

Key responsibilities:
- Model layer defines schema, ordering, and database-level uniqueness.
- Serializer layer validates user input before persistence.
- Quotation layer performs efficient SQL-based matching and returns integer-centavo amounts.
- View layer enforces role-based access and logs changes.

**Section sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [views.py:33-96](file://backend/apps/pricing/views.py#L33-L96)

## Architecture Overview
The pricing system follows a layered design:

- Input validation (serializer) ensures only valid Epson codes or wildcards are accepted.
- Persistence (model) enforces unique combinations and orders by effective date.
- Lookup (quotation) filters active rules, annotates specificity, and selects the most specific recent rule.
- Fallback pricing uses PricingSettings when no rule matches.

```mermaid
sequenceDiagram
participant Client as "Client"
participant View as "PriceRuleViewSet"
participant Serializer as "PriceRuleSerializer"
participant DB as "Django ORM"
participant Quote as "compute_quote()"
Client->>View : POST /api/pricing/rules/
View->>Serializer : validate(payload)
Serializer->>DB : check unique combination
DB-->>Serializer : ok or conflict
Serializer-->>View : validated attrs
View->>DB : create PriceRule
View-->>Client : 201 Created
Client->>Quote : compute_quote(specs)
Quote->>DB : filter active rules + wildcard OR
DB-->>Quote : annotated rules
Quote->>Quote : rank by specificity + effective_date
Quote->>Quote : apply duplex discount or fallback
Quote-->>Client : Quote(lines, subtotal)
```

**Diagram sources**
- [views.py:33-96](file://backend/apps/pricing/views.py#L33-L96)
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)

## Detailed Component Analysis

### PriceRule Model
- Fields:
  - media_size: Epson paper size code or "any".
  - media_type: Epson paper type code or "any".
  - color_mode: "color", "mono", or "any".
  - print_quality: "high", "normal", "draft", or "any".
  - price_per_page: integer centavos per printed side; must be at least 1.
  - effective_date: auto-set on creation; used for recency tie-breaking.
  - is_active: boolean flag to include/exclude rules from lookup.
- Ordering: newest effective_date first, then id.
- Unique constraint: one rule per (media_size, media_type, color_mode, print_quality).
- Helper property converts centavos to pesos for display.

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
PriceRule : "unique(media_size, media_type, color_mode, print_quality)"
```

**Diagram sources**
- [models.py:5-78](file://backend/apps/pricing/models.py#L5-L78)

**Section sources**
- [models.py:5-37](file://backend/apps/pricing/models.py#L5-L37)

### Quotation Engine and Progressive Relaxation Matching
- find_rule():
  - Filters active rules where each field either exactly matches or equals "any".
  - Annotates specificity by counting exact matches across the four fields.
  - Orders by highest specificity, then most recent effective_date, then id.
  - Returns the top result or None if no rule matches.
- compute_quote():
  - Normalizes page modes and groups pages into mono/color.
  - For each group, calls find_rule().
  - Uses rule.price_per_page if found; otherwise falls back to PricingSettings.fallback_price_per_side.
  - Applies duplex discount factor when sides are double-sided.
  - Aggregates lines and subtotal in centavos.

```mermaid
flowchart TD
Start(["Start compute_quote"]) --> Normalize["Normalize page_count, copies,<br/>requested mode, media, quality"]
Normalize --> Group["Group pages by color_mode"]
Group --> Loop{"For each group"}
Loop --> |Yes| Find["find_rule(media, type, mode, quality)"]
Find --> Match{"Rule found?"}
Match --> |Yes| UseRule["unit_price = rule.price_per_page"]
Match --> |No| Fallback["unit_price = fallback_price_per_side"]
UseRule --> Duplex{"Double-sided?"}
Fallback --> Duplex
Duplex --> |Yes| ApplyDiscount["unit_price = round(unit_price * duplex_discount_factor)"]
Duplex --> |No| KeepUnit["Keep unit_price"]
ApplyDiscount --> Line["Create LineQuote"]
KeepUnit --> Line
Line --> Next{"More groups?"}
Next --> |Yes| Loop
Next --> |No| Sum["subtotal = sum(line.amount)"]
Sum --> End(["Return Quote"])
```

**Diagram sources**
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)

**Section sources**
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)

### Serializer Validation and Allowed Codes
- Reads allowed Epson codes from printing constants:
  - EPSON_PAPER_SIZES, EPSON_PAPER_TYPES, EPSON_COLOR_MODES, EPSON_PAPER_QUALITIES.
- Validates:
  - price_per_page >= 1 centavo.
  - Each field is either "any" or a known code.
  - No duplicate combination exists (excluding current instance on update).
- Exposes price_per_page_peso as a read-only float for UI convenience.

```mermaid
flowchart TD
In(["Input attrs"]) --> CheckPrice["Validate price_per_page >= 1"]
CheckPrice --> SizeCheck{"media_size == 'any' or known?"}
SizeCheck --> |No| ErrSize["Error: unknown media_size"]
SizeCheck --> TypeCheck{"media_type == 'any' or known?"}
TypeCheck --> |No| ErrType["Error: unknown media_type"]
TypeCheck --> ModeCheck{"color_mode == 'any' or known?"}
ModeCheck --> |No| ErrMode["Error: invalid color_mode"]
ModeCheck --> QualCheck{"print_quality == 'any' or known?"}
QualCheck --> |No| ErrQual["Error: invalid print_quality"]
QualCheck --> Unique{"Unique combination?"}
Unique --> |No| ErrDup["Error: combination already exists"]
Unique --> Out(["Validated attrs"])
```

**Diagram sources**
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [constants.py:13-68](file://backend/apps/printing/constants.py#L13-L68)

**Section sources**
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [constants.py:13-68](file://backend/apps/printing/constants.py#L13-L68)

### REST API and Permissions
- PriceRuleViewSet:
  - Requires authenticated shop admin for all operations.
  - Logs create/update/delete via activity log service.
  - On validation failure, records audit details including before/after snapshots.
- PricingSettingsView:
  - GET is public; PUT requires authenticated shop admin.
  - Validates ranges for duplex_discount_factor (0.0–1.0), min_partial_percent (0–100), and fallback_price_per_side (>= 1).
  - Updates only provided fields and logs changes.

```mermaid
sequenceDiagram
participant Admin as "Shop Admin"
participant View as "PricingSettingsView"
participant Settings as "PricingSettings"
Admin->>View : PUT settings payload
View->>View : Validate fields and ranges
alt Invalid
View-->>Admin : 400 with field errors
else Valid
View->>Settings : get_solo()
View->>Settings : save(update_fields)
View-->>Admin : Updated settings
end
```

**Diagram sources**
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)

**Section sources**
- [views.py:33-96](file://backend/apps/pricing/views.py#L33-L96)
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)

### Effective Date Management and Fallback Pricing
- effective_date:
  - Set automatically on creation.
  - Used to prefer newer rules among equally specific matches.
- Fallback:
  - If no rule matches, PricingSettings.fallback_price_per_side is used.
  - The default fallback is 500 centavos per side.
- Duplex discount:
  - When sides are double-sided, unit_price is multiplied by PricingSettings.duplex_discount_factor and rounded to integer centavos.

**Section sources**
- [models.py:19-20](file://backend/apps/pricing/models.py#L19-L20)
- [quotation.py:117-154](file://backend/apps/pricing/quotation.py#L117-L154)

### Practical Examples

Creating a price rule:
- Provide media_size, media_type, color_mode, print_quality, and price_per_page (centavos).
- Use "any" for wildcards where applicable.
- Example combinations:
  - A4 plain paper, mono, normal: set price for high precision jobs.
  - Any size, photo paper, color, draft: set lower price for quick drafts.
  - Letter, roll, any, high: premium finish pricing.

Configuring different media combinations:
- Use Epson codes from constants for sizes and types.
- Color mode accepts "color" or "mono"; use "any" to cover both.
- Print quality accepts "high", "normal", "draft"; use "any" to accept all.

Understanding progressive relaxation:
- Exact matches win over wildcard matches.
- Among equal specificity, the newest effective_date wins.
- If no rule matches, fallback_price_per_side applies.

Best practices:
- Always use known Epson codes or "any".
- Avoid overlapping rules that could cause ambiguity; rely on specificity and effective_date.
- Keep price_per_page >= 1 centavo.
- Use is_active to toggle rules without deleting history.
- Audit changes through the view’s logging.

**Section sources**
- [serializers.py:18-71](file://backend/apps/pricing/serializers.py#L18-L71)
- [quotation.py:48-154](file://backend/apps/pricing/quotation.py#L48-L154)
- [constants.py:13-68](file://backend/apps/printing/constants.py#L13-L68)

## Dependency Analysis
- Serializers depend on printing constants to validate Epson codes.
- Quotation depends on models for rule retrieval and settings for global knobs.
- Views depend on serializers for validation and models for persistence.
- All monetary values remain in integer centavos throughout the pipeline to prevent floating-point drift.

```mermaid
graph LR
Constants["printing.constants"] --> Serializers["pricing.serializers"]
Models["pricing.models"] --> Quotation["pricing.quotation"]
Serializers --> Views["pricing.views"]
Models --> Views
Quotation --> Models
```

**Diagram sources**
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [models.py:1-78](file://backend/apps/pricing/models.py#L1-L78)
- [views.py:1-185](file://backend/apps/pricing/views.py#L1-L185)
- [constants.py:1-111](file://backend/apps/printing/constants.py#L1-L111)

**Section sources**
- [serializers.py:1-71](file://backend/apps/pricing/serializers.py#L1-L71)
- [quotation.py:1-166](file://backend/apps/pricing/quotation.py#L1-L166)
- [models.py:1-78](file://backend/apps/pricing/models.py#L1-L78)
- [views.py:1-185](file://backend/apps/pricing/views.py#L1-L185)
- [constants.py:1-111](file://backend/apps/printing/constants.py#L1-L111)

## Performance Considerations
- Filtering and annotation:
  - find_rule builds a single query with OR conditions per field and annotates specificity in SQL.
  - Ordering by specificity and effective_date avoids Python-side sorting.
- Indexing recommendations:
  - Consider composite indexes on (is_active, media_size, media_type, color_mode, print_quality) to accelerate filtering.
  - Add an index on effective_date to optimize ordering for large rule sets.
- Wildcard usage:
  - Heavy use of "any" increases matched rows; prefer specific rules for hot paths.
- Duplex discount rounding:
  - Rounding occurs after multiplication to keep integer arithmetic.
- Fallback path:
  - Fallback pricing is O(1) once no rule matches; ensure frequent queries have adequate coverage to minimize fallback hits.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unknown paper size/type/code:
  - Ensure media_size and media_type are Epson codes from constants or "any".
  - Verify color_mode and print_quality are from allowed lists or "any".
- Duplicate combination error:
  - A rule with the same (media_size, media_type, color_mode, print_quality) already exists.
  - Update the existing rule instead of creating a new one.
- Unexpected fallback pricing:
  - Confirm is_active is True for intended rules.
  - Check effective_date ordering; newer rules take precedence among equal specificity.
  - Verify no overly broad "any" rules shadow more specific ones.
- Duplex discount not applied:
  - Ensure sides is "long" or "short" in the spec.
  - Confirm PricingSettings.duplex_discount_factor is within 0.0–1.0.
- Validation failures on settings:
  - duplex_discount_factor must be numeric between 0.0 and 1.0.
  - min_partial_percent must be integer between 0 and 100.
  - fallback_price_per_side must be integer >= 1.

**Section sources**
- [serializers.py:27-71](file://backend/apps/pricing/serializers.py#L27-L71)
- [views.py:135-184](file://backend/apps/pricing/views.py#L135-L184)
- [quotation.py:117-154](file://backend/apps/pricing/quotation.py#L117-L154)

## Conclusion
The pricing rules system provides robust, auditable, and precise quote computation. By storing prices in centavos, enforcing unique combinations, and applying a specificity-aware lookup with effective date ordering, it ensures predictable pricing behavior. Wildcards enable flexible rule authoring while fallback pricing guarantees quoting never fails. Proper validation, permission controls, and logging maintain consistency and traceability across changes.

[No sources needed since this section summarizes without analyzing specific files]