---
kind: design
name: Enforce criteria at service layer with structured errors and client-side gating
source: session
category: adr
---

# Enforce criteria at service layer with structured errors and client-side gating

_Source: coding plans from commit period c8ee9da → 92b78e2 — records intent at planning time; the implementation may lag or differ._

**Status:** accepted

## Context
The system must prevent orders that violate product/promotion requirements while giving customers actionable hints before submit, without trusting the client.

## Decision drivers
- authoritative server-side check
- actionable per-rule feedback
- non-blocking pre-submit UX

## Considered options
- **Structured `criteria_not_met` error with per-failure `{type, required, actual, hint}` plus frontend `checkCriteria` gating** — pros: same envelope as `UploadValidationError.as_dict()`, lets the UI render exact failing lines inline/toast, submit button already blocks on `next` keys; cons: frontend must mirror backend rule logic
- **Single generic error message** _(rejected)_ — pros: simplest backend change; cons: no guidance for the customer; forces a retry loop

## Decision
On failure, return `400 {detail, code: 'criteria_not_met', failures: [...]}` from `OrderCreateView.post` and `ClientFileReuploadView`; `QuoteView.post` returns advisory `criteria.rules` + `criteria.hints`. Frontend renders hints in `CatalogueOrderFields.tsx` and gates submission via `checkCriteria` in `NewOrderPage.tsx.validate()`, mapping the `failures` array through `lib/api.ts`.

## Consequences
Customers see exactly which requirement failed and why, reducing support load. The backend remains authoritative — client hints never bypass checks. `min_resolution` uses lazy PIL decoding only when needed, and `required_fields`/file rules are advisory in the quote path since there are no files yet.