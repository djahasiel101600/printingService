# User Management (Accounts)

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/accounts/models.py)
- [serializers.py](file://backend/apps/accounts/serializers.py)
- [views.py](file://backend/apps/accounts/views.py)
- [token_views.py](file://backend/apps/accounts/token_views.py)
- [services.py](file://backend/apps/accounts/services.py)
- [urls.py](file://backend/apps/accounts/urls.py)
- [requirements.txt](file://backend/requirements.txt)
- [ProtectedRoute.tsx](file://frontend/src/components/ProtectedRoute.tsx)
- [MyOrdersPage.tsx](file://frontend/src/pages/MyOrdersPage.tsx)
- [Order model](file://backend/apps/orders/models.py)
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
This document explains the user management system for the printing service backend. It covers the custom user model, JWT authentication, role-based permissions, email verification, guest order claiming, token and session management, password policies, and integration points with other applications. The goal is to make the system understandable for beginners while providing enough technical depth for experienced developers.

## Project Structure
The accounts application is a Django app under `backend/apps/accounts`. Its main responsibilities are:
- Custom user model with roles and email verification state
- Registration, login, profile access, password change, and setup endpoints
- JWT token issuance, refresh, cookie handling, CSRF support, and logout
- Email verification token lifecycle and guest order claiming
- Owner-only staff management and customer directory endpoints

```mermaid
graph TB
subgraph "Frontend"
FE["Browser App"]
ProtectedRoute["ProtectedRoute.tsx"]
MyOrders["MyOrdersPage.tsx"]
end
subgraph "Backend Accounts App"
Views["views.py<br/>Register, Login, Me, Setup,<br/>Email Verification, Staff, Customers"]
TokenViews["token_views.py<br/>Bearer/Cookie JWT, Refresh,<br/>CSRF, Logout"]
Serializers["serializers.py<br/>User & Token Serializers"]
Models["models.py<br/>User, BootstrapState,<br/>EmailVerificationToken"]
Services["services.py<br/>Email Verification,<br/>Guest Claim, Welcome Email"]
end
subgraph "Other Apps"
OrdersModel["orders.models.Order"]
PricingPerm["pricing.views.IsShopAdmin"]
ActivityLog["activitylog.services.log_activity"]
Notifications["notifications.services.enqueue_email"]
end
FE --> Views
FE --> TokenViews
ProtectedRoute --> Views
MyOrders --> Views
Views --> Serializers
Views --> Models
Views --> Services
TokenViews --> Serializers
TokenViews --> Models
Services --> Models
Services --> OrdersModel
Services --> Notifications
Views --> PricingPerm
Views --> ActivityLog
```

**Diagram sources**
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [token_views.py:1-239](file://backend/apps/accounts/token_views.py#L1-L239)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [models.py:1-118](file://backend/apps/accounts/models.py#L1-L118)
- [services.py:1-117](file://backend/apps/accounts/services.py#L1-L117)
- [Order model:27-200](file://backend/apps/orders/models.py#L27-L200)
- [ProtectedRoute.tsx:1-27](file://frontend/src/components/ProtectedRoute.tsx#L1-L27)
- [MyOrdersPage.tsx:33-78](file://frontend/src/pages/MyOrdersPage.tsx#L33-L78)

**Section sources**
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [token_views.py:1-239](file://backend/apps/accounts/token_views.py#L1-L239)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [models.py:1-118](file://backend/apps/accounts/models.py#L1-L118)
- [services.py:1-117](file://backend/apps/accounts/services.py#L1-L117)
- [urls.py:1-24](file://backend/apps/accounts/urls.py#L1-L24)
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)
- [ProtectedRoute.tsx:1-27](file://frontend/src/components/ProtectedRoute.tsx#L1-L27)
- [MyOrdersPage.tsx:33-78](file://frontend/src/pages/MyOrdersPage.tsx#L33-L78)
- [Order model:27-200](file://backend/apps/orders/models.py#L27-L200)

## Core Components
- Custom User model with roles, email verification flags, marketing opt-in fields, and indexes.
- Serializers for registration, setup, profile, staff creation/editing, password change, and JWT payload extension.
- Views for public and authenticated flows: register, login, me, password change, email verification, resend verification, claim guest orders, setup, admin customers, and staff management.
- Token views for Bearer and Cookie-based JWT flows, refresh, CSRF token retrieval, and logout.
- Services for email verification token generation, hashing, expiration checks, welcome email, and guest order claiming.

Key implementation highlights:
- Role-based properties on the User model: `is_shop_admin`, `is_approver`, `can_review_orders`, `is_staff_member`.
- Password validation through Django’s built-in validators applied during registration and staff creation.
- JWT tokens include the user role; refresh tokens can be blacklisted on security-sensitive changes.
- Email verification uses hashed tokens stored in a dedicated table with expiration and usage tracking.
- Guest orders can be claimed by verified users when their contact matches the order snapshot.

**Section sources**
- [models.py:5-81](file://backend/apps/accounts/models.py#L5-L81)
- [serializers.py:11-249](file://backend/apps/accounts/serializers.py#L11-L249)
- [views.py:44-441](file://backend/apps/accounts/views.py#L44-L441)
- [token_views.py:23-239](file://backend/apps/accounts/token_views.py#L23-L239)
- [services.py:18-117](file://backend/apps/accounts/services.py#L18-L117)

## Architecture Overview
The authentication architecture supports both Bearer and Cookie sessions:
- Bearer flow returns access and refresh tokens in JSON responses.
- Cookie flow sets an HttpOnly refresh cookie, validates trusted origins, and provides CSRF tokens for browser requests.
- Refresh endpoint accepts either a cookie or explicit refresh token, depending on the client.
- Logout blacklists the refresh token and clears the cookie.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Auth as "CookieTokenObtainView"
participant JWT as "JWT Authentication"
participant Store as "Outstanding/Blacklist"
participant Resp as "Response"
Client->>Auth : POST /auth/login (email/password)
Auth->>JWT : Validate credentials
JWT-->>Auth : Access + Refresh tokens
Auth->>Store : Record outstanding refresh token
Auth->>Resp : Set refresh cookie + X-CSRFToken
Resp-->>Client : 200 OK with user data
```

**Diagram sources**
- [token_views.py:139-152](file://backend/apps/accounts/token_views.py#L139-L152)
- [token_views.py:102-116](file://backend/apps/accounts/token_views.py#L102-L116)

## Detailed Component Analysis

### Custom User Model and Roles
The custom user extends Django’s AbstractUser and adds:
- Unique email as username field
- Phone, Facebook handle
- Role choices: client, approver, admin
- Email verification flags and timestamps
- Marketing opt-in fields and signup attribution
- Indexes for efficient queries by role and date

Role-related behavior:
- `save()` synchronizes `is_staff` based on role or superuser status.
- Properties expose shop-admin, approver, review capability, and staff membership.

```mermaid
classDiagram
class User {
+string email
+string phone
+string facebook_handle
+string role
+bool email_verified
+datetime email_verified_at
+bool marketing_opt_in
+datetime marketing_opt_in_at
+string signup_source
+string signup_campaign
+dict signup_utm
+is_shop_admin() bool
+is_approver() bool
+can_review_orders() bool
+is_staff_member() bool
}
class BootstrapState {
+bool initialized
+datetime initialized_at
+User initialized_by
}
class EmailVerificationToken {
+User user
+string token_hash
+datetime expires_at
+datetime created_at
+datetime used_at
}
User "1" o-- "*" EmailVerificationToken : "verification_tokens"
```

**Diagram sources**
- [models.py:5-118](file://backend/apps/accounts/models.py#L5-L118)

**Section sources**
- [models.py:5-81](file://backend/apps/accounts/models.py#L5-L81)

### Registration Flow
Registration creates a client account, normalizes email, validates password using Django’s validators, sets default role, records marketing opt-in and attribution, and sends a verification email.

```mermaid
flowchart TD
Start(["POST /api/auth/register"]) --> Validate["Validate input<br/>email uniqueness, password policy"]
Validate --> Create["Create User with role=client"]
Create --> Promotion{"Promotion identifier?"}
Promotion --> |Yes| Record["Record signup event"]
Promotion --> |No| Skip["Skip promotion"]
Record --> SendVerify["Send verification email"]
Skip --> SendVerify
SendVerify --> ReturnMe["Return MeSerializer(user)"]
```

**Diagram sources**
- [views.py:44-70](file://backend/apps/accounts/views.py#L44-L70)
- [serializers.py:11-54](file://backend/apps/accounts/serializers.py#L11-L54)
- [services.py:26-49](file://backend/apps/accounts/services.py#L26-L49)

**Section sources**
- [views.py:44-70](file://backend/apps/accounts/views.py#L44-L70)
- [serializers.py:11-54](file://backend/apps/accounts/serializers.py#L11-L54)
- [services.py:26-49](file://backend/apps/accounts/services.py#L26-L49)

### Login and JWT Token Issuance
Login uses an email/password serializer that extends SimpleJWT’s base serializer. On success:
- Access and refresh tokens are returned.
- For cookie clients, the refresh token is set as an HttpOnly cookie.
- A CSRF token is provided for subsequent browser requests.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Login as "LoginView / CookieTokenObtainView"
participant Serializer as "EmailTokenObtainPairSerializer"
participant JWT as "SimpleJWT"
participant Cookie as "Cookie Helpers"
Client->>Login : POST /api/auth/login (email/password)
Login->>Serializer : validate(attrs)
Serializer->>JWT : get_token(user)
JWT-->>Serializer : access + refresh
Serializer-->>Login : user payload
alt Browser client
Login->>Cookie : set_refresh_cookie(response)
Login->>Cookie : X-CSRFToken = get_token(request)
else API client
Login-->>Client : JSON {access, refresh, user}
end
```

**Diagram sources**
- [views.py:194-196](file://backend/apps/accounts/views.py#L194-L196)
- [serializers.py:234-249](file://backend/apps/accounts/serializers.py#L234-L249)
- [token_views.py:139-152](file://backend/apps/accounts/token_views.py#L139-L152)

**Section sources**
- [views.py:194-196](file://backend/apps/accounts/views.py#L194-L196)
- [serializers.py:234-249](file://backend/apps/accounts/serializers.py#L234-L249)
- [token_views.py:139-152](file://backend/apps/accounts/token_views.py#L139-L152)

### Email Verification and Guest Order Claiming
Email verification:
- Generates a URL-safe token, hashes it, stores expiration, and enqueues an email.
- Verifying claims the token, marks the user verified, and attempts to claim matching guest orders.
- After commit, a welcome email is sent.

Guest order claiming:
- Requires verified email.
- Matches orders where user is null, not deleted, contact method is email, and value equals user email.
- Optionally filters by tracking ID.
- Locks rows, updates order.user, logs activity, and returns claimed IDs.

```mermaid
flowchart TD
VerifyStart(["POST /api/auth/verify-email"]) --> Hash["Hash raw token"]
Hash --> Lookup["Find unused, unexpired token"]
Lookup --> Valid{"Valid?"}
Valid --> |No| Error["Return invalid/expired error"]
Valid --> |Yes| MarkUsed["Mark token used"]
MarkUsed --> SetVerified["Set user.email_verified"]
SetVerified --> Claim["claim_guest_orders(user)"]
Claim --> Commit["transaction.on_commit -> send_welcome_email"]
Commit --> Success["Return verified user + claimed orders"]
```

**Diagram sources**
- [services.py:26-49](file://backend/apps/accounts/services.py#L26-L49)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [views.py:73-87](file://backend/apps/accounts/views.py#L73-L87)

**Section sources**
- [services.py:26-49](file://backend/apps/accounts/services.py#L26-L49)
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [views.py:73-87](file://backend/apps/accounts/views.py#L73-L87)

### Resend Verification and Claim Guest Orders
- Resend verification requires authentication and only works if the email is not yet verified.
- Claim guest orders requires authentication and verified email; returns claimed order IDs.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Resend as "ResendVerificationView"
participant Claim as "ClaimGuestOrdersView"
participant Service as "services.send_verification_email / claim_guest_orders"
Client->>Resend : POST /api/auth/resend-verification
Resend->>Service : send_verification_email(user)
Service-->>Resend : queued
Resend-->>Client : 200 OK
Client->>Claim : POST /api/auth/claim-guest-orders (tracking_id?)
Claim->>Service : claim_guest_orders(user, tracking_id)
Service-->>Claim : claimed list
Claim-->>Client : 200 OK with count
```

**Diagram sources**
- [views.py:90-110](file://backend/apps/accounts/views.py#L90-L110)
- [services.py:66-94](file://backend/apps/accounts/services.py#L66-L94)

**Section sources**
- [views.py:90-110](file://backend/apps/accounts/views.py#L90-L110)
- [services.py:66-94](file://backend/apps/accounts/services.py#L66-L94)

### One-Time Shop Setup
Setup creates the first admin account:
- GET reports whether setup is needed.
- POST requires an out-of-band setup token via header or body.
- Uses a process lock and database transaction; PostgreSQL row lock ensures serializability.
- Returns JWT tokens and sets refresh cookie for browser clients.

```mermaid
flowchart TD
SetupGet(["GET /api/auth/setup"]) --> Check["Check BootstrapState + admin exists"]
Check --> Response["needs_setup + setup_token_required"]
SetupPost(["POST /api/auth/setup"]) --> TokenCheck{"X-Setup-Token valid?"}
TokenCheck --> |No| Forbidden["403 setup_token_required"]
TokenCheck --> |Yes| Serialize["Validate SetupSerializer"]
Serialize --> Lock["Process lock + atomic transaction"]
Lock --> Create["Create admin user"]
Create --> State["Mark BootstrapState initialized"]
State --> Tokens["Issue access + refresh"]
Tokens --> Cookie["maybe_set_refresh_cookie"]
Cookie --> Done["201 Created"]
```

**Diagram sources**
- [views.py:113-177](file://backend/apps/accounts/views.py#L113-L177)
- [serializers.py:57-88](file://backend/apps/accounts/serializers.py#L57-L88)
- [token_views.py:91-100](file://backend/apps/accounts/token_views.py#L91-L100)

**Section sources**
- [views.py:113-177](file://backend/apps/accounts/views.py#L113-L177)
- [serializers.py:57-88](file://backend/apps/accounts/serializers.py#L57-L88)
- [token_views.py:91-100](file://backend/apps/accounts/token_views.py#L91-L100)

### Profile Access and Password Change
- Me view returns current user profile and allows partial updates.
- Password change validates current password, applies new password policy, and revokes all refresh tokens for the user.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Me as "MeView"
participant Pass as "PasswordChangeView"
participant Tokens as "revoke_user_refresh_tokens"
Client->>Me : GET /api/auth/me
Me-->>Client : user profile
Client->>Pass : POST /api/auth/password-change
Pass->>Pass : validate current + new password
Pass->>Tokens : revoke all refresh tokens
Pass-->>Client : 200 OK
```

**Diagram sources**
- [views.py:180-208](file://backend/apps/accounts/views.py#L180-L208)
- [serializers.py:220-232](file://backend/apps/accounts/serializers.py#L220-L232)
- [token_views.py:102-116](file://backend/apps/accounts/token_views.py#L102-L116)

**Section sources**
- [views.py:180-208](file://backend/apps/accounts/views.py#L180-L208)
- [serializers.py:220-232](file://backend/apps/accounts/serializers.py#L220-L232)
- [token_views.py:102-116](file://backend/apps/accounts/token_views.py#L102-L116)

### Admin Customer Directory
Owner-only endpoint lists registered clients:
- Supports search across email, name, phone, Facebook handle.
- Optional pagination with computed order_count and last_order_at.
- Legacy typeahead response without page parameter.

```mermaid
flowchart TD
AdminCustomers(["GET /api/admin/customers"]) --> Search{"search param?"}
Search --> |Yes| Filter["Filter by email/name/phone/facebook"]
Search --> |No| Base["Base queryset"]
Filter --> Page{"page param?"}
Base --> Page
Page --> |Yes| Paginate["Annotate counts + paginate"]
Page --> |No| Typeahead["Typeahead response"]
Paginate --> Return["Paginated JSON"]
Typeahead --> Return
```

**Diagram sources**
- [views.py:211-257](file://backend/apps/accounts/views.py#L211-L257)

**Section sources**
- [views.py:211-257](file://backend/apps/accounts/views.py#L211-L257)

### Staff Management (Owner-Only)
Staff management allows listing, creating, editing, and deactivating admin/approver accounts:
- Creation requires a password and validates against Django’s password rules.
- Editing protects self-demotion/deactivation and prevents removing the last active admin.
- Changes to role, active flag, or password revoke refresh tokens.
- All actions log activity with before/after snapshots.

```mermaid
flowchart TD
StaffList(["GET /api/admin/users"]) --> Search["Search + filter role in admin/approver"]
StaffList --> Return["StaffMemberSerializer"]
StaffCreate(["POST /api/admin/users"]) --> Validate["StaffMemberWriteSerializer.validate"]
Validate --> Save["Create user, set is_staff/email_verified"]
Save --> Log["log_activity staff.create"]
Log --> Return
StaffEdit(["PATCH /api/admin/users/:pk"]) --> Guards["Self-guard + last admin guard"]
Guards --> ValidateEdit["Validate edit fields"]
ValidateEdit --> Update["Update role/is_active/password"]
Update --> Revoke["Revoke refresh tokens if sensitive"]
Revoke --> LogEdit["log_activity staff.update/demote/promote/deactivate/reactivate"]
LogEdit --> Return
StaffDelete(["DELETE /api/admin/users/:pk"]) --> GuardsDel["Self-guard + last admin guard"]
GuardsDel --> Deactivate["Soft deactivate + revoke tokens"]
Deactivate --> LogDel["log_activity staff.deactivate"]
LogDel --> Return
```

**Diagram sources**
- [views.py:260-441](file://backend/apps/accounts/views.py#L260-L441)
- [serializers.py:163-217](file://backend/apps/accounts/serializers.py#L163-L217)
- [token_views.py:102-116](file://backend/apps/accounts/token_views.py#L102-L116)

**Section sources**
- [views.py:260-441](file://backend/apps/accounts/views.py#L260-L441)
- [serializers.py:163-217](file://backend/apps/accounts/serializers.py#L163-L217)
- [token_views.py:102-116](file://backend/apps/accounts/token_views.py#L102-L116)

### Permission Decorators and Frontend Guards
Backend permission enforcement:
- Endpoints use DRF permission classes such as `IsAuthenticated` and `IsShopAdmin`.
- `IsShopAdmin` comes from the pricing app and restricts owner-only operations.

Frontend route guards:
- `RequireAuth` checks user presence and role flags (`is_shop_admin`, `can_review_orders`).
- Routes can enforce admin-only or staff-only access.

```mermaid
graph LR
Backend["DRF Permissions<br/>IsAuthenticated, IsShopAdmin"] --> Endpoints["Protected Endpoints"]
Frontend["RequireAuth.tsx"] --> Routes["Admin/Staff Routes"]
Endpoints --> Data["Restricted Data"]
Routes --> UI["UI Sections"]
```

**Diagram sources**
- [views.py:218-219](file://backend/apps/accounts/views.py#L218-L219)
- [views.py:271-271](file://backend/apps/accounts/views.py#L271-L271)
- [ProtectedRoute.tsx:6-27](file://frontend/src/components/ProtectedRoute.tsx#L6-L27)

**Section sources**
- [views.py:218-219](file://backend/apps/accounts/views.py#L218-L219)
- [views.py:271-271](file://backend/apps/accounts/views.py#L271-L271)
- [ProtectedRoute.tsx:6-27](file://frontend/src/components/ProtectedRoute.tsx#L6-L27)

### Token Management, Cookies, and Logout
- Bearer challenge authentication advertises challenges without parsing cookies.
- Trusted origin validation rejects missing/null/unapproved origins for cookie writes.
- Cookie helpers set secure, HttpOnly cookies with configurable SameSite and path/domain.
- Refresh serializers handle both explicit and cookie-based refresh tokens.
- Logout blacklists refresh token and clears cookie.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Refresh as "CookieTokenRefreshView"
participant Serializer as "CookieTokenRefreshSerializer"
participant Store as "Outstanding/Blacklist"
participant Cookie as "Cookie Helpers"
Client->>Refresh : POST /auth/refresh (cookie or body)
Refresh->>Serializer : validate(refresh)
Serializer->>Store : check outstanding token
Store-->>Serializer : valid
Serializer-->>Refresh : new access token
Refresh->>Cookie : set_refresh_cookie(new refresh)
Refresh->>Cookie : X-CSRFToken
Refresh-->>Client : 200 OK
```

**Diagram sources**
- [token_views.py:155-200](file://backend/apps/accounts/token_views.py#L155-L200)
- [token_views.py:49-70](file://backend/apps/accounts/token_views.py#L49-L70)
- [token_views.py:203-219](file://backend/apps/accounts/token_views.py#L203-L219)

**Section sources**
- [token_views.py:23-239](file://backend/apps/accounts/token_views.py#L23-L239)

### Integration with Other Apps
- Activity logging: staff management and guest claiming log actions with snapshots.
- Promotions: registration may record signup events linked to promotions.
- Notifications: verification and welcome emails are enqueued asynchronously.
- Orders: guest order claiming updates Order.user and relies on Order.contact_matches.

```mermaid
graph TB
Accounts["accounts.views / services"] --> Activity["activitylog.services.log_activity"]
Accounts --> Promotions["promotions.services.record_event"]
Accounts --> Notifications["notifications.services.enqueue_email"]
Accounts --> Orders["orders.models.Order"]
```

**Diagram sources**
- [views.py:16-19](file://backend/apps/accounts/views.py#L16-L19)
- [views.py:283-306](file://backend/apps/accounts/views.py#L283-L306)
- [services.py:11-13](file://backend/apps/accounts/services.py#L11-L13)
- [services.py:66-94](file://backend/apps/accounts/services.py#L66-L94)

**Section sources**
- [views.py:16-19](file://backend/apps/accounts/views.py#L16-L19)
- [views.py:283-306](file://backend/apps/accounts/views.py#L283-L306)
- [services.py:11-13](file://backend/apps/accounts/services.py#L11-L13)
- [services.py:66-94](file://backend/apps/accounts/services.py#L66-L94)

## Dependency Analysis
External dependencies relevant to authentication and user management:
- Django REST Framework and SimpleJWT for API and token handling.
- CORS headers for cross-origin configuration.
- Cryptography library for secure operations.
- Redis and Celery for background tasks like email queuing.

```mermaid
graph TB
Req["requirements.txt"] --> DRF["djangorestframework"]
Req --> JWT["djangorestframework-simplejwt"]
Req --> CORS["django-cors-headers"]
Req --> Crypto["cryptography"]
Req --> Celery["celery[redis]"]
Req --> Redis["redis"]
```

**Diagram sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)

**Section sources**
- [requirements.txt:1-17](file://backend/requirements.txt#L1-L17)

## Performance Considerations
- Use pagination for large customer directories to avoid heavy queries.
- Leverage existing indexes on user role and date joined for staff listings.
- Annotate order counts and last order times efficiently with Count and Max.
- Blacklisting refresh tokens uses bulk create to minimize DB round-trips.
- Throttling on auth endpoints prevents abuse and protects resources.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid or expired verification link: ensure the token is present, unused, and within lifetime; request a new link if expired.
- Missing trusted origin on cookie endpoints: verify Origin or Referer headers match allowed origins; configure CORS and CSRF trusted origins.
- Refresh token errors: confirm the token is outstanding and not blacklisted; re-login if revoked due to password change or deactivation.
- Last admin protection: ensure at least one active admin remains; do not attempt self-deactivation or demotion.
- Password validation failures: meet Django’s configured password policy; provide current password for change endpoint.

**Section sources**
- [services.py:97-117](file://backend/apps/accounts/services.py#L97-L117)
- [token_views.py:49-70](file://backend/apps/accounts/token_views.py#L49-L70)
- [token_views.py:155-182](file://backend/apps/accounts/token_views.py#L155-L182)
- [views.py:339-345](file://backend/apps/accounts/views.py#L339-L345)
- [serializers.py:220-232](file://backend/apps/accounts/serializers.py#L220-L232)

## Conclusion
The user management system provides robust authentication, role-based access control, email verification, and guest order claiming. It supports both Bearer and Cookie JWT flows with secure cookie handling and CSRF protection. Security measures include password validation, token blacklisting, trusted origin checks, and safeguards against locking out the last admin. Integrations with activity logging, promotions, notifications, and orders complete the workflow. Follow the documented flows and guards to implement secure and maintainable user experiences.

[No sources needed since this section summarizes without analyzing specific files]