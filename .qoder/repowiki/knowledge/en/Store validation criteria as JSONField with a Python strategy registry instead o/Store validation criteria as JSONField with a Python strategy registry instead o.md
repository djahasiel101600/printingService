---
kind: design
name: Store validation criteria as JSONField with a Python strategy registry instead of a dedicated model
source: session
category: adr
---

# Store validation criteria as JSONField with a Python strategy registry instead of a dedicated model

_Source: coding plans from commit period 15279e8 → 7d7e309 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
Products and promotions need an ordered list of typed rules (minimum_files, required_file_type, minimum/maximum_file_size, min_resolution, required_fields) that are evaluated at order creation, file reupload, and quote hinting. A dedicated table would add joins, orphan-row handling, and per-type schema changes.

## Decision drivers
- no migrations for new rule types
- criteria always fetched with their owner (product/promotion)
- zero-coupling between apps via a pure-logic module

## Considered options
- **Dedicated Criterion model with contenttypes GFK or explicit FKs** _(rejected)_ — pros: relational integrity, queryable, standard Django admin ORM; cons: adds joins on every product/promotion fetch; orphan rows to clean; each new type+params needs a migration; no lifecycle independence — criteria never exist without an owner
- **JSONField + Python strategy registry in `apps/common/criteria.py`** — pros: single column, zero migrations when adding types, one registry entry per type, no circular model imports, mirrors existing `default_spec` pattern; cons: schema-less params validated only by Python validators; must keep serializer/admin validation in sync

## Decision
Add `validation_criteria = JSONField(default=list)` on `Product` and `Promotion`, validated by `validate_validation_criteria`, with all rule logic in a pure `apps/common/criteria.py` module exposing `CRITERION_CHECKS`, `merge_rules`, `evaluate_rules`, and `humanize_rules`. New rule types require only a registry entry.

## Consequences
Adding a rule type is a single-file change with no migrations. Criteria are read live from the owning product/promotion at enforcement time rather than snapshotted onto orders, so changing rules retroactively affects future orders but not existing ones. The JSON shape must be kept stable across API versions.