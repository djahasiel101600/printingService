# Staff Notification System

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/notifications/models.py)
- [services.py](file://backend/apps/notifications/services.py)
- [tasks.py](file://backend/apps/notifications/tasks.py)
- [views.py](file://backend/apps/notifications/views.py)
- [serializers.py](file://backend/apps/notifications/serializers.py)
- [urls.py](file://backend/apps/notifications/urls.py)
- [notifications.py](file://backend/apps/orders/services/notifications.py)
- [NotificationBell.tsx](file://frontend/src/components/NotificationBell.tsx)
- [notifications.ts](file://frontend/src/lib/notifications.ts)
- [browser-notifications.ts](file://frontend/src/lib/browser-notifications.ts)
- [staff_new_order.html](file://backend/apps/notifications/templates/emails/staff_new_order.html)
- [staff_new_order.txt](file://backend/apps/notifications/templates/emails/staff_new_order.txt)
- [settings.py](file://backend/print_service/settings.py)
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
The Staff Notification System notifies shop staff when new orders are placed. It combines two channels:
- An in-app bell feed that polls unread alerts and marks them read, so each order is announced once per staff member.
- A durable email outbox that persists and retries staff emails through Celery workers, ensuring delivery even if the site is not open.

The system is designed to be best-effort: notification failures never break order placement or status transitions.

## Project Structure
The backend exposes a small REST API for the bell feed and provides durable email enqueueing. The frontend polls the API, shows toasts, and optionally uses desktop notifications via a service worker.

```mermaid
graph TB
subgraph "Frontend"
Bell["NotificationBell.tsx"]
Lib["notifications.ts"]
Desktop["browser-notifications.ts"]
end
subgraph "Backend API"
Views["notifications/views.py"]
Serializers["notifications/serializers.py"]
Models["notifications/models.py"]
end
subgraph "Order Integration"
OrderSvc["orders/services/notifications.py"]
end
subgraph "Email Delivery"
Svc["notifications/services.py"]
Tasks["notifications/tasks.py"]
Templates["templates/emails/staff_new_order.*"]
end
Bell --> Lib
Lib --> Views
Views --> Serializers
Views --> Models
OrderSvc --> Models
OrderSvc --> Svc
Svc --> Tasks
Tasks --> Templates
Bell -.-> Desktop
```

**Diagram sources**
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [notifications.py:1-316](file://backend/apps/orders/services/notifications.py#L1-L316)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)
- [staff_new_order.html:1-25](file://backend/apps/notifications/templates/emails/staff_new_order.html#L1-L25)
- [staff_new_order.txt:1-19](file://backend/apps/notifications/templates/emails/staff_new_order.txt#L1-L19)
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [notifications.ts:1-84](file://frontend/src/lib/notifications.ts#L1-L84)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)

**Section sources**
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [notifications.py:1-316](file://backend/apps/orders/services/notifications.py#L1-L316)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [notifications.ts:1-84](file://frontend/src/lib/notifications.ts#L1-L84)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)

## Core Components
- In-app alert model with unique constraints to prevent duplicates per person and event.
- Durable email outbox with lease-based processing, retry scheduling, and reconciliation.
- REST endpoints for reading unread alerts and marking them read.
- Order integration that creates both an in-app alert and an email for every new order placement.
- Frontend bell component that polls, announces toasts, and optionally shows desktop notifications.

**Section sources**
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [notifications.py:136-214](file://backend/apps/orders/services/notifications.py#L136-L214)
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)

## Architecture Overview
The system separates concerns between UI polling, durable queuing, and background delivery.

```mermaid
sequenceDiagram
participant Client as "Staff Browser"
participant API as "Notifications API"
participant DB as "Database"
participant Queue as "Celery Broker"
participant Worker as "Celery Worker"
participant Mail as "SMTP / Console Backend"
Client->>API : GET /api/notifications/?unread_only=1&limit=20
API->>DB : Query unread rows for request.user
DB-->>API : Results + unread_count
API-->>Client : JSON feed
Note over Client : On new row, show toast and optional desktop alert
Client->>API : POST /api/notifications/read/ {ids}
API->>DB : Mark selected rows read_at=now()
DB-->>API : updated count
API-->>Client : {updated}
Note over Client,DB : Order placement triggers staff alert creation and email enqueue
Client->>Orders : Place order
Orders->>DB : Create Notification (unique per recipient+order)
Orders->>Queue : Enqueue email outbox
Queue->>Worker : deliver_email(outbox_id)
Worker->>DB : Claim lease and update attempts
Worker->>Mail : Render templates and send
Mail-->>Worker : success/failure
Worker->>DB : Update status sent/pending/failed
```

**Diagram sources**
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [notifications.py:136-214](file://backend/apps/orders/services/notifications.py#L136-L214)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)

## Detailed Component Analysis

### Data Model: Notification and EmailOutbox
The Notification model stores one in-app alert per staff member per order event, with a unique constraint preventing duplicates. The EmailOutbox model persists email jobs with deduplication keys, retry counters, leases, and timestamps.

```mermaid
classDiagram
class Notification {
+recipient
+order
+kind
+title
+body
+payload
+created_at
+read_at
+__str__()
}
class EmailOutbox {
+deduplication_key
+template
+recipient
+subject
+context
+status
+attempts
+next_retry_at
+lease_token
+lease_expires_at
+created_at
+sent_at
+__str__()
}
Notification --> "1" User : "recipient"
Notification --> "0..1" Order : "order"
```

**Diagram sources**
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)

**Section sources**
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)

### API Endpoints: Read and Mark Read
Two endpoints serve the bell feed:
- GET /api/notifications/: returns newest unread entries and unread_count.
- POST /api/notifications/read/: accepts ids or all flag to mark rows read.

Both require authentication and shop staff permissions.

```mermaid
flowchart TD
Start(["Request"]) --> Auth["Authenticate + IsShopStaff"]
Auth --> Method{"GET or POST?"}
Method --> |GET| Feed["Filter by recipient<br/>Optionally unread_only<br/>Limit to MAX_FEED_SIZE"]
Feed --> Count["Count unread across full inbox"]
Count --> Serialize["Serialize results"]
Serialize --> Response(["{results, unread_count}"])
Method --> |POST| Validate["Validate {ids | all}"]
Validate --> Filter["Filter current user's unread rows"]
Filter --> Update["Update read_at = now()"]
Update --> Resp(["{updated}"])
```

**Diagram sources**
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)

**Section sources**
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)

### Order Integration: Staff Placement Alerts
When an order is placed, the system:
- Creates one Notification row per active admin/approver using get_or_create to ensure idempotency.
- Enqueues one durable email per staff member using a per-recipient deduplication key.
- Emits observability events and logs failures without breaking the order flow.

```mermaid
sequenceDiagram
participant Order as "Order Lifecycle"
participant Notif as "notifications.services.notify_staff_of_placement"
participant DB as "Database"
participant Outbox as "EmailOutbox"
participant Queue as "Celery"
Order->>Notif : notify_staff_of_placement(order, old_status, new_status)
Notif->>DB : get_or_create(Notification) per staff
Notif->>Outbox : enqueue_email(dedup_key, template, recipient, subject, context)
Outbox->>Queue : dispatch_email(outbox_id)
Queue-->>Outbox : deliver_email.delay(outbox_id)
```

**Diagram sources**
- [notifications.py:136-214](file://backend/apps/orders/services/notifications.py#L136-L214)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)

**Section sources**
- [notifications.py:136-214](file://backend/apps/orders/services/notifications.py#L136-L214)

### Durable Email Outbox and Retry Logic
The outbox ensures emails survive broker or SMTP failures:
- Enqueue records context safely, redacting sensitive keys.
- Workers claim a lease, render templates, and update status atomically.
- Failed deliveries schedule exponential backoff; terminal failures stop retries.
- A reconciliation task requeues due or stale rows.

```mermaid
flowchart TD
Enq["enqueue_email()"] --> Persist["Create EmailOutbox row"]
Persist --> Dispatch["dispatch_email(outbox_id)"]
Dispatch --> Task["deliver_email(outbox_id)"]
Task --> Lease["Claim lease if available"]
Lease --> Send{"Send succeeds?"}
Send --> |Yes| Sent["Set status=SENT, clear lease"]
Send --> |No| Attempts{"Attempts >= MAX?"}
Attempts --> |No| Backoff["Set PENDING, next_retry_at = delay"]
Attempts --> |Yes| Failed["Set FAILED, no retry"]
Backoff --> Reconcile["reconcile_email_outbox() queues due rows"]
Reconcile --> Task
```

**Diagram sources**
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

**Section sources**
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

### Frontend Bell and Desktop Notifications
The bell component:
- Polls unread alerts every 20 seconds.
- Shows toasts for newly arrived alerts and navigates on click.
- Optionally enables desktop notifications via a service worker.
- Marks alerts read to ensure single announcement per order.

```mermaid
sequenceDiagram
participant UI as "NotificationBell.tsx"
participant API as "/notifications/"
participant Desk as "browser-notifications.ts"
UI->>API : fetchNotificationFeed({unreadOnly : true})
API-->>UI : {results, unread_count}
UI->>UI : announce fresh rows (toasts)
UI->>Desk : showDesktopAlert(title, body, path)
UI->>API : markNotificationsRead(ids)
API-->>UI : {updated}
```

**Diagram sources**
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [notifications.ts:1-84](file://frontend/src/lib/notifications.ts#L1-L84)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)

**Section sources**
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [notifications.ts:1-84](file://frontend/src/lib/notifications.ts#L1-L84)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)

### Email Templates
Staff emails use HTML and plain-text templates rendered from the outbox context.

**Section sources**
- [staff_new_order.html:1-25](file://backend/apps/notifications/templates/emails/staff_new_order.html#L1-L25)
- [staff_new_order.txt:1-19](file://backend/apps/notifications/templates/emails/staff_new_order.txt#L1-L19)

## Dependency Analysis
Key relationships:
- Order services depend on Notification models and the durable outbox service.
- Views depend on serializers and models; they do not write payloads.
- Tasks depend on settings and common metrics/observability utilities.
- Frontend depends on API helpers and browser notification utilities.

```mermaid
graph LR
OrderSvc["orders/services/notifications.py"] --> NotifModels["notifications/models.py"]
OrderSvc --> NotifSvc["notifications/services.py"]
NotifSvc --> NotifTasks["notifications/tasks.py"]
Views["notifications/views.py"] --> NotifSerializers["notifications/serializers.py"]
Views --> NotifModels
FrontBell["frontend NotificationBell.tsx"] --> FrontLib["frontend notifications.ts"]
FrontLib --> Views
FrontBell --> BrowserNotif["frontend browser-notifications.ts"]
```

**Diagram sources**
- [notifications.py:1-316](file://backend/apps/orders/services/notifications.py#L1-L316)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [notifications.ts:1-84](file://frontend/src/lib/notifications.ts#L1-L84)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)

**Section sources**
- [notifications.py:1-316](file://backend/apps/orders/services/notifications.py#L1-L316)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [notifications.ts:1-84](file://frontend/src/lib/notifications.ts#L1-L84)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)

## Performance Considerations
- Polling interval balances responsiveness and load; 20 seconds is used by the frontend.
- Server-side indexes optimize inbox queries and outbox scheduling.
- Unique constraints and deduplication keys prevent duplicate alerts and emails.
- Lease-based processing avoids concurrent delivery of the same job.
- Exponential backoff limits repeated work during outages.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and checks:
- No bell alerts appear: verify the user has shop staff role and the order transition triggered placement detection.
- Duplicate emails: confirm deduplication keys are stable and outbox status transitions occur as expected.
- Emails not delivered: check EMAIL_NOTIFICATIONS_ENABLED, SMTP settings, and Celery worker health.
- Stale processing: ensure reconcile_email_outbox runs periodically to recover expired leases.

Configuration references:
- EMAIL_BACKEND, EMAIL_HOST, EMAIL_PORT, EMAIL_USE_TLS, EMAIL_TIMEOUT, DEFAULT_FROM_EMAIL, EMAIL_NOTIFICATIONS_ENABLED.

**Section sources**
- [settings.py:330-354](file://backend/print_service/settings.py#L330-L354)
- [tasks.py:113-138](file://backend/apps/notifications/tasks.py#L113-L138)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)

## Conclusion
The Staff Notification System provides reliable, best-effort alerts for new orders through both in-app and email channels. Its design emphasizes idempotency, durability, and non-blocking behavior so that operational workflows remain smooth even under failures.

[No sources needed since this section summarizes without analyzing specific files]