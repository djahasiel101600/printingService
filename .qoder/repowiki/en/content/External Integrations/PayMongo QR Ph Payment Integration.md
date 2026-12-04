# PayMongo QR Ph Payment Integration

<cite>
**Referenced Files in This Document**
- [paymongo.py](file://backend/apps/payments/paymongo.py)
- [webhook.py](file://backend/apps/payments/webhook.py)
- [views.py](file://backend/apps/payments/views.py)
- [models.py](file://backend/apps/payments/models.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [services.py](file://backend/apps/payments/services.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
- [requirements.txt](file://backend/requirements.txt)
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

This document explains the PayMongo QR Ph payment integration used by the printing service. It covers how a customer checkout creates a payment intent, attaches a QR Ph payment method, renders the QR code, and transitions to paid or failed states through webhooks. It also documents refund processing, partial payment support, transaction reconciliation, configuration requirements, error handling, and testing approaches.

The implementation is a Django application with:

- A REST API for checkout, webhook receipt, connection testing, sales reporting, and simulation endpoints.
- A PayMongo HTTP client that supports live and mock modes.
- Durable webhook persistence, idempotent event processing, and Celery-based background work.
- Refund request, gateway submission, webhook-driven completion, and reconciliation logic.
- An append-only sales ledger that remains accurate even when orders are deleted.

## Project Structure

The payment feature lives under `backend/apps/payments`. The most relevant files are:

| File | Responsibility |
|---|---|
| `paymongo.py` | PayMongo HTTP client, QR image normalization, payment intent, payment method, attach, and refund calls. |
| `views.py` | Checkout endpoint, webhook receiver, signature verification, connection test, simulation, and sales dashboard. |
| `webhook.py` | Webhook payload parsing, deduplication, durable storage, and asynchronous event processing. |
| `lifecycle.py` | Atomic payment lifecycle transitions, cash payment recording, and late-payment refund triggering. |
| `refunds.py` | Refund request creation, gateway submission, webhook application, reconciliation, and order-level refund orchestration. |
| `services.py` | Public orchestration helpers for checkout, pickup selection, manual payment, marking payment state, and refunds. |
| `models.py` | Payment, Refund, FinancialAdjustment, WebhookEvent, PaymentSettings, and SalesEntry schemas. |
| `tasks.py` | Celery tasks for webhook processing, refund processing, and periodic reconciliation. |

```mermaid
graph TB
Client["Frontend / Admin UI"] --> CheckoutView["CheckoutView<br/>POST /checkout"]
CheckoutView --> Services["services.create_checkout"]
Services --> PayMongoClient["PayMongoClient"]
PayMongoClient --> PayMongoAPI["PayMongo API"]
PayMongoAPI --> WebhookReceiver["WebhookView<br/>POST /webhook"]
WebhookReceiver --> WebhookModule["webhook.receive_webhook"]
WebhookModule --> Lifecycle["lifecycle.apply_payment_event"]
Lifecycle --> Models["Payment / Order / SalesEntry"]
AdminRefund["Admin Refund Flow"] --> RefundService["refunds.request_refund"]
RefundService --> PayMongoClient
RefundService --> Tasks["Celery tasks"]
Tasks --> RefundProcessor["process_refund_now"]
RefundProcessor --> PayMongoAPI
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [paymongo.py:36-182](file://backend/apps/payments/paymongo.py#L36-L182)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [tasks.py:20-105](file://backend/apps/payments/tasks.py#L20-L105)

**Section sources**
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [models.py:1-287](file://backend/apps/payments/models.py#L1-L287)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)

## Core Components

### PayMongo Client

The client encapsulates all direct interactions with PayMongo. It:

- Uses HTTP Basic authentication with the secret key as the username.
- Supports an optional idempotency header for retries.
- Normalizes QR image values so the frontend can render them directly.
- Provides mock mode for development without live keys.
- Raises a typed `PayMongoError` with the provider status code.

Key responsibilities:

- Create a payment intent for QR Ph.
- Create a QR Ph payment method with billing details.
- Attach the payment method to obtain the QR image URL and expiry.
- Create and retrieve refunds.

**Section sources**
- [paymongo.py:30-182](file://backend/apps/payments/paymongo.py#L30-L182)

### Checkout View

The checkout view accepts an order ID, payment method choice, and payment type. For QR Ph, it:

- Validates ownership or guest access.
- Ensures the order is payable and file processing is complete.
- Calls the checkout service to create or reuse a payment intent.
- Returns the payment ID, amount, QR image URL, expiry, status, and mock-mode flag.
- Converts provider errors into readable JSON responses instead of opaque server errors.

For pay-on-pickup, it records the customer’s choice and returns a confirmation response.

**Section sources**
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)

### Webhook Receiver and Idempotent Processing

The webhook receiver:

- Requires a configured webhook secret.
- Verifies the PayMongo signature using timestamp tolerance and HMAC comparison.
- Parses the payload into a normalized event structure.
- Persists the event before mutating any payment state.
- Rejects duplicate events whose signed payload differs from the stored digest.
- Enqueues background processing through Celery.

Background processing:

- Locks the persisted event row.
- Routes refund events and payment events differently.
- Applies lifecycle transitions only after validation.
- Records success, failure, ignored, and duplicate outcomes.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:21-184](file://backend/apps/payments/webhook.py#L21-L184)

### Payment Lifecycle

The lifecycle module applies provider events atomically:

- Locks the related order and payment rows.
- Validates amount, currency, intent identity, and gateway payment identity.
- Transitions pending payments to paid.
- Marks failed or expired events without regressing already paid or refunded states.
- Updates order amounts, pricing lock time, and order status.
- Records sales entries and sends notifications.
- Requests automatic refunds for unexpected late payments.

**Section sources**
- [lifecycle.py:17-215](file://backend/apps/payments/lifecycle.py#L17-L215)

### Refund Processing

Refund handling supports full and partial refunds:

- Creates or reuses a refund record using an idempotency key.
- Prevents over-refunding by computing remaining balance from succeeded refunds.
- Enqueues gateway refund submission.
- Handles transient provider failures with exponential backoff.
- Applies refund webhooks safely.
- Reconciles unknown or pending refunds by polling the provider.
- Completes cash refunds locally without calling the gateway.

**Section sources**
- [refunds.py:24-548](file://backend/apps/payments/refunds.py#L24-L548)

### Data Models

The models define the durable state for payments, refunds, webhook events, settings, and the sales ledger. Important design points:

- Payments track intent IDs, gateway payment IDs, QR image URL, expiry, and failure codes.
- Refunds track gateway refund IDs, retry attempts, next retry time, and audit fields.
- Webhook events store provider event IDs, payload hashes, and processing status.
- Sales entries are append-only and snapshot tracking IDs, methods, and amounts.
- Unique constraints prevent duplicate active QR intents per order and duplicate gateway identifiers.

**Section sources**
- [models.py:8-287](file://backend/apps/payments/models.py#L8-L287)

## Architecture Overview

The checkout flow follows PayMongo’s documented QR Ph sequence:

1. Create a payment intent with PHP currency and QR Ph allowed.
2. Create a QR Ph payment method with billing details.
3. Attach the payment method to receive the QR image URL and expiry.
4. Display the QR code to the customer.
5. Receive webhooks for payment.paid, payment.failed, qrph.expired, and refund events.
6. Process refunds through the gateway or locally for cash payments.

```mermaid
sequenceDiagram
participant Frontend as "Frontend"
participant Checkout as "CheckoutView"
participant Service as "services.create_checkout"
participant Client as "PayMongoClient"
participant Provider as "PayMongo API"
participant Webhook as "WebhookView"
participant Processor as "webhook.process_webhook_event"
participant Lifecycle as "lifecycle.apply_payment_event"
Frontend->>Checkout : POST order_id, method=qrph, payment_type
Checkout->>Service : create_checkout(order, payment_type)
Service->>Client : create_payment_intent(amount, description)
Client->>Provider : POST /payment_intents
Provider-->>Client : intent data
Service->>Client : create_payment_method(qrph, billing)
Client->>Provider : POST /payment_methods
Provider-->>Client : payment method id
Service->>Client : attach_payment_method(intent_id, payment_method_id, client_key, return_url)
Client->>Provider : POST /payment_intents/{id}/attach
Provider-->>Client : next_action with QR image URL
Client-->>Service : QR image URL and expiry
Service-->>Checkout : Payment record
Checkout-->>Frontend : QR image URL, expires_at, status
Provider-->>Webhook : payment.paid webhook
Webhook->>Processor : enqueue and process event
Processor->>Lifecycle : apply_payment_event(payment, event_type, resource)
Lifecycle-->>Processor : applied or ignored
Processor-->>Webhook : processed status
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [paymongo.py:94-170](file://backend/apps/payments/paymongo.py#L94-L170)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [lifecycle.py:90-215](file://backend/apps/payments/lifecycle.py#L90-L215)

## Detailed Component Analysis

### Checkout Flow

The checkout flow begins with `CheckoutView.post`. It validates the request, checks order eligibility, and branches between QR Ph and pay-on-pickup. For QR Ph, it delegates to `services.create_checkout`, which resolves to the locked checkout intent service. The response includes:

- Payment ID
- Amount in centavos and pesos
- Payment type
- QR image URL
- Expiry timestamp
- Current payment status
- Mock-mode flag

Provider errors are converted into user-friendly JSON responses with distinct codes such as `order_not_payable`, `files_processing`, `checkout_rejected`, `payment_unavailable`, and `checkout_unavailable`.

```mermaid
flowchart TD
Start(["POST /checkout"]) --> Validate["Validate order_id, method, payment_type"]
Validate --> Eligible{"Order payable and ready?"}
Eligible --> |No| ReturnError["Return 409 or 400 error"]
Eligible --> |Yes| Method{"method == pickup?"}
Method --> |Yes| Pickup["Record pay-on-pickup selection"]
Method --> |No| Intent["Create or reuse QR Ph payment intent"]
Intent --> Attach["Attach payment method and get QR image"]
Attach --> Response["Return QR image URL, expiry, status"]
Pickup --> Response
ReturnError --> End(["Exit"])
Response --> End
```

**Diagram sources**
- [views.py:56-157](file://backend/apps/payments/views.py#L56-L157)
- [services.py:59-70](file://backend/apps/payments/services.py#L59-L70)

**Section sources**
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [services.py:59-70](file://backend/apps/payments/services.py#L59-L70)

### QR Code Generation and Expiry Handling

QR generation is performed by attaching the payment method to the payment intent. The client normalizes the returned `next_action.code.image_url` so the frontend can render it directly. If the value is a bare Base64 string, it is prefixed with a data URL; if it is already a data or HTTP URL, it is passed through unchanged.

Expiry handling is robust across formats:

- Integer or float Unix timestamps.
- Numeric strings.
- ISO-8601 datetime strings.
- Unknown or invalid values degrade gracefully to `None` instead of failing checkout.

**Section sources**
- [paymongo.py:43-58](file://backend/apps/payments/paymongo.py#L43-L58)
- [paymongo.py:139-170](file://backend/apps/payments/paymongo.py#L139-L170)
- [services.py:18-57](file://backend/apps/payments/services.py#L18-L57)

### Webhook Signature Verification

Signature verification parses the `Paymongo-Signature` header into key-value pairs, validates the timestamp against a configurable tolerance, constructs the signed payload as `<timestamp>.<raw_body>`, computes the SHA-256 HMAC, and compares it against the received digest. Supported digest keys include `v1`, `te`, and `li`.

If the secret is missing, the endpoint returns a 503 with a webhook-unavailable code. If the signature is invalid, it returns 400 with an invalid-signature code.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)

### Webhook Payload Deduplication and Event Processing

Deduplication uses two strategies:

- Provider event ID uniqueness.
- Payload hash uniqueness when no provider event ID is present.

When a stored event has a different payload hash than the incoming request, the system rejects it as a payload conflict and emits a failure metric.

Event processing:

- Loads the event row with a row lock.
- Skips already processed or ignored events.
- Routes refund events to refund-specific logic.
- Routes payment.paid, payment.failed, and qrph.expired to the shared lifecycle.
- Records attempt counts, error codes, and processing timestamps.
- Emits observability events for received, duplicate, processed, ignored, and failed outcomes.

```mermaid
flowchart TD
Receive(["receive_webhook"]) --> Parse["parse_event + payload_hash"]
Parse --> Persist["get_or_create WebhookEvent"]
Persist --> Created{"New event?"}
Created --> |Yes| Enqueue["Enqueue Celery task"]
Created --> |No| Conflict{"Payload hash changed?"}
Conflict --> |Yes| Reject["Reject as payload conflict"]
Conflict --> |No| Duplicate["Mark as duplicate"]
Enqueue --> Process["process_webhook_event"]
Process --> Route{"Event type"}
Route --> |refund.*| RefundApply["apply_refund_event"]
Route --> |payment.paid / payment.failed / qrph.expired| PaymentApply["apply_payment_event"]
Route --> |other| Ignore["Ignore event"]
RefundApply --> Done(["Persist final status"])
PaymentApply --> Done
Ignore --> Done
```

**Diagram sources**
- [webhook.py:35-184](file://backend/apps/payments/webhook.py#L35-L184)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)

**Section sources**
- [webhook.py:21-184](file://backend/apps/payments/webhook.py#L21-L184)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)

### Refund Workflow and Partial Payment Support

Refund requests are idempotent through an explicit idempotency key. When none is provided, one is generated per payment. The system:

- Computes the remaining refundable amount from succeeded refunds.
- Reuses an existing active refund if the amount matches.
- Rejects mismatched idempotency keys or conflicting amounts.
- Creates a new refund record and enqueues gateway processing.
- Completes cash refunds immediately without calling the gateway.
- Handles transient provider errors with exponential backoff.
- Applies refund webhooks to update status and complete money movement.
- Reconciles pending or unknown refunds by querying the provider.

Partial refunds are supported because the remaining balance is calculated dynamically and each completed refund reduces the payment’s effective refundable amount.

```mermaid
sequenceDiagram
participant Admin as "Admin"
participant RefundService as "refunds.request_refund"
participant DB as "Database"
participant Queue as "Celery queue"
participant Gateway as "PayMongo API"
participant Lifecycle as "lifecycle / refunds.apply_refund_event"
Admin->>RefundService : Request refund for payment
RefundService->>DB : Lock order and payment
RefundService->>DB : Check idempotency key and remaining balance
DB-->>RefundService : Existing or new Refund
RefundService->>Queue : Enqueue process_refund
Queue->>Gateway : POST /refunds
Gateway-->>Queue : Refund result
Queue->>Lifecycle : Apply refund event or reconcile
Lifecycle->>DB : Update Refund, Payment, Order, SalesEntry
Lifecycle-->>Admin : Refund confirmed or queued for retry
```

**Diagram sources**
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [tasks.py:35-105](file://backend/apps/payments/tasks.py#L35-L105)

**Section sources**
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [tasks.py:35-105](file://backend/apps/payments/tasks.py#L35-L105)

### Transaction Reconciliation and Sales Ledger

Reconciliation is handled by Celery tasks:

- `reconcile_webhooks` retries webhook events stuck in received or processing state.
- `reconcile_refunds` retries refunds that need gateway submission or provider polling.
- `reconcile_refund` polls the provider for a known gateway refund and applies its current status.

Sales reconciliation reads from the append-only `SalesEntry` table. Payments and refunds are recorded as positive and negative entries respectively. Deleting an order does not erase revenue because the ledger retains tracking IDs and method snapshots.

**Section sources**
- [tasks.py:50-105](file://backend/apps/payments/tasks.py#L50-L105)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)
- [views.py:409-514](file://backend/apps/payments/views.py#L409-L514)

## Dependency Analysis

The payment module depends on:

- Django and Django REST Framework for routing, serialization, permissions, and database transactions.
- `requests` for HTTP calls to PayMongo.
- Celery and Redis for durable background processing.
- `cryptography` for secure operations at the application level.
- Prometheus client for metrics.
- Common modules for metrics, observability, throttling, and activity logging.

```mermaid
graph LR
Views["payments.views"] --> PayMongo["payments.paymongo"]
Views --> Webhook["payments.webhook"]
Views --> Services["payments.services"]
Views --> Models["payments.models"]
Webhook --> Lifecycle["payments.lifecycle"]
Webhook --> Refunds["payments.refunds"]
Refunds --> PayMongo
Refunds --> Models
Lifecycle --> Models
Tasks["payments.tasks"] --> Webhook
Tasks --> Refunds
Services --> PayMongo
Services --> Lifecycle
Services --> Refunds
```

**Diagram sources**
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [views.py:1-514](file://backend/apps/payments/views.py#L1-L514)
- [paymongo.py:1-182](file://backend/apps/payments/paymongo.py#L1-L182)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [services.py:1-119](file://backend/apps/payments/services.py#L1-L119)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)

## Performance Considerations

- Use mock mode during development to avoid network latency and provider rate limits.
- Keep webhook processing off the request path by persisting first and enqueuing later.
- Rely on database indexes for `payment_order_status_idx`, `payment_status_created_idx`, `unique_nonempty_gateway_refund_id`, and `sales_occurred_kind_idx`.
- Avoid sending empty billing fields to PayMongo to reduce validation failures.
- Use idempotency keys for both checkout attachments and refund submissions.
- Monitor Prometheus counters for webhook and refund failures.
- Limit sales dashboard ranges to 366 days and paginate recent entries.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Checkout Failures

Common causes and responses:

| Symptom | Likely Cause | Response Code | Action |
|---|---|---|---|
| Order not payable | Order is not draft or awaiting payment | 409 | Wait for order state change or correct order selection. |
| Files still processing | Print job not finished | 409 | Retry after processing completes. |
| PayMongo rejected checkout | Invalid amount, disabled method, bad key, or business rule rejection | 400 | Log provider details server-side and ask the customer to retry. |
| PayMongo unreachable | Timeout, rate limit, or server error | 503 | Retry later; monitor `printservice_webhook_failures_total`. |
| Unexpected internal error | Unhandled exception | 502 | Inspect logs and fix the underlying bug. |

Use the admin connection test endpoint to validate intent creation, payment method creation, and attachment behavior. In production, mock mode is disabled unless explicitly requested and blocked by the environment check.

**Section sources**
- [views.py:108-157](file://backend/apps/payments/views.py#L108-L157)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)

### Webhook Issues

| Symptom | Cause | Resolution |
|---|---|---|
| Invalid signature | Missing or wrong `PAYMONGO_WEBHOOK_SECRET`, clock skew, or tampered body | Configure the secret, keep server clocks synchronized, and inspect `invalid_signature` events. |
| Payload conflict | Same provider event ID with different signed payload | Investigate replay or tampering; reject with `webhook_event_conflict`. |
| Event never processed | Broker failure or worker crash | Use `reconcile_webhooks` and inspect `RECEIVED` or `PROCESSING` rows. |
| Failed event | Validation error or lifecycle mismatch | Check `error_code`, `attempt_count`, and `processed_at`. |

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:55-184](file://backend/apps/payments/webhook.py#L55-L184)
- [tasks.py:50-61](file://backend/apps/payments/tasks.py#L50-L61)

### Refund Problems

| Symptom | Cause | Resolution |
|---|---|---|
| Refund amount exceeds payment | Over-refund attempt | Validate remaining balance before requesting. |
| Refund provider unavailable | Timeout, rate limit, or 5xx | Retry with exponential backoff; use `reconcile_refunds`. |
| Duplicate gateway refund | Provider returned an existing refund ID | Mark local refund as canceled. |
| Amount or currency mismatch | Provider response differs from local record | Set status to `unknown` and schedule reconciliation. |
| Cash refund not refunded via gateway | Cash method bypasses gateway | Complete locally and record sales entry. |

**Section sources**
- [refunds.py:88-548](file://backend/apps/payments/refunds.py#L88-L548)
- [tasks.py:35-105](file://backend/apps/payments/tasks.py#L35-L105)

### Security Considerations

- Store `PAYMONGO_SECRET_KEY` and `PAYMONGO_WEBHOOK_SECRET` in environment variables, never in source code.
- Verify every webhook with the configured secret and timestamp tolerance.
- Never expose raw PayMongo error text to customers.
- Restrict mock mode and simulation endpoints to non-production environments.
- Use idempotency keys for sensitive mutations.
- Audit refund requests and completions through activity logging.
- Protect sales dashboard endpoints with shop-admin permissions.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:246-319](file://backend/apps/payments/views.py#L246-L319)
- [refunds.py:41-76](file://backend/apps/payments/refunds.py#L41-L76)

### Testing Approaches

Recommended testing strategy:

1. Enable mock mode to simulate checkout without live keys.
2. Use the connection test endpoint to verify intent, payment method, and attachment steps.
3. Use the simulation endpoint to mark a payment paid in mock mode.
4. Simulate webhooks by posting payloads through the webhook endpoint with a valid signature.
5. Test refund flows end-to-end, including partial refunds and reconciliation.
6. Verify sales dashboard totals match the append-only ledger.
7. Confirm that deleting an order preserves sales records through tracking ID snapshots.

**Section sources**
- [views.py:246-344](file://backend/apps/payments/views.py#L246-L344)
- [services.py:80-99](file://backend/apps/payments/services.py#L80-L99)
- [models.py:191-287](file://backend/apps/payments/models.py#L191-L287)

## Conclusion

The PayMongo QR Ph integration provides a secure, durable, and auditable payment flow. It separates request-time checkout from webhook processing, enforces idempotency, handles partial refunds, and maintains an accurate sales ledger independent of order deletion. Configuration requires a secret key, webhook secret, and optional mock mode. Error handling surfaces clear codes to clients while preserving detailed diagnostics server-side. Testing should combine mock mode, connection tests, webhook simulation, and reconciliation checks to ensure reliability before enabling live payments.

[No sources needed since this section summarizes without analyzing specific files]