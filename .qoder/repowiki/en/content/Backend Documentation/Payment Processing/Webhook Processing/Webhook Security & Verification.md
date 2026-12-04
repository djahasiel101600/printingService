# Webhook Security & Verification

<cite>
**Referenced Files in This Document**
- [webhook.py](file://backend/apps/payments/webhook.py)
- [views.py](file://backend/apps/payments/views.py)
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
This document explains the webhook security and verification mechanisms used by the payment integration. It covers:
- Payload hash computation using SHA-256
- Signature verification with HMAC-SHA256, timestamp validation, and constant-time comparison
- Payload conflict detection and idempotent event handling
- The `WebhookPayloadConflict` exception and its handling
- Secure endpoint implementation patterns, input sanitization, replay attack protection, and monitoring for suspicious activity

## Project Structure
The webhook security logic spans three primary files:
- `backend/apps/payments/views.py`: HTTP entry point, signature verification, and error responses
- `backend/apps/payments/webhook.py`: Event parsing, payload hashing, deduplication, and durable processing
- `backend/apps/payments/tests.py`: End-to-end tests validating signature formats, rejection paths, and idempotency

```mermaid
graph TB
A["PayMongo Provider"] --> B["HTTP /webhook<br/>WebhookView.post()"]
B --> C["_signature_valid()<br/>HMAC-SHA256 + timestamp"]
C --> D["webhook.receive_webhook()"]
D --> E["payload_hash()<br/>SHA-256"]
D --> F["WebhookEvent<br/>dedupe + enqueue"]
F --> G["process_webhook_event()<br/>worker task"]
G --> H["apply_payment_event()<br/>apply_refund_event()"]
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [tests.py:303-371](file://backend/apps/payments/tests.py#L303-L371)

## Core Components
- WebhookView: Accepts provider webhooks, enforces secret configuration, verifies signatures, and delegates to durable event handling.
- _signature_valid(): Validates the Paymongo-Signature header using HMAC-SHA256 over a canonical string including timestamp and raw body; supports multiple digest keys and a configurable time tolerance.
- receive_webhook(): Parses events, computes payload hashes, persists events atomically, detects conflicts, and enqueues background processing.
- process_webhook_event(): Applies refund or payment lifecycle changes safely under retries and duplicates.
- WebhookPayloadConflict: Exception raised when an existing event ID is reused with a different signed payload.

Key responsibilities:
- Cryptographic integrity via HMAC-SHA256
- Replay protection via timestamp tolerance
- Idempotency via provider event IDs and payload hashing
- Conflict detection and safe rejection
- Observability through counters and events

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:21-97](file://backend/apps/payments/webhook.py#L21-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

## Architecture Overview
The webhook flow ensures that only authenticated, untampered, and unique events mutate state.

```mermaid
sequenceDiagram
participant Provider as "PayMongo"
participant View as "WebhookView.post()"
participant Sig as "_signature_valid()"
participant Recv as "receive_webhook()"
participant DB as "WebhookEvent"
participant Worker as "process_webhook_event()"
participant Life as "apply_payment_event()/apply_refund_event()"
Provider->>View : POST /webhook (raw JSON + Paymongo-Signature)
View->>Sig : Verify signature (timestamp + HMAC-SHA256)
Sig-->>View : True/False
alt Invalid or missing signature
View-->>Provider : 400 invalid_signature
else Valid signature
View->>Recv : receive_webhook(payload, raw_body)
Recv->>DB : get_or_create(provider, event_id/payload_hash)
alt Duplicate with same hash
Recv-->>View : event, created=False
else New event
Recv->>DB : persist event
Recv-->>View : event, created=True
end
View-->>Provider : 200 received
Note over Recv,DB : Enqueue worker task on commit
Worker->>DB : select_for_update(event)
Worker->>Life : apply_payment_event() or apply_refund_event()
Life-->>Worker : status
Worker->>DB : update status, attempt_count, processed_at
Worker-->>Provider : no direct response (async)
end
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

## Detailed Component Analysis

### Signature Verification and Timestamp Tolerance
- The signature header contains key-value pairs such as `t=<unix>,te=<hmac>,li=<hmac>` or legacy `v1=<hmac>`.
- The signed payload is constructed as `<timestamp>.` concatenated with the raw request body.
- HMAC-SHA256 is computed using the configured webhook secret.
- Constant-time comparison is used to prevent timing attacks.
- A configurable tolerance window rejects stale timestamps.

```mermaid
flowchart TD
Start(["Receive webhook"]) --> CheckSecret["Check PAYMONGO_WEBHOOK_SECRET"]
CheckSecret --> |Missing| RejectUnavailable["Return 503 webhook_unavailable"]
CheckSecret --> |Present| ParseHeader["Parse Paymongo-Signature into parts"]
ParseHeader --> ExtractTS["Extract t=<unix>"]
ExtractTS --> ValidateTS{"Within tolerance?"}
ValidateTS --> |No| RejectStale["Return 400 invalid_signature"]
ValidateTS --> |Yes| BuildSigned["Build '<timestamp>.' + raw_body"]
BuildSigned --> ComputeHMAC["Compute HMAC-SHA256(secret, signed)"]
ComputeHMAC --> CompareKeys["Compare against v1/te/li keys"]
CompareKeys --> |Match| Accept["Accept webhook"]
CompareKeys --> |No Match| RejectTampered["Return 400 invalid_signature"]
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [tests.py:343-371](file://backend/apps/payments/tests.py#L343-L371)

### Payload Hash Computation and Conflict Detection
- Payload hashing uses SHA-256. If raw bytes are provided, they are hashed directly; otherwise, the dictionary is serialized deterministically (sorted keys, compact separators) before hashing.
- Deduplication occurs via `get_or_create` on `provider` and `event_id`, storing `payload_hash`.
- If an existing row has a different `payload_hash` for the same `event_id`, a conflict is detected and `WebhookPayloadConflict` is raised.
- Conflicts increment failure metrics and emit observability events.

```mermaid
flowchart TD
Enter(["receive_webhook(payload, raw_body)"]) --> Parse["parse_event(payload)"]
Parse --> Hash["payload_hash(payload/raw_body)"]
Hash --> Persist["transaction.atomic()"]
Persist --> GetOrCreate{"get_or_create(provider, event_id)<br/>defaults={event_type, payload_hash, payload}"}
GetOrCreate --> |Created| Enqueue["on_commit -> enqueue worker"]
GetOrCreate --> |Exists| CompareHash{"existing.payload_hash == new_hash?"}
CompareHash --> |Yes| EmitDuplicate["emit duplicate event"]
CompareHash --> |No| Conflict["increment_counter('failures')<br/>emit 'rejected' with 'payload_conflict'<br/>raise WebhookPayloadConflict"]
Enqueue --> EmitReceived["emit 'received' or 'duplicate'"]
EmitDuplicate --> Return["return event, created"]
EmitReceived --> Return
```

**Diagram sources**
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)

**Section sources**
- [webhook.py:21-97](file://backend/apps/payments/webhook.py#L21-L97)
- [tests.py:570-577](file://backend/apps/payments/tests.py#L570-L577)

### WebhookPayloadConflict Exception Handling
- The view catches `WebhookPayloadConflict` and returns a 409 conflict response with a clear code.
- This prevents silent acceptance of tampered or conflicting payloads sharing an event ID.

```mermaid
sequenceDiagram
participant View as "WebhookView.post()"
participant Recv as "receive_webhook()"
participant Prov as "Client"
View->>Recv : receive_webhook(...)
Recv-->>View : raises WebhookPayloadConflict
View-->>Prov : 409 {detail, code="webhook_event_conflict"}
```

**Diagram sources**
- [views.py:235-239](file://backend/apps/payments/views.py#L235-L239)
- [webhook.py:82-90](file://backend/apps/payments/webhook.py#L82-L90)

**Section sources**
- [views.py:235-239](file://backend/apps/payments/views.py#L235-L239)
- [webhook.py:21-97](file://backend/apps/payments/webhook.py#L21-L97)

### Durable Processing and Idempotency
- Events are persisted before any mutation. Background workers process them safely under retries.
- Workers lock rows, skip already processed/ignored events, and update statuses deterministically.
- Refund and payment lifecycles are applied with guards against mismatches and unknown states.

```mermaid
flowchart TD
Start(["process_webhook_event(event_id)"]) --> Lock["select_for_update()"]
Lock --> StatusCheck{"status in PROCESSED/IGNORED?"}
StatusCheck --> |Yes| ReturnStatus["return status"]
StatusCheck --> |No| SetProcessing["set PROCESSING, increment attempt_count"]
SetProcessing --> Parse["parse_event(event.payload)"]
Parse --> Route{"event_type"}
Route --> |refund.*| ApplyRefund["find refund/payment<br/>apply_refund_event()"]
Route --> |payment.paid/failed/qrph.expired| ApplyPayment["find payment<br/>apply_payment_event()"]
Route --> |other| Ignore["set IGNORED"]
ApplyRefund --> Update["update status, processed_at, error_code"]
ApplyPayment --> Update
Ignore --> Update
Update --> Emit["emit processed/ignored/failed events"]
Emit --> ReturnStatus
```

**Diagram sources**
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

**Section sources**
- [webhook.py:100-184](file://backend/apps/payments/webhook.py#L100-L184)

### Secure Webhook Endpoint Implementation Patterns
- Require a non-empty webhook secret; reject requests with a 503 if missing.
- Validate the signature header format and timestamp tolerance strictly.
- Use constant-time comparison for digests.
- Reject unsigned or malformed headers with a 400.
- Delegate to durable event handling to ensure idempotency and conflict detection.

Best practices demonstrated:
- Fail closed when secrets are missing
- Reject tampered or stale signatures
- Avoid leaking provider errors to clients
- Emit structured observability events for failures

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [tests.py:303-371](file://backend/apps/payments/tests.py#L303-L371)

### Payload Validation Patterns
- Normalize nested provider payloads safely, defaulting to empty strings/dicts where fields are missing.
- Truncate identifiers to bounded lengths to avoid oversized storage.
- Compute deterministic hashes from either raw bytes or canonical JSON serialization.

Validation highlights:
- Safe extraction of `data.attributes.data.attributes`
- Bounded `event_id` and `event_type`
- Deterministic canonical JSON for hashing

**Section sources**
- [webhook.py:35-52](file://backend/apps/payments/webhook.py#L35-L52)

### Protection Against Replay Attacks
- Timestamp tolerance limits accepted windows for incoming webhooks.
- HMAC-SHA256 over `<timestamp>.` + raw body ensures message integrity.
- Constant-time comparison avoids timing side channels.
- Deduplication by provider event ID plus payload hash prevents reprocessing of altered payloads.

Replay defenses:
- Strict timestamp checks
- Canonical signed string construction
- Atomic persistence and conflict detection

**Section sources**
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:55-97](file://backend/apps/payments/webhook.py#L55-L97)

### Monitoring Suspicious Activity
- Failure counters incremented on signature rejection, payload conflicts, and processing failures.
- Observability events emitted for rejected, duplicate, failed, processed, and ignored events.
- Logs include error codes and truncated identifiers for traceability without leaking sensitive data.

Monitoring signals:
- `printservice_webhook_failures_total` counter
- Events: `webhook.rejected`, `webhook.failed`, `webhook.processed`, `webhook.ignored`, `webhook.enqueue_failed`

**Section sources**
- [webhook.py:25-33](file://backend/apps/payments/webhook.py#L25-L33)
- [webhook.py:82-97](file://backend/apps/payments/webhook.py#L82-L97)
- [webhook.py:165-183](file://backend/apps/payments/webhook.py#L165-L183)
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)

## Dependency Analysis
The webhook security pipeline depends on:
- Django settings for webhook secret and tolerance
- REST framework views for HTTP handling
- Database transactions and atomic operations for durability
- Background tasks for resilient processing
- Metrics and observability utilities for monitoring

```mermaid
graph LR
Views["views.py<br/>WebhookView, _signature_valid"] --> WebhookMod["webhook.py<br/>receive_webhook, payload_hash"]
WebhookMod --> Models["models.WebhookEvent"]
WebhookMod --> Lifecycle["lifecycle.apply_payment_event"]
WebhookMod --> Refunds["refunds.apply_refund_event"]
WebhookMod --> Tasks["tasks.process_webhook_event"]
Views --> Settings["settings.PAYMONGO_WEBHOOK_SECRET,<br/>PAYMONGO_WEBHOOK_TOLERANCE_SECONDS"]
Views --> Metrics["metrics.increment_counter"]
Views --> Obs["observability.emit_event"]
```

**Diagram sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [views.py:347-368](file://backend/apps/payments/views.py#L347-L368)
- [webhook.py:25-33](file://backend/apps/payments/webhook.py#L25-L33)
- [webhook.py:35-97](file://backend/apps/payments/webhook.py#L35-L97)

**Section sources**
- [views.py:207-243](file://backend/apps/payments/views.py#L207-L243)
- [webhook.py:25-33](file://backend/apps/payments/webhook.py#L25-L33)

## Performance Considerations
- Signature verification is O(1) relative to header size and O(n) for body hashing; it runs synchronously on the request path but remains lightweight.
- Payload hashing uses canonical JSON serialization; large payloads increase CPU usage proportionally.
- Database writes are wrapped in atomic transactions; `select_for_update` serializes concurrent processing of the same event.
- Background processing decouples business logic from the HTTP request, improving responsiveness.

Recommendations:
- Keep webhook payloads minimal and well-structured
- Monitor latency and failure rates via emitted events and counters
- Tune tolerance window based on provider behavior and network conditions

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing webhook secret: Returns 503 with `webhook_unavailable`. Configure `PAYMONGO_WEBHOOK_SECRET`.
- Invalid or expired signature: Returns 400 with `invalid_signature`. Verify header format, timestamp, and secret.
- Payload conflict: Returns 409 with `webhook_event_conflict`. Indicates reused event ID with different payload; investigate tampering or misconfiguration.
- Processing failures: Inspect `webhook.failed` events and `error_code` fields for root causes like amount/currency mismatches.

Diagnostic steps:
- Confirm `PAYMONGO_WEBHOOK_SECRET` is set and matches provider configuration
- Validate timestamp tolerance and system clock synchronization
- Review logs and observability events for `webhook.rejected`, `webhook.failed`, and `webhook.enqueue_failed`
- Ensure background workers are running and able to process queued events

**Section sources**
- [views.py:213-243](file://backend/apps/payments/views.py#L213-L243)
- [webhook.py:82-97](file://backend/apps/payments/webhook.py#L82-L97)
- [webhook.py:165-183](file://backend/apps/payments/webhook.py#L165-L183)

## Conclusion
The webhook security design combines cryptographic verification, strict timestamp enforcement, and durable idempotent processing to protect payment state transitions. Payload hashing and conflict detection guard against tampering and replay attempts, while comprehensive observability enables proactive monitoring and rapid troubleshooting. Following the documented patterns ensures secure, reliable, and auditable webhook handling.

[No sources needed since this section summarizes without analyzing specific files]