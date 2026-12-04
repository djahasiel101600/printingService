# Email Service Integration

<cite>
**Referenced Files in This Document**
- [notifications.py](file://backend/apps/orders/services/notifications.py)
- [tasks.py](file://backend/apps/notifications/tasks.py)
- [services.py](file://backend/apps/notifications/services.py)
- [settings.py](file://backend/print_service/settings.py)
- [production_checks.py](file://backend/print_service/production_checks.py)
- [test_notifications.py](file://backend/apps/orders/test_notifications.py)
- [docker-compose.dev.yml](file://docker-compose.dev.yml)
- [SETUP.md](file://SETUP.md)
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
This document explains the email service integration pattern used by the application. It covers SMTP configuration, provider options, authentication, template rendering, and the asynchronous notification queue powered by Celery with retry logic and durable outbox persistence. It also documents template management for HTML and plain text variants, dynamic content insertion, localization considerations, rate limiting, bounce handling, example notifications, testing strategies, and debugging delivery issues.

## Project Structure
The email system spans three primary areas:
- Business triggers that decide when to notify customers (order status changes and payment receipts).
- A durable outbox and enqueueing layer that persists emails and dispatches them asynchronously.
- Celery workers that render templates, send via Django’s mail backend, and manage retries and reconciliation.

```mermaid
graph TB
subgraph "Business Layer"
ORDERS["Order Notifications<br/>apps/orders/services/notifications.py"]
end
subgraph "Notification Services"
ENQ["Enqueue & Safe Context<br/>apps/notifications/services.py"]
MODEL["EmailOutbox Model<br/>apps/notifications/models.py"]
end
subth "Celery Workers"
DELIVER["deliver_email Task<br/>apps/notifications/tasks.py"]
RECON["reconcile_email_outbox Task<br/>apps/notifications/tasks.py"]
end
subgraph "Django Mail Backend"
SMTP["SMTP / Console / Locmem<br/>print_service/settings.py"]
end
ORDERS --> ENQ
ENQ --> MODEL
ENQ --> DELIVER
DELIVER --> SMTP
RECON --> DELIVER
```

**Diagram sources**
- [notifications.py:1-195](file://backend/apps/orders/services/notifications.py#L1-L195)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)
- [settings.py:329-339](file://backend/print_service/settings.py#L329-L339)

**Section sources**
- [notifications.py:1-195](file://backend/apps/orders/services/notifications.py#L1-L195)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)
- [settings.py:329-339](file://backend/print_service/settings.py#L329-L339)

## Core Components
- Order and payment notification triggers build context and call a shared enqueue function.
- The enqueue layer sanitizes context, deduplicates by key, persists to the durable outbox, and schedules delivery.
- Celery tasks claim rows, render HTML and plain-text templates, send via Django’s configured mail backend, and implement exponential backoff retries with lease-based concurrency control.
- A reconciliation task requeues due deliveries and recovers from worker failures.

Key responsibilities:
- Trigger selection and message mapping for order lifecycle events.
- Safe serialization of template context to avoid leaking sensitive data.
- Robust delivery with idempotent claims, retries, and observability events.

**Section sources**
- [notifications.py:60-195](file://backend/apps/orders/services/notifications.py#L60-L195)
- [services.py:24-84](file://backend/apps/notifications/services.py#L24-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

## Architecture Overview
The system uses an outbox pattern to decouple business logic from email delivery. Orders and payments enqueue messages; Celery workers process them asynchronously.

```mermaid
sequenceDiagram
participant App as "Order/Payment Flow"
participant Notif as "Order Notifications<br/>apps/orders/services/notifications.py"
participant Svc as "Enqueue Service<br/>apps/notifications/services.py"
participant DB as "EmailOutbox"
participant Worker as "Celery Worker<br/>apps/notifications/tasks.py"
participant Mail as "Django Email Backend"
App->>Notif : Status change or payment received
Notif->>Svc : enqueue_email(dedup_key, template, recipient, subject, context)
Svc->>DB : get_or_create(outbox row)
Svc-->>Notif : outbox_id
Svc->>Worker : deliver_email.delay(outbox_id)
Worker->>DB : Claim row (lease + attempt)
Worker->>Mail : Send EmailMultiAlternatives(html+txt)
Mail-->>Worker : success/failure
Worker->>DB : Update status/sent_at or schedule retry
```

**Diagram sources**
- [notifications.py:176-195](file://backend/apps/orders/services/notifications.py#L176-L195)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-110](file://backend/apps/notifications/tasks.py#L24-L110)

## Detailed Component Analysis

### Notification Triggers and Template Selection
- Order placement and status transitions select appropriate subjects and templates.
- Payment receipts include amount, method labels, gateway reference, and paid timestamp.
- Recipients are derived from order contact information with validation.

```mermaid
flowchart TD
Start(["Status Change or Payment"]) --> CheckEnabled{"EMAIL_NOTIFICATIONS_ENABLED?"}
CheckEnabled --> |No| Skip["Log and return False"]
CheckEnabled --> |Yes| GetRecipient["Resolve recipient from order"]
GetRecipient --> HasRecipient{"Recipient present?"}
HasRecipient --> |No| LogSkip["Log skip reason"]
HasRecipient --> |Yes| BuildContext["Build context and choose template"]
BuildContext --> Enqueue["enqueue_email(...)"]
Enqueue --> End(["Done"])
LogSkip --> End
Skip --> End
```

**Diagram sources**
- [notifications.py:60-195](file://backend/apps/orders/services/notifications.py#L60-L195)

**Section sources**
- [notifications.py:38-195](file://backend/apps/orders/services/notifications.py#L38-L195)

### Durable Outbox and Safe Context Serialization
- Context is sanitized to redact sensitive keys and truncate large values.
- Deduplication prevents duplicate emails for the same logical event.
- On commit, the outbox row is dispatched to Celery; if dispatch fails, reconciliation will retry.

```mermaid
classDiagram
class EmailOutbox {
+int pk
+string deduplication_key
+string template
+string recipient
+string subject
+dict context
+string status
+int attempts
+datetime next_retry_at
+datetime sent_at
+string last_error_code
}
class EnqueueService {
+safe_context(value) dict
+enqueue_email(deduplication_key, template, recipient, subject, context) EmailOutbox
+dispatch_email(outbox_id) void
+retry_delay(attempts) int
}
EnqueueService --> EmailOutbox : "persists and manages"
```

**Diagram sources**
- [services.py:24-84](file://backend/apps/notifications/services.py#L24-L84)

**Section sources**
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)

### Celery Delivery Task with Retry and Lease Control
- The task claims a pending or expired-lease row, increments attempts, and renders both plain-text and HTML templates.
- On failure, it computes an exponential backoff delay, updates status, emits metrics/events, and retries up to a maximum.
- On success, it marks the row as sent and clears lease fields.

```mermaid
flowchart TD
Enter(["deliver_email(outbox_id)"]) --> Claim["Claim row if available"]
Claim --> Claimed{"Row claimed?"}
Claimed --> |No| ExitMissing["Return current status or 'missing'"]
Claimed --> |Yes| Render["Render txt and html templates"]
Render --> Send["Send via Django EmailBackend"]
Send --> Ok{"Success?"}
Ok --> |Yes| MarkSent["Mark SENT, clear lease, emit events"]
Ok --> |No| ComputeDelay["Compute retry delay"]
ComputeDelay --> Terminal{"Attempts >= MAX?"}
Terminal --> |Yes| MarkFailed["Mark FAILED, set next_retry_at=None"]
Terminal --> |No| ScheduleRetry["Set next_retry_at and raise retry"]
MarkSent --> Exit(["Exit"])
MarkFailed --> Exit
ScheduleRetry --> Exit
ExitMissing --> Exit
```

**Diagram sources**
- [tasks.py:24-110](file://backend/apps/notifications/tasks.py#L24-L110)

**Section sources**
- [tasks.py:24-110](file://backend/apps/notifications/tasks.py#L24-L110)

### Reconciliation Task
- Periodically requeues due PENDING rows and recovers PROCESSING rows whose leases have expired.
- Protects against losing work if workers crash mid-delivery.

```mermaid
flowchart TD
Start(["reconcile_email_outbox()"]) --> FindDue["Find due PENDING or expired-lease PROCESSING rows"]
FindDue --> ForEach["For each row"]
ForEach --> TryQueue["Try deliver_email.delay(row.pk)"]
TryQueue --> Success{"Queued?"}
Success --> |Yes| Next["Next row"]
Success --> |No| LogFail["Log exception and continue"]
LogFail --> Next
Next --> Emit["Emit reconciled event"]
Emit --> End(["Done"])
```

**Diagram sources**
- [tasks.py:113-138](file://backend/apps/notifications/tasks.py#L113-L138)

**Section sources**
- [tasks.py:113-138](file://backend/apps/notifications/tasks.py#L113-L138)

### SMTP Configuration and Provider Options
- Django’s EMAIL_BACKEND controls the transport. Common choices:
  - SMTP backend for providers such as Gmail, SendGrid, Mailgun, AWS SES (via their SMTP endpoints).
  - Console or locmem backends for development/testing.
- Required settings include host, port, user/password, and DEFAULT_FROM_EMAIL.
- Production checks validate that SMTP host and default sender are properly configured when enabled.

Configuration highlights:
- EMAIL_BACKEND defaults to console in development overrides.
- EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, DEFAULT_FROM_EMAIL are read from environment variables.
- EMAIL_TIMEOUT can be set to limit send latency.
- EMAIL_NOTIFICATIONS_ENABLED toggles all outbound notifications.

Provider guidance:
- SendGrid/Mailgun/AWS SES: Use their SMTP relay endpoints with EMAIL_BACKEND set to the SMTP backend and appropriate host/port/credentials.
- Ensure DEFAULT_FROM_EMAIL matches a verified domain where required by the provider.

**Section sources**
- [settings.py:329-339](file://backend/print_service/settings.py#L329-L339)
- [production_checks.py:93-97](file://backend/print_service/production_checks.py#L93-L97)
- [docker-compose.dev.yml:24-25](file://docker-compose.dev.yml#L24-L25)
- [SETUP.md:593-606](file://SETUP.md#L593-L606)

### Template Management and Localization
- Templates are selected by name and rendered in both .txt and .html variants using Django’s template loader.
- Dynamic content includes order details, tracking ID, status display, client name, totals, file count, and tracking URL.
- Localization:
  - Status display strings come from model methods.
  - Dates are formatted locally before insertion into context.
  - Frontend URL is injected into context for tracking links.

Best practices:
- Keep templates minimal and focused on presentation.
- Avoid embedding secrets in context; use safe_context to sanitize.
- Provide fallback messages for unknown statuses to ensure emails still send.

**Section sources**
- [tasks.py:53-62](file://backend/apps/notifications/tasks.py#L53-L62)
- [notifications.py:161-173](file://backend/apps/orders/services/notifications.py#L161-L173)

### Rate Limiting and Bounce Handling
- Rate limiting:
  - Exponential backoff is applied per outbox row based on attempt count.
  - Maximum delivery attempts cap retries to prevent infinite loops.
  - Lease expiration ensures stuck rows are reclaimed by reconciliation.
- Bounce handling:
  - Current implementation records error codes and sets terminal status after max attempts.
  - For provider-specific bounces, integrate provider webhooks or monitoring to update customer records and alert staff.

Operational tips:
- Monitor “email.delivery_failed” and “email.reconciled” events.
- Inspect last_error_code on failed rows to diagnose transient vs permanent errors.

**Section sources**
- [tasks.py:24-110](file://backend/apps/notifications/tasks.py#L24-L110)
- [services.py:82-84](file://backend/apps/notifications/services.py#L82-L84)

### Example Notifications
- Order placed: Sends tracking ID and initial instructions.
- Status updates: Include new status, optional staff note, and tracking link.
- Payment receipt: Includes amount, method label, gateway reference, paid timestamp, and refund status.

These flows are implemented by selecting templates and building context before enqueuing.

**Section sources**
- [notifications.py:60-129](file://backend/apps/orders/services/notifications.py#L60-L129)

### Testing Strategies and Debugging
- Tests verify:
  - Subject and body contain expected identifiers and status text.
  - Repeating the same status does not resend.
  - Draft state never triggers notifications.
  - Staff notes appear in both parts when provided.
  - Mail server failures do not break order creation (best-effort design).
- Debugging:
  - Use console backend in development to print emails to logs.
  - Validate production SMTP settings with built-in checks.
  - Inspect outbox rows for attempts, error codes, and retry scheduling.

**Section sources**
- [test_notifications.py:181-236](file://backend/apps/orders/test_notifications.py#L181-L236)
- [docker-compose.dev.yml:24-25](file://docker-compose.dev.yml#L24-L25)
- [production_checks.py:93-97](file://backend/print_service/production_checks.py#L93-L97)

## Dependency Analysis
```mermaid
graph LR
A["apps/orders/services/notifications.py"] --> B["apps/notifications/services.py"]
B --> C["apps/notifications/tasks.py"]
C --> D["Django EmailBackend (SMTP/Console/Locmem)"]
B --> E["EmailOutbox (DB)"]
C --> E
```

**Diagram sources**
- [notifications.py:1-195](file://backend/apps/orders/services/notifications.py#L1-L195)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

**Section sources**
- [notifications.py:1-195](file://backend/apps/orders/services/notifications.py#L1-L195)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

## Performance Considerations
- Asynchronous delivery keeps request paths fast and resilient.
- Exponential backoff reduces pressure on mail servers during outages.
- Lease-based claiming prevents duplicate processing across workers.
- Reconciliation batches up to a fixed number of rows to avoid long-running jobs.
- Safe context truncation limits payload size and avoids serializing heavy objects.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Emails not sending in development:
  - Ensure EMAIL_BACKEND is set appropriately (console for logs).
  - Verify DEFAULT_FROM_EMAIL is configured.
- Production SMTP misconfiguration:
  - Confirm EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD.
  - Run production checks to catch invalid defaults.
- Retries not occurring:
  - Check CELERY_BROKER_URL and CELERY_RESULT_BACKEND point to Redis.
  - Ensure reconcile task runs periodically.
- Delivery failures:
  - Inspect last_error_code and attempts on EmailOutbox rows.
  - Review “email.delivery_failed” events and terminal flag.

**Section sources**
- [settings.py:200-206](file://backend/print_service/settings.py#L200-L206)
- [production_checks.py:93-97](file://backend/print_service/production_checks.py#L93-L97)
- [tasks.py:63-86](file://backend/apps/notifications/tasks.py#L63-L86)

## Conclusion
The email integration follows a robust outbox pattern with Celery-driven asynchronous delivery, exponential backoff retries, and lease-based concurrency control. SMTP configuration is flexible to support multiple providers, while safe context serialization and deduplication protect data integrity and reduce noise. With comprehensive tests and production checks, the system remains resilient even under mail service failures.

[No sources needed since this section summarizes without analyzing specific files]