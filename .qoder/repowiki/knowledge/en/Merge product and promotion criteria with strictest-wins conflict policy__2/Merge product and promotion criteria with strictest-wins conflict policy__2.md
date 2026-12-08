---
kind: design
name: Merge product and promotion criteria with strictest-wins conflict policy
source: session
category: adr
---

# Merge product and promotion criteria with strictest-wins conflict policy

_Source: coding plans from commit period c8ee9da → 92b78e2 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
A Product and a Promotion can both declare criteria on the same order. The system must combine them deterministically and surface conflicts early, while keeping enforcement non-retroactive.

## Decision drivers
- deterministic merge
- fail-fast on unsatisfiable combinations
- no retroactive enforcement of existing orders

## Considered options
- **Strictest-wins per type (max for minimums, min for maximums, component-wise max for resolution, intersection for file types, union for required fields)** — pros: predictable, catches unsatisfiable combos via empty intersection → `criteria_conflict`, keeps both surfaces useful; cons: requires careful per-type semantics
- **First-wins or last-wins override** _(rejected)_ — pros: simpler; cons: silently discards the other side's intent; harder to explain to admins

## Decision
Adopt an additive union where same-type rules take the strictest bound (`minimum_files`/`minimum_file_size` = max, `maximum_file_size` = min, `min_resolution` = component-wise max, `required_file_type` = intersection, `required_fields` = set union). An empty intersection yields a `criteria_conflict` error. Enforcement runs at order creation, file reupload, and quote hinting only — never retroactively.

## Consequences
Admins get a clear failure when combining incompatible rules instead of silent precedence surprises. The frontend mirrors this merge in `lib/criteria.ts` (`mergeCriteria`) and prefers the server-merged `quote.criteria` when present, falling back to local merge. Enforcement points are limited to `OrderCreateView.post`, `ClientFileReuploadView`, and `QuoteView.post` catalogue branch.