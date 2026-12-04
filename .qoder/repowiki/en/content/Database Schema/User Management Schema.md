# User Management Schema

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/accounts/models.py)
- [views.py](file://backend/apps/accounts/views.py)
- [serializers.py](file://backend/apps/accounts/serializers.py)
- [services.py](file://backend/apps/accounts/services.py)
- [0001_initial.py](file://backend/apps/accounts/migrations/0001_initial.py)
- [0002_alter_user_role.py](file://backend/apps/accounts/migrations/0002_alter_user_role.py)
- [tests.py](file://backend/apps/accounts/tests.py)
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
This document describes the user management data model for the shop administration system. It focuses on:

- The `User` model and its role-based access control with roles `CLIENT`, `APPROVER`, and `ADMIN`.
- Email verification, marketing preferences, signup tracking, and social media integration fields.
- The `BootstrapState` singleton used to serialize first-admin setup.
- The `EmailVerificationToken` model that provides secure, time-limited email validation.
- Entity relationships, constraints, indexes, cascading behavior, role hierarchy, permission inheritance, and security considerations for shop administration.

The schema is implemented in Django under the `accounts` application and integrates with registration, login, staff management, and email verification flows.

## Project Structure
The relevant implementation lives under `backend/apps/accounts`:

- `models.py` defines `User`, `BootstrapState`, and `EmailVerificationToken`.
- `serializers.py` validates input and controls which fields are readable or writable.
- `views.py` exposes REST endpoints for registration, email verification, setup, and staff management.
- `services.py` implements token generation, verification, and guest order claiming.
- Migrations capture schema evolution, including the addition of the `approver` role.

```mermaid
graph TB
subgraph "Accounts Application"
Models["models.py<br/>User, BootstrapState, EmailVerificationToken"]
Serializers["serializers.py<br/>RegisterSerializer,<br/>SetupSerializer,<br/>StaffMemberWriteSerializer"]
Views["views.py<br/>RegisterView,<br/>SetupView,<br/>AdminStaffView"]
Services["services.py<br/>send_verification_email,<br/>verify_email_token,<br/>claim_guest_orders"]
end
subgraph "External Dependencies"
Auth["Django AbstractUser"]
Orders["apps.orders.models.Order"]
Notifications["apps.notifications.services.enqueue_email"]
end
Serializers --> Models
Views --> Serializers
Views --> Models
Views --> Services
Services --> Models
Services --> Orders
Services --> Notifications
```

**Diagram sources**
- [models.py:1-118](file://backend/apps/accounts/models.py#L1-L118)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [services.py:1-117](file://backend/apps/accounts/services.py#L1-L117)

**Section sources**
- [models.py:1-118](file://backend/apps/accounts/models.py#L1-L118)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [services.py:1-117](file://backend/apps/accounts/services.py#L1-L117)

## Core Components
- `User` extends Django’s `AbstractUser` and adds shop-specific fields and role logic.
- `BootstrapState` is a singleton row ensuring only one first admin can be created.
- `EmailVerificationToken` stores hashed tokens with expiration and usage tracking.

Key responsibilities:
- Role enforcement and derived permissions.
- Email verification lifecycle.
- Marketing opt-in tracking.
- Signup attribution and campaign tracking.
- Social media handle storage.

**Section sources**
- [models.py:5-81](file://backend/apps/accounts/models.py#L5-L81)
- [models.py:83-118](file://backend/apps/accounts/models.py#L83-L118)

## Architecture Overview
The user management architecture centers around three models and their supporting serializers and services:

- Registration creates a `User` with role `CLIENT`, optional marketing opt-in, and signup attribution.
- First-run setup creates the initial `ADMIN` through a guarded endpoint backed by `BootstrapState`.
- Staff management allows an admin to create or edit `APPROVER` and `ADMIN` accounts.
- Email verification uses `EmailVerificationToken` to securely validate users and claim guest orders.

```mermaid
classDiagram
class User {
+string email
+string phone
+string facebook_handle
+string role
+boolean email_verified
+datetime email_verified_at
+boolean marketing_opt_in
+datetime marketing_opt_in_at
+string signup_source
+string signup_campaign
+json signup_utm
+is_shop_admin() bool
+is_approver() bool
+can_review_orders() bool
+is_staff_member() bool
}
class BootstrapState {
+boolean initialized
+datetime initialized_at
+User initialized_by
+get_solo() BootstrapState
}
class EmailVerificationToken {
+User user
+string token_hash
+datetime expires_at
+datetime created_at
+datetime used_at
}
User "1" o-- "*" EmailVerificationToken : "verification_tokens"
BootstrapState "1" o-- "0..1" User : "initialized_by"
```

**Diagram sources**
- [models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)

## Detailed Component Analysis

### User Model
The `User` model represents both customers and shop staff. Roles determine what actions a user can perform:

- `CLIENT`: Self-registered customer. Cannot manage staff or shop configuration.
- `APPROVER`: Can review print orders but cannot change shop configuration or manage staff.
- `ADMIN`: Full shop administration, including pricing, printer credentials, payment settings, and staff management.

Derived properties:
- `is_shop_admin`: True only for `ADMIN`.
- `is_approver`: True only for `APPROVER`.
- `can_review_orders`: True for `ADMIN` or `APPROVER`.
- `is_staff_member`: True for `ADMIN`, `APPROVER`, or Django superuser.

Field definitions:
- `email`: Unique email address used as username.
- `phone`: Optional contact number.
- `facebook_handle`: Optional social media identifier.
- `role`: One of `client`, `approver`, `admin`.
- `email_verified` and `email_verified_at`: Track email verification status and timestamp.
- `marketing_opt_in` and `marketing_opt_in_at`: Track marketing consent and when it was granted.
- `signup_source`, `signup_campaign`, `signup_utm`: Capture where the user came from and campaign attribution.

Indexes:
- Composite index on `(role, -date_joined, -id)` optimizes staff listing and recent-user queries.

Cascading behaviors:
- None directly on `User`; related objects such as `EmailVerificationToken` use explicit cascade rules.

Security considerations:
- `save()` sets `is_staff` based on role or superuser status.
- Shop ownership is decoupled from Django superuser status; demotion removes shop privileges even if `is_superuser` remains true.

```mermaid
flowchart TD
Start(["User.save()"]) --> CheckRole{"Role is ADMIN or APPROVER?"}
CheckRole --> |Yes| SetStaffTrue["Set is_staff = True"]
CheckRole --> |No| CheckSuperuser{"is_superuser?"}
CheckSuperuser --> |Yes| SetStaffTrue
CheckSuperuser --> |No| SetStaffFalse["Set is_staff = False"]
SetStaffTrue --> Save["Persist User"]
SetStaffFalse --> Save
Save --> End(["Done"])
```

**Diagram sources**
- [models.py:48-52](file://backend/apps/accounts/models.py#L48-L52)

**Section sources**
- [models.py:5-81](file://backend/apps/accounts/models.py#L5-L81)
- [serializers.py:11-54](file://backend/apps/accounts/serializers.py#L11-L54)
- [serializers.py:91-115](file://backend/apps/accounts/serializers.py#L91-L115)
- [serializers.py:148-217](file://backend/apps/accounts/serializers.py#L148-L217)

### BootstrapState Singleton
`BootstrapState` ensures only one first administrator can be created per shop instance:

- `initialized`: Boolean flag indicating whether setup has completed.
- `initialized_at`: Timestamp when setup completed.
- `initialized_by`: Reference to the first admin account created.

Singleton access:
- `get_solo()` returns the single row with primary key `1`, creating it if necessary.

Concurrency safety:
- In production (PostgreSQL), the setup view uses `select_for_update()` to lock the singleton row within an atomic transaction.
- A process-level lock serializes requests during development (SQLite).

Validation:
- Setup requires an out-of-band `SETUP_TOKEN` supplied via header or request body.
- If setup is already complete, subsequent attempts return a 403 response.

```mermaid
sequenceDiagram
participant Client as "Frontend"
participant View as "SetupView"
participant State as "BootstrapState"
participant DB as "Database"
Client->>View : GET /api/auth/setup/
View->>State : get_solo()
State->>DB : SELECT ... WHERE pk=1
DB-->>State : Row or None
State-->>View : State object
View-->>Client : needs_setup boolean
Client->>View : POST /api/auth/setup/ (setup_token, user fields)
View->>View : Validate SETUP_TOKEN
View->>DB : BEGIN TRANSACTION
View->>State : get_or_create(pk=1)
View->>DB : SELECT FOR UPDATE (PostgreSQL)
View->>DB : Create User (role=admin)
View->>State : Mark initialized, set timestamps, link user
View->>DB : COMMIT
View-->>Client : Tokens and user payload
```

**Diagram sources**
- [views.py:113-177](file://backend/apps/accounts/views.py#L113-L177)
- [models.py:83-102](file://backend/apps/accounts/models.py#L83-L102)

**Section sources**
- [models.py:83-102](file://backend/apps/accounts/models.py#L83-L102)
- [views.py:113-177](file://backend/apps/accounts/views.py#L113-L177)
- [tests.py:22-72](file://backend/apps/accounts/tests.py#L22-L72)

### EmailVerificationToken Model
`EmailVerificationToken` provides secure, time-limited email validation:

- `user`: Foreign key to `User` with `on_delete=CASCADE`.
- `token_hash`: SHA-256 hash of the raw token; stored instead of plaintext.
- `expires_at`: Expiration timestamp.
- `created_at`: Auto-set creation timestamp.
- `used_at`: Timestamp when the token was consumed; null until used.

Indexing:
- Index on `(user, used_at)` optimizes lookups for active tokens per user.

Lifecycle:
- `send_verification_email(user)` generates a random URL-safe token, hashes it, persists the record, and enqueues an email.
- `verify_email_token(raw_token)` locates the token by hash, checks expiration and reuse, marks it used, updates the user’s verification status, claims guest orders, and schedules a welcome email.

Security:
- Raw tokens are never stored; only hashes are persisted.
- Tokens are single-use and time-bound.
- Verification is wrapped in atomic transactions with row locks to prevent race conditions.

```mermaid
flowchart TD
Start(["verify_email_token(raw_token)"]) --> Hash["Compute token_hash"]
Hash --> Find["Find token by token_hash"]
Find --> Exists{"Token exists?"}
Exists --> |No| ErrorInvalid["Raise VerificationError"]
Exists --> |Yes| UsedCheck{"used_at is null?"}
UsedCheck --> |No| ErrorUsed["Raise VerificationError"]
UsedCheck --> |Yes| Expired{"expires_at > now?"}
Expired --> |No| ErrorExpired["Raise VerificationError"]
Expired --> |Yes| LockUser["Lock user row"]
LockUser --> MarkUsed["Mark token used_at"]
MarkUsed --> UpdateUser["Set email_verified and timestamp"]
UpdateUser --> ClaimOrders["Claim guest orders"]
ClaimOrders --> ScheduleWelcome["Schedule welcome email"]
ScheduleWelcome --> Return(["Return user and claimed orders"])
ErrorInvalid --> End(["Exit"])
ErrorUsed --> End
ErrorExpired --> End
```

**Diagram sources**
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [models.py:105-118](file://backend/apps/accounts/models.py#L105-L118)

**Section sources**
- [models.py:105-118](file://backend/apps/accounts/models.py#L105-L118)
- [services.py:22-49](file://backend/apps/accounts/services.py#L22-L49)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)

### Role Hierarchy and Permission Inheritance
Roles define a clear hierarchy:

- `ADMIN`: Full shop administration.
- `APPROVER`: Order review capabilities without shop configuration access.
- `CLIENT`: Customer-facing operations only.

Permission inheritance:
- `is_shop_admin` grants full administrative access.
- `can_review_orders` includes both `ADMIN` and `APPROVER`.
- `is_staff_member` includes `ADMIN`, `APPROVER`, and Django superusers.

Staff management:
- Only `ADMIN` can create or modify other staff accounts.
- Demoting or deactivating the last active admin is forbidden to prevent lockout.
- Users cannot demote or deactivate themselves.

```mermaid
stateDiagram-v2
[*] --> Client
Client --> Approver : "Promoted by Admin"
Client --> Admin : "Promoted by Admin"
Approver --> Admin : "Promoted by Admin"
Admin --> Approver : "Demoted by Admin"
Approver --> Client : "Demoted by Admin"
Admin --> Client : "Demoted by Admin"
```

**Diagram sources**
- [models.py:12-18](file://backend/apps/accounts/models.py#L12-L18)
- [models.py:54-81](file://backend/apps/accounts/models.py#L54-L81)
- [views.py:260-441](file://backend/apps/accounts/views.py#L260-L441)

**Section sources**
- [models.py:12-81](file://backend/apps/accounts/models.py#L12-L81)
- [views.py:260-441](file://backend/apps/accounts/views.py#L260-L441)

### Field Definitions and Constraints
- `email`: Unique, case-insensitive normalization enforced in serializers.
- `phone`: Optional, max length 32.
- `facebook_handle`: Optional, max length 128.
- `role`: Enumerated choices; default `client`.
- `email_verified`: Boolean; set to true after successful verification or during staff/admin setup.
- `email_verified_at`: Nullable timestamp; set when verification completes.
- `marketing_opt_in`: Boolean; optional during registration.
- `marketing_opt_in_at`: Nullable timestamp; updated when opt-in changes.
- `signup_source`: Optional string capturing source channel.
- `signup_campaign`: Optional string capturing campaign slug.
- `signup_utm`: JSON field for UTM parameters; validated to accept only keys starting with `utm_`.

Constraints:
- Unique email constraint at the database level.
- Password validation enforced for registration, setup, and staff creation/editing.
- Staff write serializer prevents duplicate emails and requires passwords for new accounts.

**Section sources**
- [models.py:20-31](file://backend/apps/accounts/models.py#L20-L31)
- [serializers.py:25-42](file://backend/apps/accounts/serializers.py#L25-L42)
- [serializers.py:174-194](file://backend/apps/accounts/serializers.py#L174-L194)

### Entity Relationships
- `User` has a one-to-many relationship with `EmailVerificationToken` via `verification_tokens`.
- `BootstrapState.initialized_by` references a single `User` with `on_delete=SET_NULL`.
- Guest order claiming links unassigned `Order` records to verified users.

Cascading behaviors:
- Deleting a `User` cascades deletion of associated `EmailVerificationToken` records.
- Deleting the first admin does not delete `BootstrapState`; the reference becomes null.

**Section sources**
- [models.py:83-118](file://backend/apps/accounts/models.py#L83-L118)
- [services.py:66-94](file://backend/apps/accounts/services.py#L66-L94)

### Security Considerations for Shop Administration
- Setup token comparison uses constant-time comparison to prevent timing attacks.
- First-admin setup is serialized using database row locks in PostgreSQL and a process lock in development.
- Passwords are validated against Django’s password policy before saving.
- Staff account changes log activity and revoke refresh tokens on sensitive updates.
- Last active admin protection prevents accidental lockout.

**Section sources**
- [views.py:138-177](file://backend/apps/accounts/views.py#L138-L177)
- [views.py:309-441](file://backend/apps/accounts/views.py#L309-L441)
- [serializers.py:36-42](file://backend/apps/accounts/serializers.py#L36-L42)
- [serializers.py:183-194](file://backend/apps/accounts/serializers.py#L183-L194)

## Dependency Analysis
The user management module depends on several internal and external components:

- Django’s `AbstractUser` provides base authentication fields.
- `apps.orders.models.Order` is referenced during guest order claiming.
- `apps.notifications.services.enqueue_email` sends verification and welcome emails asynchronously.
- `apps.activitylog.services.log_activity` records staff management actions.

```mermaid
graph TB
Accounts["accounts.models.User"]
Orders["orders.models.Order"]
Notifications["notifications.services.enqueue_email"]
Activity["activitylog.services.log_activity"]
Accounts --> Orders
Accounts --> Notifications
Accounts --> Activity
```

**Diagram sources**
- [models.py:1-3](file://backend/apps/accounts/models.py#L1-L3)
- [services.py:11-15](file://backend/apps/accounts/services.py#L11-L15)
- [views.py:16-19](file://backend/apps/accounts/views.py#L16-L19)

**Section sources**
- [models.py:1-3](file://backend/apps/accounts/models.py#L1-L3)
- [services.py:11-15](file://backend/apps/accounts/services.py#L11-L15)
- [views.py:16-19](file://backend/apps/accounts/views.py#L16-L19)

## Performance Considerations
- Composite index on `(role, -date_joined, -id)` accelerates staff listing and recent-user queries.
- Index on `(user, used_at)` speeds up verification token lookups per user.
- Atomic transactions and row locks prevent race conditions during setup and verification.
- Pagination in customer directory limits memory usage for large datasets.

Recommendations:
- Monitor query performance for staff search filters.
- Ensure database statistics are up to date for optimal index usage.
- Consider archiving old verification tokens to keep the table lean.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:

- **Setup already completed**: The endpoint returns 403 because `BootstrapState.initialized` is true or an admin already exists. Verify the setup token and check existing admin accounts.
- **Invalid verification token**: Token may be missing, already used, or expired. Request a new verification email.
- **Duplicate email**: Registration or staff creation fails due to unique email constraint. Normalize and deduplicate inputs.
- **Password validation failure**: Ensure passwords meet Django’s configured policy.
- **Last admin required**: Demoting or deactivating the final active admin is blocked. Maintain at least one active admin.

Logs:
- Staff management actions are logged with before/after snapshots and error codes for failures.

**Section sources**
- [views.py:138-177](file://backend/apps/accounts/views.py#L138-L177)
- [views.py:309-441](file://backend/apps/accounts/views.py#L309-L441)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)

## Conclusion
The user management schema provides a robust foundation for shop administration with clear role separation, secure email verification, and safe first-admin setup. The `User` model encapsulates role-based permissions, while `BootstrapState` and `EmailVerificationToken` enforce operational integrity. Proper indexing, atomic transactions, and logging ensure reliability and auditability. Administrators should maintain at least one active admin account and follow password and email validation policies to preserve system security.

[No sources needed since this section summarizes without analyzing specific files]