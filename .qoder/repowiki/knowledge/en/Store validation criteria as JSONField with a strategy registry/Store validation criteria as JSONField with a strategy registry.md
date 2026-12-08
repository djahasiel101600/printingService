---
kind: design
name: Store validation criteria as JSONField with a strategy registry
source: session
category: adr
---

# Store validation criteria as JSONField with a strategy registry

_Source: coding plans from commit period c8ee9da → 92b78e2 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
Admins need to attach typed, parameterised rules (minimum files, MIME allow-list, size bounds, min resolution, required fields) to Products and Promotions, and the backend must merge product + promotion rules before accepting an order. A dedicated model was considered but rejected because criteria have no independent lifecycle, are always fetched alongside their owner, and adding new rule types would still require schema or row-shape changes.

## Decision drivers
- zero migrations for new rule types
- no joins/orphan-row handling
- reuse existing default_spec pattern
- single registration point per rule type

## Considered options
- **Dedicated model with contenttypes GFK or dual explicit FKs** _(rejected)_ — pros: relational integrity, queryable; cons: criteria have no independent lifecycle; adds joins and orphan-row cleanup; each new rule type with parameters still needs schema/row-shape changes
- **JSONField on Product/Promotion with validate_validation_criteria + CRITERION_CHECKS registry** — pros: mirrors default_spec, zero migrations, one registry entry per new type, additive merge is pure logic; cons: schema-less rule shape validated only at save time; rules not independently queryable

## Decision
Add `validation_criteria = models.JSONField(default=list, blank=True, validators=[validate_validation_criteria])` to both `Product` and `Promotion`, backed by a pure-logic engine in `backend/apps/common/criteria.py` that exposes `merge_rules`, `evaluate_rules`, `humanize_rules`, and a `CRITERION_CHECKS` registry keyed by rule `type`.

## Consequences
New rule types require only a registry entry — no migrations. Criteria are read live from `order.catalogue_product` / `OrderPromotion` rather than snapshotted onto the Order, so they stay in sync with catalogue/promotion edits. Backward compatibility is guaranteed: field defaults to `[]` and every hook short-circuits on empty rules, leaving existing orders/products/promotions unchanged.