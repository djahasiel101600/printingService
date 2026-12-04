# Security Hardening

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [views.py](file://backend/apps/accounts/views.py)
- [token_views.py](file://backend/apps/accounts/token_views.py)
- [serializers.py](file://backend/apps/accounts/serializers.py)
- [nginx.conf](file://frontend/nginx.conf)
- [openapi.spec](file://openapi.spec)
- [test_estimate.py](file://backend/apps/orders/test_estimate.py)
- [tests.py](file://backend/apps/printing/tests.py)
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
This document provides production-grade security hardening guidance for the printing service. It covers SSL/TLS termination, CORS and CSRF protection, JWT token handling, input validation, API rate limiting, security headers, file upload restrictions, database encryption, secure inter-service communication, audit procedures, vulnerability scanning, and compliance considerations. The guidance is grounded in the repository’s configuration and implementation details.

## Project Structure
The backend is a Django application using Django REST Framework and SimpleJWT. A frontend serves static assets through Nginx and proxies API traffic to the backend. Configuration is centralized in settings, with environment-driven toggles for production behavior. Authentication flows support both Bearer tokens and browser cookie sessions. File uploads are constrained by size limits and validated through serializers and tests. External integrations (Epson, PayMongo) are configured via environment variables.

```mermaid
graph TB
Client["Browser / API Client"] --> Nginx["Nginx Reverse Proxy"]
Nginx --> Backend["Django REST API"]
Backend --> DB["PostgreSQL or SQLite"]
Backend --> Redis["Redis Cache / Broker"]
Backend --> Epson["Epson Connect API"]
Backend --> PayMongo["PayMongo Webhooks"]
```

**Diagram sources**
- [nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:200-221](file://backend/print_service/settings.py#L200-L221)
- [settings.py:297-325](file://backend/print_service/settings.py#L297-L325)

**Section sources**
- [settings.py:1-428](file://backend/print_service/settings.py#L1-L428)
- [nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)

## Core Components
- Security middleware and headers: Django SecurityMiddleware, X-Frame-Options, HSTS, content-type sniffing, referrer policy, session and CSRF cookie flags.
- CORS and CSRF: Allowed origins, credentials, exposed headers, trusted origins, CSRF token endpoints, and cookie-based session helpers.
- JWT lifecycle: Short-lived access tokens, rotating refresh tokens, blacklist enforcement, and secure cookie options.
- Rate limiting: Scoped throttle rates for auth, checkout, tracking, upload, preview, estimate.
- Input validation: Password validators, serializer-level checks, strict parsing classes, and upload size limits.
- File upload controls: Memory/disk limits, retention policies, staging root, and max file counts/sizes.
- Database configuration: Postgres vs SQLite selection, connection timeouts, and field encryption key exposure.
- Inter-service communication: Forwarded protocol header, proxy headers, webhook alias, and external API base URLs.

**Section sources**
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:119-149](file://backend/print_service/settings.py#L119-L149)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)
- [settings.py:349-356](file://backend/print_service/settings.py#L349-L356)
- [settings.py:207-221](file://backend/print_service/settings.py#L207-L221)
- [nginx.conf:40-78](file://frontend/nginx.conf#L40-L78)

## Architecture Overview
The reverse proxy terminates TLS and forwards requests with standardized headers. Django enforces security headers, CORS, CSRF, authentication, and throttling. Browser clients may use a secure httpOnly refresh cookie; non-browser clients use Bearer tokens. Sensitive operations validate inputs and enforce role-based permissions. External calls use HTTPS endpoints configured via environment variables.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Nginx as "Nginx"
participant DRF as "Django REST Framework"
participant Auth as "Auth Views"
participant Token as "Token Helpers"
participant DB as "Database"
Client->>Nginx : HTTPS request
Nginx->>DRF : Proxy with forwarded headers
DRF->>DRF : SecurityMiddleware + CORS + CSRF
alt Cookie session flow
DRF->>Auth : Login/Refresh
Auth->>Token : Set refresh cookie
Token-->>DRF : X-CSRFToken
DRF-->>Client : 200 OK + Secure Cookie
else Bearer flow
DRF->>Auth : Validate JWT
Auth-->>DRF : User context
DRF-->>Client : JSON response
end
DRF->>DB : Persist data
```

**Diagram sources**
- [nginx.conf:40-78](file://frontend/nginx.conf#L40-L78)
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [token_views.py:119-239](file://backend/apps/accounts/token_views.py#L119-L239)

## Detailed Component Analysis

### SSL/TLS Termination and Security Headers
- TLS termination occurs at the reverse proxy; Django trusts the forwarded protocol header for correct URL generation and CSRF checks behind proxies.
- Production enables secure redirects, HSTS with subdomains and preload, content-type sniffing prevention, same-origin referrer policy, and secure session/CSRF cookies.
- Health and metrics endpoints are exempt from redirect to allow dependency checks before full TLS-dependent validation.

```mermaid
flowchart TD
Start(["Request Received"]) --> CheckTLS{"Is HTTPS?"}
CheckTLS --> |No| Redirect["Redirect to HTTPS<br/>except health/metrics"]
CheckTLS --> |Yes| ApplyHeaders["Apply HSTS, NOSNIFF,<br/>SAME-ORIGIN Referrer,<br/>Secure Cookies"]
ApplyHeaders --> Serve["Serve Response"]
Redirect --> Serve
```

**Diagram sources**
- [settings.py:189-193](file://backend/print_service/settings.py#L189-L193)
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)

**Section sources**
- [settings.py:189-193](file://backend/print_service/settings.py#L189-L193)
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)

### CORS and CSRF Protection
- CORS allows explicit origins, supports credentials, and exposes CSRF and request ID headers.
- Trusted origins include configured CORS and CSRF trusted origins plus the frontend origin derived from FRONTEND_URL.
- Cookie-based endpoints require a trusted Origin or Referer; missing or null origins are rejected.
- CSRF tokens are issued and echoed via dedicated endpoints; cookie login sets the token on responses.

```mermaid
flowchart TD
Req(["Incoming Request"]) --> ReadOrigin["Read Origin/Referer"]
ReadOrigin --> Allowed{"Origin allowed?"}
Allowed --> |No| Deny["403 Forbidden"]
Allowed --> |Yes| CSRFCheck["Validate CSRF if state-changing"]
CSRFCheck --> Pass["Proceed to View"]
```

**Diagram sources**
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [token_views.py:34-61](file://backend/apps/accounts/token_views.py#L34-L61)
- [token_views.py:127-152](file://backend/apps/accounts/token_views.py#L127-L152)

**Section sources**
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)
- [token_views.py:34-61](file://backend/apps/accounts/token_views.py#L34-L61)
- [token_views.py:127-152](file://backend/apps/accounts/token_views.py#L127-L152)

### JWT Token Security
- Access tokens have short lifetimes; refresh tokens rotate and are blacklisted after rotation.
- Browser sessions store only the refresh token in an httpOnly, secure, SameSite cookie scoped to a specific path/domain.
- Non-browser clients use Bearer tokens; legacy bearer exchange is gated by a feature flag.
- Refresh token validation rejects invalid or revoked tokens and ensures the account still exists.

```mermaid
classDiagram
class TokenHelpers {
+set_refresh_cookie(response, token)
+clear_refresh_cookie(response)
+maybe_set_refresh_cookie(request, response, token)
+revoke_user_refresh_tokens(user) int
}
class CookieLogin {
+post(request) Response
}
class CookieRefresh {
+post(request) Response
}
class CookieLogout {
+post(request) Response
}
CookieLogin --> TokenHelpers : "uses"
CookieRefresh --> TokenHelpers : "uses"
CookieLogout --> TokenHelpers : "uses"
```

**Diagram sources**
- [settings.py:144-159](file://backend/print_service/settings.py#L144-L159)
- [token_views.py:63-116](file://backend/apps/accounts/token_views.py#L63-L116)
- [token_views.py:139-239](file://backend/apps/accounts/token_views.py#L139-L239)

**Section sources**
- [settings.py:144-159](file://backend/print_service/settings.py#L144-L159)
- [token_views.py:63-116](file://backend/apps/accounts/token_views.py#L63-L116)
- [token_views.py:139-239](file://backend/apps/accounts/token_views.py#L139-L239)

### Input Validation and Password Policy
- Passwords must meet minimum length and common password rules; serializers invoke Django’s password validators.
- Registration and setup create users with enforced roles and verified email states where applicable.
- Staff creation requires a password; updates can omit it to preserve existing credentials.
- Email uniqueness is enforced across case-insensitive lookups.

```mermaid
flowchart TD
Submit(["Register/Setup/Update"]) --> Validate["Serializer Validation"]
Validate --> PasswordOK{"Password valid?"}
PasswordOK --> |No| Error["Return validation errors"]
PasswordOK --> |Yes| Persist["Persist user record"]
Persist --> Done(["Success"])
```

**Diagram sources**
- [settings.py:119-123](file://backend/print_service/settings.py#L119-L123)
- [serializers.py:11-54](file://backend/apps/accounts/serializers.py#L11-L54)
- [serializers.py:57-88](file://backend/apps/accounts/serializers.py#L57-L88)
- [serializers.py:163-217](file://backend/apps/accounts/serializers.py#L163-L217)

**Section sources**
- [settings.py:119-123](file://backend/print_service/settings.py#L119-L123)
- [serializers.py:11-54](file://backend/apps/accounts/serializers.py#L11-L54)
- [serializers.py:57-88](file://backend/apps/accounts/serializers.py#L57-L88)
- [serializers.py:163-217](file://backend/apps/accounts/serializers.py#L163-L217)

### API Rate Limiting
- Scoped throttle rates protect auth, checkout, tracking, upload, preview, and estimate endpoints.
- Estimate endpoint has a per-process cache-backed throttle tested to allow a fixed number of requests per minute.
- Throttling reduces abuse on sensitive and resource-intensive operations.

```mermaid
flowchart TD
Req(["Estimate Request"]) --> CheckRate["Scoped Throttle Check"]
CheckRate --> Allowed{"Within limit?"}
Allowed --> |Yes| Process["Count pages / return estimate"]
Allowed --> |No| Block["429 Too Many Requests"]
```

**Diagram sources**
- [settings.py:138-142](file://backend/print_service/settings.py#L138-L142)
- [test_estimate.py:108-121](file://backend/apps/orders/test_estimate.py#L108-L121)

**Section sources**
- [settings.py:138-142](file://backend/print_service/settings.py#L138-L142)
- [test_estimate.py:108-121](file://backend/apps/orders/test_estimate.py#L108-L121)

### File Upload Restrictions
- Global memory and disk upload sizes are bounded by order and per-file limits.
- Retention policies purge uploaded files after completion; staging root isolates temporary artifacts.
- Tests verify safe content-type detection, filename sanitization, and transcoding of unsupported formats.

```mermaid
flowchart TD
Upload(["File Upload"]) --> SizeCheck{"Under limits?"}
SizeCheck --> |No| Reject["Reject oversized payload"]
SizeCheck --> |Yes| Validate["Validate type/name/content"]
Validate --> Store["Store in staging/media"]
Store --> Purge["Purge after retention window"]
```

**Diagram sources**
- [settings.py:349-356](file://backend/print_service/settings.py#L349-L356)
- [settings.py:371-374](file://backend/print_service/settings.py#L371-L374)
- [tests.py:91-164](file://backend/apps/printing/tests.py#L91-L164)

**Section sources**
- [settings.py:349-356](file://backend/print_service/settings.py#L349-L356)
- [settings.py:371-374](file://backend/print_service/settings.py#L371-L374)
- [tests.py:91-164](file://backend/apps/printing/tests.py#L91-L164)

### Database Encryption and Storage
- Field encryption key is loaded from environment; ensure it is never committed and rotated securely.
- Postgres is preferred in production; connection parameters and timeouts are configurable.
- Logging avoids raw SQL output to prevent accidental leakage of sensitive data.

```mermaid
flowchart TD
Config(["Environment Variables"]) --> LoadKey["Load FIELD_ENCRYPTION_KEY"]
LoadKey --> Encrypt["Encrypt sensitive fields"]
Encrypt --> Store["Persist to DB"]
Store --> Audit["Log events without secrets"]
```

**Diagram sources**
- [settings.py:207-221](file://backend/print_service/settings.py#L207-L221)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:387-426](file://backend/print_service/settings.py#L387-L426)

**Section sources**
- [settings.py:207-221](file://backend/print_service/settings.py#L207-L221)
- [settings.py:89-114](file://backend/print_service/settings.py#L89-L114)
- [settings.py:387-426](file://backend/print_service/settings.py#L387-L426)

### Secure Communication Between Services
- Nginx forwards standard proxy headers including real IP, forwarded host/proto, and request ID.
- Django trusts the forwarded protocol header when behind a reverse proxy or tunnel.
- External APIs (Epson, PayMongo) are accessed over HTTPS using configured base URLs and secrets.

```mermaid
graph LR
Nginx["Nginx"] -- "X-Forwarded-* headers" --> Django["Django"]
Django -- "HTTPS" --> Epson["Epson Connect"]
Django -- "HTTPS" --> PayMongo["PayMongo"]
```

**Diagram sources**
- [nginx.conf:40-78](file://frontend/nginx.conf#L40-L78)
- [settings.py:189-193](file://backend/print_service/settings.py#L189-L193)
- [settings.py:297-325](file://backend/print_service/settings.py#L297-L325)

**Section sources**
- [nginx.conf:40-78](file://frontend/nginx.conf#L40-L78)
- [settings.py:189-193](file://backend/print_service/settings.py#L189-L193)
- [settings.py:297-325](file://backend/print_service/settings.py#L297-L325)

### Security Audit Procedures and Compliance
- Activity logging captures administrative actions such as staff changes and pricing rule updates, including before/after snapshots and failure reasons.
- Setup is one-time and protected by a token; bootstrap state prevents repeated initialization.
- OpenAPI documentation includes examples of device tokens and API keys for external integrations; treat these as secrets.

```mermaid
flowchart TD
Action(["Admin Action"]) --> Log["Record activity log"]
Log --> Snapshot["Capture before/after state"]
Snapshot --> Outcome["Mark success/failure"]
Outcome --> Review["Audit review and alerting"]
```

**Diagram sources**
- [views.py:283-306](file://backend/apps/accounts/views.py#L283-L306)
- [views.py:350-412](file://backend/apps/accounts/views.py#L350-L412)
- [openapi.spec:3079-3085](file://openapi.spec#L3079-L3085)

**Section sources**
- [views.py:283-306](file://backend/apps/accounts/views.py#L283-L306)
- [views.py:350-412](file://backend/apps/accounts/views.py#L350-L412)
- [openapi.spec:3079-3085](file://openapi.spec#L3079-L3085)

## Dependency Analysis
- Middleware chain enforces request ID propagation, CORS, security headers, sessions, CSRF, authentication, messages, and clickjacking protection.
- REST framework defaults include JWT authentication, pagination, exception handler, parsers, and scoped throttles.
- SimpleJWT integrates token blacklist for refresh rotation and revocation.
- CORS and CSRF trusted origins are merged with the frontend origin for robust browser session validation.

```mermaid
graph TB
MW["Middleware Chain"] --> CORS["CORS Middleware"]
MW --> SEC["SecurityMiddleware"]
MW --> CSRF["CsrfViewMiddleware"]
MW --> AUTH["AuthenticationMiddleware"]
DRF["REST Framework"] --> JWT["SimpleJWT"]
DRF --> THROTTLE["Scoped Throttles"]
```

**Diagram sources**
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:125-142](file://backend/print_service/settings.py#L125-L142)
- [settings.py:144-149](file://backend/print_service/settings.py#L144-L149)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)

**Section sources**
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:125-142](file://backend/print_service/settings.py#L125-L142)
- [settings.py:144-149](file://backend/print_service/settings.py#L144-L149)
- [settings.py:180-193](file://backend/print_service/settings.py#L180-L193)

## Performance Considerations
- Keep access tokens short-lived to reduce exposure windows.
- Use Redis-backed cache and broker for scalable throttling and task coordination.
- Bound Celery task time limits relative to external upload timeouts to avoid premature worker termination.
- Enable gzip compression at the reverse proxy for supported content types.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- If browser login fails with CSRF errors, ensure the client obtains the CSRF token and sends it with state-changing requests.
- If refresh token rotation fails, check that the blacklist is enabled and tokens are being invalidated on password changes or logout.
- For upload rejections, verify per-file and total upload limits and that content types match expected payloads.
- When behind a reverse proxy, confirm forwarded proto headers and trusted origins are correctly set.

**Section sources**
- [token_views.py:127-152](file://backend/apps/accounts/token_views.py#L127-L152)
- [settings.py:358-375](file://backend/print_service/settings.py#L358-L375)
- [settings.py:349-356](file://backend/print_service/settings.py#L349-L356)
- [nginx.conf:40-78](file://frontend/nginx.conf#L40-L78)

## Conclusion
Production hardening relies on disciplined configuration: terminate TLS at the edge, enforce strict CORS and CSRF, minimize JWT lifetime, validate all inputs, limit rates and uploads, encrypt sensitive fields, and log auditable events. Regularly scan dependencies, rotate secrets, and verify compliance with organizational policies. The repository’s settings and views provide a strong foundation; extend it with monitoring, secret management, and periodic security reviews.