# Financial Auditing

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/payments/models.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [0004_backfill_sales_entries.py](file://backend/apps/payments/migrations/0004_backfill_sales_entries.py)
- [models.py (orders)](file://backend/apps/orders/models.py)
- [views.py (orders)](file://backend/apps/orders/views.py)
- [models.py (activitylog)](file://backend/apps/activitylog/models.py)
- [AdminSalesPage.tsx](file://frontend/src/pages/AdminSalesPage.tsx)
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
This document explains the financial auditing and sales ledger system used to record, reconcile, and report money movements for print orders. The design centers on an append-only SalesEntry ledger that captures payments and refunds exactly once, while Payment, Refund, Order, and ActivityLog models provide supporting context and auditability. Sales records are created when money moves; they are never modified or deleted. Reporting reads from the ledger so historical revenue remains intact even if related orders are deleted.

## Project Structure
The financial domain spans several modules:
- Payments module defines Payment, Refund, FinancialAdjustment, WebhookEvent, and the append-only SalesEntry ledger.
- Orders module defines Order with payment-related fields and derived helpers such as refunded_amount.
- ActivityLog provides a separate append-only staff/admin audit trail.
- Lifecycle and refund services orchestrate atomic transitions, idempotency, gateway interactions, and ledger writes.
- Admin UI consumes aggregated sales data and renders the ledger.

```mermaid
graph TB
subgraph "Payments"
P["Payment"]
R["Refund"]
SA["SalesEntry"]
FA["FinancialAdjustment"]
end
subgraph "Orders"
O["Order"]
end
subgraph "Audit"
AL["ActivityLog"]
end
subgraph "UI"
UI["Admin Sales Page"]
end
O --> P
P --> R
P --> SA
R --> SA
O --> SA
O --> AL
P --> AL
R --> AL
UI --> SA
```

**Diagram sources**
- [models.py:8-131](file://backend/apps/payments/models.py#L8-L131)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [models.py (orders):27-173](file://backend/apps/orders/models.py#L27-L173)
- [models.py (activitylog):5-40](file://backend/apps/activitylog/models.py#L5-L40)
- [AdminSalesPage.tsx:342-401](file://frontend/src/pages/AdminSalesPage.tsx#L342-L401)

**Section sources**
- [models.py:8-131](file://backend/apps/payments/models.py#L8-L131)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [models.py (orders):27-173](file://backend/apps/orders/models.py#L27-L173)
- [models.py (activitylog):5-40](file://backend/apps/activitylog/models.py#L5-L40)
- [AdminSalesPage.tsx:342-401](file://frontend/src/pages/AdminSalesPage.tsx#L342-L401)

## Core Components
- SalesEntry is the shop’s book of record. It stores one row per confirmed payment or refund, with kind determining sign (+payment, −refund). Rows are immutable after creation.
- Payment represents a PayMongo intent attached to an order, tracking status, timestamps, method, and gateway identifiers.
- Refund tracks partial/full refunds against a Payment, including idempotency keys, gateway IDs, retry state, and outcomes.
- FinancialAdjustment records post-payment price changes with signed deltas and snapshots of old/new subtotals.
- Order holds pricing, payment totals, and derived helpers like refunded_amount.
- ActivityLog provides an append-only staff/admin audit trail with snapshots and change diffs.

Key responsibilities:
- Create SalesEntry rows only through controlled entry points (webhooks, manual recording, refund completion).
- Never mutate or delete SalesEntry rows.
- Snapshot tracking_id and method into SalesEntry so deletions do not break reporting.
- Use unique constraints to prevent duplicate ledger entries for the same payment or refund.

**Section sources**
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [models.py:8-131](file://backend/apps/payments/models.py#L8-L131)
- [models.py (orders):27-173](file://backend/apps/orders/models.py#L27-L173)
- [models.py (activitylog):5-40](file://backend/apps/activitylog/models.py#L5-L40)

## Architecture Overview
Money movement flows through two primary paths:
- Online payments via webhooks update Payment and create a SalesEntry.
- Manual cash recording updates Order amount_paid and creates a SalesEntry.
- Refunds either complete locally (cash) or go through the gateway; successful refunds create a SalesEntry and adjust Order/Payment totals.

```mermaid
sequenceDiagram
participant Gateway as "PayMongo"
participant Webhook as "Webhook Handler"
participant Life as "apply_payment_event"
participant Order as "Order"
participant Pay as "Payment"
participant Ledger as "SalesEntry"
Gateway->>Webhook : "payment.paid" event
Webhook->>Life : apply_payment_event(payment, event_type, resource)
Life->>Order : select_for_update()
Life->>Pay : select_for_update()
Life->>Pay : validate amount/currency/status
Life->>Pay : set PAID, paid_at, gateway_status
Life->>Order : update amount_paid, pricing_locked_at
Life->>Ledger : record_payment(payment)
Life-->>Webhook : "applied"
```

**Diagram sources**
- [lifecycle.py:90-196](file://backend/apps/payments/lifecycle.py#L90-L196)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Detailed Component Analysis

### SalesEntry: Append-Only Ledger
SalesEntry is designed as an immutable ledger:
- One row per confirmed payment or refund.
- Unique constraints ensure exactly one payment entry per Payment and one refund entry per Refund.
- Tracking ID and method are snapshotted at write time.
- Signed amounts are computed by kind; queries can sum signed values for net sales.

```mermaid
classDiagram
class SalesEntry {
+int amount
+string kind
+string method
+string tracking_id
+datetime occurred_at
+record_payment(payment)
+record_refund(refund, reason)
}
class Payment {
+int amount
+string method
+string status
+datetime paid_at
}
class Refund {
+int amount
+string status
+string gateway_refund_id
}
class Order {
+int subtotal
+int amount_paid
+string tracking_id
}
SalesEntry --> Payment : "links"
SalesEntry --> Refund : "links"
SalesEntry --> Order : "snapshots tracking_id"
```

**Diagram sources**
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [models.py:8-131](file://backend/apps/payments/models.py#L8-L131)
- [models.py (orders):27-173](file://backend/apps/orders/models.py#L27-L173)

**Section sources**
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

### Recording Payments
Two mechanisms create payment entries:
- Webhook path: apply_payment_event validates provider events, transitions Payment to PAID, updates Order totals, and calls SalesEntry.record_payment.
- Manual cash path: record_cash_payment locks the Order, creates a Payment row with method cash, updates totals, transitions order lifecycle, and calls SalesEntry.record_payment.

```mermaid
flowchart TD
Start(["Payment Recorded"]) --> CheckExisting{"SalesEntry exists?"}
CheckExisting --> |Yes| Skip["Return None (idempotent)"]
CheckExisting --> |No| Create["Create SalesEntry<br/>kind=payment<br/>amount=centavos<br/>method=snapshot<br/>tracking_id=snapshot<br/>occurred_at=paid_at or now"]
Create --> End(["Ledger Updated"])
```

**Diagram sources**
- [models.py:264-274](file://backend/apps/payments/models.py#L264-L274)
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:90-196](file://backend/apps/payments/lifecycle.py#L90-L196)

**Section sources**
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:90-196](file://backend/apps/payments/lifecycle.py#L90-L196)
- [models.py:264-274](file://backend/apps/payments/models.py#L264-L274)

### Recording Refunds
Refunds follow a guarded workflow:
- request_refund enforces idempotency, remaining balance checks, and active refund conflicts.
- Cash refunds complete immediately; gateway refunds enqueue processing.
- Successful refunds call _complete_refund, which adjusts Payment/Order totals and calls SalesEntry.record_refund.

```mermaid
sequenceDiagram
participant Admin as "Admin/Service"
participant RefSvc as "request_refund/_complete_refund"
participant Pay as "Payment"
participant Ord as "Order"
participant Ref as "Refund"
participant Ledger as "SalesEntry"
Admin->>RefSvc : request_refund(payment, amount?, reason)
RefSvc->>Ref : create or reuse Refund
alt method == "cash"
RefSvc->>Ref : _complete_refund(refund)
else gateway
RefSvc->>Ref : enqueue process_refund
end
RefSvc->>Pay : update status/refund_status
RefSvc->>Ord : update amount_paid
RefSvc->>Ledger : record_refund(refund, reason)
```

**Diagram sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:201-256](file://backend/apps/payments/refunds.py#L201-L256)
- [models.py:277-286](file://backend/apps/payments/models.py#L277-L286)

**Section sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [refunds.py:201-256](file://backend/apps/payments/refunds.py#L201-L256)
- [models.py:277-286](file://backend/apps/payments/models.py#L277-L286)

### FinancialAdjustment: Post-Payment Price Changes
FinancialAdjustment captures audited price changes after payment:
- Stores signed delta and snapshots of old/new subtotals.
- Links to Order, optional Payment/Refund, and actor.
- Ensures adjustments are explicit and traceable rather than silent mutations.

```mermaid
classDiagram
class FinancialAdjustment {
+int delta
+int old_subtotal
+int new_subtotal
+string reason
+order FK
+payment FK?
+refund FK?
+actor FK?
}
class Order
class Payment
class Refund
FinancialAdjustment --> Order
FinancialAdjustment --> Payment
FinancialAdjustment --> Refund
```

**Diagram sources**
- [models.py:104-131](file://backend/apps/payments/models.py#L104-L131)

**Section sources**
- [models.py:104-131](file://backend/apps/payments/models.py#L104-L131)

### Audit Trail Maintenance
ActivityLog provides a separate append-only trail for staff/admin actions:
- Captures actor, action verb, object type/id, snapshot repr, detail, JSON changes, outcome, and request_id.
- Uses SET_NULL for actor/object references and snapshots for email/repr to keep history meaningful after deletions.

```mermaid
classDiagram
class ActivityLog {
+string actor_email
+string action
+string object_type
+int object_id
+string object_repr
+json changes
+string outcome
+string request_id
+datetime created_at
}
```

**Diagram sources**
- [models.py (activitylog):5-40](file://backend/apps/activitylog/models.py#L5-L40)

**Section sources**
- [models.py (activitylog):5-40](file://backend/apps/activitylog/models.py#L5-L40)

### Data Integrity and Compliance
- Idempotency:
  - Payment intents use idempotency_key and unique constraints to avoid duplicates.
  - Refunds enforce idempotency_key uniqueness and check active/succeeded states.
- Immutability:
  - SalesEntry rows are never updated or deleted; unique constraints enforce one entry per payment/refund.
- Snapshots:
  - SalesEntry stores tracking_id and method; Order deletion leaves a traceable ledger row.
- Validation:
  - Webhook handlers validate amount, currency, identity, and status before applying changes.
- Reconciliation:
  - Backfill migration ensures pre-existing paid/refunded payments have corresponding SalesEntry rows.

**Section sources**
- [models.py:44-58](file://backend/apps/payments/models.py#L44-L58)
- [models.py:91-98](file://backend/apps/payments/models.py#L91-L98)
- [models.py:235-249](file://backend/apps/payments/models.py#L235-L249)
- [0004_backfill_sales_entries.py:1-31](file://backend/apps/payments/migrations/0004_backfill_sales_entries.py#L1-L31)

### Financial Reporting Queries
Reporting reads from SalesEntry:
- Net sales = sum(signed_amount) over a date range.
- Gross vs refunds per method are grouped by method and kind.
- The admin dashboard aggregates counts, gross, refunds, and net per method, then displays the paginated ledger.

```mermaid
flowchart TD
QStart(["Report Period"]) --> Filter["Filter SalesEntry by occurred_at range"]
Filter --> GroupByMethod["Group by method"]
GroupByMethod --> SumSigned["Sum signed_amount per kind"]
SumSigned --> Render["Render totals and ledger table"]
```

[No sources needed since this diagram shows conceptual workflow, not actual code structure]

**Section sources**
- [AdminSalesPage.tsx:342-401](file://frontend/src/pages/AdminSalesPage.tsx#L342-L401)

### Relationship Between Orders, Payments, Refunds, and Sales Entries
- Order has many Payments; each Payment may have many Refunds.
- SalesEntry links to Payment and/or Refund and snapshots Order tracking_id.
- Deleting an Order does not remove SalesEntry rows; it preserves the financial history.

```mermaid
erDiagram
ORDER ||--o{ PAYMENT : "has"
PAYMENT ||--o{ REFUND : "has"
PAYMENT ||--o{ SALES_ENTRY : "creates payment entry"
REFUND ||--o{ SALES_ENTRY : "creates refund entry"
ORDER ||--o{ SALES_ENTRY : "snapshots tracking_id"
```

**Diagram sources**
- [models.py:8-131](file://backend/apps/payments/models.py#L8-L131)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [models.py (orders):27-173](file://backend/apps/orders/models.py#L27-L173)

**Section sources**
- [models.py:8-131](file://backend/apps/payments/models.py#L8-L131)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [models.py (orders):27-173](file://backend/apps/orders/models.py#L27-L173)

## Dependency Analysis
- Lifecycle depends on Order lifecycle services and notifications; it also writes SalesEntry.
- Refunds depend on PayMongo client, activity logging, metrics, and observability; they write SalesEntry upon success.
- Views trigger manual payment recording and log activity.

```mermaid
graph LR
LC["payments/lifecycle.py"] --> M["payments/models.py"]
LC --> OM["orders/models.py"]
RF["payments/refunds.py"] --> M
RF --> OM
V["orders/views.py"] --> LC
V --> RF
UI["frontend/AdminSalesPage.tsx"] --> M
```

**Diagram sources**
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [views.py (orders):1270-1469](file://backend/apps/orders/views.py#L1270-L1469)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [AdminSalesPage.tsx:342-401](file://frontend/src/pages/AdminSalesPage.tsx#L342-L401)

**Section sources**
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [views.py (orders):1270-1469](file://backend/apps/orders/views.py#L1270-L1469)

## Performance Considerations
- Indexes:
  - SalesEntry uses indexes on occurred_at and kind to optimize period-based reports.
  - Payment uses indexes on order+status and status+created_at for common queries.
- Row locking:
  - Webhook and manual payment paths use select_for_update on Order and Payment to prevent races.
- Idempotency:
  - Unique constraints and existence checks prevent duplicate ledger writes under retries.
- Aggregation:
  - Dashboard groups by method and sums signed amounts; ensure filters are applied early.

**Section sources**
- [models.py:40-43](file://backend/apps/payments/models.py#L40-L43)
- [models.py:237-239](file://backend/apps/payments/models.py#L237-L239)
- [lifecycle.py:31-87](file://backend/apps/payments/lifecycle.py#L31-L87)
- [lifecycle.py:90-196](file://backend/apps/payments/lifecycle.py#L90-L196)

## Troubleshooting Guide
Common issues and resolutions:
- Duplicate webhook events:
  - apply_payment_event returns "duplicate" when already PAID/REFUNDED; no extra SalesEntry is written.
- Amount or currency mismatch:
  - Handlers raise validation errors; check provider payload and local Payment fields.
- Late payments:
  - If payment arrives after cancellation or pickup, failure_code is set and automatic refund is requested; verify refund status.
- Refund reconciliation:
  - Use reconcile_refund_now to fetch gateway status; unknown statuses are retried with backoff.
- Missing ledger rows:
  - Run the backfill migration to populate SalesEntry for existing paid/refunded payments.

**Section sources**
- [lifecycle.py:90-196](file://backend/apps/payments/lifecycle.py#L90-L196)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)
- [0004_backfill_sales_entries.py:1-31](file://backend/apps/payments/migrations/0004_backfill_sales_entries.py#L1-L31)

## Conclusion
The financial auditing system guarantees an immutable, reconcilable ledger of money movements. SalesEntry captures every payment and refund exactly once, with strong idempotency, validation, and snapshotting. Reporting relies on this ledger, ensuring compliance and integrity even when operational entities change or are deleted. Refunds and adjustments are fully auditable, and reconciliation tools help resolve gateway discrepancies.