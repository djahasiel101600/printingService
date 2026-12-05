---
kind: design
name: Store validation criteria as JSONField with a strategy registry instead of a dedicated model
source: session
category: adr
---

# Store validation criteria as JSONField with a strategy registry instead of a dedicated model

_Source: coding plans from commit period ea39ef0 → 449386c — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
Products and Promotions need an ordered, typed list of validation rules (minimum files, file type/size, resolution, required fields) that must be merged at order creation time. A dedicated model would require contenttypes GFK or dual FKs, extra joins, orphan-row cleanup, and schema changes for every new rule type.

## Decision drivers
- zero migrations on new rule types
- no independent lifecycle / always fetched with owner
- avoid joins and orphan handling
- keep the existing default_spec pattern

## Considered options
- **Dedicated criteria model with contenttypes GFK or explicit FKs** _(rejected)_ — pros: relational integrity, queryable per rule; cons: adds joins, orphan-row cleanup, schema changes per new rule type, independent lifecycle not needed
- **JSONField + Python strategy registry** — pros: single migration, no new app, one registry entry to add a type, zero migrations for new params, mirrors existing default_spec pattern; cons: schema-less params; validation lives in code rather than DB constraints

## Decision
Add `validation_criteria = JSONField(default=list)` to `Product` and `Promotion`, validated by `validate_validation_criteria`, with all rule logic in a pure `backend/apps/common/criteria.py` module using a `CRITERION_CHECKS` registry.

## Consequences
New rule types cost only a registry entry and serializer/admin wiring — no migrations. Rule params are server-side trusted after save-time validation; enforcement never trusts client hints. The Django admin exposes the field plus a humanized summary, and CRUD is served via dedicated `/api/admin/catalogue/products/<pk>/criteria/` and `/api/admin/promotions/<pk>/criteria/` endpoints.