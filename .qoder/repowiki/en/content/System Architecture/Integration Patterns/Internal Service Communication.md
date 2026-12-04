# Internal Service Communication

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [requirements.txt](file://backend/requirements.txt)
- [exceptions.py](file://backend/apps/common/exceptions.py)
- [observability.py](file://backend/apps/common/observability.py)
- [services.py](file://backend/apps/activitylog/services.py)
- [notifications.py](file://backend/apps/orders/services/notiﬁcations.py)
- [test_notifications.py](file://backend/apps/orders/test_notiﬁcations.py)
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
This document explains internal service communication patterns in the Django application, focusing on how business logic is encapsulated behind clean service interfaces and how apps coordinate without tight coupling. It covers shared utilities for exceptions, logging, observability, and configuration; event-driven notifications using Celery-backed email delivery; cross-app data sharing through durable outbox-style patterns; transaction-safe operations across app boundaries; performance and caching considerations; monitoring via structured events; and testing strategies that use mocks and test doubles to validate inter-service behavior.

## Project Structure
The backend is organized into feature apps under `apps`, with a central settings module wiring them together. Key characteristics:
- Feature apps include accounts, catalogue, promotions, pricing, orders, payments, printing, activitylog, and notifications.
- Shared utilities live in `apps.common` (exceptions, observability, pagination, throttling, etc.).
- Cross-app coordination uses services modules rather than direct model imports from views.
- Asynchronous work and durable messaging are supported by Celery and Redis.

```mermaid
graph TB
subgraph "Django Apps"
ORDERS["orders"]
PAYMENTS["payments"]
PRINTING["printing"]
NOTIFICATIONS["notifications"]
ACTIVITYLOG["activitylog"]
COMMON["common"]
end
subgraph "Infrastructure"
CELERY["Celery + Redis"]
DB["Database"]
end
ORDERS --> NOTIFICATIONS
ORDERS --> ACTIVITYLOG
PAYMENTS --> NOTIFICATIONS
PRINTING --> ORDERS
NOTIFICATIONS --> CELERY
ACTIVITYLOG --> DB
ORDERS --> DB
PAYMENTS --> DB
PRINTING --> DB
```

**Diagram sources**
- [settings.py:40-56](file://backend/print_service/settings.py#L40-L56)
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)

**Section sources**
- [settings.py:40-56](file://backend/print_service/settings.py#L40-L56)
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)

## Core Components
- Exception handling: A centralized DRF exception handler normalizes errors, redacts sensitive data, attaches request IDs, and logs server-side diagnostics while returning safe messages to clients.
- Observability: A small helper emits low-cardinality business events with redacted fields, used across services like audit logging and notifications.
- Audit logging: Best-effort activity logging writes JSON-safe snapshots without failing the primary action, emitting structured events for monitoring.
- Notifications: Customer-facing emails are enqueued asynchronously via Celery, persisted durably, and decoupled from order/payment flows so mail failures never break core transactions.

**Section sources**
- [exceptions.py:1-108](file://backend/apps/common/exceptions.py#L1-L108)
- [observability.py:1-16](file://backend/apps/common/observability.py#L1-L16)
- [services.py:1-76](file://backend/apps/activitylog/services.py#L1-L76)
- [notifications.py:1-147](file://backend/apps/orders/services/notiﬁcations.py#L1-L147)

## Architecture Overview
Internal service communication follows these principles:
- Service layer encapsulation: Business logic lives in `services` modules per app, exposing clear functions for cross-app use.
- Event-driven notifications: Order and payment state changes enqueue durable email tasks; delivery happens after commit via Celery.
- Best-effort side effects: Auditing and notifications swallow failures and log them, ensuring they cannot fail user-facing transactions.
- Structured observability: All cross-app actions emit stable events with redacted payloads for consistent monitoring.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Orders as "Orders Service"
participant Payments as "Payments Service"
participant Notif as "Notifications Service"
participant Celery as "Celery Broker"
participant Mail as "Mail Backend"
Client->>Orders : Create order
Orders->>Orders : Persist order<br/>emit_event("order.created")
Orders->>Notif : Enqueue "order placed" email
Notif->>Celery : deliver_email.delay(...)
Note over Orders,Celery : Transaction commits before async delivery
Client->>Payments : Apply payment
Payments->>Payments : Record payment<br/>emit_event("payment.received")
Payments->>Notif : Enqueue receipt email
Notif->>Celery : deliver_email.delay(...)
Celery-->>Mail : Send email (best-effort)
Mail-->>Celery : Success/Failure
Celery-->>Notif : Log outcome
```

**Diagram sources**
- [notifications.py:1-147](file://backend/apps/orders/services/notiﬁcations.py#L1-L147)
- [test_notifications.py:220-236](file://backend/apps/orders/test_notiﬁcations.py#L220-L236)

## Detailed Component Analysis

### Exception Handling and Safe Responses
A centralized DRF exception handler:
- Detects known processing errors and returns safe 400 responses with stable codes.
- Logs unhandled exceptions with rich context (path, method, view, exception type).
- Normalizes all responses to include a `request_id` and an `X-Request-ID` header.
- Redacts sensitive text in logs to protect PII.

```mermaid
flowchart TD
Start(["Exception raised"]) --> Classify{"Known file error?"}
Classify --> |Yes| Safe400["Return 400 with 'invalid_file'"]
Classify --> |No| DefaultHandler["DRF default handler"]
DefaultHandler --> StatusCheck{"Status >= 500?"}
StatusCheck --> |Yes| LogError["Log error with context"]
LogError --> Return500["Return 500 with 'internal_error'"]
StatusCheck --> |No| RejectCheck{"Status >= 400?"}
RejectCheck --> |Yes| LogWarning["Log warning with context"]
LogWarning --> AttachId["Attach request_id"]
RejectCheck --> |No| AttachId
AttachId --> End(["Response returned"])
```

**Diagram sources**
- [exceptions.py:1-108](file://backend/apps/common/exceptions.py#L1-L108)

**Section sources**
- [exceptions.py:1-108](file://backend/apps/common/exceptions.py#L1-L108)

### Observability and Structured Events
The observability helper provides a stable interface for emitting business events:
- Accepts an event name and arbitrary fields.
- Redacts sensitive data before logging.
- Uses a dedicated logger channel for events.

Usage example path: audit logging emits events for admin actions and audit write outcomes.

**Section sources**
- [observability.py:1-16](file://backend/apps/common/observability.py#L1-L16)
- [services.py:40-76](file://backend/apps/activitylog/services.py#L40-L76)

### Audit Logging Across App Boundaries
Audit logging is best-effort and transaction-safe:
- Converts model values to JSON-safe structures.
- Writes an ActivityLog row and emits an event.
- Catches any exception, logs it, and emits a failure event without breaking the caller’s operation.

```mermaid
flowchart TD
Entry(["log_activity(...)"]) --> Prepare["Prepare JSON-safe snapshot"]
Prepare --> WriteDB["Write ActivityLog"]
WriteDB --> EmitEvent["Emit structured event"]
EmitEvent --> Exit(["Return"])
WriteDB --> |Exception| CatchErr["Catch and log"]
CatchErr --> EmitFail["Emit 'audit.write_failed'"]
EmitFail --> Exit
```

**Diagram sources**
- [services.py:15-76](file://backend/apps/activitylog/services.py#L15-L76)

**Section sources**
- [services.py:1-76](file://backend/apps/activitylog/services.py#L1-L76)

### Notification Service and Durable Outbox Pattern
Customer notifications are designed as durable, best-effort side effects:
- Three notification types: order placed, status update, payment receipt.
- Recipients derived from order contact info; guests without email receive no mail but keep tracking page access.
- Emails are enqueued via Celery after transaction commit; broker or mail failures do not fail orders/payments.
- Deduplication keys prevent duplicate receipts.

```mermaid
sequenceDiagram
participant OrderSvc as "Order Service"
participant PaySvc as "Payment Service"
participant Notif as "Notification Service"
participant Queue as "Celery Queue"
participant Worker as "Email Worker"
OrderSvc->>Notif : notify_order_placed(order)
Notif->>Queue : enqueue deduplicated task
PaySvc->>Notif : notify_payment_received(payment)
Notif->>Queue : enqueue deduplicated task
Worker->>Worker : Build context & templates
Worker->>Worker : Send email (best-effort)
Worker-->>Notif : Log success/failure
```

**Diagram sources**
- [notifications.py:1-147](file://backend/apps/orders/services/notiﬁcations.py#L1-L147)

**Section sources**
- [notifications.py:1-147](file://backend/apps/orders/services/notiﬁcations.py#L1-L147)

### Testing Inter-Service Behavior with Mocks and Test Doubles
Tests verify both correctness and resilience:
- Assert tracking ID inclusion on placement and one email per customer-visible transition.
- Validate content includes tracking ID, status display, and staff notes when present.
- Simulate mail server failures to ensure order creation remains unaffected.

```mermaid
flowchart TD
Setup(["Create users & fixtures"]) --> PlaceOrder["Place guest/order"]
PlaceOrder --> VerifyPlacement["Assert tracking ID in email"]
VerifyPlacement --> Transition["Transition order status"]
Transition --> VerifyStatus["Assert exactly one email per transition"]
VerifyStatus --> SimulateFailure["Mock mail send failure"]
SimulateFailure --> AssertResilience["Assert order created successfully"]
```

**Diagram sources**
- [test_notifications.py:1-236](file://backend/apps/orders/test_notiﬁcations.py#L1-L236)

**Section sources**
- [test_notifications.py:1-236](file://backend/apps/orders/test_notiﬁcations.py#L1-L236)

## Dependency Analysis
Apps are registered centrally and depend on shared infrastructure:
- Apps list includes accounts, catalogue, promotions, pricing, orders, payments, printing, activitylog, and notifications.
- External dependencies include Celery, Redis, Prometheus client, cryptography, and PDF libraries.

```mermaid
graph LR
Settings["print_service.settings"] --> Accounts["apps.accounts"]
Settings --> Catalogue["apps.catalogue"]
Settings --> Promotions["apps.promotions"]
Settings --> Pricing["apps.pricing"]
Settings --> Orders["apps.orders"]
Settings --> Payments["apps.payments"]
Settings --> Printing["apps.printing"]
Settings --> Activitylog["apps.activitylog"]
Settings --> Notifications["apps.notifications"]
Requirements["requirements.txt"] --> Celery["celery[redis]"]
Requirements --> Prometheus["prometheus-client"]
```

**Diagram sources**
- [settings.py:40-56](file://backend/print_service/settings.py#L40-L56)
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)

**Section sources**
- [settings.py:40-56](file://backend/print_service/settings.py#L40-L56)
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)

## Performance Considerations
- Asynchronous delivery: Email tasks run off the request path via Celery, reducing latency and isolating failures.
- Deduplication: Stable deduplication keys avoid redundant emails for repeated events.
- Best-effort side effects: Auditing and notifications swallow exceptions, preventing slow or failing I/O from impacting user requests.
- Structured logging: Low-cardinality events reduce noise and improve query performance in log aggregation systems.
- Monitoring: Prometheus client dependency indicates metrics collection points for observability.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- File processing rejected: The system returns a stable `invalid_file` code with a safe message; check file format and size.
- Unhandled API exceptions: Server logs capture full context including path, method, view, and exception type; search logs by `request_id`.
- Audit write failures: If auditing fails, the primary action still succeeds; look for `audit.write_failed` events to diagnose storage or permission issues.
- Mail outages: Email failures are logged and swallowed; orders and payments remain unaffected. Use tests to simulate failures and confirm resilience.

**Section sources**
- [exceptions.py:31-108](file://backend/apps/common/exceptions.py#L31-L108)
- [services.py:67-76](file://backend/apps/activitylog/services.py#L67-L76)
- [test_notifications.py:220-236](file://backend/apps/orders/test_notiﬁcations.py#L220-L236)

## Conclusion
The application implements robust internal service communication through a layered service architecture, durable asynchronous notifications, best-effort side effects, and structured observability. Exceptions are normalized and safe for clients, while server-side diagnostics remain comprehensive. Cross-app boundaries are respected via services and signals-like patterns backed by Celery, ensuring transaction safety and resilience. Tests validate both functional correctness and fault tolerance, providing confidence in production behavior.

[No sources needed since this section summarizes without analyzing specific files]