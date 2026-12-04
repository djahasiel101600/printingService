# Webhook Processing

<cite>
**Referenced Files in This Document**
- [webhook.py](file://backend/apps/payments/webhook.py)
- [views.py](file://backend/apps/payments/views.py)
- [tasks.py](file://backend/apps/payments/tasks.py)
- [models.py](file://backend/apps/payments/models.py)
- [lifecycle.py](file://backend/apps/payments/lifecycle.py)
- [refunds.py](file://backend/apps/payments/refunds.py)
- [urls.py](file://backend/apps/payments/urls.py)
- [tests.py](file://backend/apps/payments/tests.py)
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
This document explains how webhooks are received, verified, validated, and processed for payments and refunds. It covers signature verification, payload validation, idempotency handling, asynchronous task processing, event routing, failure recovery, security considerations, monitoring, and troubleshooting. The system is built around a durable webhook receipt model, an atomic processing pipeline, and Celery-backed retries with reconciliation jobs.

## Project Structure
Webhook-related code lives under the payments application:
- HTTP entry point and signature verification live in the views module.
- Payload parsing, deduplication, and persistence live in the webhook module.
- Event routing and business logic live in lifecycle and refunds modules.
- Asynchronous execution and reconciliation live in the tasks module.
- Data models define durable records for events, payments, refunds, and sales entries.
- URL configuration exposes the webhook endpoint and related admin endpoints.

```mermaid
graph TB
Provider["PayMongo Provider"] --> Endpoint["WebhookView<br/>Signature Verification"]
Endpoint --> Receiver["receive_webhook()<br/>Parse + Deduplicate"]
Receiver --> Queue["Celery Broker"]
Queue --> Worker["process_webhook_event()<br/>Task Worker"]
Worker --> Router["process_webhook_event()<br/>Event Router"]
Router --> PaymentLogic["apply_payment_event()"]
Router --> RefundLogic["apply_refund_event()"]
PaymentLogic --> Models["Payment / Order / SalesEntry"]
RefundLogic --> Models
Reconcile["reconcile_webhooks()<br/>Recovery Job"] --> Queue
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:25-97](file://backend/apps/payments/webhook.py#L25-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

**Section sources**
- [urls.py:1-29](file://backend/apps/payments/urls.py#L1-L29)
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

## Core Components
- WebhookView: Validates the provider signature, persists the event, and returns immediately.
- receive_webhook(): Parses the payload, computes a hash, creates or reuses a WebhookEvent row, enqueues processing, and emits observability events.
- process_webhook_event(): Loads the event atomically, routes by event type, applies payment or refund logic, updates status, and emits metrics/events.
- apply_payment_event(): Applies payment.paid, payment.failed, qrph.expired with strict validation and order state transitions.
- apply_refund_event(): Applies refund lifecycle events with amount/currency identity checks and safe completion.
- Celery tasks: process_webhook_event(), reconcile_webhooks(), process_refund(), reconcile_refund().
- Models: WebhookEvent, Payment, Refund, SalesEntry provide durable state and audit trails.

Key responsibilities:
- Security: HMAC signature verification with timestamp tolerance.
- Idempotency: Unique constraints on provider event_id and payload_hash; duplicate detection and rejection when payloads conflict.
- Reliability: Atomic transactions, select_for_update locks, retryable tasks, and reconciliation jobs.
- Observability: Metrics counters and structured events for failures, duplicates, and processing outcomes.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:25-97](file://backend/apps/payments/webhook.py#L25-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

## Architecture Overview
The webhook architecture separates fast path verification from slow path processing:
- Fast path (HTTP): Verify signature, parse payload, persist event, enqueue task, respond 200.
- Slow path (Worker): Load event, route to payment/refund handlers, update state, emit events/metrics.
- Recovery: Periodic reconciliation picks up stuck or unprocessed events and re-enqueues them.

```mermaid
sequenceDiagram
participant Provider as "PayMongo"
participant View as "WebhookView"
participant Webhook as "receive_webhook()"
participant Broker as "Celery Broker"
participant Task as "process_webhook_event()"
participant DB as "Django ORM"
participant Logic as "Lifecycle/Refunds"
Provider->>View : POST /payments/webhook/ with Paymongo-Signature
View->>View : _signature_valid(body, header, secret)
View->>Webhook : receive_webhook(payload, raw_body)
Webhook->>DB : get_or_create(WebhookEvent)
Webhook-->>View : event, created
View-->>Provider : 200 {event_id, duplicate}
Webhook->>Broker : process_webhook_event.delay(event.pk)
Broker->>Task : execute task
Task->>DB : select_for_update(WebhookEvent)
Task->>Logic : route by event_type
Logic->>DB : update Payment/Refund/SalesEntry
Task->>DB : set status PROCESSED/IGNORED/FAILED
Task-->>Broker : return status
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:25-97](file://backend/apps/payments/webhook.py#L25-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

## Detailed Component Analysis

### Webhook Signature Verification
- The webhook endpoint reads the Paymongo-Signature header and verifies it against the configured secret.
- The signed string is "<timestamp>." concatenated with the raw request body.
- Supported digest keys include v1, te, li; timestamp tolerance is configurable.
- Missing or invalid signatures result in a 400 response and failure metrics.

```mermaid
flowchart TD
Start(["POST /payments/webhook/"]) --> ReadHeader["Read Paymongo-Signature"]
ReadHeader --> HasSecret{"Secret configured?"}
HasSecret --> |No| RejectUnavailable["Return 503 webhook_unavailable"]
HasSecret --> |Yes| ValidateSig["_signature_valid()"]
ValidateSig --> Valid{"Valid?"}
Valid --> |No| RejectInvalid["Return 400 invalid_signature"]
Valid --> |Yes| Continue["Proceed to receive_webhook()"]
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [tests.py:303-315](file://backend/apps/payments/tests.py#L303-L315)

### Payload Validation and Idempotency
- Payload parsing extracts event_id, event_type, resource_type, and resource attributes.
- A canonical JSON hash is computed; if no provider event_id exists, uniqueness falls back to payload_hash.
- Duplicate events reuse the existing WebhookEvent row; conflicting payloads raise a dedicated exception.
- Enqueueing happens only for newly created rows; duplicates are acknowledged without reprocessing.

```mermaid
flowchart TD
Parse["parse_event(payload)"] --> Hash["payload_hash(raw_body or canonical)"]
Hash --> Upsert["get_or_create(WebhookEvent)"]
Upsert --> Created{"Created?"}
Created --> |Yes| Enqueue["enqueue_task(event.pk)"]
Created --> |No| CompareHash{"payload_hash matches?"}
CompareHash --> |No| Conflict["Raise WebhookPayloadConflict"]
CompareHash --> |Yes| Ack["Acknowledge duplicate"]
Enqueue --> Done(["Return event, created=True"])
Ack --> Done
Conflict --> Error(["Return 409 webhook_event_conflict"])
```

**Diagram sources**
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)

**Section sources**
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [models.py:133-167](file://backend/apps/payments/models.py#L133-L167)

### Asynchronous Task Processing Pipeline
- After persistence, the webhook receiver enqueues a Celery task to process the event.
- The worker loads the event with row-level locking, marks it processing, increments attempt count, and routes by event type.
- On success or ignore, processed_at is set; on failure, error_code is recorded and metrics/events emitted.
- Reconciliation periodically re-enqueues events stuck in RECEIVED or PROCESSING beyond a short cutoff.

```mermaid
sequenceDiagram
participant Receiver as "receive_webhook()"
participant Broker as "Celery Broker"
participant Worker as "process_webhook_event()"
participant DB as "Django ORM"
participant Router as "process_webhook_event()"
participant Handler as "apply_payment_event()/apply_refund_event()"
Receiver->>Broker : delay(process_webhook_event, event_id)
Broker->>Worker : invoke task
Worker->>DB : select_for_update(WebhookEvent)
Worker->>Router : call router(event_id)
Router->>Handler : route by event_type
Handler->>DB : mutate Payment/Refund/SalesEntry
Router->>DB : update status, attempt_count, processed_at
Router-->>Worker : status
Worker-->>Broker : return
```

**Diagram sources**
- [webhook.py:25-33](file://backend/apps/payments/webhook.py#L25-L33)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)

**Section sources**
- [webhook.py:25-33](file://backend/apps/payments/webhook.py#L25-L33)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)

### Event Routing and Business Logic
- Payment events:
  - payment.paid validates amount, currency, intent/payment IDs, prevents duplicates, updates Payment and Order, records SalesEntry, notifies, and may request a refund for late payments.
  - payment.failed and qrph.expired transition Payment to failed/expired and record gateway status.
- Refund events:
  - refund.succeeded completes the refund and updates Payment/Order/SalesEntry.
  - refund.pending/processing sets next_retry_at and status.
  - refund.failed/canceled mark terminal states.

```mermaid
flowchart TD
RouteStart["Route by event_type"] --> CheckType{"Type?"}
CheckType --> |payment.paid| Paid["Validate amount/currency/intent/payment_id"]
Paid --> PaidApply["Update Payment/Order, SalesEntry, notify, possible refund"]
CheckType --> |payment.failed| Failed["Set Payment.FAILED, gateway_status, failure_code"]
CheckType --> |qrph.expired| Expired["Set Payment.EXPIRED, gateway_status, failure_code"]
CheckType --> |refund.*| RefundRoute["Find Refund by gateway_refund_id or payment_id"]
RefundRoute --> RefundApply["apply_refund_event()"]
RefundApply --> RefundTerminal{"Terminal?"}
RefundTerminal --> |Yes| Done(["PROCESSED/IGNORED"])
RefundTerminal --> |No| Retry["Set next_retry_at, PROCESSING"]
PaidApply --> Done
Failed --> Done
Expired --> Done
```

**Diagram sources**
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

**Section sources**
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

### Failure Recovery and Reconciliation
- If enqueueing fails, the receiver logs and emits an event; reconciliation will retry later.
- reconcile_webhooks() scans for events stuck in RECEIVED or PROCESSING older than a cutoff and re-enqueues them.
- Refund reconciliation retrieves provider state and applies appropriate events; transient errors trigger exponential backoff retries.

```mermaid
flowchart TD
Scan["reconcile_webhooks()"] --> Filter["Filter RECEIVED/PROCESSING older than cutoff"]
Filter --> Queue["Enqueue process_webhook_event()"]
Queue --> Count["Return queued count"]
RefundScan["reconcile_refunds()"] --> RefundQueue["Enqueue process_refund/reconcile_refund"]
RefundQueue --> RefundCount["Return queued count"]
```

**Diagram sources**
- [tasks.py:50-80](file://backend/apps/payments/tasks.py#L50-L80)

**Section sources**
- [webhook.py:25-33](file://backend/apps/payments/webhook.py#L25-L33)
- [tasks.py:50-80](file://backend/apps/payments/tasks.py#L50-L80)
- [tasks.py:83-105](file://backend/apps/payments/tasks.py#L83-L105)

### Security Considerations
- Always configure PAYMONGO_WEBHOOK_SECRET; missing secret results in a 503 and failure metric.
- Accept only valid signatures within the configured timestamp tolerance.
- Reject payloads that conflict with previously persisted events.
- Never expose raw provider error details to clients; log server-side instead.

Best practices:
- Store secrets via environment variables or secure configuration management.
- Monitor webhook.rejected and printservice_webhook_failures_total counters.
- Use HTTPS end-to-end and restrict webhook endpoint access at the network layer where possible.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:21-33](file://backend/apps/payments/webhook.py#L21-L33)

### Monitoring and Observability
- Counters:
  - printservice_webhook_failures_total incremented on signature rejection, payload conflict, and processing failures.
- Events:
  - webhook.received, webhook.duplicate, webhook.rejected, webhook.processed, webhook.ignored, webhook.failed, webhook.enqueue_failed, webhook.task_failed.
- Refund events:
  - refund.requested, refund.processed, refund.process_failed, refund.webhook_applied, refund.failed, refund.reconcile_unknown.

Operational guidance:
- Alert on spikes in webhook.failures and task_failed events.
- Track duplicate rate to detect provider retries.
- Inspect error_code fields on failed events for targeted remediation.

**Section sources**
- [webhook.py:25-33](file://backend/apps/payments/webhook.py#L25-L33)
- [webhook.py:80-97](file://backend/apps/payments/webhook.py#L80-L97)
- [webhook.py:159-184](file://backend/apps/payments/webhook.py#L159-L184)
- [tasks.py:20-33](file://backend/apps/payments/tasks.py#L20-L33)
- [refunds.py:179-187](file://backend/apps/payments/refunds.py#L179-L187)
- [refunds.py:269-316](file://backend/apps/payments/refunds.py#L269-L316)
- [refunds.py:475-487](file://backend/apps/payments/refunds.py#L475-L487)

### Troubleshooting Failed Webhooks
Common issues and resolutions:
- Invalid signature:
  - Ensure PAYMONGO_WEBHOOK_SECRET matches the provider dashboard.
  - Confirm timestamp tolerance is sufficient for clock skew.
  - Check printservice_webhook_failures_total and webhook.rejected events.
- Payload conflict:
  - Indicates reused provider event_id with different payload; inspect stored WebhookEvent payload_hash vs incoming.
  - Return 409 webhook_event_conflict and investigate provider behavior.
- Stuck events:
  - Verify reconcile_webhooks() runs and processes events older than cutoff.
  - Check broker connectivity; enqueue failures are logged and retried by reconciliation.
- Payment mismatches:
  - Amount, currency, or intent/payment ID mismatches cause PaymentEventError; review lifecycle validation and resource payload.
- Refund mismatches:
  - Amount/currency/identity mismatches raise ValueError; verify provider payload and local Refund state.

Diagnostic steps:
- Query WebhookEvent rows by status RECEIVED/PROCESSING/FAILED and inspect error_code.
- Review emitted events for webhook.failed and webhook.task_failed with exception types.
- For refunds, check next_retry_at and attempt_count; ensure reconcile_refunds() is scheduled.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:80-97](file://backend/apps/payments/webhook.py#L80-L97)
- [webhook.py:150-184](file://backend/apps/payments/webhook.py#L150-L184)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)
- [tasks.py:50-80](file://backend/apps/payments/tasks.py#L50-L80)

## Dependency Analysis
High-level dependencies:
- WebhookView depends on settings, signature helper, and webhook.receive_webhook.
- receive_webhook depends on models.WebhookEvent, lifecycle.apply_payment_event, refunds.apply_refund_event, and tasks.process_webhook_event.
- process_webhook_event depends on lifecycle and refunds for business logic and models for persistence.
- Tasks depend on webhook router and refunds processing functions.
- Lifecycle depends on orders services and notifications; refunds depend on paymongo client and audit/logging utilities.

```mermaid
graph LR
Views["views.WebhookView"] --> WH["webhook.receive_webhook"]
WH --> Models["models.WebhookEvent"]
WH --> Tasks["tasks.process_webhook_event"]
Tasks --> Router["webhook.process_webhook_event"]
Router --> LC["lifecycle.apply_payment_event"]
Router --> RF["refunds.apply_refund_event"]
LC --> Orders["orders.services.lifecycle"]
LC --> Notify["orders.services.notifications"]
RF --> Client["paymongo.PayMongoClient"]
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:25-97](file://backend/apps/payments/webhook.py#L25-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)
- [tasks.py:20-61](file://backend/apps/payments/tasks.py#L20-L61)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:1-184](file://backend/apps/payments/webhook.py#L1-L184)
- [tasks.py:1-105](file://backend/apps/payments/tasks.py#L1-L105)
- [lifecycle.py:1-215](file://backend/apps/payments/lifecycle.py#L1-L215)
- [refunds.py:1-548](file://backend/apps/payments/refunds.py#L1-L548)

## Performance Considerations
- Keep the HTTP path minimal: signature verification, persistence, and enqueueing only.
- Use select_for_update in workers to avoid race conditions during concurrent retries.
- Prefer unique constraints on provider event_id and payload_hash to prevent duplicate work.
- Batch reconciliation jobs to limit queue pressure; current limits cap per-run processing.
- Avoid heavy I/O in the request handler; delegate to background tasks.
- Tune PAYMONGO_WEBHOOK_TOLERANCE_SECONDS to balance replay protection and clock skew.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Verify signature configuration and header format; test with unsigned requests to confirm 400 behavior.
- Inspect WebhookEvent rows for duplicates and conflicts; compare payload_hash values.
- Monitor counters and events for webhook failures and task failures.
- Ensure reconcile_webhooks() and reconcile_refunds() are scheduled and running.
- For payment mismatches, validate resource fields against Payment records; check lifecycle error codes.
- For refund mismatches, validate amount/currency/identity and check next_retry_at scheduling.

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:80-97](file://backend/apps/payments/webhook.py#L80-L97)
- [webhook.py:150-184](file://backend/apps/payments/webhook.py#L150-L184)
- [tasks.py:50-80](file://backend/apps/payments/tasks.py#L50-L80)
- [lifecycle.py:90-214](file://backend/apps/payments/lifecycle.py#L90-L214)
- [refunds.py:418-487](file://backend/apps/payments/refunds.py#L418-L487)

## Conclusion
The webhook system prioritizes security, idempotency, and reliability. Signature verification gates all inbound events; durable persistence and unique constraints guarantee deduplication; Celery tasks and reconciliation ensure eventual consistency even under failures. Strict validation in lifecycle and refunds protects financial integrity, while comprehensive metrics and events enable proactive monitoring and rapid troubleshooting.