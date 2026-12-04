# Order Management Schema

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/orders/models.py)
- [lifecycle.py](file://backend/apps/orders/services/lifecycle.py)
- [settings.py](file://backend/print_service/settings.py)
- [models.py](file://backend/apps/payments/models.py)
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [repricing.py](file://backend/apps/orders/services/repricing.py)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)

## Introduction
This document describes the order management data model with a focus on:
- The Order lifecycle from draft to completed, including status transitions and business rules.
- Versioned file storage through OrderFile and OrderFileVersion, including upload validation and preview generation.
- Relationships between orders, files, pricing calculations, and payment records.
- Field definitions for order specifications, customer information, file metadata, and audit trails.
- Data validation rules, cascading deletes, and performance optimizations for large file handling.

The schema supports both catalogue-based and custom print orders, tracks guest and registered customers, and maintains immutable snapshots for historical accuracy.

## Project Structure
The relevant domain lives under the orders app and integrates with payments and pricing modules:
- Orders models define orders, files, versions, specifications, and status history.
- Lifecycle service enforces allowed transitions and writes audit entries.
- Payments module defines payment intents, refunds, adjustments, and an append-only sales ledger.
- Pricing module computes itemised quotes based on print specifications and price rules.
- Settings configure upload limits, retention, and async processing behaviour.

```mermaid
graph TB
subgraph "Orders"
O["Order"]
OF["OrderFile"]
OFV["OrderFileVersion"]
PS["PrintSpecification"]
OH["OrderStatusHistory"]
end
subgraph "Payments"
P["Payment"]
R["Refund"]
FA["FinancialAdjustment"]
SE["SalesEntry"]
end
subgraph "Pricing"
PR["PriceRule"]
PQ["Quotation Engine"]
end
O --> OF
OF --> OFV
O --> PS
O --> OH
O --> P
P --> R
O --> FA
P --> SE
R --> SE
PQ --> PR
O -.uses.-> PQ
```

**Diagram sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [models.py:284-462](file://backend/apps/orders/models.py#L284-L462)
- [models.py:482-513](file://backend/apps/orders/models.py#L482-L513)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [models.py:8-61](file://backend/apps/payments/models.py#L8-L61)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-130](file://backend/apps/payments/models.py#L104-L130)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [quotation.py:23-42](file://backend/apps/pricing/quotation.py#L23-L42)

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [models.py:284-462](file://backend/apps/orders/models.py#L284-L462)
- [models.py:482-513](file://backend/apps/orders/models.py#L482-L513)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [models.py:8-61](file://backend/apps/payments/models.py#L8-L61)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-130](file://backend/apps/payments/models.py#L104-L130)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [quotation.py:23-42](file://backend/apps/pricing/quotation.py#L23-L42)

## Core Components
- Order: Central entity representing a print job with tracking ID, customer snapshot, pricing fields, status, and timestamps.
- OrderFile: Uploaded or edited file linked to an order, with versioning, page selection, color analysis, and print-ready logic.
- OrderFileVersion: Immutable archive of superseded uploads preserving quote-relevant metadata.
- PrintSpecification: Client-facing print options mapped to printer parameters.
- OrderStatusHistory: Audit trail of every status transition.
- Payment, Refund, FinancialAdjustment, SalesEntry: Payment lifecycle, refunds, post-payment adjustments, and append-only sales ledger.
- Quotation Engine: Computes itemised centavo totals from specifications and price rules.

Key relationships:
- Order has many OrderFiles; each OrderFile may have many OrderFileVersions.
- Order has one PrintSpecification per file (OneToOne), plus order-wide specs.
- Order has many Payments; Payment has many Refunds.
- SalesEntry is append-only and references Payment/Refund/Order by nullable FKs with snapshotted tracking_id and method.

Validation and integrity:
- File extension validation via Django validators.
- Unique constraints on payment intent/payment IDs and active QR intent per order.
- Unique constraint on file version numbers per OrderFile.
- Cascading deletes for files and versions when their parent is deleted.

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [models.py:284-462](file://backend/apps/orders/models.py#L284-L462)
- [models.py:482-513](file://backend/apps/orders/models.py#L482-L513)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [models.py:8-61](file://backend/apps/payments/models.py#L8-L61)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-130](file://backend/apps/payments/models.py#L104-L130)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Architecture Overview
The order lifecycle is enforced by a locked transition service that validates allowed moves, updates timestamps, locks pricing at terminal states, records history, emits events, and notifies stakeholders.

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "Order API"
participant Lifecycle as "Lifecycle Service"
participant DB as "Database"
participant Audit as "Activity Log"
participant Notify as "Notifications"
Client->>API : "Transition order to new status"
API->>Lifecycle : "transition_order(order, target)"
Lifecycle->>DB : "SELECT ... FOR UPDATE"
Lifecycle->>Lifecycle : "Validate allowed transition"
Lifecycle->>DB : "UPDATE Order + timestamps"
Lifecycle->>Audit : "log_activity(...)"
Lifecycle->>Notify : "notify_status_change(...)"
Lifecycle-->>API : "Updated Order"
API-->>Client : "Success response"
```

**Diagram sources**
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)

## Detailed Component Analysis

### Order Model
- Tracking ID: auto-generated unique code used for public tracking.
- Customer info: optional user link; guest name and contact snapshot for non-authenticated users.
- Status: text choices covering draft through completed, with dedicated cancelled-at-printer state.
- Payment fields: type, method, subtotal, gross subtotal, discount total, amount paid, and JSON breakdown.
- Catalogue snapshot: protected reference to product with field snapshots so archived products remain reviewable.
- Promotion linkage: promotion request and input code; redemption/release handled during transitions.
- Processing fields: pending/processing/ready/failed, error codes, attempts, completion time, deduplication key, purge timestamp.
- Admin notes, revision note, reprint count, timestamps for creation/update/approval/completion.
- Soft delete: deleted_at and deleted_by with manager filtering out soft-deleted rows.
- Indexes: status+created_at and user+created_at for common queries.

Business rules:
- Balance due computed from subtotal minus amount paid.
- Paid-in-full check includes zero-subtotal cases.
- Contact matching supports guest tracking by email/phone match.
- set_status delegates to lifecycle service; direct persistence is disallowed.

```mermaid
classDiagram
class Order {
+tracking_id
+user
+guest_name
+guest_contact_method
+guest_contact_value
+status
+payment_type
+payment_method
+subtotal
+gross_subtotal
+discount_total
+quote_breakdown
+amount_paid
+catalogue_product
+product_*_snapshot
+promotion_request
+promotion_code_input
+pricing_locked_at
+deleted_at
+deleted_by
+deletion_reason
+processing_*
+admin_notes
+revision_note
+reprint_count
+created_at
+updated_at
+approved_at
+completed_at
+order_mode()
+balance_due()
+is_paid_in_full()
+refunded_amount()
+client_display_name()
+contact_email()
+contact_matches(value)
+set_status(new_status, note, actor, save)
+quote_specs()
}
```

**Diagram sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)

### Order Lifecycle and Status Transitions
Allowed transitions are explicitly defined. Terminal statuses are completed, rejected, and cancelled. Transition validation checks:
- Target status validity.
- Deleted orders cannot change status.
- Terminal orders require admin reopening.
- Completion requires no outstanding balance.
- In-house completion requires shop-prepared layouts for all catalogue files.
- Ready-for-pickup requires all current-run print jobs completed and none active.

Transitions:
- Draft → Awaiting Payment, Pending Review, Cancelled.
- Awaiting Payment → Pending Review, Rejected, Cancelled.
- Pending Review → Revision Requested, Approved Queued, Rejected, Cancelled, Completed.
- Revision Requested → Pending Review, Cancelled.
- Approved Queued → Printing, On Hold, Cancelled at Printer, Cancelled.
- Printing → On Hold, Printed Ready, Cancelled at Printer, Approved Queued, Cancelled.
- On Hold → Approved Queued, Printing, Printed Ready, Cancelled at Printer, Rejected, Cancelled.
- Printed Ready → Approved Queued, On Hold, Completed, Cancelled.
- Cancelled at Printer → Approved Queued, On Hold, Rejected, Cancelled.

Reopening:
- Admin-only reopen to Pending Review with required reason.

Audit and notifications:
- History row created with from/to status, note, and actor.
- Activity log entry written with before/after changes.
- Status change notification dispatched.

```mermaid
flowchart TD
Start(["Start"]) --> Validate["Validate target status<br/>and preconditions"]
Validate --> |Invalid| Reject["Reject with error code"]
Validate --> Apply["Apply transition:<br/>update status + timestamps"]
Apply --> LockPricing{"Terminal status?"}
LockPricing --> |Yes| SetLock["Set pricing_locked_at"]
LockPricing --> |No| SkipLock["Skip lock"]
SetLock --> History["Create OrderStatusHistory"]
SkipLock --> History
History --> Audit["Write activity log"]
Audit --> Notify["Send status notification"]
Notify --> End(["End"])
Reject --> End
```

**Diagram sources**
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [lifecycle.py:335-369](file://backend/apps/orders/services/lifecycle.py#L335-L369)

**Section sources**
- [lifecycle.py:14-78](file://backend/apps/orders/services/lifecycle.py#L14-L78)
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [lifecycle.py:174-245](file://backend/apps/orders/services/lifecycle.py#L174-L245)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [lifecycle.py:335-369](file://backend/apps/orders/services/lifecycle.py#L335-L369)

### OrderFile and Versioned Storage
OrderFile stores:
- Original, edited, and final (shop-prepared) files.
- Metadata: filename, type, content type, size, checksum, page count.
- Processing status and error codes.
- Color analysis and per-page overrides.
- Edit actions log, page selection, replacement flags, and current version counter.

Preview and print readiness:
- Previewable extensions include PDF, images, Office/text formats.
- Printable extensions limited to PDF and images for direct Epson upload.
- print_ready requires processing_status ready and, for documents, an edited or final artifact.

Page selection:
- selected_pages returns valid, sorted, de-duplicated 1-based indices within page_count.
- selected_page_count defaults to full document unless explicit selection exists.
- Page selection label provides human-readable summary.

Print file resolution:
- Prefers final_file if it matches current source/spec; otherwise edited_file; otherwise original file.
- Content type derived from prepared artifacts or original content type.

Versioning:
- OrderFileVersion archives superseded uploads with unique version_number per OrderFile.
- Only original bytes are archived; derived artefacts are discarded with old version.
- Cascade delete removes versions when OrderFile is deleted.

Upload validation:
- FileExtensionValidator restricts uploads to previewable extensions.

```mermaid
classDiagram
class OrderFile {
+order
+file
+edited_file
+final_file
+file_name
+file_type
+content_type
+size
+checksum
+processing_status
+processing_error_code
+processing_key
+page_count
+color_analysis
+color_page_overrides
+edit_actions
+page_selection
+replaced_by_admin
+rendered_by_admin
+current_version
+uploaded_at
+extension()
+print_ready()
+selected_pages()
+selected_page_count()
+page_selection_active()
+page_selection_label()
+print_file
+print_file_name()
+print_content_type()
}
class OrderFileVersion {
+order_file
+version_number
+file
+file_name
+file_type
+content_type
+size
+page_count
+edit_actions
+uploaded_by
+created_at
}
OrderFile "1" o-- "*" OrderFileVersion : "versions"
```

**Diagram sources**
- [models.py:284-462](file://backend/apps/orders/models.py#L284-L462)

**Section sources**
- [models.py:284-462](file://backend/apps/orders/models.py#L284-L462)

### PrintSpecification
- One-to-one with OrderFile; also supports order-wide specs.
- Fields map directly to Epson Connect v2 parameters: media size/type, color mode, sides, quality, copies, borderless, orientation, paper source, advanced options.
- Free-text instructions preserved for shop context.

Relationships:
- Back-reference to OrderFile via specification.
- Consumed by quotation engine through effective page modes and spec values.

**Section sources**
- [models.py:482-513](file://backend/apps/orders/models.py#L482-L513)

### OrderStatusHistory
- Records from_status, to_status, note, actor, and created_at.
- Ordered by creation time; pluralized verbose name for admin clarity.
- Used by lifecycle service to maintain an immutable audit trail.

**Section sources**
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)

### Payment, Refund, FinancialAdjustment, SalesEntry
Payment:
- Linked to Order with PROTECT to prevent accidental deletion.
- Idempotency keys, gateway identifiers, status, QR image URL, checkout expiry, paid timestamp, raw response.
- Indexes on order+status and status+created_at.
- Constraints ensure unique non-empty gateway IDs and only one active QR intent per order.

Refund:
- Linked to Payment with PROTECT.
- Tracks idempotency key, gateway refund ID, status, retries, errors, requester, and request ID.
- Constraint ensures unique non-empty gateway refund ID.

FinancialAdjustment:
- Audited post-payment price change with signed delta and old/new subtotal.
- Optional links to Payment and Refund.

SalesEntry:
- Append-only ledger recording payments and refunds.
- Snapshots tracking_id and method; uses SET_NULL on FKs to preserve records after deletions.
- Unique constraints per payment/refund kind; indexes on occurred_at+kind.
- Methods record_payment and record_refund are idempotent.

```mermaid
classDiagram
class Payment {
+order
+idempotency_key
+payment_intent_id
+payment_id
+amount
+currency
+method
+status
+gateway_status
+last_gateway_event_at
+superseded_at
+failure_code
+qr_image_url
+checkout_expires_at
+paid_at
+refund_status
+raw_response
+created_at
+updated_at
}
class Refund {
+payment
+amount
+reason
+method
+idempotency_key
+gateway_refund_id
+status
+requested_at
+completed_at
+attempt_count
+next_retry_at
+error_code
+requested_by
+request_id
}
class FinancialAdjustment {
+order
+actor
+reason
+delta
+old_subtotal
+new_subtotal
+payment
+refund
+created_at
}
class SalesEntry {
+payment
+refund
+order
+kind
+amount
+method
+tracking_id
+reason
+occurred_at
+created_at
+record_payment(payment)
+record_refund(refund, reason)
}
Payment "1" o-- "*" Refund : "refunds"
Order "1" o-- "*" Payment : "payments"
Order "1" o-- "*" FinancialAdjustment : "financial_adjustments"
Payment "1" o-- "*" SalesEntry : "sales_entries"
Refund "1" o-- "*" SalesEntry : "sales_entries"
```

**Diagram sources**
- [models.py:8-61](file://backend/apps/payments/models.py#L8-L61)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-130](file://backend/apps/payments/models.py#L104-L130)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

**Section sources**
- [models.py:8-61](file://backend/apps/payments/models.py#L8-L61)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-130](file://backend/apps/payments/models.py#L104-L130)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### Pricing Calculations
- Quotation engine computes itemised lines from print specifications and page counts.
- Price per side determined by PriceRule matching on media size/type/color/quality; wildcard “any” supported.
- Double-sided printing applies duplex discount factor.
- Auto color mode expands into mono and color lines with per-mode pricing.
- Fallback price per side used when no rule matches.

Integration points:
- Order.quote_specs aggregates per-file specs and page counts.
- Effective page modes consider color analysis results.
- Repricing service protects paid/locked orders and coordinates with promotions.

**Section sources**
- [quotation.py:23-42](file://backend/apps/pricing/quotation.py#L23-L42)
- [quotation.py:138-154](file://backend/apps/pricing/quotation.py#L138-L154)
- [models.py:212-231](file://backend/apps/orders/models.py#L212-L231)
- [repricing.py:15-33](file://backend/apps/orders/services/repricing.py#L15-L33)

## Dependency Analysis
- Order depends on:
  - User (optional), Catalogue.Product (protected), Promotion (nullable).
  - Many OrderFiles; each OrderFile has many OrderFileVersions.
  - Many PrintSpecifications (one per file).
  - Many Payments; Payment has many Refunds.
  - Many FinancialAdjustments.
  - Many SalesEntries (via nullable FKs).
- Lifecycle service depends on:
  - Order and OrderStatusHistory.
  - Activity logging and observability event emission.
  - Notification dispatch.
- Pricing engine depends on:
  - PriceRule and PricingSettings.
  - Effective page modes from color analysis.

Potential circular dependencies:
- Avoid importing services inside models where possible; use lazy imports (already present in methods like set_status and print_file).

External integrations:
- Epson Connect upload and capabilities (configuration in settings).
- PayMongo payment webhooks and reconciliation (payments module).

```mermaid
graph LR
Order --> OrderFile
OrderFile --> OrderFileVersion
Order --> PrintSpecification
Order --> OrderStatusHistory
Order --> Payment
Payment --> Refund
Order --> FinancialAdjustment
Payment --> SalesEntry
Refund --> SalesEntry
PricingEngine --> PriceRule
Order -.uses.-> PricingEngine
```

**Diagram sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [models.py:284-462](file://backend/apps/orders/models.py#L284-L462)
- [models.py:482-513](file://backend/apps/orders/models.py#L482-L513)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [models.py:8-61](file://backend/apps/payments/models.py#L8-L61)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-130](file://backend/apps/payments/models.py#L104-L130)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [quotation.py:23-42](file://backend/apps/pricing/quotation.py#L23-L42)

**Section sources**
- [models.py:27-147](file://backend/apps/orders/models.py#L27-L147)
- [models.py:284-462](file://backend/apps/orders/models.py#L284-L462)
- [models.py:482-513](file://backend/apps/orders/models.py#L482-L513)
- [models.py:516-530](file://backend/apps/orders/models.py#L516-L530)
- [models.py:8-61](file://backend/apps/payments/models.py#L8-L61)
- [models.py:64-101](file://backend/apps/payments/models.py#L64-L101)
- [models.py:104-130](file://backend/apps/payments/models.py#L104-L130)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [quotation.py:23-42](file://backend/apps/pricing/quotation.py#L23-L42)

## Performance Considerations
- Database indexes:
  - Order: status+created_at, user+created_at.
  - OrderFile: checksum, processing_key.
  - Payment: order+status, status+created_at.
  - Refund: next_retry_at.
  - SalesEntry: occurred_at+kind.
- Upload limits and memory:
  - MAX_UPLOAD_MB controls per-file memory limit.
  - MAX_ORDER_UPLOAD_MB controls total order upload memory.
  - DATA_UPLOAD_MAX_MEMORY_SIZE and FILE_UPLOAD_MAX_MEMORY_SIZE configured accordingly.
- Retention and cleanup:
  - FILE_RETENTION_DAYS controls purge timing.
  - ORPHAN_MIN_AGE_HOURS controls orphan cleanup threshold.
  - Scheduled tasks handle stalled processing, orphan cleanup, expired file purge, and webhook reconciliation.
- Async processing:
  - Celery task timeouts clamped relative to Epson upload timeout to avoid losing durable work.
  - Task acks late and reject-on-worker-lost ensure reliability.
- Query efficiency:
  - Manager filters out soft-deleted orders by default.
  - Select-for-update in lifecycle prevents race conditions during transitions.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid status transition:
  - Ensure target status is allowed from current status.
  - For terminal orders, use admin reopen with a reason.
  - Check balance due before completing; record remaining payment first.
- Print-ready constraints:
  - For printed-ready, ensure all current-run print jobs are completed and none are active.
  - For in-house completion, ensure every catalogue file has a shop-prepared layout.
- File upload failures:
  - Verify extension is in PREVIEWABLE_EXTENSIONS.
  - For documents, ensure edited_file or final_file exists for print readiness.
- Payment reconciliation:
  - Use SalesEntry.record_payment and record_refund to avoid duplicate ledger entries.
  - Check unique constraints on payment_intent_id and gateway_refund_id.
- Large file handling:
  - Adjust MAX_UPLOAD_MB and MAX_ORDER_UPLOAD_MB to fit workload.
  - Monitor scheduled cleanup tasks for orphan and expired files.

**Section sources**
- [lifecycle.py:109-172](file://backend/apps/orders/services/lifecycle.py#L109-L172)
- [lifecycle.py:274-332](file://backend/apps/orders/services/lifecycle.py#L274-L332)
- [models.py:284-462](file://backend/apps/orders/models.py#L284-L462)
- [models.py:8-61](file://backend/apps/payments/models.py#L8-L61)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [settings.py:349-375](file://backend/print_service/settings.py#L349-L375)
- [settings.py:223-282](file://backend/print_service/settings.py#L223-L282)

## Conclusion
The order management schema provides a robust foundation for print order lifecycle management, versioned file storage, precise pricing, and auditable financial records. Strict transition rules, comprehensive validation, and thoughtful indexing ensure correctness and performance at scale. Integration points with payments and pricing enable accurate quoting, secure transactions, and reliable operational workflows.

[No sources needed since this section summarizes without analyzing specific files]