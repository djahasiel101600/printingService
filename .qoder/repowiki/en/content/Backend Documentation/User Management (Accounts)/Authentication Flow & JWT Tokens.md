# Authentication Flow & JWT Tokens

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [token_views.py](file://backend/apps/accounts/token_views.py)
- [views.py](file://backend/apps/accounts/views.py)
- [serializers.py](file://backend/apps/accounts/serializers.py)
- [urls.py](file://backend/apps/accounts/urls.py)
- [api.ts](file://frontend/src/lib/api.ts)
- [auth.tsx](file://frontend/src/components/auth.tsx)
- [LoginPage.tsx](file://frontend/src/pages/LoginPage.tsx)
- [RegisterPage.tsx](file://frontend/src/pages/RegisterPage.tsx)
- [button.tsx](file://frontend/src/components/ui/button.tsx)
</cite>

## Update Summary
**Changes Made**
- Updated the Frontend Integration Patterns section to reflect new button variants and brand-consistent visual elements in LoginPage and RegisterPage.
- Added a new UI Styling and Brand Consistency subsection under Frontend Integration Patterns to document the updated form styling, card headers with brand gradients, and pill-shaped buttons.
- Refreshed diagram sources to include the updated LoginPage.tsx and RegisterPage.tsx files.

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
This document explains the authentication system and JWT token management for the printing service. It covers login and logout flows, access and refresh token handling, cookie-based browser sessions, CSRF protection, token rotation and blacklisting, and security considerations. It also provides practical guidance for client-side integration, token storage strategies, error handling, and common failure modes.

## Project Structure
Authentication spans backend Django REST Framework views, SimpleJWT configuration, serializers, and a frontend axios client with React context.

```mermaid
graph TB
subgraph "Frontend"
FE_API["axios client<br/>api.ts"]
FE_AUTH["Auth provider<br/>auth.tsx"]
FE_LOGIN["Login page<br/>LoginPage.tsx"]
FE_REGISTER["Register page<br/>RegisterPage.tsx"]
end
subgraph "Backend"
CFG["Django settings<br/>SIMPLE_JWT + cookies"]
AUTH_VIEWS["Account views<br/>views.py"]
TOKEN_VIEWS["Cookie/Bearer token endpoints<br/>token_views.py"]
SER["Serializers<br/>serializers.py"]
URLS["URL routes<br/>urls.py"]
end
FE_LOGIN --> FE_AUTH
FE_REGISTER --> FE_AUTH
FE_AUTH --> FE_API
FE_API --> URLS
URLS --> TOKEN_VIEWS
URLS --> AUTH_VIEWS
TOKEN_VIEWS --> SER
AUTH_VIEWS --> SER
CFG --> TOKEN_VIEWS
CFG --> AUTH_VIEWS
```

**Diagram sources**
- [settings.py:125-159](file://backend/print_service/settings.py#L125-L159)
- [urls.py:1-24](file://backend/apps/accounts/urls.py#L1-L24)
- [token_views.py:1-239](file://backend/apps/accounts/token_views.py#L1-L239)
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [auth.tsx:1-97](file://frontend/src/components/auth.tsx#L1-L97)
- [LoginPage.tsx:33-74](file://frontend/src/pages/LoginPage.tsx#L33-L74)
- [RegisterPage.tsx:24-48](file://frontend/src/pages/RegisterPage.tsx#L24-L48)

**Section sources**
- [settings.py:125-159](file://backend/print_service/settings.py#L125-L159)
- [urls.py:1-24](file://backend/apps/accounts/urls.py#L1-L24)

## Core Components
- Backend JWT configuration: short-lived access tokens, long-lived refresh tokens, automatic rotation, and blacklist enforcement.
- Cookie-based browser session: httpOnly refresh cookie scoped to an API path, CSRF token exchange, and trusted-origin checks.
- Token endpoints: email/password login, bearer refresh, cookie refresh, cookie logout, legacy bearer exchange, and CSRF token retrieval.
- Serializers: email/password login, user profile serialization, and role injection into tokens.
- Frontend client: in-memory access token, httpOnly refresh cookie usage, CSRF handling, automatic 401 retry with refresh, and session expiration events.

Key behaviors:
- Access tokens are short-lived (minutes). Refresh tokens are longer-lived (days) and rotate on use.
- Browser clients receive an httpOnly refresh cookie; non-browser clients can use Bearer tokens directly.
- All state-changing cookie endpoints require a trusted Origin or Referer and enforce CSRF.
- Sensitive account changes revoke all outstanding refresh tokens for the affected user.

**Section sources**
- [settings.py:144-159](file://backend/print_service/settings.py#L144-L159)
- [token_views.py:23-116](file://backend/apps/accounts/token_views.py#L23-L116)
- [token_views.py:139-239](file://backend/apps/accounts/token_views.py#L139-L239)
- [serializers.py:234-249](file://backend/apps/accounts/serializers.py#L234-L249)
- [api.ts:114-237](file://frontend/src/lib/api.ts#L114-L237)

## Architecture Overview
The system supports two authentication styles:
- Browser cookie-session flow: login sets an httpOnly refresh cookie and returns an access token; subsequent requests carry the cookie and Authorization header after refresh.
- Bearer-only flow: non-browser clients send Bearer access tokens and can refresh using the refresh endpoint.

```mermaid
sequenceDiagram
participant Client as "Browser Client"
participant FE as "Frontend api.ts"
participant BE as "Backend token_views.py"
participant DB as "OutstandingToken / Blacklist"
Client->>FE : Submit email/password
FE->>BE : POST /auth/cookie/ (CSRF protected)
BE->>DB : Create refresh token
BE-->>FE : 200 {access, X-CSRFToken} + httpOnly refresh cookie
Note over FE,BE : Access token stored in memory only
Client->>FE : Protected request
FE->>BE : GET /protected/ with Authorization Bearer
BE-->>FE : 401 Unauthorized
FE->>BE : POST /auth/cookie/refresh/ (httpOnly cookie)
BE->>DB : Rotate refresh token and blacklist old one
BE-->>FE : 200 {access} + new httpOnly refresh cookie
FE->>BE : Retry original request with new Bearer
BE-->>Client : 200 Protected data
```

**Diagram sources**
- [token_views.py:139-200](file://backend/apps/accounts/token_views.py#L139-L200)
- [api.ts:156-179](file://frontend/src/lib/api.ts#L156-L179)
- [api.ts:209-237](file://frontend/src/lib/api.ts#L209-L237)

## Detailed Component Analysis

### Login Flow (Email/Password)
- The login view uses an email/password serializer that issues both access and refresh tokens and records last login time.
- For browser clients, the cookie login view sets an httpOnly refresh cookie scoped to the auth path and returns the CSRF token.
- Non-browser clients can use the standard bearer login endpoint.

```mermaid
flowchart TD
Start(["POST /auth/cookie/"]) --> Validate["Validate email/password"]
Validate --> Valid{"Valid?"}
Valid --> |No| Error["Return validation error"]
Valid --> |Yes| IssueTokens["Issue access + refresh tokens"]
IssueTokens --> SetCookie["Set httpOnly refresh cookie"]
SetCookie --> ReturnCSRF["Return access + X-CSRFToken"]
ReturnCSRF --> End(["200 OK"])
Error --> End
```

**Diagram sources**
- [views.py:194-196](file://backend/apps/accounts/views.py#L194-L196)
- [serializers.py:234-249](file://backend/apps/accounts/serializers.py#L234-L249)
- [token_views.py:139-153](file://backend/apps/accounts/token_views.py#L139-L153)

**Section sources**
- [views.py:194-196](file://backend/apps/accounts/views.py#L194-L196)
- [serializers.py:234-249](file://backend/apps/accounts/serializers.py#L234-L249)
- [token_views.py:139-153](file://backend/apps/accounts/token_views.py#L139-L153)

### Token Refresh and Rotation
- Both bearer and cookie refresh endpoints validate the refresh token, rotate it, and blacklist the previous version.
- The cookie refresh reads the refresh token from the httpOnly cookie when not provided in the body.
- The frontend automatically retries once on 401 by refreshing the token and reissuing the request.

```mermaid
sequenceDiagram
participant FE as "Frontend api.ts"
participant BE as "CookieTokenRefreshView"
participant JWT as "SimpleJWT"
participant BL as "Blacklist"
FE->>BE : POST /auth/cookie/refresh/ (no body)
BE->>JWT : Validate refresh from cookie
JWT->>BL : Check if revoked
JWT-->>BE : New access + rotated refresh
BE-->>FE : 200 {access} + new httpOnly refresh cookie
FE->>FE : Update in-memory access token
```

**Diagram sources**
- [token_views.py:155-200](file://backend/apps/accounts/token_views.py#L155-L200)
- [api.ts:156-179](file://frontend/src/lib/api.ts#L156-L179)

**Section sources**
- [token_views.py:155-200](file://backend/apps/accounts/token_views.py#L155-L200)
- [api.ts:156-179](file://frontend/src/lib/api.ts#L156-L179)

### Logout Flow
- Cookie logout blacklists the current refresh token (if valid), clears the httpOnly refresh cookie, and returns a success response.
- Expired or malformed cookies are still cleared to ensure clean state.

```mermaid
flowchart TD
Start(["POST /auth/cookie/logout/"]) --> ReadCookie["Read httpOnly refresh cookie"]
ReadCookie --> TryBlacklist{"Valid refresh?"}
TryBlacklist --> |Yes| Blacklist["Blacklist refresh token"]
TryBlacklist --> |No| Skip["Skip blacklist"]
Blacklist --> ClearCookie["Delete refresh cookie"]
Skip --> ClearCookie
ClearCookie --> Done(["200 Logged out"])
```

**Diagram sources**
- [token_views.py:203-219](file://backend/apps/accounts/token_views.py#L203-L219)

**Section sources**
- [token_views.py:203-219](file://backend/apps/accounts/token_views.py#L203-L219)

### CSRF Protection and Trusted Origins
- Cookie endpoints are CSRF-protected and require a trusted Origin or Referer.
- A dedicated endpoint returns the CSRF token and sets the cookie for frontend use.
- The frontend caches and attaches the CSRF token to non-safe HTTP methods.

```mermaid
sequenceDiagram
participant FE as "Frontend api.ts"
participant BE as "CSRFTokenView"
FE->>BE : GET /auth/csrf/
BE-->>FE : 200 {csrf_token} + X-CSRFToken
FE->>FE : Cache csrfToken
FE->>BE : POST /auth/cookie/ with X-CSRFToken
BE-->>FE : 200 Success
```

**Diagram sources**
- [token_views.py:127-137](file://backend/apps/accounts/token_views.py#L127-L137)
- [api.ts:116-136](file://frontend/src/lib/api.ts#L116-L136)

**Section sources**
- [token_views.py:127-137](file://backend/apps/accounts/token_views.py#L127-L137)
- [api.ts:116-136](file://frontend/src/lib/api.ts#L116-L136)

### Security-Sensitive Changes and Token Revocation
- Password change and staff updates deactivate or invalidate existing refresh tokens for the affected user.
- This ensures that sensitive changes immediately terminate prior sessions.

```mermaid
flowchart TD
Start(["Sensitive Change"]) --> Invalidate["Revoke all outstanding refresh tokens"]
Invalidate --> Persist["Persist blacklist entries"]
Persist --> Done(["Session invalidated"])
```

**Diagram sources**
- [token_views.py:102-116](file://backend/apps/accounts/token_views.py#L102-L116)
- [views.py:180-191](file://backend/apps/accounts/views.py#L180-L191)

**Section sources**
- [token_views.py:102-116](file://backend/apps/accounts/token_views.py#L102-L116)
- [views.py:180-191](file://backend/apps/accounts/views.py#L180-L191)

### Legacy Bearer Exchange
- Existing clients holding a short-lived bearer token can exchange it for a fresh session with a new httpOnly refresh cookie and user payload.
- This is gated by a feature flag and requires an authenticated user.

```mermaid
sequenceDiagram
participant FE as "Frontend api.ts"
participant BE as "LegacyBearerExchangeView"
FE->>BE : POST /auth/cookie/exchange/ (Authorization Bearer)
BE-->>FE : 200 {access, user} + httpOnly refresh cookie
```

**Diagram sources**
- [token_views.py:222-239](file://backend/apps/accounts/token_views.py#L222-L239)
- [api.ts:181-194](file://frontend/src/lib/api.ts#L181-L194)

**Section sources**
- [token_views.py:222-239](file://backend/apps/accounts/token_views.py#L222-L239)
- [api.ts:181-194](file://frontend/src/lib/api.ts#L181-L194)

### Frontend Integration Patterns
- Access tokens are kept in memory only; they are never written to localStorage or sessionStorage.
- The httpOnly refresh cookie is used for server-side refresh; the frontend does not read it.
- On 401, the client attempts a single refresh and retries the original request once.
- Session expiration triggers a global event to clear UI state.

```mermaid
flowchart TD
Start(["App bootstrap"]) --> Restore["Restore legacy token or refresh"]
Restore --> AuthCheck{"Has access token?"}
AuthCheck --> |No| Refresh["Call /auth/cookie/refresh/"]
AuthCheck --> |Yes| FetchMe["GET /auth/me/"]
Refresh --> FetchMe
FetchMe --> Ready(["User session active"])
```

**Diagram sources**
- [auth.tsx:49-97](file://frontend/src/components/auth.tsx#L49-L97)
- [api.ts:62-79](file://frontend/src/lib/api.ts#L62-79)
- [api.ts:156-179](file://frontend/src/lib/api.ts#L156-L179)

**Updated** LoginPage and RegisterPage now use brand-consistent visual elements including pill-shaped buttons, gradient card headers, and consistent spacing while preserving the same authentication flow and JWT token handling.

**UI Styling and Brand Consistency**
- Buttons use the shared Button component with default variant, which applies a brand gradient, rounded-pill shape, and hover brightness effect.
- Card headers use a brand-gradient class with primary-foreground text for consistent branding across login and registration forms.
- Form inputs and labels follow the shared UI components for accessibility and consistency.
- The login and registration flows remain unchanged in terms of JWT token handling and API interactions.

**Section sources**
- [LoginPage.tsx:44-99](file://frontend/src/pages/LoginPage.tsx#L44-L99)
- [RegisterPage.tsx:50-119](file://frontend/src/pages/RegisterPage.tsx#L50-L119)
- [button.tsx:7-38](file://frontend/src/components/ui/button.tsx#L7-L38)

## Dependency Analysis
- Settings define JWT lifetimes, rotation, and blacklist behavior, plus cookie attributes and CORS/CSRF options.
- Views depend on serializers for input validation and token issuance.
- Token views depend on SimpleJWT’s token blacklist tables for rotation and revocation.
- Frontend depends on axios interceptors for CSRF and automatic refresh on 401.

```mermaid
graph LR
CFG["settings.py"] --> TV["token_views.py"]
CFG --> V["views.py"]
S["serializers.py"] --> TV
S --> V
U["urls.py"] --> TV
U --> V
FE["api.ts"] --> U
```

**Diagram sources**
- [settings.py:125-159](file://backend/print_service/settings.py#L125-L159)
- [urls.py:1-24](file://backend/apps/accounts/urls.py#L1-L24)
- [token_views.py:1-239](file://backend/apps/accounts/token_views.py#L1-L239)
- [views.py:1-441](file://backend/apps/accounts/views.py#L1-L441)
- [serializers.py:1-249](file://backend/apps/accounts/serializers.py#L1-L249)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)

**Section sources**
- [settings.py:125-159](file://backend/print_service/settings.py#L125-L159)
- [urls.py:1-24](file://backend/apps/accounts/urls.py#L1-L24)

## Performance Considerations
- Short access token lifetimes reduce exposure window but increase refresh frequency; the client batches refresh attempts and retries once per 401.
- Refresh token rotation adds database writes; keep refresh calls idempotent at the client level.
- CSRF token caching avoids repeated round-trips for the initial token fetch.
- Throttling is applied to authentication endpoints to mitigate brute-force and abuse.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- 401 Unauthorized during API calls:
  - Ensure the frontend has called the CSRF endpoint and attached X-CSRFToken to non-safe requests.
  - Confirm the httpOnly refresh cookie is present and not blocked by SameSite or Secure flags.
  - Verify the refresh endpoint is reachable and not rate-limited.
- Login fails with validation errors:
  - Check email uniqueness and password policy enforced by serializers.
- Logout does not clear session:
  - Confirm the logout endpoint is called and the refresh cookie is deleted.
- Cross-origin failures:
  - Ensure Origin or Referer matches allowed origins and CSRF trusted origins.
- Legacy token migration:
  - Use the exchange endpoint to convert a stored bearer token into a cookie session.

**Section sources**
- [api.ts:116-136](file://frontend/src/lib/api.ts#L116-L136)
- [api.ts:156-179](file://frontend/src/lib/api.ts#L156-L179)
- [api.ts:209-237](file://frontend/src/lib/api.ts#L209-L237)
- [serializers.py:11-54](file://backend/apps/accounts/serializers.py#L11-L54)
- [token_views.py:127-137](file://backend/apps/accounts/token_views.py#L127-L137)
- [token_views.py:203-219](file://backend/apps/accounts/token_views.py#L203-L219)

## Conclusion
The authentication system combines short-lived JWT access tokens with rotating refresh tokens and httpOnly cookies for secure browser sessions. CSRF protection and trusted-origin checks harden cookie endpoints, while automatic client-side refresh and selective token revocation provide resilience and security. Non-browser clients can continue using bearer tokens through dedicated endpoints. Following the documented flows and storage strategies ensures robust, secure, and maintainable authentication across the application.

[No sources needed since this section summarizes without analyzing specific files]