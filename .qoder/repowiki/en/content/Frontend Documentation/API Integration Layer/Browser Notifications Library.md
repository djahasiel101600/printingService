# Browser Notifications Library

<cite>
**Referenced Files in This Document**
- [browser-notifications.ts](file://frontend/src/lib/browser-notifications.ts)
- [NotificationBell.tsx](file://frontend/src/components/NotificationBell.tsx)
- [notifications.ts](file://frontend/src/lib/notifcations.ts)
- [sw-notifications.js](file://frontend/public/sw-notifications.js)
- [models.py](file://backend/apps/notifications/models.py)
- [views.py](file://backend/apps/notifications/views.py)
- [serializers.py](file://backend/apps/notifications/serializers.py)
- [services.py](file://backend/apps/notifications/services.py)
- [tasks.py](file://backend/apps/notifications/tasks.py)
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
This document explains the browser notifications library used by the staff dashboard to alert users about new orders. It covers how desktop alerts are raised, how the unread feed is polled and acknowledged, and how durable email delivery fits into the same notification story. The goal is to make the system understandable for both developers and non-technical readers while providing precise references to the source files that implement each behavior.

## Project Structure
The feature spans a small frontend module, a React component, a lightweight service worker, and a Django backend with models, views, serializers, and Celery tasks.

```mermaid
graph TB
subgraph "Frontend"
Bell["NotificationBell.tsx"]
Lib["browser-notifications.ts"]
Feed["notifications.ts"]
SW["sw-notifications.js"]
end
subgraph "Backend"
Views["views.py"]
Serial["serializers.py"]
Models["models.py"]
Svc["services.py"]
Tasks["tasks.py"]
end
Bell --> Feed
Bell --> Lib
Lib --> SW
Feed --> Views
Views --> Serial
Views --> Models
Svc --> Tasks
```

**Diagram sources**
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)
- [notifications.ts:1-84](file://frontend/src/lib/notifcations.ts#L1-L84)
- [sw-notifications.js:1-60](file://frontend/public/sw-notifications.js#L1-L60)
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

**Section sources**
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)
- [notifications.ts:1-84](file://frontend/src/lib/notifcations.ts#L1-L84)
- [sw-notifications.js:1-60](file://frontend/public/sw-notifications.js#L1-L60)
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

## Core Components
- Frontend notification bell component polls an unread-only feed, shows in-app toasts, and raises native desktop alerts when permitted.
- A thin browser API registers a service worker, requests permission, and displays notifications through the worker or page fallback.
- Backend endpoints expose the notification feed and mark items read.
- Durable email outbox enqueues and retries emails via Celery.

Key responsibilities:
- UI orchestration and polling: [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286), [notifications.ts:1-84](file://frontend/src/lib/notifcations.ts#L1-L84)
- Desktop alerting seam: [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)
- Service worker ownership of notifications: [sw-notifications.js:1-60](file://frontend/public/sw-notifications.js#L1-L60)
- Notification feed API: [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71), [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35), [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- Email outbox enqueue and delivery: [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84), [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

**Section sources**
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)
- [notifications.ts:1-84](file://frontend/src/lib/notifcations.ts#L1-L84)
- [sw-notifications.js:1-60](file://frontend/public/sw-notifications.js#L1-L60)
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

## Architecture Overview
The system uses polling rather than WebSockets. The bell component polls every 20 seconds for unread notifications. When new rows appear, it shows an in-app toast and, if permissions allow, a native desktop alert owned by the service worker. The backend exposes a read-only feed and a mark-as-read endpoint. Emails are queued durably and delivered asynchronously by Celery.

```mermaid
sequenceDiagram
participant UI as "NotificationBell.tsx"
participant FE as "notifications.ts"
participant API as "views.py"
participant DB as "models.py"
participant SW as "sw-notifications.js"
participant BE as "browser-notifications.ts"
UI->>FE : fetchNotificationFeed({ unreadOnly : true })
FE->>API : GET /api/notifications/?unread_only=1&limit=20
API->>DB : Query unread notifications for user
DB-->>API : Results + unread_count
API-->>FE : { results, unread_count }
FE-->>UI : Rows sorted newest-first
UI->>UI : Show toast for fresh rows
UI->>BE : showDesktopAlert(title, options)
BE->>SW : registration.showNotification(...)
SW-->>UI : Native notification shown
```

**Diagram sources**
- [NotificationBell.tsx:90-131](file://frontend/src/components/NotificationBell.tsx#L90-L131)
- [notifications.ts:42-65](file://frontend/src/lib/notifcations.ts#L42-L65)
- [views.py:31-53](file://backend/apps/notifications/views.py#L31-L53)
- [models.py:6-50](file://backend/apps/notifications/models.py#L6-L50)
- [browser-notifications.ts:92-118](file://frontend/src/lib/browser-notifications.ts#L92-L118)
- [sw-notifications.js:23-41](file://frontend/public/sw-notifications.js#L23-L41)

## Detailed Component Analysis

### Frontend Notification Bell
The bell component owns the polling loop, badge count, in-app toasts, and desktop alert enablement. It ensures each order is announced once per session and only after the first poll has primed the view.

Highlights:
- Polls every 20 seconds and on visibility change.
- Shows up to five toasts for newly arrived alerts, oldest first so the freshest ends on top.
- Marks notifications read before navigating to the order.
- Enables desktop alerts through a user gesture, registering the service worker and requesting permission.

```mermaid
flowchart TD
Start(["Mount bell"]) --> Init["Initialize state<br/>unread, feed, desktop status"]
Init --> Poll["Poll unread feed"]
Poll --> HasNew{"Any new rows?"}
HasNew --> |No| Wait["Wait for next interval"]
HasNew --> |Yes| Toast["Show in-app toast"]
Toast --> Permitted{"Permission granted?"}
Permitted --> |Yes| Desktop["Raise desktop alert via worker"]
Permitted --> |No| Skip["Skip desktop alert"]
Desktop --> Ack["Mark read and navigate"]
Skip --> Ack
Ack --> Poll
Wait --> Poll
```

**Diagram sources**
- [NotificationBell.tsx:90-131](file://frontend/src/components/NotificationBell.tsx#L90-L131)
- [NotificationBell.tsx:158-171](file://frontend/src/components/NotificationBell.tsx#L158-L171)
- [notifications.ts:38-40](file://frontend/src/lib/notifcations.ts#L38-L40)

**Section sources**
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [notifications.ts:1-84](file://frontend/src/lib/notifcations.ts#L1-L84)

### Browser Notification API
This module abstracts permission checks, service worker registration, and showing desktop alerts. It prefers the service worker path (works when the tab is hidden) and falls back to the page constructor.

Highlights:
- Guards against unsupported browsers and insecure contexts.
- Registers the worker once and reuses the promise to avoid duplicate registrations.
- Provides a push subscription seam for future closed-tab support.

```mermaid
classDiagram
class BrowserNotifications {
+notificationsSupported() boolean
+currentPermission() string
+canRegisterWorker() boolean
+ensureNotificationWorker() Promise
+requestNotificationPermission() Promise
+showDesktopAlert(title, options) Promise
+subscribeToPush(publicVapidKey) Promise
}
```

**Diagram sources**
- [browser-notifications.ts:27-137](file://frontend/src/lib/browser-notifications.ts#L27-L137)

**Section sources**
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)

### Service Worker
The worker owns the native notifications so they persist when the dashboard tab is hidden. It focuses or navigates to the deep link stored in the notification data.

Highlights:
- Activates immediately and claims clients.
- Handles click events to focus or open the target window.
- Includes a no-op push handler ready for future Web Push integration.

```mermaid
flowchart TD
Install["Install"] --> Activate["Activate and claim clients"]
Activate --> Click{"notificationclick?"}
Click --> |Yes| Focus["Focus existing client or navigate"]
Click --> |No| Idle["Idle"]
Idle --> Push{"push event?"}
Push --> |Yes| Show["Show notification from payload"]
Push --> |No| Idle
```

**Diagram sources**
- [sw-notifications.js:15-59](file://frontend/public/sw-notifications.js#L15-L59)

**Section sources**
- [sw-notifications.js:1-60](file://frontend/public/sw-notifications.js#L1-L60)

### Backend Notification Feed API
Two endpoints serve the staff dashboard:
- GET /api/notifications/: returns newest entries, optionally unread-only, with a truthful unread count.
- POST /api/notifications/read/: marks specific ids or all unread notifications as read.

Highlights:
- Scoped to the authenticated staff user.
- Limits and validates the feed size.
- Uses a single UPDATE to mark read, making repeated calls idempotent.

```mermaid
sequenceDiagram
participant FE as "notifications.ts"
participant API as "views.py"
participant SER as "serializers.py"
participant MOD as "models.py"
FE->>API : GET /api/notifications/?unread_only=1&limit=20
API->>MOD : Filter unread for request.user
MOD-->>API : Rows
API->>SER : Serialize rows
SER-->>API : Payload
API-->>FE : { results, unread_count }
FE->>API : POST /api/notifications/read/ { ids | all }
API->>SER : Validate body
SER-->>API : Validated attrs
API->>MOD : Update read_at for matching rows
MOD-->>API : updated count
API-->>FE : { updated }
```

**Diagram sources**
- [views.py:31-71](file://backend/apps/notifications/views.py#L31-L71)
- [serializers.py:7-35](file://backend/apps/notifications/serializers.py#L7-L35)
- [models.py:6-50](file://backend/apps/notifications/models.py#L6-L50)

**Section sources**
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)

### Durable Email Outbox
Emails are enqueued safely and delivered asynchronously with retry and lease handling.

Highlights:
- Enqueueing is deduplicated and safe from sensitive context leakage.
- Delivery attempts are retried with exponential backoff capped at six attempts.
- A reconciliation task recovers due deliveries and leases held by dead workers.

```mermaid
flowchart TD
Enq["enqueue_email(dedup_key, template, recipient, subject, context)"] --> Create["get_or_create EmailOutbox"]
Create --> OnCommit["On commit -> dispatch_email(outbox_id)"]
Dispatch["deliver_email(outbox_id)"] --> Claim["Claim row with lease"]
Claim --> Send{"Send email"}
Send --> |Success| MarkSent["Mark SENT, clear lease"]
Send --> |Failure| Retry{"Attempts < max?"}
Retry --> |Yes| Backoff["Set next_retry_at and PENDING"]
Retry --> |No| Fail["Mark FAILED"]
Reconcile["reconcile_email_outbox()"] --> Requeue["Requeue due rows"]
```

**Diagram sources**
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

**Section sources**
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

## Dependency Analysis
The frontend depends on the backend API for the notification feed and read operations. The bell component composes the browser notification API and the service worker. The backend models define the schema and constraints; views serialize and enforce access; services enqueue durable emails; tasks perform delivery and reconciliation.

```mermaid
graph LR
Bell["NotificationBell.tsx"] --> NotifLib["notifications.ts"]
Bell --> BrowserNotif["browser-notifications.ts"]
BrowserNotif --> SW["sw-notifications.js"]
NotifLib --> Views["views.py"]
Views --> Serial["serializers.py"]
Views --> Models["models.py"]
Services["services.py"] --> Tasks["tasks.py"]
```

**Diagram sources**
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [notifications.ts:1-84](file://frontend/src/lib/notifcations.ts#L1-L84)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)
- [sw-notifications.js:1-60](file://frontend/public/sw-notifications.js#L1-L60)
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

**Section sources**
- [NotificationBell.tsx:1-286](file://frontend/src/components/NotificationBell.tsx#L1-L286)
- [notifications.ts:1-84](file://frontend/src/lib/notifcations.ts#L1-L84)
- [browser-notifications.ts:1-137](file://frontend/src/lib/browser-notifications.ts#L1-L137)
- [sw-notifications.js:1-60](file://frontend/public/sw-notifications.js#L1-L60)
- [views.py:1-71](file://backend/apps/notifications/views.py#L1-L71)
- [serializers.py:1-35](file://backend/apps/notifications/serializers.py#L1-L35)
- [models.py:1-91](file://backend/apps/notifications/models.py#L1-L91)
- [services.py:1-84](file://backend/apps/notifications/services.py#L1-L84)
- [tasks.py:1-138](file://backend/apps/notifications/tasks.py#L1-L138)

## Performance Considerations
- Polling interval: 20 seconds balances responsiveness with server load. Hidden tabs are throttled by the browser, reducing overhead further.
- Unread-only queries: The bell polls only unread rows, minimizing payload and ensuring one-time announcements.
- Badge count: Computed over the whole inbox, not the trimmed page, keeping the badge accurate.
- Service worker: Keeps notifications alive without requiring the page to be visible.
- Email retries: Exponential backoff with a cap prevents thundering herds during outages.
- Lease-based delivery: Prevents duplicate processing across multiple workers.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and remedies:
- No desktop alerts:
  - Ensure the site is served over HTTPS or localhost.
  - Grant notification permission via the bell’s “Enable desktop alerts” action.
  - Confirm the service worker is registered and active.
- Alerts do not appear when the tab is hidden:
  - Verify the service worker is registered and the worker’s `showNotification` path is used.
- Duplicate toasts:
  - The bell tracks announced IDs per session and marks rows read server-side to prevent repeats.
- API errors break the shell:
  - Poll failures are caught silently; the bell degrades gracefully.
- Emails not sent:
  - Check the durable outbox status and Celery worker logs.
  - Use the reconciliation task to recover due or leased-out deliveries.

**Section sources**
- [browser-notifications.ts:36-67](file://frontend/src/lib/browser-notifications.ts#L36-L67)
- [browser-notifications.ts:92-118](file://frontend/src/lib/browser-notifications.ts#L92-L118)
- [NotificationBell.tsx:158-171](file://frontend/src/components/NotificationBell.tsx#L158-L171)
- [views.py:31-71](file://backend/apps/notifications/views.py#L31-L71)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

## Conclusion
The browser notifications library provides reliable, best-effort desktop alerts for new orders using a service worker and a simple polling pattern. The backend maintains durable in-app notifications and a robust email outbox with retries and reconciliation. Together, these pieces ensure staff see timely alerts even when the dashboard is minimized, while preserving correctness and resilience under failure conditions.

[No sources needed since this section summarizes without analyzing specific files]