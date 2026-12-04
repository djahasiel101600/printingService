# Payment Status Checking

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/payments/views.py)
- [urls.py](file://backend/apps/payments/urls.py)
- [checkout.py](file://backend/apps/payments/checkout.py)
- [services.py](file://backend/apps/payments/services.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [models.py](file://backend/apps/payments/models.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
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
This document explains how to check payment status using the payment reference returned when starting a checkout. It covers:
- How to query and interpret payment status for an order.
- Polling patterns and real-time updates via webhooks.
- The meaning of payment status transitions (pending, paid, failed, expired, refunded).
- Example flows for handling different outcomes.
- Rate limiting considerations and best practices for efficient polling.

The implementation uses PayMongo QR Ph payments. A customer initiates checkout, receives a payment intent with a QR image URL and expiry, then either scans the QR or waits for a webhook. The server persists a durable Payment row whose status reflects the current outcome.

## Project Structure
Payment status checking is centered around the payments app:
- Checkout creation returns a reusable Payment row with status, QR image URL, and expiry.
- Webhooks update the Payment row as the gateway reports events.
- Clients can poll the Order/Payment state or rely on webhooks for near-real-time updates.

```mermaid
graph TB
Client["Client App"] --> Checkout["Checkout View<br/>POST /api/payments/checkout/"]
Checkout --> CheckoutLogic["Checkout Logic<br/>get_or_create_checkout_intent()"]
CheckoutLogic --> Gateway["PayMongo Client<br/>create intent / attach"]
Gateway --> PaymentRow["Payment Row<br/>status, qr_image_url, expires_at"]
PaymentRow --> Client
Gateway -- "Webhook" --> WebhookView["Webhook View<br/>POST /api/payments/webhook/"]
WebhookView --> WebhookProcessor["Webhook Processor<br/>receive_webhook() + process_webhook_event()"]
WebhookProcessor --> PaymentRow
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-161](file://backend/apps/payments/paymongo.py#L94-L161)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

**Section sources**
- [urls.py:14-28](file://backend/apps/payments/urls.py#L14-L28)
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)

## Core Components
- Checkout endpoint: Creates or reuses a Payment row, obtains a QR image URL, and sets expiry. Returns the current status.
- Webhook endpoint: Validates signatures, deduplicates events, and applies them idempotently to Payment rows.
- Payment model: Stores status transitions, gateway identifiers, QR metadata, and timestamps.
- Checkout logic: Ensures idempotency, handles stale/expired intents, and transitions orders to awaiting payment.
- Services layer: Provides wrappers for lifecycle operations such as marking payments paid/failed/refunded.

Key responsibilities:
- Querying status: Use the payment_id returned by checkout and/or the order tracking ID to read the latest Payment row.
- Real-time updates: Subscribe to webhooks; do not rely solely on polling.
- Expiry handling: Expired QRs are marked EXPIRED and require a new checkout.

**Section sources**
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [services.py:80-109](file://backend/apps/payments/services.py#L80-L109)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)

## Architecture Overview
The status flow combines synchronous checkout responses with asynchronous webhook-driven updates.

```mermaid
sequenceDiagram
participant C as "Client"
participant V as "CheckoutView"
participant L as "Checkout Logic"
participant G as "PayMongo Client"
participant DB as "Database"
participant W as "WebhookView"
participant P as "Webhook Processor"
C->>V : POST /api/payments/checkout/ {order_id, method, payment_type}
V->>L : create_checkout(order, payment_type)
L->>DB : Create/lock Payment row (PENDING)
L->>G : create_payment_intent()
G-->>L : intent {id, amount, status}
L->>G : create_payment_method()
G-->>L : method {id}
L->>G : attach_payment_method(intent_id, method_id)
G-->>L : attached {image_url, expires_at, status}
L->>DB : Persist qr_image_url, expires_at, gateway_status
L-->>V : Payment row
V-->>C : 201 {payment_id, amount, qr_image_url, expires_at, status}
Note over G,W : Later, gateway sends webhook
G->>W : POST /api/payments/webhook/ {event payload}
W->>P : receive_webhook() + enqueue
P->>DB : apply_payment_event(payment, event_type, resource)
P->>DB : Update Payment.status (paid/failed/expired)
P-->>W : processed/ignored
W-->>G : 200
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-161](file://backend/apps/payments/paymongo.py#L94-L161)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

## Detailed Component Analysis

### Payment Status Model and Transitions
The Payment model defines the authoritative status values used across the system:
- pending: Awaiting scan or payment completion.
- paid: Confirmed paid.
- failed: Payment rejected or declined.
- expired: QR checkout expired without payment.
- refunded: Refund completed.

Transitions are driven by:
- Checkout logic: marks EXPIRED when QR expires before payment.
- Webhook processor: applies payment.paid, payment.failed, qrph.expired events.
- Refunds module: updates refund-related states.

```mermaid
stateDiagram-v2
[*] --> Pending : "checkout created"
Pending --> Paid : "payment.paid"
Pending --> Failed : "payment.failed"
Pending --> Expired : "qrph.expired or timeout"
Paid --> Refunded : "refund.succeeded"
Failed --> [*]
Expired --> [*]
Refunded --> [*]
```

**Diagram sources**
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)
- [checkout.py:64-75](file://backend/apps/payments/checkout.py#L64-L75)
- [webhook.py:131-147](file://backend/apps/payments/webhook.py#L131-L147)

**Section sources**
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)
- [checkout.py:64-75](file://backend/apps/payments/checkout.py#L64-L75)
- [webhook.py:131-147](file://backend/apps/payments/webhook.py#L131-L147)

### Checkout Endpoint and Status Response
The checkout endpoint creates or reuses a Payment row and returns:
- payment_id: Identifier for the Payment row.
- amount and amount_peso: Amount due.
- payment_type: Full or partial.
- qr_image_url: QR code image URL for scanning.
- expires_at: When the QR becomes invalid.
- status: Current Payment status (typically pending at first response).

If pay-on-pickup is selected, the response indicates pickup selection and returns the updated order.

```mermaid
flowchart TD
Start(["POST /api/payments/checkout/"]) --> Validate["Validate request<br/>order_id, method, payment_type"]
Validate --> Ready{"Order payable<br/>and processing ready?"}
Ready -- No --> Error409["Return 409<br/>order_not_payable / files_processing"]
Ready -- Yes --> Method{"method == 'pickup'?"}
Method -- Yes --> Pickup["choose_pay_on_pickup()<br/>return 201 with order"]
Method -- No --> Intent["Create/reuse Payment row<br/>intent -> method -> attach"]
Intent --> QR["Persist qr_image_url, expires_at"]
QR --> Return201["Return 201 with payment details"]
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)

**Section sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)

### Webhook Processing and Idempotency
Webhooks are validated, deduplicated, and applied idempotently:
- Signature verification ensures authenticity.
- Payload hashing prevents duplicate processing.
- Events are enqueued and processed asynchronously.
- Supported events include payment.paid, payment.failed, and qrph.expired.

```mermaid
sequenceDiagram
participant GM as "Gateway"
participant WV as "WebhookView"
participant WP as "Webhook Processor"
participant DB as "Database"
GM->>WV : POST /api/payments/webhook/ {payload, signature}
WV->>WV : Verify signature & secret
WV->>WP : receive_webhook(payload)
WP->>DB : get_or_create(WebhookEvent)
WP->>DB : Enqueue process_webhook_event(event_id)
DB-->>WP : Event persisted
WP->>DB : select_for_update() + apply_payment_event()
DB-->>WP : Payment.status updated
WP-->>WV : processed/ignored
WV-->>GM : 200
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

### Simulate Payment (Development Only)
A development-only endpoint simulates a payment.paid webhook for a given Payment row. It is gated behind mock mode and non-production settings.

Use cases:
- Test UI flows that depend on payment confirmation.
- Validate downstream order transitions after payment.

**Section sources**
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)
- [urls.py:24-28](file://backend/apps/payments/urls.py#L24-L28)

## Dependency Analysis
The following diagram shows key dependencies between components involved in status checking.

```mermaid
graph LR
CheckoutView["CheckoutView"] --> CheckoutLogic["checkout.get_or_create_checkout_intent()"]
CheckoutView --> Services["services.create_checkout()"]
CheckoutLogic --> PayMongoClient["PayMongoClient"]
CheckoutLogic --> Models["Payment model"]
WebhookView["WebhookView"] --> WebhookProc["webhook.receive_webhook()"]
WebhookProc --> Lifecycle["lifecycle.apply_payment_event()"]
WebhookProc --> Models
Services --> Lifecycle
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [services.py:59-63](file://backend/apps/payments/services.py#L59-L63)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)

**Section sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [services.py:59-63](file://backend/apps/payments/services.py#L59-L63)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)

## Performance Considerations
- Prefer webhooks over polling: Webhooks provide near-real-time updates without repeated requests.
- If polling is necessary:
  - Use exponential backoff with jitter.
  - Stop polling once the Payment status reaches a terminal state (paid, failed, expired, refunded).
  - Cache the last known status client-side to avoid redundant calls.
- Respect rate limits:
  - The checkout endpoint applies throttling to protect against abuse.
  - Avoid tight loops; batch status checks where possible.
- Reuse checkout results:
  - The checkout logic returns a durable Payment row; reuse qr_image_url until expires_at.
  - Do not recreate intents unnecessarily; the service reuses active intents when appropriate.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid or missing webhook signature:
  - Ensure PAYMONGO_WEBHOOK_SECRET is configured and headers match expected format.
  - Check timestamp tolerance and digest keys accepted by the verifier.
- Duplicate webhook events:
  - The system deduplicates by event_id or payload hash; expect 200 with duplicate flag.
- Payment unavailable errors:
  - Temporary gateway issues return specific codes; retry with backoff.
- Expired QR:
  - If expires_at has passed, start a new checkout to obtain a fresh QR.
- Order not payable:
  - Ensure order status is DRAFT or AWAITING_PAYMENT and processing_status is ready.

Operational tips:
- Use the admin test connection endpoint to validate PayMongo integration steps (intent, method, attach).
- In development, simulate payment.paid to exercise end-to-end flows without live transactions.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [views.py:322-344](file://backend/apps/payments/views.py#L322-L344)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)
- [webhook.py:100-183](file://backend/apps/payments/webhook.py#L100-L183)

## Conclusion
Payment status checking relies on a durable Payment row that reflects the current state of a QR Ph checkout. Clients should:
- Use the payment_id from checkout to track status.
- Implement webhook listeners for real-time updates.
- Apply exponential backoff if polling is required.
- Handle terminal states (paid, failed, expired, refunded) and restart checkout when QR expires.

This approach balances reliability, idempotency, and performance while providing clear status semantics for all payment outcomes.