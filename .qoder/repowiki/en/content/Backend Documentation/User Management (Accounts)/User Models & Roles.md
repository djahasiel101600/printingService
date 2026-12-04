# User Models & Roles

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/accounts/models.py)
- [serializers.py](file://backend/apps/accounts/serializers.py)
- [views.py](file://backend/apps/accounts/views.py)
- [services.py](file://backend/apps/accounts/services.py)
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
This document explains the user data model and role-based access control used by the application. It covers:
- The custom `User` model extending Django’s `AbstractUser`.
- Role definitions for Client, Approver, and Admin.
- Permission properties such as shop admin, approver, review access, and staff membership.
- The `BootstrapState` singleton that serializes first-admin setup.
- The `EmailVerificationToken` model and email verification workflow.
- Concrete examples of role checking, permission validation, and user creation flows.
- Database constraints, indexes, and performance considerations.

## Project Structure
The user and role logic lives under the accounts app:
- Data model and roles are defined in the models file.
- Serializers enforce input validation and control writable fields.
- Views expose REST endpoints for registration, login, setup, email verification, and staff management.
- Services implement token hashing, email verification, guest order claiming, and background email enqueueing.

```mermaid
graph TB
subgraph "Accounts App"
M["models.py<br/>User, BootstrapState, EmailVerificationToken"]
S["serializers.py<br/>RegisterSerializer, SetupSerializer,<br/>MeSerializer, Staff serializers"]
V["views.py<br/>RegisterView, SetupView,<br/>EmailVerificationView, AdminStaff*"]
SV["services.py<br/>send_verification_email,<br/>verify_email_token,<br/>claim_guest_orders"]
end
V --> S
V --> M
V --> SV
SV --> M
```

**Diagram sources**
- [models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)
- [serializers.py:11-249](file://backend/apps/accounts/serializers.py#L11-L249)
- [views.py:44-441](file://backend/apps/accounts/views.py#L44-L441)
- [services.py:22-117](file://backend/apps/accounts/services.py#L22-L117)

**Section sources**
- [models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)
- [serializers.py:11-249](file://backend/apps/accounts/serializers.py#L11-L249)
- [views.py:44-441](file://backend/apps/accounts/views.py#L44-L441)
- [services.py:22-117](file://backend/apps/accounts/services.py#L22-L117)

## Core Components
- Custom `User` model with role choices, metadata fields, and computed permission properties.
- `BootstrapState` singleton to serialize first-run admin setup.
- `EmailVerificationToken` for secure, single-use email verification.
- Serializers for registration, setup, profile updates, and staff management.
- Views for public registration, protected setup, email verification, and owner-only staff operations.
- Services for token hashing, verification, welcome emails, and guest order claiming.

Key responsibilities:
- Model defines roles, constraints, and derived permissions.
- Serializers validate inputs and set defaults.
- Views orchestrate request handling, authorization, and persistence.
- Services encapsulate business logic and side effects like email sending.

**Section sources**
- [models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)
- [serializers.py:11-249](file://backend/apps/accounts/serializers.py#L11-L249)
- [views.py:44-441](file://backend/apps/accounts/views.py#L44-L441)
- [services.py:22-117](file://backend/apps/accounts/services.py#L22-L117)

## Architecture Overview
The system uses a layered approach:
- API layer (views) handles HTTP requests and delegates to serializers and services.
- Business logic (services) performs atomic operations, hashing tokens, and enqueuing emails.
- Data layer (models) provides roles, constraints, and indexes.

```mermaid
sequenceDiagram
participant Client as "Client"
participant View as "SetupView"
participant Serializer as "SetupSerializer"
participant DB as "Database"
participant Service as "Email Services"
Client->>View : POST /setup with setup token
View->>View : Validate setup token
View->>Serializer : Validate payload
Serializer-->>View : Validated attrs
View->>DB : Create first admin (atomic + row lock)
DB-->>View : Persisted user
View->>Service : Issue JWT and optional refresh cookie
View-->>Client : 201 Created with tokens and user
```

**Diagram sources**
- [views.py:113-177](file://backend/apps/accounts/views.py#L113-L177)
- [serializers.py:57-88](file://backend/apps/accounts/serializers.py#L57-L88)

## Detailed Component Analysis

### User Model and Roles
The `User` model extends `AbstractUser`, sets email as the username field, and adds:
- Role choices: Client, Approver, Admin.
- Metadata fields: phone, social handle, marketing opt-in flags, signup source/campaign/UTM.
- Verification flags and timestamps.
- A composite index on role and join/id for efficient staff queries.
- Computed properties:
  - `is_shop_admin`: true only for Admin role.
  - `is_approver`: true only for Approver role.
  - `can_review_orders`: true for Admin or Approver.
  - `is_staff_member`: true for Admin, Approver, or Django superuser.
- `save()` synchronizes `is_staff` with role and superuser status.

Role semantics:
- Client: self-registered customer; no shop-side privileges.
- Approver: can work the review queue but cannot change shop configuration or manage staff.
- Admin: full shop-owner access including configuration, payments, credentials, and staff management.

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
+bool is_shop_admin()
+bool is_approver()
+bool can_review_orders()
+bool is_staff_member()
+save()
}
class BootstrapState {
+boolean initialized
+datetime initialized_at
+User initialized_by
+get_solo()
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

**Section sources**
- [models.py:5-81](file://backend/apps/accounts/models.py#L5-L81)

### BootstrapState Singleton
Purpose:
- Serialize first-admin setup so concurrent requests do not create multiple admins.
- Track initialization state, timestamp, and the user who performed setup.

Behavior:
- `get_solo()` returns or creates the singleton row with primary key 1.
- `SetupView` uses a process-level lock plus database transaction and PostgreSQL row locking to ensure exactly one successful setup.

```mermaid
flowchart TD
Start(["POST /api/setup"]) --> CheckToken["Validate X-Setup-Token"]
CheckToken --> |Invalid| Return403["Return 403 missing token"]
CheckToken --> |Valid| Lock["Acquire process lock + atomic transaction"]
Lock --> GetOrCreate["get_or_create(pk=1)"]
GetOrCreate --> RowLock{"PostgreSQL?"}
RowLock --> |Yes| SelectForUpdate["select_for_update()"]
RowLock --> |No| SkipLock["Skip DB row lock"]
SelectForUpdate --> NeedsSetup{"needs_setup(state)?"}
SkipLock --> NeedsSetup
NeedsSetup --> |No| AlreadyDone["Return 403 already completed"]
NeedsSetup --> |Yes| CreateUser["Create first admin via serializer"]
CreateUser --> MarkInit["Set initialized=true, timestamps, initialized_by"]
MarkInit --> ReturnTokens["Return JWT + user"]
```

**Diagram sources**
- [views.py:113-177](file://backend/apps/accounts/views.py#L113-L177)
- [models.py:83-102](file://backend/apps/accounts/models.py#L83-L102)

**Section sources**
- [models.py:83-102](file://backend/apps/accounts/models.py#L83-L102)
- [views.py:113-177](file://backend/apps/accounts/views.py#L113-L177)

### EmailVerificationToken and Verification Workflow
Purpose:
- Provide secure, single-use verification links.
- Store hashed tokens, expiration, and usage state.

Workflow:
- Registration sends a verification email containing a URL with a raw token.
- The backend hashes the token and stores it alongside expiration and user reference.
- Verification endpoint validates hash, checks expiry and reuse, marks token used, sets user verified, claims guest orders, and enqueues a welcome email.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Register as "RegisterView"
participant Service as "send_verification_email"
participant Token as "EmailVerificationToken"
participant Verify as "EmailVerificationView"
participant Claim as "claim_guest_orders"
Client->>Register : POST /auth/register
Register->>Service : send_verification_email(user)
Service->>Token : Create hashed token with expiry
Service-->>Register : Raw token returned
Register-->>Client : 201 Created with user
Client->>Verify : POST /verify-email with token
Verify->>Service : verify_email_token(token)
Service->>Token : select_for_update() by hash
Service->>Service : Validate expiry and reuse
Service->>Token : Mark used_at
Service->>Service : Set user email_verified
Service->>Claim : claim_guest_orders(user)
Claim-->>Service : claimed tracking IDs
Service-->>Verify : user + claimed
Verify-->>Client : Verified response
```

**Diagram sources**
- [services.py:26-49](file://backend/apps/accounts/services.py#L26-L49)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [views.py:44-87](file://backend/apps/accounts/views.py#L44-L87)

**Section sources**
- [models.py:105-118](file://backend/apps/accounts/models.py#L105-L118)
- [services.py:22-117](file://backend/apps/accounts/services.py#L22-L117)
- [views.py:44-87](file://backend/apps/accounts/views.py#L44-L87)

### Role Checking and Permission Validation
Permission checks are implemented as model properties and enforced at view boundaries:
- `is_shop_admin`: restricts owner-only endpoints.
- `is_approver`: indicates approval queue access.
- `can_review_orders`: allows working the review queue.
- `is_staff_member`: distinguishes shop-side accounts from clients.

Examples:
- Owner-only endpoints use an additional permission class (`IsShopAdmin`) to guard admin and staff views.
- Staff management endpoints filter users by role and prevent removing the last active admin.
- Profile endpoints expose read-only role-derived fields through `MeSerializer`.

```mermaid
flowchart TD
Request["Incoming Request"] --> Auth["Authenticated?"]
Auth --> |No| Deny["401 Unauthorized"]
Auth --> |Yes| RoleCheck{"Owner-only endpoint?"}
RoleCheck --> |Yes| ShopAdmin{"user.is_shop_admin?"}
ShopAdmin --> |No| Deny
ShopAdmin --> |Yes| Proceed["Proceed"]
RoleCheck --> |No| ReviewCheck{"Review queue endpoint?"}
ReviewCheck --> |Yes| CanReview{"user.can_review_orders?"}
CanReview --> |No| Deny
CanReview --> |Yes| Proceed
ReviewCheck --> |No| Proceed
```

**Diagram sources**
- [models.py:54-81](file://backend/apps/accounts/models.py#L54-L81)
- [views.py:211-441](file://backend/apps/accounts/views.py#L211-L441)

**Section sources**
- [models.py:54-81](file://backend/apps/accounts/models.py#L54-L81)
- [views.py:211-441](file://backend/apps/accounts/views.py#L211-L441)

### User Creation Flows
Two distinct creation paths exist:
- Public registration:
  - Validates email uniqueness and password strength.
  - Creates a Client with default role.
  - Sends verification email.
- First-admin setup:
  - Requires out-of-band setup token.
  - Creates an Admin, sets staff, verifies email, and marks bootstrap complete.

```mermaid
flowchart TD
RegStart["POST /auth/register"] --> ValidateReg["Validate email, password, UTM"]
ValidateReg --> CreateClient["Create User(role=CLIENT)"]
CreateClient --> SendVerify["send_verification_email(user)"]
SendVerify --> RegEnd["Return 201 Created"]
SetupStart["POST /api/setup"] --> ValidateSetup["Validate setup token"]
ValidateSetup --> ValidatePayload["Validate admin payload"]
ValidatePayload --> CreateAdmin["Create User(role=ADMIN), is_staff=True, email_verified=True"]
CreateAdmin --> MarkBootstrap["Mark BootstrapState.initialized"]
MarkBootstrap --> SetupEnd["Return 201 Created with tokens"]
```

**Diagram sources**
- [serializers.py:11-54](file://backend/apps/accounts/serializers.py#L11-L54)
- [serializers.py:57-88](file://backend/apps/accounts/serializers.py#L57-L88)
- [views.py:44-70](file://backend/apps/accounts/views.py#L44-L70)
- [views.py:113-177](file://backend/apps/accounts/views.py#L113-L177)

**Section sources**
- [serializers.py:11-88](file://backend/apps/accounts/serializers.py#L11-L88)
- [views.py:44-177](file://backend/apps/accounts/views.py#L44-L177)

## Dependency Analysis
- Views depend on serializers for validation and serialization.
- Views depend on services for email verification and guest order claiming.
- Services depend on models for token and user persistence.
- Serializers depend on Django’s password validators and the custom User model.

```mermaid
graph LR
V["views.py"] --> S["serializers.py"]
V --> SV["services.py"]
SV --> M["models.py"]
S --> M
```

**Diagram sources**
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [services.py:1-117](file://backend/apps/accounts/services.py#L1-L117)
- [models.py:1-118](file://backend/apps/accounts/models.py#L1-L118)

**Section sources**
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [services.py:1-117](file://backend/apps/accounts/services.py#L1-L117)
- [models.py:1-118](file://backend/apps/accounts/models.py#L1-L118)

## Performance Considerations
- Composite index on `(role, -date_joined, -id)` supports efficient staff listing and pagination.
- `EmailVerificationToken` has an index on `(user, used_at)` to speed up per-user token lookups and cleanup.
- Verification and setup operations use `select_for_update()` and atomic transactions to avoid race conditions and ensure consistency.
- Pagination parameters are bounded to prevent excessive page sizes.
- Email sending is enqueued asynchronously to keep request latency low.

Recommendations:
- Keep the composite index when adding new staff queries involving role and date ordering.
- Monitor token table growth and consider periodic cleanup of expired or used tokens.
- Ensure database connection pooling and appropriate timeouts for high-concurrency setup and verification endpoints.

**Section sources**
- [models.py:35-43](file://backend/apps/accounts/models.py#L35-L43)
- [models.py:112-114](file://backend/apps/accounts/models.py#L112-L114)
- [views.py:230-257](file://backend/apps/accounts/views.py#L230-L257)
- [services.py:30-36](file://backend/apps/accounts/services.py#L30-L36)
- [services.py:101-116](file://backend/apps/accounts/services.py#L101-L116)

## Troubleshooting Guide
Common issues and resolutions:
- Invalid or reused verification link:
  - Cause: Token not found, already used, or expired.
  - Resolution: Request a new verification email; ensure frontend passes the raw token correctly.
- Missing setup token:
  - Cause: Header or payload token absent or mismatched.
  - Resolution: Provide the configured setup token in `X-Setup-Token` header or payload field.
- Cannot remove last admin:
  - Cause: Prevents shop lockout.
  - Resolution: Promote another account to Admin before deactivating or demoting the last one.
- Self-change forbidden:
  - Cause: Users cannot demote or deactivate themselves.
  - Resolution: Use another admin account to perform changes.

Operational tips:
- Log activity around staff changes to audit role transitions and deactivations.
- Revoke refresh tokens on password changes or role changes to invalidate sessions.

**Section sources**
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [views.py:138-177](file://backend/apps/accounts/views.py#L138-L177)
- [views.py:328-441](file://backend/apps/accounts/views.py#L328-L441)

## Conclusion
The user model and role system provide clear separation between Clients, Approvers, and Admins, with explicit permission properties and guarded endpoints. The BootstrapState singleton ensures safe first-admin setup, while EmailVerificationToken secures the verification flow. Indexes and atomic operations support reliable, performant behavior under concurrency. Follow the troubleshooting guidance to resolve common issues and maintain secure, auditable user management.