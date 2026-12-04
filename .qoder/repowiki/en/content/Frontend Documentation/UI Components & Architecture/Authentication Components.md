# Authentication Components

<cite>
**Referenced Files in This Document**
- [App.tsx](file://frontend/src/App.tsx)
- [main.tsx](file://frontend/src/main.tsx)
- [auth.tsx](file://frontend/src/components/auth.tsx)
- [ProtectedRoute.tsx](file://frontend/src/components/ProtectedRoute.tsx)
- [api.ts](file://frontend/src/lib/api.ts)
- [types.ts](file://frontend/src/lib/types.ts)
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
This document explains the authentication-related React components and supporting modules that secure routes, manage user sessions, and integrate with a backend JWT authentication system. It covers:
- Route protection using RequireAuth
- Role-based access control for staff and admin areas
- The AuthProvider context and useAuth hook
- Login, register, setup, and logout flows
- Token handling, CSRF protection, refresh token rotation, and session persistence
- Error handling and security considerations

## Project Structure
The authentication logic is implemented across a small set of focused files:
- App entrypoint and routing configuration
- Authentication context provider and hooks
- Protected route wrapper
- HTTP client with CSRF and token refresh interceptors
- Shared TypeScript types for current user and payloads

```mermaid
graph TB
A["main.tsx"] --> B["App.tsx"]
B --> C["AuthProvider (auth.tsx)"]
B --> D["RequireAuth (ProtectedRoute.tsx)"]
C --> E["HTTP Client (api.ts)"]
D --> C
C --> F["Types (types.ts)"]
E --> F
```

**Diagram sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:460-476](file://frontend/src/lib/types.ts#L460-L476)

**Section sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Core Components
- RequireAuth: Protects routes by checking authentication state and roles. Redirects unauthenticated users to login and shows role-specific error messages when permissions are insufficient.
- AuthProvider: Provides user state, loading state, and actions (login, register, setupAdmin, logout, refresh). Restores sessions on app start and listens for session expiration events.
- useAuth: Hook to consume authentication context safely within components.
- api.ts: Axios instance with request/response interceptors for CSRF tokens, bearer tokens, automatic refresh on 401, and session expiration signaling.

Key responsibilities:
- Session restoration at startup
- In-memory access token management
- CSRF token acquisition and injection
- Refresh token rotation via httpOnly cookie
- Role checks for staff-only and admin-only routes

**Section sources**
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:460-476](file://frontend/src/lib/types.ts#L460-L476)

## Architecture Overview
The frontend uses React Router for navigation, React Context for authentication state, and an Axios-based HTTP client for API communication. Tokens are kept in memory; cookies handle CSRF and refresh tokens.

```mermaid
sequenceDiagram
participant Browser as "Browser"
participant Router as "React Router"
participant Provider as "AuthProvider"
participant Route as "RequireAuth"
participant Client as "axios (api.ts)"
participant Backend as "Backend /auth/*"
Browser->>Router : Navigate to protected route
Router->>Route : Render RequireAuth
Route->>Provider : Read user/loading
alt Not authenticated or loading
Route-->>Browser : Show loader or redirect to /login
else Authenticated
Route->>Route : Check role (adminOnly/staffOnly)
alt Insufficient role
Route-->>Browser : Show permission error
else Authorized
Route-->>Browser : Render protected page
end
end
Note over Provider,Client : On app start, restore session and fetch profile
Provider->>Client : GET /auth/me/
Client->>Backend : Request with Bearer token
Backend-->>Client : User profile or 401
alt 401 detected
Client->>Client : Attempt refreshAccessToken()
Client->>Backend : POST /auth/cookie/refresh/
Backend-->>Client : New access token
Client->>Backend : Retry original request
end
```

**Diagram sources**
- [App.tsx:47-167](file://frontend/src/App.tsx#L47-L167)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:49-143](file://frontend/src/components/auth.tsx#L49-L143)
- [api.ts:140-237](file://frontend/src/lib/api.ts#L140-L237)

## Detailed Component Analysis

### RequireAuth (Route Protection and Role-Based Access Control)
- Checks loading state and renders a placeholder while authentication initializes.
- Redirects unauthenticated users to /login with the intended destination preserved in location state.
- Enforces role-based access:
  - adminOnly requires is_shop_admin.
  - staffOnly allows approvers and admins (can_review_orders or is_shop_admin).
- Displays clear error messages for insufficient permissions.

```mermaid
flowchart TD
Start(["Render RequireAuth"]) --> LoadCheck{"loading?"}
LoadCheck --> |Yes| ShowLoader["Show 'Loading…'"]
LoadCheck --> |No| HasUser{"user present?"}
HasUser --> |No| RedirectLogin["Navigate to /login<br/>with state.from"]
HasUser --> |Yes| AdminCheck{"adminOnly?"}
AdminCheck --> |Yes| IsAdmin{"is_shop_admin?"}
IsAdmin --> |No| ShowAdminError["Show 'Admin access required.'"]
IsAdmin --> |Yes| StaffCheck{"staffOnly?"}
AdminCheck --> |No| StaffCheck
StaffCheck --> |Yes| CanReview{"can_review_orders or is_shop_admin?"}
CanReview --> |No| ShowStaffError["Show 'Staff access required.'"]
CanReview --> |Yes| Allow["Render children"]
StaffCheck --> |No| Allow
```

**Diagram sources**
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)

**Section sources**
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)

### AuthProvider and useAuth (Authentication State Management)
- Initializes user and loading states.
- On mount:
  - Attempts to exchange legacy tokens if present.
  - Calls refresh to obtain a fresh profile via /auth/me/.
  - Subscribes to SESSION_EXPIRED_EVENT to clear local state.
- Actions:
  - login: Ensures CSRF, posts credentials to /auth/cookie/, stores access token, sets user.
  - register: Posts registration payload, then logs in.
  - setupAdmin: Creates first admin with X-Setup-Token header, stores token, sets user.
  - logout: Calls /auth/cookie/logout/ (skipAuthRefresh), clears token and user.
  - refresh: Optionally refreshes access token, fetches profile, handles errors by clearing state.

```mermaid
classDiagram
class AuthContextValue {
+CurrentUser user
+boolean loading
+login(email, password) CurrentUser
+register(payload) CurrentUser
+setupAdmin(payload, setupToken) CurrentUser
+logout() void
+refresh() void
}
class AuthProvider {
-CurrentUser user
-boolean loading
+render(children)
}
class useAuth {
+returns(AuthContextValue)
}
AuthProvider --> AuthContextValue : "provides"
useAuth --> AuthContextValue : "consumes"
```

**Diagram sources**
- [auth.tsx:16-149](file://frontend/src/components/auth.tsx#L16-L149)

**Section sources**
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

### HTTP Client Interceptors (CSRF, Bearer Token, Refresh Flow)
- Requests:
  - Attaches Authorization Bearer token from in-memory store unless skipAccessToken is true.
  - Adds X-CSRFToken header for non-safe methods after ensuring a CSRF token is available.
- Responses:
  - Captures CSRF token from response headers or body.
  - On 401, attempts refreshAccessToken() once, retries the original request, and notifies session expiration on failure.
- Utilities:
  - ensureCsrfToken(): Returns cached CSRF or fetches from /auth/csrf/.
  - refreshAccessToken(): Rotates httpOnly refresh cookie and returns new access token.
  - exchangeLegacySession(): Migrates legacy tokens to new session flow.

```mermaid
sequenceDiagram
participant UI as "Component"
participant Api as "api.ts"
participant Server as "Backend"
UI->>Api : api.post("/auth/cookie/", credentials)
Api->>Api : ensureCsrfToken()
Api->>Server : GET /auth/csrf/ (if needed)
Server-->>Api : CSRF token
Api->>Server : POST /auth/cookie/ (Bearer + CSRF)
Server-->>Api : {access, user}
Api->>Api : setToken(access)
Api-->>UI : user
Note over Api,Server : Later requests include Bearer token
Api->>Server : GET /orders/...
Server-->>Api : 401 Unauthorized
Api->>Api : refreshAccessToken()
Api->>Server : POST /auth/cookie/refresh/
Server-->>Api : {access}
Api->>Server : Retry original request with new token
Server-->>Api : Success response
```

**Diagram sources**
- [api.ts:116-179](file://frontend/src/lib/api.ts#L116-L179)
- [api.ts:196-237](file://frontend/src/lib/api.ts#L196-L237)

**Section sources**
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)

### Routing Integration and Examples
- App wraps all routes with QueryClientProvider, AuthProvider, and BrowserRouter.
- Public routes do not require authentication (e.g., home, catalogue, offers, order tracking).
- Protected routes wrap pages with RequireAuth:
  - staffOnly for review queue and certain admin order details.
  - adminOnly for settings, promotions, pricing, catalogue, sales, customers, users, and creating orders.

Examples of protecting routes:
- Wrap any route element with <RequireAuth staffOnly> or <RequireAuth adminOnly>.
- Preserve intended destination by relying on built-in redirect behavior when unauthenticated.

Checking user permissions:
- Use useAuth().user.is_shop_admin for owner-level checks.
- Use useAuth().user.can_review_orders for staff/approver checks.

Handling authentication errors:
- Use apiErrorMessage(error) to extract user-friendly messages from server responses or network errors.

**Section sources**
- [App.tsx:47-167](file://frontend/src/App.tsx#L47-L167)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)

## Dependency Analysis
- App depends on AuthProvider and RequireAuth to gate routes.
- RequireAuth depends on useAuth to read user and loading state.
- AuthProvider depends on api utilities for CSRF, token storage, refresh, and session migration.
- api depends on axios and shared types for CurrentUser.

```mermaid
graph LR
App["App.tsx"] --> Auth["auth.tsx"]
App --> Route["ProtectedRoute.tsx"]
Route --> Auth
Auth --> Api["api.ts"]
Api --> Types["types.ts"]
```

**Diagram sources**
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:460-476](file://frontend/src/lib/types.ts#L460-L476)

**Section sources**
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:460-476](file://frontend/src/lib/types.ts#L460-L476)

## Performance Considerations
- Loading state prevents rendering protected content before authentication resolves.
- CSRF token fetching is memoized per request cycle to avoid redundant calls.
- Refresh token rotation is deduplicated to prevent concurrent refresh storms.
- Guest order references are limited to a maximum of 50 entries in localStorage to keep storage bounded.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Session expired during navigation:
  - The client dispatches a session expiration event; AuthProvider clears local state. Ensure your UI reacts to this event or re-navigate to login.
- 401 Unauthorized on protected endpoints:
  - The interceptor attempts a single refresh; if it fails, the request is rejected and session is cleared. Verify the refresh cookie is present and valid.
- CSRF errors:
  - Ensure ensureCsrfToken() runs before mutating requests. The interceptor automatically injects X-CSRFToken for non-safe methods.
- Legacy token migration failures:
  - Exchange may fail temporarily; the short-lived bearer token can still load the profile. If exchange fails, the app falls back to normal refresh flow.

Useful utilities:
- apiErrorMessage(error): Extracts human-readable messages from Axios errors.

**Section sources**
- [api.ts:152-179](file://frontend/src/lib/api.ts#L152-L179)
- [api.ts:209-237](file://frontend/src/lib/api.ts#L209-L237)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)
- [auth.tsx:66-99](file://frontend/src/components/auth.tsx#L66-L99)

## Conclusion
The authentication layer combines a lightweight React Context provider, a robust route guard, and an Axios client with CSRF and refresh token support. It enforces role-based access, persists minimal session data securely, and integrates cleanly with backend JWT endpoints. By following the patterns shown here, you can protect routes, check permissions, and handle errors consistently across the application.

[No sources needed since this section summarizes without analyzing specific files]