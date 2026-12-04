# Refund Processing

<cite>
**Referenced Files in This Document**
- [refunds.py](file://backend/apps/payments/refunds.py)
- [models.py](file://backend/apps/payments/models.py)
- [views.py](file://backend/apps/payments/views.py)
- [urls.py](file://backend/apps/payments/urls.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
- [orders_models.py](file://backend/apps/orders/models.py)
- [orders_services_init.py](file://backend/apps/orders/services/__init__.py)
- [orders_adjustments.py](file://backend/apps/orders/services/adjustments.py)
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
This document provides detailed API documentation for refund processing. It covers refund initiation, partial refunds, and refund status tracking. It explains the refund lifecycle states, business rules for eligibility, request/response formats, error handling, and integration with order cancellation workflows and financial reconciliation.

Refunds are modeled as durable records attached to payments. They can be full or partial, gateway-driven or cash-backed, and are reconciled against provider responses and webhooks. Completed refunds update payment and order balances and append an immutable sales ledger entry.

## Project Structure
Refund functionality lives primarily under the payments application:
- Domain logic: refund creation, validation, gateway submission, webhook application, and reconciliation.
- Data models: Payment, Refund, SalesEntry, WebhookEvent.
- HTTP endpoints: checkout, settings, webhook receiver, admin test/simulation, and sales dashboards.
- Background tasks: asynchronous refund processing.
- Order integration: cancellation triggers refund requests; adjustments validate refundable balances.

```mermaid
graph TB
subgraph "Payments App"
R["refunds.py"]
M["models.py"]
V["views.py"]
U["urls.py"]
T["tasks.py"]
end
subgraph "Orders App"
OM["orders_models.py"]
OS["orders_services_init.py"]
OA["orders_adjustments.py"]
end
V --> R
R --> M
R --> T
R --> OM
OS --> R
OA --> M
U --> V
```

**Diagram sources**
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [urls.py:1-29](file://backend/apps/payments/urls.py#L1-L29)
- [tasks.py:1-80](file://backend/apps/payments/tasks.py#L1-L80)
- [orders_models.py:1-531](file://backend/apps/orders/models.py#L1-L531)
- [orders_services_init.py:1-80](file://backend/apps/orders/services/__init__.py#L1-L80)
- [orders_adjustments.py:1-130](file://backend/apps/orders/services/adjustments.py#L1-L130)

**Section sources**
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [urls.py:1-29](file://backend/apps/payments/urls.py#L1-L29)
- [tasks.py:1-80](file://backend/apps/payments/tasks.py#L1-L80)
- [orders_models.py:1-531](file://backend/apps/orders/models.py#L1-L531)
- [orders_services_init.py:1-80](file://backend/apps/orders/services/__init__.py#L1-L80)
- [orders_adjustments.py:1-130](file://backend/apps/orders/services/adjustments.py#L1-L130)

## Core Components
- Refund domain functions:
  - Request creation with idempotency and partial amount support.
  - Gateway submission and transient retry scheduling.
  - Webhook event application without assuming success.
  - Reconciliation against provider state.
  - Order-level refund orchestration across all paid payments.
- Data models:
  - Payment tracks intent, gateway identifiers, amounts, method, and refund status.
  - Refund tracks amount, reason, method, idempotency key, gateway ID, lifecycle status, retries, errors, and audit fields.
  - SalesEntry is an append-only ledger capturing payments and refunds for reconciliation.
  - WebhookEvent stores provider events with deduplication.
- HTTP surface:
  - Checkout endpoint creates payment intents and QR Ph sessions.
  - Webhook endpoint receives signed provider events.
  - Admin endpoints provide connection tests, simulation, and sales dashboards.

**Section sources**
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)
- [views.py:56-514](file://backend/apps/payments/views.py#L56-L514)
- [urls.py:14-29](file://backend/apps/payments/urls.py#L14-L29)

## Architecture Overview
The refund architecture combines synchronous request validation, asynchronous gateway processing, and durable reconciliation.

```mermaid
sequenceDiagram
participant Client as "Client"
participant API as "Payment Views"
participant Refund as "Refund Logic"
participant Task as "Background Task"
participant Provider as "PayMongo"
participant DB as "Django ORM"
Client->>API : "POST /api/payments/checkout/"
API->>DB : "Create Payment"
API-->>Client : "Checkout response"
Note over Client,Refund : "Order cancellation or admin action triggers refund request"
Client->>Refund : "request_refund(payment, amount?, idempotency_key)"
Refund->>DB : "Validate balance, idempotency, active refunds"
alt Cash method
Refund->>DB : "Complete refund immediately"
else Gateway method
Refund->>Task : "Enqueue process_refund(refund_id)"
Task->>Provider : "create_refund(...)"
Provider-->>Task : "Result (status, amount, currency)"
Task->>Refund : "_process_refund_now(...)"
Refund->>DB : "Update status, schedule retries if needed"
end
Provider-->>API : "Webhook event"
API->>Refund : "apply_refund_event(refund, event_type, resource)"
Refund->>DB : "Apply state changes, complete if succeeded"
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [tasks.py:1-80](file://backend/apps/payments/tasks.py#L1-L80)

## Detailed Component Analysis

### Refund Lifecycle States and Eligibility Rules
- Statuses:
  - REQUESTED: Created and awaiting processing.
  - PROCESSING: Submitted to provider or pending provider state.
  - SUCCEEDED: Money movement confirmed; payment/order balances updated; sales ledger appended.
  - FAILED: Non-transient rejection; completed_at set.
  - CANCELED: Duplicate gateway refund or explicit cancel; completed_at set.
  - UNKNOWN: Needs reconciliation; next_retry_at scheduled.
- Eligibility:
  - Amount must be a positive integer centavos and cannot exceed unrefunded balance.
  - Idempotency keys prevent duplicate operations and enforce matching payment and amount.
  - Only one active refund per payment unless it matches the requested amount.
  - Cash refunds complete immediately; gateway refunds go through provider flow.
  - Completed refunds cannot exceed original payment amount.

```mermaid
stateDiagram-v2
[*] --> REQUESTED
REQUESTED --> PROCESSING : "Submit to provider"
PROCESSING --> SUCCEEDED : "Provider confirms"
PROCESSING --> UNKNOWN : "Amount/currency mismatch or unknown status"
PROCESSING --> FAILED : "Non-transient rejection"
PROCESSING --> CANCELED : "Duplicate gateway refund"
UNKNOWN --> PROCESSING : "Reconcile and retry"
FAILED --> [*]
CANCELED --> [*]
SUCCEEDED --> [*]
```

**Diagram sources**
- [refunds.py:24-33](file://backend/apps/payments/refunds.py#L24-L33)
- [refunds.py:126-198](file://backend/apps/payments/refunds.py#L126-L198)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

**Section sources**
- [refunds.py:24-33](file://backend/apps/payments/refunds.py#L24-L33)
- [refunds.py:126-198](file://backend/apps/payments/refunds.py#L126-L198)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

### Refund Initiation API
- Purpose: Create a refund record for a payment, optionally partial, with idempotency.
- Inputs:
  - payment: Payment object reference.
  - amount: Optional integer centavos; defaults to remaining unrefunded balance.
  - idempotency_key: Optional unique string to prevent duplicates.
  - reason: Optional short text.
  - actor/request_id: Optional audit fields.
- Behavior:
  - Validates payment ownership and locks rows.
  - Enforces idempotency and active-refund constraints.
  - Computes refund amount and validates positivity and cap.
  - Creates Refund row; emits audit and observability events.
  - For cash method, completes immediately; otherwise enqueues background processing.
- Outputs:
  - Returns the created or reused Refund instance.

```mermaid
flowchart TD
Start(["request_refund"]) --> Lock["Lock Order + Payment"]
Lock --> Idem{"Idempotency key present?"}
Idem --> |Yes| CheckExisting["Find existing refund by key"]
CheckExisting --> Match{"Same payment and amount?"}
Match --> |No| ErrorKey["Raise idempotency conflict"]
Match --> |Yes| ReturnExisting["Return existing refund"]
Idem --> |No| CalcRemaining["Compute remaining unrefunded balance"]
CalcRemaining --> ActiveCheck{"Active refund exists?"}
ActiveCheck --> |Yes| ActiveMatch{"Matches requested amount?"}
ActiveMatch --> |No| ErrorActive["Raise conflicting active refund"]
ActiveMatch --> |Yes| ReturnActive["Return active refund"]
ActiveCheck --> |No| ValidateAmount["Validate amount type and bounds"]
ValidateAmount --> CreateRefund["Create Refund row"]
CreateRefund --> Method{"Cash method?"}
Method --> |Yes| Complete["Complete refund immediately"]
Method --> |No| Enqueue["Enqueue background processing"]
Enqueue --> End(["Return Refund"])
Complete --> End
ErrorKey --> End
ErrorActive --> End
```

**Diagram sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)

**Section sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)

### Partial Refunds
- Supported via optional amount parameter.
- Remaining balance is computed from succeeded refunds; partials are allowed up to that balance.
- Multiple partials can be issued until the payment is fully refunded.
- Completed refunds cannot exceed original payment amount; system enforces this invariant.

**Section sources**
- [refunds.py:151-169](file://backend/apps/payments/refunds.py#L151-L169)
- [refunds.py:217-242](file://backend/apps/payments/refunds.py#L217-L242)

### Refund Status Tracking
- Query Refund rows by payment and status.
- Track attempt_count, next_retry_at, error_code, gateway_refund_id.
- Use reconcile_refund_now to fetch provider state and apply updates.
- Webhook events update status without assuming success; duplicates and ignored cases are handled.

**Section sources**
- [refunds.py:259-316](file://backend/apps/payments/refunds.py#L259-L316)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)

### Integration with Order Cancellation Workflow
- Order deletion or rejection triggers refund requests for all paid payments.
- The service collects paid payments and calls request_refund for each.
- If unresolved refunds exist, deletion may be blocked unless overridden.
- Adjustments require sufficient unrefunded balance on a single payment; otherwise they fail with guidance.

```mermaid
sequenceDiagram
participant Admin as "Admin Action"
participant OrderSvc as "Order Services"
participant Refund as "Refund Logic"
participant Payments as "Payments"
Admin->>OrderSvc : "Delete/Reject order"
OrderSvc->>Payments : "Collect paid payments"
Payments-->>OrderSvc : "List of payments"
OrderSvc->>Refund : "refund_order(order, reason, actor, request_id)"
loop Each payment
Refund->>Refund : "request_refund(payment, ...)"
end
OrderSvc-->>Admin : "Result or block if unresolved refunds"
```

**Diagram sources**
- [orders_services_init.py:26-80](file://backend/apps/orders/services/__init__.py#L26-L80)
- [refunds.py:536-548](file://backend/apps/payments/refunds.py#L536-L548)

**Section sources**
- [orders_services_init.py:26-80](file://backend/apps/orders/services/__init__.py#L26-L80)
- [refunds.py:536-548](file://backend/apps/payments/refunds.py#L536-L548)

### Financial Reconciliation Process
- Completed refunds update:
  - Payment.status to REFUNDED or PAID depending on total refunded vs amount.
  - Payment.refund_status to "succeeded" or "partially_refunded".
  - Order.amount_paid reduced by refunded amount.
  - SalesEntry appended with kind=REFUND and amount in centavos.
- Sales dashboard reads the append-only ledger to compute gross, refunds, and net totals.

```mermaid
flowchart TD
A["Refund SUCCEEDED"] --> B["Update Payment status and refund_status"]
B --> C["Reduce Order.amount_paid"]
C --> D["Append SalesEntry(kind=REFUND)"]
D --> E["SalesDashboard aggregates gross/refunds/net"]
```

**Diagram sources**
- [refunds.py:201-256](file://backend/apps/payments/refunds.py#L201-L256)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)

**Section sources**
- [refunds.py:201-256](file://backend/apps/payments/refunds.py#L201-L256)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [views.py:409-484](file://backend/apps/payments/views.py#L409-L484)

### API Endpoints Related to Refunds
- Checkout:
  - POST /api/payments/checkout/
  - Creates payment intent or records pay-on-pickup selection.
  - Returns payment metadata including amount, QR image URL, expiration, and status.
- Webhook:
  - POST /api/payments/webhook/
  - Verifies signature, stores event, and applies provider events including refund outcomes.
- Admin helpers:
  - GET /api/admin/paymongo/test-connection/
  - POST /api/payments/webhook/simulate/ (dev only)
  - GET /api/admin/sales/dashboard/
  - GET /api/admin/sales/entries/

Note: Refund initiation is typically triggered by order workflows or internal services rather than a direct public endpoint. The refund lifecycle is driven by request_refund and processed via background tasks and webhooks.

**Section sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)
- [views.py:409-514](file://backend/apps/payments/views.py#L409-L514)
- [urls.py:14-29](file://backend/apps/payments/urls.py#L14-L29)

### Request and Response Formats
- Refund request inputs:
  - payment: Payment identifier or object reference.
  - amount: Integer centavos (optional).
  - idempotency_key: String (optional).
  - reason: String (optional).
  - actor/request_id: Audit fields (optional).
- Refund outputs:
  - Refund instance with fields such as id, payment_id, amount, method, status, gateway_refund_id, requested_at, completed_at, attempt_count, next_retry_at, error_code, requested_by, request_id.
- Payment outputs:
  - Fields include id, payment_intent_id, payment_id, amount, currency, method, status, gateway_status, last_gateway_event_at, superseded_at, failure_code, qr_image_url, checkout_expires_at, paid_at, refund_status, raw_response, timestamps.
- Sales entries:
  - Fields include id, kind, amount, amount_peso, method, tracking_id, order_id, reason, occurred_at.

**Section sources**
- [refunds.py:88-198](file://backend/apps/payments/refunds.py#L88-L198)
- [models.py:8-102](file://backend/apps/payments/models.py#L8-L102)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [views.py:371-384](file://backend/apps/payments/views.py#L371-L384)

### Error Handling for Failed Refunds
- Validation errors:
  - Invalid amount type or bounds.
  - Idempotency conflicts.
  - Conflicting active refund.
  - Payment mismatch.
- Provider errors:
  - Transient errors schedule retries with exponential backoff capped at five attempts.
  - Non-transient rejections mark refund as FAILED with error_code.
  - Amount/currency mismarks refund as UNKNOWN with retry window.
  - Duplicate gateway refund marks refund as CANCELED.
- Webhook application:
  - Duplicates return "duplicate"; canceled refunds return "ignored".
  - Unknown statuses schedule reconciliation.

**Section sources**
- [refunds.py:126-198](file://backend/apps/payments/refunds.py#L126-L198)
- [refunds.py:319-415](file://backend/apps/payments/refunds.py#L319-L415)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

## Dependency Analysis
- Refund logic depends on:
  - Payment and Order models for locking and balance checks.
  - PayMongo client for creating and retrieving refunds.
  - Tasks module for background processing.
  - Activity log and metrics for auditing and observability.
- Order services depend on refund logic during cancellation/deletion.
- Adjustments depend on refundable balances and active refund states.

```mermaid
graph LR
Refunds["refunds.py"] --> Models["models.py"]
Refunds --> Tasks["tasks.py"]
Refunds --> OrdersModels["orders_models.py"]
Views["views.py"] --> Refunds
OrderServices["orders_services_init.py"] --> Refunds
Adjustments["orders_adjustments.py"] --> Models
```

**Diagram sources**
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [tasks.py:1-80](file://backend/apps/payments/tasks.py#L1-L80)
- [orders_models.py:1-531](file://backend/apps/orders/models.py#L1-L531)
- [orders_services_init.py:1-80](file://backend/apps/orders/services/__init__.py#L1-L80)
- [orders_adjustments.py:1-130](file://backend/apps/orders/services/adjustments.py#L1-L130)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)

**Section sources**
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [tasks.py:1-80](file://backend/apps/payments/tasks.py#L1-L80)
- [orders_models.py:1-531](file://backend/apps/orders/models.py#L1-L531)
- [orders_services_init.py:1-80](file://backend/apps/orders/services/__init__.py#L1-L80)
- [orders_adjustments.py:1-130](file://backend/apps/orders/services/adjustments.py#L1-L130)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)

## Performance Considerations
- Database locking:
  - select_for_update ensures safe concurrent access to Order, Payment, and Refund rows.
- Retry strategy:
  - Exponential backoff with capped attempts reduces provider load while preserving durability.
- Ledger design:
  - Append-only SalesEntry avoids expensive recomputation and supports efficient aggregation.
- Observability:
  - Metrics and events track failures and reconciliation anomalies for proactive monitoring.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Refund stuck in REQUESTED:
  - Ensure background worker is running; check enqueue logs.
  - Use reconcile_refund_now to fetch provider state.
- Refund marked FAILED:
  - Inspect error_code and attempt_count.
  - Verify provider credentials and network connectivity.
- Refund marked UNKNOWN:
  - Trigger reconciliation; check amount/currency mismatches.
- Payment not updating to REFUNDED:
  - Confirm succeeded total equals or exceeds payment amount.
  - Check SalesEntry for refund recording.
- Order deletion blocked due to unresolved refunds:
  - Resolve pending refunds or override reason where appropriate.

**Section sources**
- [refunds.py:259-316](file://backend/apps/payments/refunds.py#L259-L316)
- [refunds.py:490-533](file://backend/apps/payments/refunds.py#L490-L533)
- [orders_services_init.py:26-80](file://backend/apps/orders/services/__init__.py#L26-L80)

## Conclusion
The refund system provides robust, auditable, and reconcilable processing for both full and partial refunds. It integrates tightly with payment and order lifecycles, enforces strict eligibility rules, and maintains financial integrity through an append-only ledger. Operational reliability is ensured by idempotency, transactional safety, retry scheduling, and webhook-driven reconciliation.

[No sources needed since this section summarizes without analyzing specific files]