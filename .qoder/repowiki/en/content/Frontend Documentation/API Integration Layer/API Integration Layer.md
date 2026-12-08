# API Integration Layer

<cite>
**Referenced Files in This Document**
- [api.ts](file://frontend/src/lib/api.ts)
- [auth.tsx](file://frontend/src/components/auth.tsx)
- [types.ts](file://frontend/src/lib/types.ts)
- [AsyncBoundary.tsx](file://frontend/src/components/AsyncBoundary.tsx)
- [package.json](file://frontend/package.json)
- [openapi.spec](file://openapi.spec)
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
This document explains the frontend API integration layer for the printing service application. It covers HTTP client configuration, request/response handling, authentication with JWT and CSRF protection, error management, caching via TanStack Query, loading states, retry logic, and real-time considerations. The goal is to help developers understand how API calls are made, how tokens are managed, and how errors and loading states are surfaced consistently across the UI.

## Project Structure
The API integration layer lives primarily under the frontend source tree:
- HTTP client and interceptors: `frontend/src/lib/api.ts`
- Authentication context and flows: `frontend/src/components/auth.tsx`
- Shared TypeScript types used by API responses and requests: `frontend/src/lib/types.ts`
- Async boundary component for consistent loading/error states: `frontend/src/components/AsyncBoundary.tsx`
- Dependencies including Axios and TanStack Query: `frontend/package.json`
- External Epson Connect OpenAPI specification (for reference): `openapi.spec`

```mermaid
graph TB
subgraph "Frontend"
A["Auth Context<br/>components/auth.tsx"]
B["HTTP Client & Interceptors<br/>lib/api.ts"]
C["Shared Types<br/>lib/types.ts"]
D["Async Boundary<br/>components/AsyncBoundary.tsx"]
E["TanStack Query + Axios<br/>package.json"]
end
subgraph "Backend"
F["Django REST APIs"]
end
A --> B
B --> F
A --> F
D --> B
C --> A
C --> B
E --> B
```

**Diagram sources**
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [types.ts:1-703](file://frontend/src/lib/types.ts#L1-L703)
- [AsyncBoundary.tsx:1-45](file://frontend/src/components/AsyncBoundary.tsx#L1-L45)
- [package.json:1-55](file://frontend/package.json#L1-L55)

**Section sources**
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [types.ts:1-703](file://frontend/src/lib/types.ts#L1-L703)
- [AsyncBoundary.tsx:1-45](file://frontend/src/components/AsyncBoundary.tsx#L1-L45)
- [package.json:1-55](file://frontend/package.json#L1-L55)

## Core Components
- HTTP client (`api.ts`)
  - Base URL from environment variables or fallback.
  - Two Axios instances: a session-scoped client for CSRF and cookie-based auth, and a shared `api` client for authenticated requests.
  - Request interceptor attaches Bearer token and CSRF header; response interceptor handles CSRF headers and automatic token refresh on 401.
  - Token storage is in-memory only; legacy token migration bridge provided.
  - Centralized error message extraction utility.
- Authentication context (`auth.tsx`)
  - Provides login, register, setup admin, logout, and profile refresh.
  - Restores session on app start, supports legacy bearer exchange, and listens for session expiration events.
- Shared types (`types.ts`)
  - Strongly typed models for orders, users, quotes, promotions, sales, Epson status, etc., consumed by API consumers.
- Async boundary (`AsyncBoundary.tsx`)
  - Standardizes loading skeletons, empty state, and error presentation with optional retry.

**Section sources**
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [types.ts:1-703](file://frontend/src/lib/types.ts#L1-L703)
- [AsyncBoundary.tsx:1-45](file://frontend/src/components/AsyncBoundary.tsx#L1-L45)

## Architecture Overview
The integration architecture centers around a single Axios instance with global interceptors that enforce authentication and CSRF rules. The Auth provider coordinates token lifecycle and user profile synchronization. TanStack Query is used throughout the app to cache and refetch data, while the AsyncBoundary ensures consistent UI states.

```mermaid
sequenceDiagram
participant UI as "React Component"
participant AQ as "TanStack Query"
participant AC as "Auth Context"
participant AX as "Axios Instance"
participant BE as "Backend API"
UI->>AQ : Use query/mutation
AQ->>AX : GET /auth/me/
AX->>AX : Attach Bearer + CSRF
AX->>BE : HTTP Request
BE-->>AX : Response (may set X-CSRFToken)
AX-->>AQ : Data
AQ-->>UI : Render data
Note over AX,BE : On 401, interceptor refreshes token once and retries
```

**Diagram sources**
- [api.ts:138-237](file://frontend/src/lib/api.ts#L138-L237)
- [auth.tsx:49-99](file://frontend/src/components/auth.tsx#L49-L99)

## Detailed Component Analysis

### HTTP Client and Interceptors (`api.ts`)
Responsibilities:
- Base URL configuration and CSRF token acquisition.
- In-memory access token management with legacy token migration.
- Automatic Bearer injection and CSRF header attachment for non-safe methods.
- Response-side CSRF header capture.
- Automatic 401 handling: refresh access token via cookie endpoint, then retry once.
- Error normalization helper for user-friendly messages.

Key behaviors:
- `ensureCsrfToken()` fetches or reads CSRF token from cookies or server response.
- `refreshAccessToken()` rotates the httpOnly refresh cookie and returns a new in-memory access token.
- `exchangeLegacySession()` migrates old bearer tokens to the new cookie flow.
- `isAuthEndpoint()` prevents refresh loops on auth endpoints.
- `apiErrorMessage()` extracts readable error strings from Axios errors.

```mermaid
flowchart TD
Start(["Request"]) --> CheckToken{"Has Bearer?"}
CheckToken --> |Yes| AddBearer["Add Authorization header"]
CheckToken --> |No| SkipBearer["Skip Bearer"]
AddBearer --> MethodCheck{"Method safe?"}
SkipBearer --> MethodCheck
MethodCheck --> |GET/HEAD/OPTIONS| SendReq["Send request"]
MethodCheck --> |Other| EnsureCSRF["Ensure CSRF token"]
EnsureCSRF --> AddCSRF["Attach X-CSRFToken"]
AddCSRF --> SendReq
SendReq --> Resp{"Status 401?"}
Resp --> |No| ReturnResp["Return response"]
Resp --> |Yes| Refresh{"Can refresh?"}
Refresh --> |Yes| DoRefresh["Call refresh endpoint"]
DoRefresh --> Retry["Retry original request once"]
Retry --> ReturnResp
Refresh --> |No| Reject["Reject with error"]
```

**Diagram sources**
- [api.ts:114-237](file://frontend/src/lib/api.ts#L114-L237)

**Section sources**
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)

### Authentication Flow (`auth.tsx`)
Responsibilities:
- Provide login, register, setup admin, logout, and profile refresh.
- Restore session on mount: try legacy token exchange, otherwise refresh via cookie and load `/auth/me/`.
- Listen for `SESSION_EXPIRED_EVENT` to clear local state.

Flow highlights:
- Login posts to `/auth/cookie/`, sets in-memory token, and updates user.
- Logout posts to `/auth/cookie/logout/` and clears local state even if network fails.
- Setup admin creates first admin account and logs in.

```mermaid
sequenceDiagram
participant User as "User"
participant AC as "Auth Context"
participant AX as "Axios Instance"
participant BE as "Backend API"
User->>AC : login(email, password)
AC->>AX : POST /auth/cookie/
AX->>BE : Request with CSRF
BE-->>AX : {access, user}
AX-->>AC : Response
AC->>AC : setToken(access), setUser(user)
User->>AC : logout()
AC->>AX : POST /auth/cookie/logout/
AX-->>AC : Done
AC->>AC : Clear token and user
```

**Diagram sources**
- [auth.tsx:49-150](file://frontend/src/components/auth.tsx#L49-L150)
- [api.ts:156-194](file://frontend/src/lib/api.ts#L156-L194)

**Section sources**
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [api.ts:156-194](file://frontend/src/lib/api.ts#L156-L194)

### Loading States and Error Boundaries (`AsyncBoundary.tsx`)
Responsibilities:
- Consistent skeleton rendering during loading.
- Empty state after successful but empty results.
- Error presentation with optional retry action.

Usage pattern:
- Wrap list/detail screens to declare isLoading, error, isEmpty, skeleton, empty, children, and onRetry.
- Ensures predictable UX across pages.

```mermaid
flowchart TD
S(["Render"]) --> L{"isLoading?"}
L --> |Yes| ShowSkeleton["Show Skeleton"]
L --> |No| E{"error?"}
E --> |Yes| ShowError["Show Error + Retry"]
E --> |No| K{"isEmpty?"}
K --> |Yes| ShowEmpty["Show Empty State"]
K --> |No| Children["Render Children"]
```

**Diagram sources**
- [AsyncBoundary.tsx:1-45](file://frontend/src/components/AsyncBoundary.tsx#L1-L45)

**Section sources**
- [AsyncBoundary.tsx:1-45](file://frontend/src/components/AsyncBoundary.tsx#L1-L45)

### Caching with TanStack Query
- TanStack Query is included in dependencies and is intended to be used for all data fetching to provide caching, background refetching, and optimistic updates.
- Recommended patterns:
  - Use `useQuery` for read operations with stable keys per resource.
  - Use `useMutation` for writes; invalidate related queries on success.
  - Configure `staleTime` and `gcTime` based on data volatility.
  - Combine with `AsyncBoundary` to present unified loading and error states.

[No sources needed since this section provides general guidance]

### Request/Response Handling and Error Management
- Requests:
  - Bearer token attached automatically when available.
  - CSRF header added for non-safe methods using `ensureCsrfToken()`.
- Responses:
  - CSRF token captured from response headers or body.
  - On 401, the interceptor attempts one refresh and retries once; otherwise rejects.
- Errors:
  - `apiErrorMessage()` normalizes server payloads and network errors into user-friendly strings.

**Section sources**
- [api.ts:138-252](file://frontend/src/lib/api.ts#L138-L252)

### Making API Calls
- For reading data, use TanStack Query with an axios call through the shared `api` instance.
- For mutations, use `useMutation` and handle errors via `apiErrorMessage()`.
- Always wrap UI with `AsyncBoundary` to show loading, empty, and error states consistently.

[No sources needed since this section provides general guidance]

### Managing Global State
- Authentication state is centralized in `AuthProvider`:
  - `user` and `loading` exposed via context.
  - `login`, `register`, `setupAdmin`, `logout`, and `refresh` functions.
- Access token is kept in memory; no persistence to localStorage/sessionStorage.
- Legacy token migration is supported via `exchangeLegacySession()`.

**Section sources**
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [api.ts:62-194](file://frontend/src/lib/api.ts#L62-L194)

### Real-Time Updates and WebSockets
- No WebSocket implementation is present in the analyzed files.
- If real-time updates are required, consider adding a WebSocket client alongside TanStack Query for live notifications, while keeping HTTP for authoritative state changes.

[No sources needed since this section provides general guidance]

## Dependency Analysis
- Axios is used for HTTP communication and configured with base URL and interceptors.
- TanStack Query is declared as a dependency and should be used for caching and data synchronization.
- Shared types define contracts between frontend and backend, reducing integration friction.

```mermaid
graph LR
P["package.json"] --> AX["axios"]
P --> TQ["@tanstack/react-query"]
AX --> API["lib/api.ts"]
TQ --> UI["Components"]
API --> TYPES["lib/types.ts"]
```

**Diagram sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:1-703](file://frontend/src/lib/types.ts#L1-L703)

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:1-703](file://frontend/src/lib/types.ts#L1-L703)

## Performance Considerations
- Prefer TanStack Query for caching and deduplication of requests.
- Keep tokens in memory to avoid unnecessary persistence overhead.
- Use `staleTime` and `refetchOnWindowFocus` judiciously to balance freshness and network usage.
- Avoid redundant re-renders by memoizing derived values and using proper query keys.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- 401 Unauthorized:
  - The interceptor will attempt to refresh the access token once. If refresh fails, it clears the token and dispatches `SESSION_EXPIRED_EVENT`.
  - Ensure the backend sets the refresh cookie correctly and that CSRF is available.
- Missing CSRF token:
  - Verify `/auth/csrf/` is reachable and returns a valid token.
  - Confirm `withCredentials: true` is set (already configured).
- Network errors:
  - `apiErrorMessage()` returns a friendly message for network failures; check connectivity and CORS settings.
- Session not restored:
  - Ensure legacy token exchange path is handled or that `/auth/me/` is reachable after refresh.

**Section sources**
- [api.ts:114-237](file://frontend/src/lib/api.ts#L114-L237)
- [auth.tsx:49-99](file://frontend/src/components/auth.tsx#L49-L99)

## Conclusion
The API integration layer provides a robust foundation for secure, maintainable HTTP communication:
- Centralized Axios configuration with automatic authentication and CSRF handling.
- Clean separation of concerns via Auth context and shared types.
- Consistent UI states through AsyncBoundary and TanStack Query caching.
- Clear error handling and retry logic for resilient user experiences.

Adopt these patterns to keep API interactions predictable, secure, and performant across the application.