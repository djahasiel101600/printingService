---
kind: design
name: Merge product and promotion criteria with strictest-wins conflict policy
source: session
category: adr
---

# Merge product and promotion criteria with strictest-wins conflict policy

_Source: coding plans from commit period ebfdc79 → ea39ef0 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
Orders can carry both a catalogue Product and an active Promotion, each potentially declaring criteria. The system must combine them deterministically and fail fast when they contradict.

## Decision drivers
- predictable precedence
- fail-fast on contradictory requirements
- additive union so promos tighten rather than replace product rules

## Considered options
- **Promotion overrides product entirely** — pros: simple precedence; cons: promos silently drop product constraints; not additive
- **Strictest-wins merge per type (max for minimums, min for maximums, intersection for required_file_type, set union for required_fields)** — pros: additive union; same-type conflicts resolve deterministically; empty intersection yields unsatisfiable → 400 `criteria_conflict`; cons: merge logic must be implemented and tested per type

## Decision
Implement `merge_rules(*rule_lists)` that unions rule lists and applies strictest-wins semantics per type (`minimum_files`/`minimum_file_size` take max, `maximum_file_size` takes min, `min_resolution` takes component-wise max, `required_file_type` takes intersection, `required_fields` takes set union). An empty intersection is treated as unsatisfiable and returns 400 `criteria_conflict`.

## Consequences
Product and promo criteria compose predictably; conflicting constraints are rejected early with a structured error. Enforcement runs at order creation, file reupload, and quote hinting only — never retroactively against existing orders.