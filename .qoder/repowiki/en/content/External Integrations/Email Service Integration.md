# Email Service Integration

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [notifications.py](file://backend/apps/orders/services/notifications.py)
- [services.py](file://backend/apps/notifications/services.py)
- [tasks.py](file://backend/apps/notifications/tasks.py)
- [models.py](file://backend/apps/notifications/models.py)
- [production_checks.py](file://backend/print_service/production_checks.py)
- [test_notifications.py](file://backend/apps/orders/test_notifications.py)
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
This document explains how the printing service sends customer emails. It covers SMTP configuration, Django template rendering, notification types (order placement, status updates, payment receipts), environment-specific behavior, and operational concerns such as delivery monitoring, retries, and bulk performance. The email system is intentionally best-effort: notifications are persisted durably and delivered asynchronously by Celery workers so that mail failures never block order or payment flows.

## Project Structure
Email functionality spans three layers:
- Configuration: SMTP backend selection, TLS settings, timeouts, master switch, and default sender.
- Notification orchestration: business logic that decides when to send which message and builds context for templates.
- Durable outbox and delivery: persistent queue with deduplication, retry scheduling, lease-based concurrency control, and Celery task execution.

```mermaid
graph TB
subgraph "Configuration"
S["settings.py<br/>SMTP, TLS, timeout, defaults"]
end
subgraph "Business Layer"
N["orders/services/notifications.py<br/>Order placed / Status / Receipt"]
end
subgraph "Outbox Layer"
O["notifications/services.py<br/>enqueue_email()"]
M["notifications/models.py<br/>EmailOutbox"]
end
subgraph "Delivery Layer"
T["notifications/tasks.py<br/>deliver_email(), reconcile_email_outbox()"]
end
S --> N
N --> O
O --> M
O --> T
T --> M
```

**Diagram sources**
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)
- [notifications.py:1-195](file://backend/apps/orders/services/notifications.py#L1-L195)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [models.py:1-40](file://backend/apps/notifications/models.py#L1-L40)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

**Section sources**
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)
- [notifications.py:1-195](file://backend/apps/orders/services/notifications.py#L1-L195)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [models.py:1-40](file://backend/apps/notifications/models.py#L1-L40)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

## Core Components
- SMTP configuration and security: backend selection, host/port/TLS, timeout, master switch, and default sender.
- Notification triggers: order placement, status transitions, and payment receipts.
- Durable outbox: deduplicated, JSON-context storage with status, attempts, leases, and retry scheduling.
- Delivery tasks: Celery worker that renders templates, sends via Django’s email framework, and records outcomes.
- Reconciliation: periodic beat task that requeues due items and recovers from lost leases.

Key responsibilities:
- Business layer composes subject, template name, recipient, and context.
- Outbox layer persists messages safely and schedules async dispatch.
- Delivery layer performs actual SMTP send and tracks lifecycle events.

**Section sources**
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)
- [notifications.py:60-195](file://backend/apps/orders/services/notifications.py#L60-L195)
- [services.py:24-84](file://backend/apps/notifications/services.py#L24-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)

## Architecture Overview
The email pipeline is event-driven and durable:
1. A business action (order created, status changed, payment applied) calls a notification function.
2. The function validates recipients, builds context, and enqueues an outbox record.
3. After transaction commit, a Celery task is scheduled to deliver the email.
4. The worker renders text and HTML templates, sends via Django’s email backend, and updates status.
5. A scheduled reconciliation task requeues pending or stale processing rows.

```mermaid
sequenceDiagram
participant App as "Order/Payment Flow"
participant Notif as "notifications.py"
participant Enq as "services.enqueue_email()"
participant DB as "EmailOutbox"
participant Worker as "tasks.deliver_email()"
participant Mail as "Django Email Backend"
App->>Notif : notify_status_change() / notify_payment_received()
Notif->>Enq : enqueue_email(dedup_key, template, recipient, subject, context)
Enq->>DB : get_or_create(outbox row)
Enq-->>Notif : outbox id
Note over Enq,DB : transaction.on_commit -> schedule worker
Enq->>Worker : deliver_email.delay(outbox_id)
Worker->>DB : claim row (lease + attempt bump)
Worker->>Mail : render_to_string(.txt/.html) + send()
Mail-->>Worker : success/failure
Worker->>DB : update SENT/FAILED + metrics/events
```

**Diagram sources**
- [notifications.py:60-195](file://backend/apps/orders/services/notifications.py#L60-L195)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)

## Detailed Component Analysis

### SMTP Configuration and Security
- Backend selection:
  - In development, the console backend logs emails; in production, SMTP is used unless overridden.
  - Explicit `EMAIL_BACKEND` overrides the default behavior.
- Server settings:
  - Host, port, username, password, and TLS flag are read from environment variables.
  - Timeout bounds SMTP calls made by workers.
- Master switch:
  - `EMAIL_NOTIFICATIONS_ENABLED` can pause all customer emails without redeploying.
- Default sender:
  - `DEFAULT_FROM_EMAIL` is used when constructing outgoing messages.
- Production checks:
  - When SMTP is enabled, the system verifies that a real host and sender are configured.

Operational implications:
- Always configure a real `EMAIL_HOST` and `DEFAULT_FROM_EMAIL` in production.
- Use TLS on port 587 for most providers; adjust port and TLS according to provider requirements.
- Keep `EMAIL_TIMEOUT` conservative to avoid long-running workers during network issues.

**Section sources**
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)
- [production_checks.py:93-97](file://backend/print_service/production_checks.py#L93-L97)

### Email Template System
- Templates are referenced by a short name (for example, “emails/order_placed”, “emails/order_status”, “emails/payment_receipt”).
- Both plain-text and HTML variants are rendered using Django’s template loader.
- Context includes order details, tracking ID, status display, client name, totals, balance, file count, and tracking URL.
- Payment receipts add amount, total paid, method label, gateway reference, paid timestamp, and refund flag.

Best practices:
- Keep both `.txt` and `.html` templates aligned.
- Avoid sensitive fields in context; the outbox serializer redacts known secret keys and truncates large values.

**Section sources**
- [notifications.py:161-195](file://backend/apps/orders/services/notifications.py#L161-L195)
- [tasks.py:52-62](file://backend/apps/notifications/tasks.py#L52-L62)
- [services.py:24-49](file://backend/apps/notifications/services.py#L24-L49)

### Notification Types
- Order placed:
  - Triggered when an order transitions from draft into awaiting payment or pending review.
  - Subject includes the tracking ID; body contains tracking link and next steps.
- Status update:
  - Every customer-visible status change sends a concise message tailored to the new status.
  - Staff notes are included when present.
- Payment receipt:
  - Sent when QR or cash payments are applied.
  - Includes amount, method, provider reference (when applicable), paid time, and remaining balance.

Recipient resolution:
- Signed-in customers use their account email.
- Guests receive emails only if they provided an email contact method.
- Invalid or missing addresses are skipped with logging.

Deduplication:
- Placement and status emails use a key derived from order, template, and note hash.
- Payment receipts use a stable key based on payment primary key and template.

**Section sources**
- [notifications.py:38-195](file://backend/apps/orders/services/notifications.py#L38-L195)
- [test_notifications.py:155-209](file://backend/apps/orders/test_notifications.py#L155-L209)

### Durable Outbox and Delivery
- Persistence:
  - Each email becomes an `EmailOutbox` row with deduplication key, template, recipient, subject, and safe context.
  - Rows are ordered by creation time and indexed for efficient querying.
- Concurrency:
  - Workers claim rows atomically using a lease token and expiry window.
  - Lost leases are recovered by the reconciliation task.
- Retries:
  - Exponential backoff capped at one hour, up to six attempts.
  - Terminal failures remain marked failed; non-terminal failures are rescheduled.
- Observability:
  - Events emitted for enqueue, start, failure, lease loss, delivery, and reconciliation.
  - Failure counter incremented on delivery errors.

```mermaid
flowchart TD
Start(["Enqueue"]) --> CheckEnabled{"Notifications enabled?"}
CheckEnabled --> |No| Skip["Return None"]
CheckEnabled --> |Yes| Persist["get_or_create EmailOutbox"]
Persist --> Schedule["transaction.on_commit -> dispatch_email()"]
Schedule --> Worker["Celery deliver_email()"]
Worker --> Claim{"Claim row?"}
Claim --> |No| EndMissing["Return existing status"]
Claim --> |Yes| Render["Render .txt and .html"]
Render --> Send["EmailMultiAlternatives.send()"]
Send --> Success{"Success?"}
Success --> |Yes| MarkSent["Mark SENT + sent_at"]
Success --> |No| RetryCheck{"Attempts >= max?"}
RetryCheck --> |Yes| MarkFailed["Mark FAILED + last_error_code"]
RetryCheck --> |No| Reschedule["Set next_retry_at + retry()"]
MarkSent --> Done(["Done"])
MarkFailed --> Done
Reschedule --> Done
```

**Diagram sources**
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)

**Section sources**
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)

### Environment-Specific Behavior
- Development:
  - Console backend prints emails to logs; local cache uses in-memory store.
  - Debug mode affects backend selection and cookie security flags.
- Production:
  - SMTP backend is selected by default; Redis-backed cache and broker are expected.
  - Production checks validate SMTP host and sender address.
- Staging:
  - Can mirror production behavior with appropriate environment variables.
  - Use separate credentials and domains to avoid cross-environment contamination.

Environment variables relevant to email:
- `DJANGO_ENV`, `DEBUG`, `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_TIMEOUT`, `EMAIL_NOTIFICATIONS_ENABLED`, `DEFAULT_FROM_EMAIL`.

**Section sources**
- [settings.py:17-31](file://backend/print_service/settings.py#L17-L31)
- [settings.py:209-221](file://backend/print_service/settings.py#L209-L221)
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)
- [production_checks.py:93-97](file://backend/print_service/production_checks.py#L93-L97)

### Provider Setup Notes
- Typical provider parameters:
  - SMTP host and port (commonly 587 with TLS).
  - Username/password or app-specific password.
  - Sender domain must match authenticated identity for better deliverability.
- DNS recommendations:
  - Ensure SPF, DKIM, and DMARC are configured for the sending domain.
  - Verify reverse DNS (PTR) for the outbound IP if using a dedicated server.
- Testing:
  - Start with console backend to validate templates and context.
  - Switch to SMTP and confirm successful delivery before enabling in production.

[No sources needed since this section provides general guidance]

## Dependency Analysis
The email subsystem depends on configuration, models, services, and Celery tasks.

```mermaid
graph LR
CFG["settings.py"] --> NOTIF["orders/services/notifications.py"]
NOTIF --> ENQ["notifications/services.py"]
ENQ --> MODEL["notifications/models.py"]
ENQ --> TASK["notifications/tasks.py"]
TASK --> MODEL
TASK --> CFG
```

**Diagram sources**
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)
- [notifications.py:1-195](file://backend/apps/orders/services/notifications.py#L1-L195)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [models.py:1-40](file://backend/apps/notifications/models.py#L1-L40)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

**Section sources**
- [settings.py:327-347](file://backend/print_service/settings.py#L327-L347)
- [notifications.py:1-195](file://backend/apps/orders/services/notifications.py#L1-L195)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [models.py:1-40](file://backend/apps/notifications/models.py#L1-L40)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

## Performance Considerations
- Asynchronous delivery:
  - All emails are enqueued and delivered by Celery workers, keeping request paths fast.
- Deduplication:
  - Prevents duplicate emails for repeated status changes or payment callbacks.
- Retry strategy:
  - Exponential backoff reduces load on failing providers while ensuring eventual delivery.
- Lease management:
  - Short-lived leases prevent deadlocks when workers crash mid-send.
- Bulk sending:
  - Prefer batching business actions where possible; each action enqueues one durable row.
  - Tune Celery worker concurrency and prefetch multiplier to match SMTP provider limits.
- Timeouts:
  - `EMAIL_TIMEOUT` prevents long hangs; reconciliation handles transient failures.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Emails not sent in production:
  - Confirm `EMAIL_BACKEND` points to SMTP and `EMAIL_HOST` is not localhost.
  - Validate `DEFAULT_FROM_EMAIL` is a real shop address.
- Authentication failures:
  - Verify username/password or app-specific passwords.
  - Ensure TLS is enabled and port matches provider expectations.
- Messages land in spam:
  - Configure SPF, DKIM, and DMARC for the sender domain.
  - Use a consistent, reputable sender domain and matching PTR records.
- Duplicate emails:
  - Check deduplication keys; ensure callers pass stable keys for payment receipts.
- Stuck or missing deliveries:
  - Inspect `EmailOutbox` status, attempts, and `next_retry_at`.
  - Confirm Celery worker is running and reconciliation task is scheduled.
- High latency or timeouts:
  - Increase `EMAIL_TIMEOUT` cautiously; monitor provider rate limits.
  - Reduce worker concurrency if the provider throttles connections.

Diagnostic references:
- Production checks validate SMTP host and sender.
- Tests assert tracking IDs, subjects, bodies, and HTML alternatives.

**Section sources**
- [production_checks.py:93-97](file://backend/print_service/production_checks.py#L93-L97)
- [test_notifications.py:86-99](file://backend/apps/orders/test_notifications.py#L86-L99)
- [test_notifications.py:155-209](file://backend/apps/orders/test_notifications.py#L155-L209)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

## Conclusion
The email integration is robust, asynchronous, and resilient. SMTP configuration is centralized, templates are standard Django templates, and the durable outbox guarantees delivery attempts even under failures. With proper environment configuration, provider setup, and observability, the system scales reliably for both interactive and bulk scenarios.