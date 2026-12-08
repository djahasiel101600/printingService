---
kind: design
name: Merge product and promotion criteria with strictest-wins conflict policy
source: session
category: adr
---

# Merge product and promotion criteria with strictest-wins conflict policy

_Source: coding plans from commit period ea39ef0 → 449386c — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
A product and an attached promotion can both declare rules. When they overlap, the system must produce a single deterministic set of requirements without manual reconciliation, and must fail fast when the combination is unsatisfiable.

## Decision drivers
- deterministic merge
- fail-fast on impossible combinations
- additive union so promotions tighten but never relax product rules

## Considered options
- **Strictest-wins per type (max for minimums, min for maximums, intersection for allow-lists, union for required sets)** — pros: predictable, fails early with `criteria_conflict` on empty intersections, additive semantics; cons: requires explicit handling per rule type in the merge function
- **Promotion overrides product entirely** _(rejected)_ — pros: simple; cons: loses product-level safety nets; not additive

## Decision
Implement `merge_rules(*rule_lists)` that unions lists and applies strictest-wins per type (`minimum_files`/`minimum_file_size` take max, `maximum_file_size` takes min, `min_resolution` is component-wise max, `required_file_type` is intersection, `required_fields` is set union); an empty intersection returns `criteria_conflict`.

## Consequences
Merging happens at order creation, file reupload, and quote hinting only; existing orders/promotions are unaffected because the field defaults to `[]`. Conflicts surface as a structured 400 error naming each failed rule, and the frontend renders them inline.