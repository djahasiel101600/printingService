---
kind: design
name: Store validation criteria as JSONField with a strategy registry instead of a dedicated model
source: session
category: adr
---

# Store validation criteria as JSONField with a strategy registry instead of a dedicated model

_Source: coding plans from commit period 160b191 → e741401 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
Products and promotions need an ordered list of typed validation rules (minimum_files, required_file_type, minimum/maximum_file_size, min_resolution, required_fields) enforced at order creation, file reupload, and quote hinting. A relational table would require contenttypes GFK or dual explicit FKs, add orphan-row handling, force joins on every product/promotion fetch, and still need schema/row-shape changes for each new rule type.

## Decision drivers
- zero migrations for new rule types
- no extra joins or orphan cleanup
- rules always fetched with their owner
- single registration point for new types

## Considered options
- **Dedicated criteria model with contenttypes GFK / dual FKs** _(rejected)_ — pros: relational integrity, queryable independently; cons: adds joins on every product/promotion load, orphan rows, per-type schema/row-shape changes, no migration-free extensibility
- **JSONField + Python strategy registry** — pros: default `[]` keeps legacy behavior, one registry entry to add a type, zero migrations, validator mirrors existing `validate_default_spec` pattern; cons: no DB-level constraint; shape validated only at save time by Django's validator

## Decision
Add `validation_criteria = JSONField(default=list, blank=True)` to both `Product` and `Promotion`, backed by `validate_validation_criteria` and a `CRITERION_CHECKS` registry in `backend/apps/common/criteria.py`. New rule types are added by registering one function — no migrations needed.

## Consequences
Rules live alongside their owner and are merged server-side (`merge_rules`) before evaluation. Unknown/duplicate types and bad params fail fast via the validator. Extending with a new rule type costs one registry entry and no schema change. The trade-off is that constraints are application-layer rather than database-enforced.