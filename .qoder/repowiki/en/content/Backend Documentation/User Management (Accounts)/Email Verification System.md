# Email Verification System

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/accounts/models.py)
- [services.py](file://backend/apps/accounts/services.py)
- [views.py](file://backend/apps/accounts/views.py)
- [verify_email.html](file://backend/apps/accounts/templates/emails/verify_email.html)
- [models.py](file://backend/apps/notifications/models.py)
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
This document explains the email verification system used by the application. It covers token generation, storage and hashing, email template rendering, verification URL construction, status tracking, expiration handling, and security measures. It also provides practical examples for sending verification emails, handling verification callbacks, and managing token states, along with guidance on email delivery configuration, template customization, and troubleshooting common issues.

## Project Structure
The email verification feature spans two Django applications:
- accounts: user model, verification token model, token lifecycle services, and API views for registration, verification, and resending.
- notifications: durable outbox model, enqueueing service, and Celery-based delivery tasks.

```mermaid
graph TB
subgraph "accounts"
A_models["User + EmailVerificationToken"]
A_services["send_verification_email()<br/>verify_email_token()"]
A_views["RegisterView<br/>EmailVerificationView<br/>ResendVerificationView"]
A_template["emails/verify_email.html"]
end
subgraph "notifications"
N_models["EmailOutbox"]
N_services["enqueue_email()<br/>dispatch_email()"]
N_tasks["deliver_email()<br/>reconcile_email_outbox()"]
end
A_views --> A_services
A_services --> A_models
A_services --> N_services
N_services --> N_models
N_services --> N_tasks
A_services --> A_template
```

**Diagram sources**
- [models.py:105-118](file://backend/apps/accounts/models.py#L105-L118)
- [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [views.py:44-98](file://backend/apps/accounts/views.py#L44-L98)
- [verify_email.html](file://backend/apps/accounts/templates/emails/verify_email.html)
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

**Section sources**
- [models.py:1-118](file://backend/apps/accounts/models.py#L1-L118)
- [services.py:1-117](file://backend/apps/accounts/services.py#L1-L117)
- [views.py:44-98](file://backend/apps/accounts/views.py#L44-L98)
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

## Core Components
- User model fields track verification state:
  - email_verified (boolean)
  - email_verified_at (datetime)
- EmailVerificationToken model stores hashed tokens, expiry, creation time, and usage timestamp.
- Services implement secure token generation, hashing, URL construction, and verification logic.
- Views expose endpoints for registration, verification, and resending.
- Notifications app provides a durable outbox and Celery-based delivery pipeline.

Key responsibilities:
- Token generation and persistence: create a random token, hash it, persist with expiry, and invalidate previous unused tokens.
- Email composition: build a verification URL using FRONTEND_URL and render an HTML template.
- Delivery: enqueue into the durable outbox; Celery worker renders templates and sends via SMTP.
- Verification: validate token existence, non-use, and expiry; mark user verified; claim guest orders; send welcome email after commit.

**Section sources**
- [models.py:24-25](file://backend/apps/accounts/models.py#L24-L25)
- [models.py:105-118](file://backend/apps/accounts/models.py#L105-L118)
- [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [views.py:44-98](file://backend/apps/accounts/views.py#L44-L98)
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

## Architecture Overview
The verification flow is split between request-time operations and background delivery.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Register as "RegisterView"
participant Svc as "send_verification_email()"
participant Outbox as "EmailOutbox"
participant Worker as "deliver_email()"
participant Mail as "SMTP"
Client->>Register : POST /register
Register->>Svc : send_verification_email(user)
Svc->>Svc : generate raw token + hash
Svc->>Outbox : enqueue_email(dedup_key, template, recipient, subject, context)
Note over Svc,Outbox : Context includes verify_url and expires_hours
Outbox-->>Worker : dispatch_email(outbox_id)
Worker->>Mail : send(HTML + TXT)
Mail-->>Worker : success/failure
Worker-->>Outbox : update status SENT/FAILED
```

**Diagram sources**
- [views.py:44-70](file://backend/apps/accounts/views.py#L44-L70)
- [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

## Detailed Component Analysis

### Token Generation and Storage
- A cryptographically secure URL-safe token is generated per call.
- The token is hashed before storage to avoid storing secrets in the database.
- Expiry is computed from a configurable setting; default lifetime is one day.
- Previous unused tokens for the same user are marked used when a new token is created.

Security considerations:
- Only the hash is stored; the raw token exists only in memory and in the email link.
- Hashing uses SHA-256; uniqueness is enforced at the database level.
- Indexes optimize lookups by user and usage status.

Practical example paths:
- Generate and store token: [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49)
- Model definition: [models.py:105-118](file://backend/apps/accounts/models.py#L105-L118)

**Section sources**
- [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49)
- [models.py:105-118](file://backend/apps/accounts/models.py#L105-L118)

### Email Template Rendering and Verification URL Construction
- The verification URL is built by appending the raw token to FRONTEND_URL under a verify-email path.
- The email template receives first_name, verify_url, and expires_hours.
- The HTML template contains a button linking to verify_url.

Template customization:
- Edit the HTML template to change messaging or styling.
- Add additional context variables in the service call if needed.

Example paths:
- URL construction and context: [services.py:37-48](file://backend/apps/accounts/services.py#L37-L48)
- Template file: [verify_email.html](file://backend/apps/accounts/templates/emails/verify_email.html)

**Section sources**
- [services.py:37-48](file://backend/apps/accounts/services.py#L37-L48)
- [verify_email.html](file://backend/apps/accounts/templates/emails/verify_email.html)

### Verification Callback Handling
- The verification endpoint accepts a token, validates it, marks the user verified, claims any matching guest orders, and schedules a welcome email after transaction commit.
- Errors return a structured response with a code for client handling.

Flow highlights:
- Lookup token by hash; reject if missing, already used, or expired.
- Mark token used atomically.
- Update user verification flags and timestamps.
- Claim guest orders tied to the verified email.
- Send welcome email asynchronously after commit.

Example paths:
- Endpoint: [views.py:73-87](file://backend/apps/accounts/views.py#L73-L87)
- Verification logic: [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)

```mermaid
flowchart TD
Start(["POST /verify-email"]) --> Validate["Validate token presence"]
Validate --> Exists{"Token exists?"}
Exists -- No --> ErrInvalid["Return invalid_verification error"]
Exists -- Yes --> Used{"Already used?"}
Used -- Yes --> ErrUsed["Return invalid_verification error"]
Used -- No --> Expired{"Expired?"}
Expired -- Yes --> ErrExpired["Return expired error"]
Expired -- No --> UseToken["Mark token used"]
UseToken --> VerifyUser["Set email_verified and timestamp"]
VerifyUser --> ClaimOrders["Claim guest orders"]
ClaimOrders --> Welcome["Schedule welcome email"]
Welcome --> Done(["Return verified response"])
```

**Diagram sources**
- [views.py:73-87](file://backend/apps/accounts/views.py#L73-L87)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)

**Section sources**
- [views.py:73-87](file://backend/apps/accounts/views.py#L73-L87)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)

### Status Tracking and Durable Outbox
- Every email is persisted in EmailOutbox with deduplication key, template, recipient, subject, context, status, attempts, retry schedule, lease metadata, and timestamps.
- Enqueueing returns immediately; delivery is handled by Celery workers.
- Delivery task claims rows with a lease, retries with exponential backoff up to a maximum, and reconciles due or orphaned leases.

Status transitions:
- PENDING -> PROCESSING (lease acquired)
- PROCESSING -> SENT (success)
- PROCESSING -> PENDING (retry) or FAILED (terminal)
- Reconciliation requeues due items and recovers expired leases.

Example paths:
- Outbox model: [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)
- Enqueueing: [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- Delivery task: [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

```mermaid
stateDiagram-v2
[*] --> Pending
Pending --> Processing : "lease acquired"
Processing --> Sent : "sent successfully"
Processing --> Pending : "retry (non-terminal)"
Processing --> Failed : "max attempts reached"
Pending --> Processing : "reconciled"
```

**Diagram sources**
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

**Section sources**
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

### Practical Examples

- Sending a verification email after registration:
  - Call the registration view; it creates the user and enqueues the verification email.
  - Path: [views.py:44-70](file://backend/apps/accounts/views.py#L44-L70), [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49)

- Resending a verification email:
  - Authenticated users can request a resend; duplicates are prevented by deduplication keys.
  - Path: [views.py:90-98](file://backend/apps/accounts/views.py#L90-L98), [services.py:51-66](file://backend/apps/notifications/services.py#L51-L66)

- Handling verification callback:
  - POST a token to the verification endpoint; handle errors and redirect based on response.
  - Path: [views.py:73-87](file://backend/apps/accounts/views.py#L73-L87), [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)

- Managing token states:
  - Tokens are hashed and stored with expiry; verification marks them used and updates user state.
  - Path: [models.py:105-118](file://backend/apps/accounts/models.py#L105-L118), [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49), [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)

## Dependency Analysis
- Registration and verification views depend on account services for token lifecycle and user state changes.
- Account services depend on the notifications service for durable email enqueueing.
- Notification services depend on the outbox model and Celery tasks for delivery.
- Templates are rendered by the delivery task using the template name provided during enqueue.

```mermaid
graph LR
V_Register["RegisterView"] --> S_Send["send_verification_email()"]
V_Verify["EmailVerificationView"] --> S_Verify["verify_email_token()"]
S_Send --> N_Enq["enqueue_email()"]
S_Verify --> N_Enq
N_Enq --> M_Outbox["EmailOutbox"]
N_Enq --> T_Deliver["deliver_email()"]
T_Deliver --> M_Outbox
```

**Diagram sources**
- [views.py:44-98](file://backend/apps/accounts/views.py#L44-L98)
- [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

**Section sources**
- [views.py:44-98](file://backend/apps/accounts/views.py#L44-L98)
- [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [models.py:5-40](file://backend/apps/notifications/models.py#L5-L40)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

## Performance Considerations
- Token lookup uses indexed fields for fast validation and prevents concurrent misuse via select_for_update.
- Deduplication keys prevent duplicate emails for the same logical operation.
- Background delivery decouples SMTP latency from request processing.
- Retry policy uses exponential backoff capped at a maximum delay; reconciliation ensures recovery from worker failures.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid or expired verification links:
  - Ensure the token was not previously used and is within the configured lifetime.
  - Paths: [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- Email not received:
  - Check EMAIL_NOTIFICATIONS_ENABLED and SMTP settings.
  - Inspect EmailOutbox status and last_error_code.
  - Paths: [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84), [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)
- Duplicate emails:
  - Confirm deduplication keys are unique per logical action.
  - Path: [services.py:51-66](file://backend/apps/notifications/services.py#L51-L66)
- Template rendering errors:
  - Verify both .html and .txt templates exist for the template name.
  - Path: [tasks.py:52-62](file://backend/apps/notifications/tasks.py#L52-L62)
- Lease lost or stuck processing:
  - Reconciliation will recover expired leases and requeue due items.
  - Path: [tasks.py:113-138](file://backend/apps/notifications/tasks.py#L113-L138)

**Section sources**
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [services.py:51-84](file://backend/apps/notifications/services.py#L51-L84)
- [tasks.py:24-138](file://backend/apps/notifications/tasks.py#L24-L138)

## Conclusion
The email verification system combines secure token handling, robust email delivery, and clear status tracking. Tokens are hashed and short-lived; verification updates user state and triggers follow-up actions. The durable outbox and Celery pipeline ensure reliable delivery even under failures. By configuring environment variables, customizing templates, and monitoring outbox status, teams can maintain a secure and resilient verification experience.

[No sources needed since this section summarizes without analyzing specific files]