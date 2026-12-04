# Authentication API

<cite>
**Referenced Files in This Document**
- [views.py](file://backend/apps/accounts/views.py)
- [token_views.py](file://backend/apps/accounts/token_views.py)
- [serializers.py](file://backend/apps/accounts/serializers.py)
- [urls.py](file://backend/apps/accounts/urls.py)
- [auth.tsx](file://frontend/src/components/auth.tsx)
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
This document provides detailed API documentation for authentication endpoints that issue, refresh, and validate JWT tokens. It covers login, logout, token refresh, user registration, email verification, password changes, session management with secure cookies, CSRF handling, rate limiting, and error responses. It also explains how clients should use access tokens in subsequent requests and how to handle common authentication errors.

## Project Structure
Authentication is implemented under the accounts application:
- URL routing maps public and cookie-aware endpoints.
- Views implement business logic for registration, login, profile access, setup, and password changes.
- Token views provide JWT refresh, cookie-based login/logout, CSRF token retrieval, and legacy bearer exchange.
- Serializers define request/response schemas and validation rules.
- The frontend demonstrates token restoration, refresh, and session lifecycle.

```mermaid
graph TB
Client["Client App"]
URLs["URL Router<br/>apps/accounts/urls.py"]
Views["Views<br/>apps/accounts/views.py"]
TokenViews["Token Views<br/>apps/accounts/token_views.py"]
Serializers["Serializers<br/>apps/accounts/serializers.py"]
DB["User Store"]
Client --> URLs
URLs --> Views
URLs --> TokenViews
Views --> Serializers
TokenViews --> Serializers
Views --> DB
TokenViews --> DB
```

**Diagram sources**
- [urls.py:1-45](file://backend/apps/accounts/urls.py#L1-L45)
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [token_views.py:1-239](file://backend/apps/accounts/token_views.py#L1-L239)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)

**Section sources**
- [urls.py:1-45](file://backend/apps/accounts/urls.py#L1-L45)
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [token_views.py:1-239](file://backend/apps/accounts/token_views.py#L1-L239)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)

## Core Components
- Registration: Creates a new client account, validates input, records promotion attribution, sends verification email, and returns the user profile.
- Login: Issues an access token and refresh token; optionally sets a secure refresh cookie for browser flows.
- Refresh: Exchanges a refresh token for a new access token; supports both Bearer and cookie-based flows.
- Logout: Blacklists the refresh token and clears the refresh cookie.
- Email verification: Validates a one-time token and marks the account verified.
- Password change: Updates the password and revokes all outstanding refresh tokens.
- Profile: Returns or updates the authenticated user’s profile.
- Setup: One-time bootstrap endpoint for creating the first admin using an out-of-band setup token.

**Section sources**
- [views.py:44-208](file://backend/apps/accounts/views.py#L44-L208)
- [token_views.py:119-239](file://backend/apps/accounts/token_views.py#L119-L239)
- [serializers.py:11-249](file://backend/apps/accounts/serializers.py#L11-L249)

## Architecture Overview
The authentication flow uses Django REST Framework with SimpleJWT. Two primary modes are supported:
- Bearer mode: Clients send an Authorization header with a JWT access token.
- Cookie mode: Browser clients receive a secure HttpOnly refresh token cookie and use CSRF protection for state-changing requests.

```mermaid
sequenceDiagram
participant C as "Client"
participant U as "URL Router"
participant V as "Login View"
participant S as "EmailTokenObtainPairSerializer"
participant T as "Token Utilities"
participant R as "Refresh Endpoint"
C->>U : POST /auth/token/ (email, password)
U->>V : Dispatch to LoginView
V->>S : Validate credentials
S-->>V : Access + Refresh tokens, user
V-->>C : 200 JSON {access, refresh?, user}
Note over V,T : For browser flows, set refresh cookie and X-CSRFToken
C->>U : POST /auth/token/refresh/ (Bearer or cookie)
U->>R : Dispatch to Bearer/Cookie refresh view
R->>S : Validate refresh token
S-->>R : New access token
R-->>C : 200 JSON {access}
```

**Diagram sources**
- [views.py:194-196](file://backend/apps/accounts/views.py#L194-L196)
- [token_views.py:139-200](file://backend/apps/accounts/token_views.py#L139-L200)
- [serializers.py:234-249](file://backend/apps/accounts/serializers.py#L234-L249)

## Detailed Component Analysis

### Endpoints Reference

- Register
  - Method: POST
  - Path: /auth/register/
  - Auth: None
  - Throttle: AuthRateThrottle
  - Request body fields:
    - email: string, required
    - password: string, required
    - first_name: string, optional
    - last_name: string, optional
    - phone: string, optional
    - facebook_handle: string, optional
    - marketing_opt_in: boolean, optional
    - signup_source: string, optional
    - signup_campaign: string, optional
    - signup_utm: object, optional
    - promotion: string or integer, optional
  - Success response: 201 JSON user profile object
  - Errors:
    - 400 Validation errors for duplicate email, invalid UTM, weak password
    - 429 Rate limited

- Email Verification
  - Method: POST
  - Path: /auth/verify-email/
  - Auth: None
  - Throttle: AuthRateThrottle
  - Request body fields:
    - token: string, required
  - Success response: 200 JSON {detail, email_verified, claimed_orders, user}
  - Errors:
    - 400 Invalid verification token

- Resend Verification
  - Method: POST
  - Path: /auth/verify-email/resend/
  - Auth: Required
  - Throttle: AuthRateThrottle
  - Success response: 200 JSON {detail}
  - Errors:
    - 403 Already verified

- Claim Guest Orders
  - Method: POST
  - Path: /auth/guest-orders/claim/
  - Auth: Required
  - Throttle: AuthRateThrottle
  - Request body fields:
    - tracking_id: string, optional
  - Success response: 200 JSON {claimed_orders, count}
  - Errors:
    - 403 Verification required

- Setup
  - Method: GET
  - Path: /auth/setup/
  - Auth: None
  - Success response: 200 JSON {needs_setup, setup_token_required}
  - Method: POST
  - Path: /auth/setup/
  - Auth: None
  - Headers: X-Setup-Token or body field setup_token
  - Request body fields:
    - email: string, required
    - password: string, required
    - first_name: string, optional
    - last_name: string, optional
    - phone: string, optional
  - Success response: 201 JSON {refresh, access, user}
  - Errors:
    - 403 Missing or invalid setup token
    - 403 Setup already completed

- Login (Bearer)
  - Method: POST
  - Path: /auth/token/
  - Auth: None
  - Throttle: AuthRateThrottle
  - Request body fields:
    - email: string, required
    - password: string, required
  - Success response: 200 JSON {access, refresh?, user}
  - Errors:
    - 400 Invalid credentials
    - 429 Rate limited

- Login (Cookie)
  - Method: POST
  - Path: /auth/cookie/
  - Auth: None
  - Throttle: AuthRateThrottle
  - Request body fields:
    - email: string, required
    - password: string, required
  - Success response: 200 JSON {user}, sets refresh cookie, includes X-CSRFToken
  - Errors:
    - 400 Invalid credentials
    - 403 Untrusted origin
    - 429 Rate limited

- Refresh (Bearer)
  - Method: POST
  - Path: /auth/token/refresh/
  - Auth: None
  - Throttle: AuthRateThrottle
  - Request body fields:
    - refresh: string, required
  - Success response: 200 JSON {access}
  - Errors:
    - 400 Invalid or revoked refresh token
    - 429 Rate limited

- Refresh (Cookie)
  - Method: POST
  - Path: /auth/cookie/refresh/
  - Auth: None
  - Throttle: AuthRateThrottle
  - Cookies: AUTH_COOKIE_NAME contains refresh token
  - Success response: 200 JSON {access}, refreshes cookie, includes X-CSRFToken
  - Errors:
    - 400 Missing or invalid refresh cookie
    - 403 Untrusted origin
    - 429 Rate limited

- Logout (Cookie)
  - Method: POST
  - Path: /auth/cookie/logout/
  - Auth: None
  - Throttle: AuthRateThrottle
  - Cookies: AUTH_COOKIE_NAME contains refresh token
  - Success response: 200 JSON {detail}
  - Behavior: Blacklists refresh token if valid, clears cookie, includes X-CSRFToken
  - Errors:
    - 403 Untrusted origin
    - 429 Rate limited

- CSRF Token
  - Method: GET
  - Path: /auth/csrf/
  - Auth: None
  - Success response: 200 JSON {detail, csrf_token}, sets CSRF cookie, includes X-CSRFToken

- Legacy Bearer Exchange
  - Method: POST
  - Path: /auth/cookie/exchange/
  - Auth: Required (JWT)
  - Throttle: AuthRateThrottle
  - Success response: 200 JSON {access, user}, sets refresh cookie, includes X-CSRFToken
  - Errors:
    - 403 Legacy exchange disabled
    - 401 Unauthorized

- Password Change
  - Method: POST
  - Path: /auth/password/
  - Auth: Required
  - Throttle: AuthRateThrottle
  - Request body fields:
    - current_password: string, required
    - new_password: string, required
  - Success response: 200 JSON {detail}
  - Errors:
    - 400 Current password incorrect
    - 400 Weak new password

- Me
  - Method: GET
  - Path: /auth/me/
  - Auth: Required
  - Success response: 200 JSON user profile
  - Method: PATCH
  - Path: /auth/me/
  - Auth: Required
  - Request body fields:
    - first_name: string, optional
    - last_name: string, optional
    - phone: string, optional
    - facebook_handle: string, optional
    - marketing_opt_in: boolean, optional
  - Success response: 200 JSON updated user profile

**Section sources**
- [views.py:44-208](file://backend/apps/accounts/views.py#L44-L208)
- [token_views.py:119-239](file://backend/apps/accounts/token_views.py#L119-L239)
- [serializers.py:11-249](file://backend/apps/accounts/serializers.py#L11-L249)
- [urls.py:25-44](file://backend/apps/accounts/urls.py#L25-L44)

### Authentication Flows

#### Login Flow (Bearer)
```mermaid
sequenceDiagram
participant Client as "Client"
participant Router as "URL Router"
participant Login as "LoginView"
participant Ser as "EmailTokenObtainPairSerializer"
participant Resp as "Response"
Client->>Router : POST /auth/token/ {email, password}
Router->>Login : Dispatch
Login->>Ser : Validate credentials
Ser-->>Login : Tokens + user
Login-->>Resp : 200 {access, refresh?, user}
Resp-->>Client : JSON payload
```

**Diagram sources**
- [views.py:194-196](file://backend/apps/accounts/views.py#L194-L196)
- [serializers.py:234-249](file://backend/apps/accounts/serializers.py#L234-L249)

#### Login Flow (Cookie)
```mermaid
sequenceDiagram
participant Client as "Browser Client"
participant Router as "URL Router"
participant CookieLogin as "CookieTokenObtainView"
participant Ser as "EmailTokenObtainPairSerializer"
participant Cookie as "Secure Cookie"
Client->>Router : POST /auth/cookie/ {email, password}
Router->>CookieLogin : Dispatch
CookieLogin->>Ser : Validate credentials
Ser-->>CookieLogin : Tokens + user
CookieLogin->>Cookie : Set refresh cookie
CookieLogin-->>Client : 200 {user}, X-CSRFToken
```

**Diagram sources**
- [token_views.py:139-152](file://backend/apps/accounts/token_views.py#L139-L152)
- [serializers.py:234-249](file://backend/apps/accounts/serializers.py#L234-L249)

#### Refresh Flow (Bearer)
```mermaid
sequenceDiagram
participant Client as "Client"
participant Router as "URL Router"
participant Refresh as "BearerTokenRefreshView"
participant Ser as "SafeTokenRefreshSerializer"
Client->>Router : POST /auth/token/refresh/ {refresh}
Router->>Refresh : Dispatch
Refresh->>Ser : Validate refresh token
Ser-->>Refresh : New access token
Refresh-->>Client : 200 {access}
```

**Diagram sources**
- [token_views.py:155-170](file://backend/apps/accounts/token_views.py#L155-L170)

#### Refresh Flow (Cookie)
```mermaid
sequenceDiagram
participant Client as "Browser Client"
participant Router as "URL Router"
participant CookieRefresh as "CookieTokenRefreshView"
participant Ser as "CookieTokenRefreshSerializer"
participant Cookie as "Secure Cookie"
Client->>Router : POST /auth/cookie/refresh/
Router->>CookieRefresh : Dispatch
CookieRefresh->>Ser : Read refresh from cookie
Ser-->>CookieRefresh : New access token
CookieRefresh->>Cookie : Update refresh cookie
CookieRefresh-->>Client : 200 {access}, X-CSRFToken
```

**Diagram sources**
- [token_views.py:172-200](file://backend/apps/accounts/token_views.py#L172-L200)

#### Logout Flow (Cookie)
```mermaid
sequenceDiagram
participant Client as "Browser Client"
participant Router as "URL Router"
participant Logout as "CookieLogoutView"
participant Token as "RefreshToken"
participant Cookie as "Secure Cookie"
Client->>Router : POST /auth/cookie/logout/
Router->>Logout : Dispatch
Logout->>Token : Blacklist refresh token if valid
Logout->>Cookie : Clear refresh cookie
Logout-->>Client : 200 {detail}, X-CSRFToken
```

**Diagram sources**
- [token_views.py:203-219](file://backend/apps/accounts/token_views.py#L203-L219)

### Token Usage in Subsequent Requests
- Bearer mode: Include Authorization: Bearer <access_token> on every protected request.
- Cookie mode: Use X-CSRFToken from /auth/csrf/ or the X-CSRFToken response header for state-changing requests. The refresh cookie is automatically sent by the browser for same-site requests.

Frontend behavior:
- On app start, restore session by refreshing access token if needed and fetching /auth/me/.
- Handle session expiration events to clear local tokens and user state.

**Section sources**
- [auth.tsx:49-97](file://frontend/src/components/auth.tsx#L49-L97)

### Error Handling and Security Controls
- Invalid credentials: Returned by login serializers when email/password do not match.
- Invalid or revoked refresh token: SafeTokenRefreshSerializer raises InvalidToken with descriptive messages.
- Untrusted origin: require_trusted_origin rejects missing or disallowed Origin/Referer headers for cookie endpoints.
- Rate limiting: All authentication endpoints use AuthRateThrottle scoped to "auth".
- CSRF protection: Cookie endpoints are decorated with csrf_protect and return X-CSRFToken.
- Session revocation: Password changes and staff role changes blacklist outstanding refresh tokens.

**Section sources**
- [token_views.py:23-116](file://backend/apps/accounts/token_views.py#L23-L116)
- [token_views.py:155-200](file://backend/apps/accounts/token_views.py#L155-L200)
- [views.py:180-191](file://backend/apps/accounts/views.py#L180-L191)

## Dependency Analysis
- URL routing depends on views and token views.
- Views depend on serializers for validation and serialization.
- Token views depend on SimpleJWT utilities and blacklisting models.
- Frontend auth context depends on API helpers for token storage, refresh, and session restoration.

```mermaid
graph LR
URLs["urls.py"] --> VIEWS["views.py"]
URLs --> TOKENVIEWS["token_views.py"]
VIEWS --> SERIALIZERS["serializers.py"]
TOKENVIEWS --> SERIALIZERS
FRONTEND["auth.tsx"] --> API["API Helpers"]
API --> ENDPOINTS["Auth Endpoints"]
```

**Diagram sources**
- [urls.py:1-45](file://backend/apps/accounts/urls.py#L1-L45)
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [token_views.py:1-239](file://backend/apps/accounts/token_views.py#L1-L239)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [auth.tsx:49-97](file://frontend/src/components/auth.tsx#L49-L97)

**Section sources**
- [urls.py:1-45](file://backend/apps/accounts/urls.py#L1-L45)
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [token_views.py:1-239](file://backend/apps/accounts/token_views.py#L1-L239)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [auth.tsx:49-97](file://frontend/src/components/auth.tsx#L49-L97)

## Performance Considerations
- Rate limiting: Apply per-IP throttling on authentication endpoints to prevent brute-force attacks.
- Token operations: Keep refresh token validation minimal; rely on SimpleJWT and blacklisting tables.
- Database queries: Avoid N+1 queries in profile endpoints; serializers expose only necessary fields.
- Cookie size: Ensure refresh cookie payload remains small; avoid storing large user data in cookies.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- 400 Invalid credentials on login:
  - Verify email and password correctness.
  - Check serializer validation errors for additional details.
- 400 Invalid or revoked refresh token:
  - Ensure the refresh token is present and unexpired.
  - If password changed or account modified, tokens may have been revoked; re-login.
- 403 Untrusted origin:
  - Include a valid Origin header matching allowed origins.
  - For cross-origin calls, configure CORS and CSRF trusted origins.
- 429 Rate limited:
  - Back off and retry after delay.
  - Review client-side retry policies.
- 401 Unauthorized on protected endpoints:
  - Ensure Authorization header is set correctly.
  - Refresh access token before making protected calls.

**Section sources**
- [token_views.py:155-200](file://backend/apps/accounts/token_views.py#L155-L200)
- [views.py:180-191](file://backend/apps/accounts/views.py#L180-L191)

## Conclusion
The authentication system provides robust JWT-based login, refresh, and logout flows with support for both Bearer and secure cookie sessions. It enforces rate limiting, CSRF protection, origin validation, and token revocation on sensitive actions. Clients should manage access tokens via Authorization headers and refresh tokens via secure cookies where applicable, always handling errors and retries gracefully.