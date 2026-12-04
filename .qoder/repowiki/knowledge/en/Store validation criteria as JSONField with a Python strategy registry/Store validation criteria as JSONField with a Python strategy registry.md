---
kind: design
name: Store validation criteria as JSONField with a Python strategy registry
source: session
category: adr
---

# Store validation criteria as JSONField with a Python strategy registry

_Source: coding plans from commit period ebfdc79 → ea39ef0 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
Admins need to attach typed, ordered rules (minimum files, MIME allow-lists, size/resolution bounds, required guest fields) to Products and Promotions before orders are accepted. A dedicated model with contenttypes GFK or dual explicit FKs was considered but would add joins, orphan-row handling, and per-type schema changes.

## Decision drivers
- zero migrations on new rule types
- no independent lifecycle for criteria
- criteria always fetched with their owner
- simplest admin + API surface

## Considered options
- **Dedicated Criteria model with contenttypes GFK / explicit FKs** _(rejected)_ — pros: relational integrity, queryable independently; cons: adds joins, orphan-row cleanup, per-type schema/row-shape changes; no independent lifecycle justifies it
- **JSONField list + Python strategy registry** — pros: single migration, zero-schema change when adding a type, one registry entry per type, mirrors existing `default_spec` pattern; cons: schema-less; must rely on `validate_validation_criteria` and serializer hooks for shape enforcement

## Decision
Add `validation_criteria = JSONField(default=list, blank=True)` to both `Product` and `Promotion`, validated by `validate_validation_criteria`, with all rule logic in a pure `backend/apps/common/criteria.py` module exposing a `CRITERION_CHECKS` registry. Adding a rule type is a single registry entry with no migrations.

## Consequences
Criteria have no independent lifecycle and are always loaded with their owner; the JSON column plus validator is the only place a new type is introduced. Backward compatibility is preserved because the field defaults to `[]` and every hook short-circuits on empty rules.