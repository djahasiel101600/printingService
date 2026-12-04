---
kind: business_term
name: Business Glossary
category: business_term
scope:
    - '**'
---

### Catalogue order
- Definition：An order created from a shop-managed catalogue product (fixed unit price, quantity bounds, snapshotted name/instructions) containing exactly one uploaded source file; differs from a custom order which is priced per-page/per-copy/side/color from a configurable price table.
- Aliases：catalogue service order、product order

### Custom order
- Definition：An order priced from the admin-configurable price table based on page count, copies, paper size/type, color mode, and sides, with optional free-text instructions; quote lines carry `kind="custom"`.
- Aliases：custom print order

### Pay upon pickup
- Definition：A payment option selected at checkout when the shop has enabled it; no online payment is created and the order moves straight to pending review, with staff later recording cash collected at pickup to close the balance.
- Aliases：pay-upon-pickup、pickup payment

### In-house completion
- Definition：A shop-admin action that marks a prepared catalogue order `completed` and stamps `completed_at` without creating or submitting an Epson print job; blocked unless every catalogue source file has `replaced_by_admin=True` and a non-empty `final_file`.
- Aliases：complete_in_house、in-house fulfilment

### Tracking ID
- Definition：A unique, human-readable identifier (e.g. `PR-YYYYMMDD-NNNN`) generated once payment succeeds, used by guests and registered clients to look up order status without logging in.
- Aliases：tracking reference、order tracking ID

### Quote line
- Definition：A single line in the computed price breakdown; `kind="catalogue"` lines carry quantity/unit label/unit price/amount with null page/copy/side/color values, while custom lines retain per-side calculations.
- Aliases：price line、quote entry

### Replaced by admin
- Definition：A flag on a catalogue source file set when shop staff upload a prepared layout; required before approval or in-house completion so the final printed output is a shop-prepared layout rather than a raw photo or auto-generated file.
- Aliases：replaced_by_admin、admin layout flag

### Print-ready
- Definition：A derived state on an `OrderFile`: `True` for `pdf`/`image` types, and `bool(edited_file or final_file)` for `document` types; gates whether the Convert-to-PDF control is offered and whether the file can be sent to the printer.
- Aliases：print_ready、rendered

### Rendered by admin
- Definition：Derived artefact flag indicating the file was converted/rendered by an admin action; must be reset together with `edited_file`/`final_file`/`replaced_by_admin` on customer revision re-upload, otherwise stale UI copy claims a conversion occurred.
- Aliases：rendered_by_admin

### Locked
- Definition：The terminal-ish state of a file once sheets have gone to the printer (`printing` / `printed_ready` / `completed`); controls remain visible but disabled with a tooltip explaining why.
- Aliases：locked、already printed

### Mock mode
- Definition：A per-integration toggle (`CONVERTAPI_MOCK_MODE`, `PAYMONGO_MOCK_MODE`) defaulting to `True` so development and test runs do not call the live third-party service or incur charges; production requires setting it to `False` with real credentials.
- Aliases：mock mode、MOCK_MODE
