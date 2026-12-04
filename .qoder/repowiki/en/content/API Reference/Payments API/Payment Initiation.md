# Payment Initiation

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/payments/views.py)
- [checkout.py](file://backend/apps/payments/checkout.py)
- [services.py](file://backend/apps/payments/services.py)
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [models.py](file://backend/apps/payments/models.py)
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
This document describes the payment initiation API that creates QR Ph payments through PayMongo for printing orders. It focuses on the checkout endpoint, its request parameters, response format, error handling, and how initiating a payment updates order lifecycle state. The implementation is idempotent, durable, and integrates with webhooks to finalize payments.

## Project Structure
Payment initiation lives under the `payments` Django app:
- HTTP entry points are REST views.
- Checkout orchestration is implemented as transactional services.
- PayMongo integration is encapsulated by a dedicated client.
- Webhooks receive provider events and apply them atomically.
- Models capture payment intent state, expiry, and ledger entries.

```mermaid
graph TB
Client["Client App"] --> CheckoutView["CheckoutView<br/>POST /payments/checkout"]
CheckoutView --> Services["services.create_checkout()"]
Services --> Checkout["checkout.get_or_create_checkout_intent()"]
Checkout --> PayMongo["PayMongoClient"]
PayMongo --> Provider["PayMongo API"]
Checkout --> OrderModel["Order model"]
Checkout --> PaymentModel["Payment model"]
Provider --> Webhook["WebhookView<br/>POST /payments/webhook"]
Webhook --> Lifecycle["lifecycle.apply_payment_event()"]
Lifecycle --> OrderModel
Lifecycle --> PaymentModel
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [services.py:59-63](file://backend/apps/payments/services.py#L59-L63)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)
- [webhook.py:207-243](file://backend/apps/payments/webhook.py#L207-L243)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

**Section sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)
- [webhook.py:207-243](file://backend/apps/payments/webhook.py#L207-L243)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)

## Core Components
- CheckoutView: Validates input, enforces order eligibility, calls checkout service, and returns either a QR Ph checkout or a pickup selection result.
- Checkout service: Creates or reuses a durable Payment row, computes amount, calls PayMongo, persists gateway IDs and QR image URL, and transitions order status.
- PayMongoClient: Encapsulates PayMongo calls (intent, payment method, attach), normalizes QR images, and supports mock mode.
- Webhook handler: Verifies signatures, deduplicates events, and applies payment lifecycle changes.
- Lifecycle engine: Applies payment events atomically, updates order balances and statuses, records sales ledger entries, and handles late payments.

**Section sources**
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [checkout.py:27-239](file://backend/apps/payments/checkout.py#L27-L239)
- [paymongo.py:30-182](file://backend/apps/payments/paymongo.py#L30-L182)
- [webhook.py:35-184](file://backend/apps/payments/webhook.py#L35-L184)
- [lifecycle.py:31-214](file://backend/apps/payments/lifecycle.py#L31-L214)

## Architecture Overview
The checkout flow creates a reusable QR Ph checkout intent, attaches a payment method, and returns an image URL for scanning. A webhook later confirms payment and moves the order forward.

```mermaid
sequenceDiagram
participant Client as "Client"
participant View as "CheckoutView"
participant Svc as "services.create_checkout()"
participant Chk as "get_or_create_checkout_intent()"
participant PM as "PayMongoClient"
participant Prov as "PayMongo API"
participant WH as "WebhookView"
participant Lif as "apply_payment_event()"
Client->>View : POST /payments/checkout {order_id, method=qrph, payment_type}
View->>Svc : validate + authorize order
Svc->>Chk : create or reuse Payment row
Chk->>PM : create_payment_intent(amount, description)
PM->>Prov : POST /payment_intents
Prov-->>PM : intent {id, client_key, amount}
Chk->>PM : create_payment_method(type=qrph, billing)
PM->>Prov : POST /payment_methods
Prov-->>PM : method {id}
Chk->>PM : attach_payment_method(intent_id, method_id, client_key, return_url)
PM->>Prov : POST /payment_intents/{id}/attach
Prov-->>PM : next_action.image_url, expires_at
Chk->>Chk : persist qr_image_url, checkout_expires_at
Chk->>View : Payment object
View-->>Client : 201 {method, payment_id, amount, qr_image_url, expires_at, status}
Note over Prov,WH : Later, PayMongo sends webhook
Prov->>WH : POST /payments/webhook {event}
WH->>Lif : apply_payment_event(payment, "payment.paid", resource)
Lif->>Lif : validate amount/currency, update Payment & Order
Lif-->>WH : applied
WH-->>Prov : 200
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [services.py:59-63](file://backend/apps/payments/services.py#L59-L63)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)
- [webhook.py:207-243](file://backend/apps/payments/webhook.py#L207-L243)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

## Detailed Component Analysis

### Checkout Endpoint
- Method and path: `POST /payments/checkout`
- Purpose: Create a QR Ph checkout or record a pay-on-pickup choice.
- Permissions: Public view; guest access validated via tracking ID and contact when unauthenticated.
- Throttling: Uses a checkout throttle class.

Request body fields
- `order_id` (integer, required): Target order.
- `method` (string, optional, default `"qrph"`): Either `"qrph"` or `"pickup"`.
- `payment_type` (string, optional): Required when `method="qrph"`. Allowed values:
  - `"full"`
  - `"partial"`
- `tracking_id` (string, optional): Used for guest verification.
- `contact` (string, optional): Used for guest verification.

Validation rules
- When `method="qrph"`, `payment_type` must be provided.
- If `method="pickup"`, shop settings must allow pay upon pickup.
- Order must be in `DRAFT` or `AWAITING_PAYMENT` and have `processing_status="ready"`.

Success responses
- For `method="qrph"`:
  - Status: `201`
  - Body includes:
    - `method`: `"qrph"`
    - `payment_id`: local Payment primary key
    - `amount`: integer centavos
    - `amount_peso`: float peso value
    - `payment_type`: full or partial
    - `qr_image_url`: scannable QR image URL or data URL
    - `expires_at`: expiry datetime string
    - `status`: local payment status
    - `mock_mode`: boolean indicating mock mode
- For `method="pickup"`:
  - Status: `201`
  - Body includes:
    - `method`: `"pickup"`
    - `detail`: confirmation message
    - `order`: serialized order data

Error responses
- `409` `order_not_payable`: Order not payable or processing not ready.
- `400` `checkout_rejected`: PayMongo rejected checkout (e.g., invalid configuration).
- `503` `payment_unavailable`: PayMongo unreachable or temporary failure.
- `502` `checkout_unavailable`: Unexpected internal error.

Example successful creation
- Request:
  - `POST /payments/checkout`
  - Body: `{ "order_id": 123, "method": "qrph", "payment_type": "full" }`
- Response:
  - `201 Created`
  - `{ "method": "qrph", "payment_id": 456, "amount": 1800, "amount_peso": 18.0, "payment_type": "full", "qr_image_url": "...", "expires_at": "2026-10-03T08:47:56Z", "status": "pending", "mock_mode": false }`

Example insufficient amount
- If the computed amount is zero or negative, the checkout service raises a provider error which surfaces as:
  - `400` `checkout_rejected` with detail explaining the rejection.

Example invalid order
- If the order is not in `DRAFT` or `AWAITING_PAYMENT`, or processing is not complete:
  - `409` `order_not_payable` or `files_processing`.

**Section sources**
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [checkout.py:27-239](file://backend/apps/payments/checkout.py#L27-L239)
- [services.py:59-63](file://backend/apps/payments/services.py#L59-L63)

### PayMongo Integration
The checkout service performs three steps:
1. Create a Payment Intent with amount, currency PHP, and allowed method QR Ph.
2. Create a QR Ph Payment Method with billing details from the order.
3. Attach the Payment Method to the Intent to obtain the QR image URL and expiry.

Key behaviors
- Idempotency: Each checkout uses a unique idempotency key so retries do not create duplicate intents.
- Reuse: If a pending QR Ph checkout exists for the same amount, it is reused rather than recreated.
- Expiry: QR expiry is normalized from ISO strings or Unix timestamps and stored locally.
- Error mapping: Network errors map to `payment_unavailable`; provider validation errors map to `checkout_rejected`.

QR image normalization
- If PayMongo returns a bare Base64 blob, it is prefixed with a data URL so the frontend can render it directly.

Mock mode
- In mock mode, all PayMongo calls are simulated and a placeholder QR image is returned.

**Section sources**
- [paymongo.py:30-182](file://backend/apps/payments/paymongo.py#L30-L182)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)

### Order Lifecycle Integration
Initiating checkout updates order state:
- On success, if the order is `DRAFT`, it transitions to `AWAITING_PAYMENT`.
- If already `AWAITING_PAYMENT`, the transition is recorded without changing status.
- After payment confirmation via webhook, the order transitions to `PENDING_REVIEW` and balance is updated.

Late payments
- If a payment arrives after the order has moved past awaiting payment or was cancelled, the payment is recorded but marked as unexpected and a refund is requested automatically.

**Section sources**
- [checkout.py:220-239](file://backend/apps/payments/checkout.py#L220-L239)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

### Webhook Handling
Webhooks verify signatures using a configured secret and timestamp tolerance. Events are persisted and deduplicated before processing. Supported event types:
- `payment.paid`
- `payment.failed`
- `qrph.expired`

Processing behavior
- `payment.paid`: Validates amount and currency, marks Payment paid, updates Order balance, transitions to `PENDING_REVIEW`, records sales ledger, and notifies relevant parties.
- `payment.failed` / `qrph.expired`: Marks Payment failed or expired without regressing paid/refunded states.

**Section sources**
- [webhook.py:35-184](file://backend/apps/payments/webhook.py#L35-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)

### Data Model Highlights
- Payment: Stores intent IDs, amount, currency, method, status, QR image URL, expiry, and raw provider response.
- Unique constraints ensure one active QR Ph intent per order.
- SalesEntry: Append-only ledger capturing payments and refunds for reporting.

**Section sources**
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Dependency Analysis
```mermaid
classDiagram
class CheckoutView {
+post(request) Response
}
class Services {
+create_checkout(order, payment_type) Payment
+choose_pay_on_pickup(order) void
}
class CheckoutService {
+get_or_create_checkout_intent(order, payment_type) Payment
+choose_pay_on_pickup(order) void
}
class PayMongoClient {
+create_payment_intent(amount, description) dict
+create_payment_method(amount, name, email, phone, expiry_seconds) dict
+attach_payment_method(intent_id, payment_method_id, client_key, return_url) dict
}
class WebhookView {
+post(request) Response
}
class Lifecycle {
+apply_payment_event(payment, event_type, resource) str
+record_cash_payment(order, actor, idempotency_key) int
}
class Payment {
+amount int
+currency string
+method string
+status string
+qr_image_url string
+checkout_expires_at datetime
}
class Order {
+status string
+processing_status string
+balance_due int
+amount_paid int
}
CheckoutView --> Services : "calls"
Services --> CheckoutService : "delegates"
CheckoutService --> PayMongoClient : "uses"
CheckoutService --> Payment : "creates/updates"
CheckoutService --> Order : "reads/updates"
WebhookView --> Lifecycle : "applies events"
Lifecycle --> Payment : "updates"
Lifecycle --> Order : "updates"
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [services.py:59-63](file://backend/apps/payments/services.py#L59-L63)
- [checkout.py:77-239](file://backend/apps/payments/checkout.py#L77-L239)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)
- [webhook.py:207-243](file://backend/apps/payments/webhook.py#L207-L243)
- [lifecycle.py:31-214](file://backend/apps/payments/lifecycle.py#L31-L214)
- [models.py:8-58](file://backend/apps/payments/models.py#L8-L58)

## Performance Considerations
- Database locking: Checkout and lifecycle operations use row-level locks to prevent race conditions during concurrent requests or webhook retries.
- Idempotency: Provider calls are protected by idempotency keys; repeated requests reuse existing resources.
- Serialization: Provider calls are kept outside the first atomic block to avoid long transactions while still ensuring durable persistence of IDs.
- Expiry handling: Stale QR intents are expired efficiently to keep only active ones.
- Mock mode: Useful for fast local testing without external dependencies.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Order not payable: Ensure order status is `DRAFT` or `AWAITING_PAYMENT` and `processing_status` is `ready`.
- Files still processing: Wait until file processing completes before attempting checkout.
- PayMongo unavailable: Network or provider outage; retry later. Logs include provider details server-side.
- Checkout rejected: PayMongo validation error (e.g., missing merchant capability or invalid amount); check configuration and amounts.
- QR image missing: Attach step did not return an image URL; verify PayMongo configuration and try again.
- Webhook signature invalid: Verify `PAYMONGO_WEBHOOK_SECRET` and timestamp tolerance settings.
- Duplicate webhook events: System deduplicates by event ID or payload hash; expect `webhook_event_conflict` on conflicting payloads.

Operational checks:
- Use the test connection endpoint to validate PayMongo credentials and QR generation end-to-end.
- Use simulation endpoints in mock mode to simulate payment completion for development.

**Section sources**
- [views.py:108-157](file://backend/apps/payments/views.py#L108-L157)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [webhook.py:207-243](file://backend/apps/payments/webhook.py#L207-L243)
- [paymongo.py:139-170](file://backend/apps/payments/paymongo.py#L139-L170)

## Conclusion
The payment initiation API provides a robust, idempotent way to create QR Ph payments for printing orders. It validates orders, computes correct amounts, integrates with PayMongo, and ensures consistent order lifecycle transitions. Webhooks finalize payments safely, and comprehensive error handling makes failures actionable for both clients and operators.

[No sources needed since this section summarizes without analyzing specific files]