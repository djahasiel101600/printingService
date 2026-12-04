---
kind: design
name: Enforce criteria at order creation, reupload, and quote hinting with backend double-check
source: session
category: adr
---

# Enforce criteria at order creation, reupload, and quote hinting with backend double-check

_Source: coding plans from commit period ebfdc79 → ea39ef0 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
Customer-facing hints must guide users before submit, but clients cannot be trusted. Enforcement must happen server-side at authoritative points while still surfacing human-readable hints via the quote payload.

## Decision drivers
- client hints are advisory only
- authoritative check on write paths
- quote response should include hints so the client can render pre-submit guidance

## Considered options
- **Client-only gating** — pros: less server load; cons: untrustworthy; customers could bypass restrictions
- **Backend enforcement at POST /orders/, ClientFileReuploadView, and QuoteView with hints returned in `_quote_response`** — pros: authoritative checks on all write surfaces; quote includes `criteria.rules` + `criteria.hints` for pre-submit rendering; staged uploads discarded on failure path; cons: requires lazy PIL dimension sniffing only when `min_resolution` is present

## Decision
Run merged-rule evaluation in `OrderCreateView.post` (catalogue mode), `ClientFileReuploadView`, and return `criteria: {rules, hints}` from `QuoteView`. Failures produce a 400 `{detail, code: 'criteria_not_met', failures: [...]}`; staged uploads are discarded on the error path. Resolution checks use lazy PIL decoding only when needed.

## Consequences
Clients get actionable hints before submit, but the backend remains the source of truth. `required_fields` and file rules are advisory in the quote (no files yet) and authoritative only at POST/reupload. Criteria are read live from `order.catalogue_product` / `OrderPromotion` rather than snapshotted onto the Order.