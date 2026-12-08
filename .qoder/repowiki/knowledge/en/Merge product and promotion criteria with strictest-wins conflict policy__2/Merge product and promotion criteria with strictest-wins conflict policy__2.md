---
kind: design
name: Merge product and promotion criteria with strictest-wins conflict policy
source: session
category: adr
---

# Merge product and promotion criteria with strictest-wins conflict policy

_Source: coding plans from commit period 160b191 → e741401 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
An order can be attached to both a catalogue Product and a Promotion, so rules from both sources must be combined into one authoritative set. Conflicting bounds (e.g. different `minimum_file_size` or `required_file_type` allow-lists) must resolve deterministically without surprising admins.

## Decision drivers
- deterministic resolution of overlapping rules
- preserve additive intent while tightening bounds
- fail-fast on unsatisfiable combinations

## Considered options
- **Strictest-wins union per type (max for minima, min for maxima, intersection for allow-lists, union for sets)** — pros: predictable, admin-friendly: combining two rule sets never relaxes a bound; cons: an empty intersection becomes unsatisfiable → 400 `criteria_conflict`
- **Promotion overrides product entirely** — pros: simple precedence rule; cons: product requirements silently dropped; harder to reason about combined constraints

## Decision
Implement `merge_rules(*rule_lists)` that unions same-type rules using the strictest bound (max for `minimum_files`/`minimum_file_size`, min for `maximum_file_size`, component-wise max for `min_resolution`, intersection for `required_file_type`, set union for `required_fields`). An empty intersection returns 400 `criteria_conflict`; otherwise `evaluate_rules` runs against staged uploads and request fields.

## Consequences
Admins can layer stricter promo requirements over product defaults without losing them. Conflicts surface immediately as `criteria_not_met`/`criteria_conflict` errors naming the failed rule. Backward compatibility is preserved because empty lists short-circuit all hooks and enforcement only applies at order creation, reupload, and quote hinting — never retroactively.