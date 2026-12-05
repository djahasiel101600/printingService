---
kind: design
name: Enforce criteria at order creation, reupload, and quote hinting — never retroactively
source: session
category: adr
---

# Enforce criteria at order creation, reupload, and quote hinting — never retroactively

_Source: coding plans from commit period ea39ef0 → 449386c — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
Validation must gate new orders and resubmissions while keeping legacy orders and products fully compatible, and must give customers a preview of requirements before submit.

## Decision drivers
- backward compatibility
- no retroactive enforcement
- client-side gating plus backend double-check

## Considered options
- **Enforce at OrderCreateView, ClientFileReuploadView, and QuoteView (hints only), with empty-criteria short-circuit** — pros: preserves existing behavior, gives pre-submit hints, blocks bypass on reupload; cons: resolution checks need lazy PIL decode only when requested
- **Snapshot criteria onto Order at creation** _(rejected)_ — pros: immutable historical view; cons: extra write, stale if product/promo changes later, not required by the spec

## Decision
Run merged criteria evaluation in `OrderCreateView.post` (catalogue mode), `ClientFileReuploadView`, and `QuoteView` (advisory hints). Failures return `400 {detail, code: 'criteria_not_met', failures}`; staged uploads are discarded on the error path. Criteria are read live from `order.catalogue_product` / `OrderPromotion` — never snapshotted.

## Consequences
Customers see hints in the product summary box and can block submit locally; the backend remains authoritative. Resolution-dependent checks stay non-blocking on the client until dimensions resolve, since the backend double-checks anyway. Existing orders and products continue to behave unchanged.