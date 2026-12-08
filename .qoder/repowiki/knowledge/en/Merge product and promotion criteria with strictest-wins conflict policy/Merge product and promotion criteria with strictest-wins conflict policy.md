---
kind: design
name: Merge product and promotion criteria with strictest-wins conflict policy
source: session
category: adr
---

# Merge product and promotion criteria with strictest-wins conflict policy

_Source: coding plans from commit period 15279e8 → 7d7e309 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
An order can attach both a product and a promotion, each carrying its own rule set. Rules must combine predictably without surprising customers, and conflicting bounds must fail fast.

## Decision drivers
- predictable precedence
- fail-fast on unsatisfiable combinations
- additive union preserves both owners' intent

## Considered options
- **Promotion overrides product entirely** _(rejected)_ — pros: simple precedence; cons: product requirements silently dropped; customers may be misled
- **Strictest-wins merge per type (max for minimums, min for maximums, intersection for allow-lists, union for required fields); empty intersection → `criteria_conflict`** — pros: both owners' constraints honored; conflicts surface as a clear 400 before submission; cons: requires per-type merge semantics and a conflict error path

## Decision
Implement `merge_rules(*rule_lists)` that unions rules additively and resolves same-type conflicts by taking the strictest bound (`minimum_files`/`minimum_file_size` = max, `maximum_file_size` = min, `min_resolution` = component-wise max, `required_file_type` = intersection, `required_fields` = set union). An empty intersection yields a 400 `criteria_conflict`.

## Consequences
Clients can render combined hints early via `QuoteView`; the backend remains authoritative. Conflicts are caught at order creation/reupload/quote time rather than at evaluation, giving actionable feedback. Empty rule lists short-circuit everywhere so legacy products/promotions behave unchanged.