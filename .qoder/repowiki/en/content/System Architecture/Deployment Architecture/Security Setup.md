# Security Setup

<cite>
**Referenced Files in This Document**
- [settings.py](file://backend/print_service/settings.py)
- [middleware.py](file://backend/print_service/middleware.py)
- [token_views.py](file://backend/apps/accounts/token_views.py)
- [serializers.py](file://backend/apps/accounts/serializers.py)
- [views.py](file://backend/apps/accounts/views.py)
- [nginx.conf](file://frontend/nginx.conf)
- [docker-compose.yml](file://docker-compose.yml)
- [Dockerfile](file://backend/Dockerfile)
- [.dockerignore](file://backend/.dockerignore)
- [DOCKER.md](file://DOCKER.md)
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
This document explains the security setup for the printingService deployment. It covers SSL/TLS termination, CORS and CSRF configuration, secure cookie handling, authentication with JWT and refresh cookies, guest user isolation, input validation, SQL injection prevention, XSS protection, security headers, rate limiting, access control, container hardening, secret management, vulnerability scanning, compliance considerations, and production monitoring. The guidance is grounded in the repository’s Django backend, Nginx frontend proxy, Docker Compose stack, and related configuration files.

## Project Structure
The deployment consists of:
- A React frontend served by Nginx inside a container.
- A Django + DRF backend served by Gunicorn inside a container.
- PostgreSQL and Redis as managed services.
- An external cloudflared tunnel acting as the public ingress target.

```mermaid
graph TB
Client["Browser"] --> Cloudflare["Cloudflare Tunnel"]
Cloudflare --> Frontend["Nginx (frontend)"]
Frontend --> Backend["Django + DRF (backend)"]
Backend --> DB["PostgreSQL"]
Backend --> Cache["Redis"]
```

**Diagram sources**
- [docker-compose.yml:91-124](file://docker-compose.yml#L91-L124)
- [docker-compose.yml:233-261](file://docker-compose.yml#L233-L261)
- [docker-compose.yml:263-301](file://docker-compose.yml#L263-L301)
- [nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)

**Section sources**
- [docker-compose.yml:1-318](file://docker-compose.yml#L1-L318)
- [nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [DOCKER.md:1-126](file://DOCKER.md#L1-L126)

## Core Components
- TLS termination occurs at the cloudflared tunnel; the frontend container exposes HTTP only.
- CORS is configured via environment variables and enforced on cookie endpoints.
- CSRF protection uses Django’s middleware plus explicit trusted origins.
- Authentication uses JWT with short-lived access tokens and an httpOnly refresh cookie for browsers.
- Guest sessions are isolated using scoped cookies and per-order verification.
- Input validation is performed through DRF serializers and endpoint-specific throttles.
- SQL injection is mitigated by Django ORM usage and parameterized queries.
- XSS protections include HSTS, content-type sniffing, referrer policy, and X-Frame-Options.
- Rate limiting is applied globally and per scope.
- Access control uses DRF permissions and shop-admin checks.
- Container images run as unprivileged users and exclude secrets from builds.
- Secrets are injected via environment variables and never committed.
- Monitoring includes structured JSON logs, request IDs, metrics token, and health checks.

**Section sources**
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:116-154](file://backend/print_service/settings.py#L116-L154)
- [settings.py:180-194](file://backend/print_service/settings.py#L180-L194)
- [settings.py:358-374](file://backend/print_service/settings.py#L358-L374)
- [token_views.py:23-28](file://backend/apps/accounts/token_views.py#L23-L28)
- [token_views.py:49-100](file://backend/apps/accounts/token_views.py#L49-L100)
- [token_views.py:119-239](file://backend/apps/accounts/token_views.py#L119-L239)
- [serializers.py:11-35](file://backend/apps/accounts/serializers.py#L11-L35)
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)
- [nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)
- [Dockerfile:40-55](file://backend/Dockerfile#L40-L55)
- [.dockerignore:1-19](file://backend/.dockerignore#L1-L19)

## Architecture Overview
The public surface is secured by the cloudflared tunnel. Nginx proxies API paths to the backend while blocking direct media access. Django enforces security headers, CORS, CSRF, and authentication. JWT access tokens are short-lived; browser clients use an httpOnly refresh cookie. Redis backs caches, Celery, and token blacklisting. PostgreSQL stores application data.

```mermaid
sequenceDiagram
participant Browser as "Browser"
participant Nginx as "Nginx"
participant Django as "Django"
participant Redis as "Redis"
participant DB as "PostgreSQL"
Browser->>Nginx : HTTPS request (tunnel)
Nginx->>Django : Proxy /api/*
Django->>Django : SecurityMiddleware, CORS, CSRF
alt Authenticated cookie flow
Django->>Redis : Validate refresh token / blacklist
Redis-->>Django : OK or revoked
Django->>DB : Query authenticated resources
DB-->>Django : Data
Django-->>Nginx : Response with X-CSRFToken
Nginx-->>Browser : Secure response
else Bearer flow
Django->>DB : Validate JWT claims
DB-->>Django : User context
Django-->>Nginx : Response
Nginx-->>Browser : Secure response
end
```

**Diagram sources**
- [nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:116-154](file://backend/print_service/settings.py#L116-L154)
- [token_views.py:119-239](file://backend/apps/accounts/token_views.py#L119-L239)
- [docker-compose.yml:91-124](file://docker-compose.yml#L91-L124)

## Detailed Component Analysis

### SSL/TLS Termination and Reverse Proxy
- Public traffic terminates at the cloudflared tunnel; the frontend container listens on HTTP.
- Nginx forwards essential headers including scheme, real IP, forwarded host, and request ID.
- Media paths are blocked at the proxy layer to prevent unauthorized static exposure.

```mermaid
flowchart TD
Start(["HTTPS to tunnel"]) --> Nginx["Nginx receives request"]
Nginx --> CheckPath{"Path matches /api/* ?"}
CheckPath --> |Yes| ProxyAPI["Proxy to backend"]
CheckPath --> |No| BlockMedia{"Path starts with /media/ ?"}
BlockMedia --> |Yes| Return404["Return 404"]
BlockMedia --> |No| ServeSPA["Serve SPA/static"]
ProxyAPI --> End(["Response"])
Return404 --> End
ServeSPA --> End
```

**Diagram sources**
- [nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [docker-compose.yml:233-261](file://docker-compose.yml#L233-L261)

**Section sources**
- [nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [DOCKER.md:1-126](file://DOCKER.md#L1-L126)

### CORS Configuration
- Allowed origins are read from environment variables and validated on sensitive cookie endpoints.
- Credentials are allowed where needed, and specific headers are exposed.
- Trusted origins also feed into CSRF origin checks.

Key behaviors:
- Cookie endpoints reject requests without a trusted Origin or Referer.
- Origins are derived from CORS_ALLOWED_ORIGINS, CSRF_TRUSTED_ORIGINS, and FRONTEND_URL.

**Section sources**
- [settings.py:180-194](file://backend/print_service/settings.py#L180-L194)
- [token_views.py:34-60](file://backend/apps/accounts/token_views.py#L34-L60)

### CSRF Protection
- Django’s CsrfViewMiddleware is enabled.
- CSRF_TRUSTED_ORIGINS must match production origins.
- Cookie-based endpoints explicitly protect state-changing operations and return X-CSRFToken.

Operational notes:
- Clients should fetch the CSRF token from the dedicated endpoint before mutating state.
- Health and metrics endpoints are exempt from HTTPS redirect but still pass through security middleware.

**Section sources**
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:180-194](file://backend/print_service/settings.py#L180-L194)
- [token_views.py:127-152](file://backend/apps/accounts/token_views.py#L127-L152)
- [settings.py:358-374](file://backend/print_service/settings.py#L358-L374)

### Secure Cookie Configuration
- Refresh cookie is httpOnly, secure when enabled, and scoped to a narrow path.
- SameSite is set to Lax by default; domain can be restricted.
- Cookie options are centralized and reused across login, refresh, and logout flows.

Security implications:
- Cookies are not sent cross-site unless explicitly allowed by SameSite policy.
- Secure flag ensures cookies are only transmitted over HTTPS.

**Section sources**
- [settings.py:151-158](file://backend/print_service/settings.py#L151-L158)
- [token_views.py:63-100](file://backend/apps/accounts/token_views.py#L63-L100)
- [docker-compose.yml:10-21](file://docker-compose.yml#L10-L21)

### Authentication Security: JWT and Session Management
- Default authentication class uses JWT.
- Access tokens are short-lived; refresh tokens rotate and are blacklisted after rotation.
- Browser clients receive an httpOnly refresh cookie; non-browser clients can use bearer tokens.
- Token refresh validates user existence and handles invalid/revoked tokens safely.
- Logout blacklists the current refresh token and clears the cookie.

```mermaid
classDiagram
class CookieTokenObtainView {
+post(request)
}
class CookieTokenRefreshView {
+post(request)
}
class CookieLogoutView {
+post(request)
}
class SafeTokenRefreshSerializer {
+validate(attrs)
}
class TrustedCookieView {
+initial(request)
}
CookieTokenObtainView --> TrustedCookieView : "inherits"
CookieTokenRefreshView --> TrustedCookieView : "inherits"
CookieLogoutView --> TrustedCookieView : "inherits"
CookieTokenRefreshView --> SafeTokenRefreshSerializer : "uses"
```

**Diagram sources**
- [token_views.py:119-239](file://backend/apps/accounts/token_views.py#L119-L239)

**Section sources**
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [token_views.py:23-28](file://backend/apps/accounts/token_views.py#L23-L28)
- [token_views.py:155-239](file://backend/apps/accounts/token_views.py#L155-L239)

### Guest User Isolation
- Guest access is time-bounded and uses a separate secure cookie setting.
- Guest order references are scoped; signed-in users see account orders, guests see only verified or recently created orders.
- Verification endpoints tie guest access to contact information and tracking identifiers.

Best practices:
- Keep guest cookies short-lived and secure.
- Avoid exposing guest order details beyond the intended reference.

**Section sources**
- [settings.py:283-284](file://backend/print_service/settings.py#L283-L284)
- [docker-compose.yml:10-21](file://docker-compose.yml#L10-L21)

### Input Validation, SQL Injection Prevention, and XSS Protection
- Input validation is enforced via DRF serializers with strict typing and length limits.
- Email uniqueness and UTM field constraints are validated server-side.
- Database interactions use Django ORM, which prevents SQL injection by design.
- XSS protections include HSTS, content-type sniffing disabled, referrer policy same-origin, and X-Frame-Options DENY.

Recommendations:
- Always validate and sanitize inputs at the serializer level.
- Avoid raw SQL; prefer ORM methods and parameterized queries.
- Ensure templates render escaped output.

**Section sources**
- [serializers.py:11-35](file://backend/apps/accounts/serializers.py#L11-L35)
- [settings.py:358-374](file://backend/print_service/settings.py#L358-L374)

### Security Headers
- HSTS is enabled in production with subdomains and preload flags configurable.
- Content-Type sniffing is disabled.
- Referrer policy is set to same-origin.
- X-Frame-Options is DENY.
- SecurityMiddleware is active in the middleware chain.

**Section sources**
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:358-374](file://backend/print_service/settings.py#L358-L374)

### Rate Limiting
- Global throttle rates are defined for checkout, tracking, upload, preview, auth, and estimate endpoints.
- Auth endpoints use a scoped throttle to limit brute-force attempts.
- Estimate endpoint has its own throttle class and test coverage.

Guidance:
- Tune rates based on observed traffic patterns.
- Monitor 429 responses and adjust scopes accordingly.

**Section sources**
- [settings.py:138-142](file://backend/print_service/settings.py#L138-L142)
- [token_views.py:23-25](file://backend/apps/accounts/token_views.py#L23-L25)

### Access Control Policies
- Default permission class is AllowAny at the framework level; individual views enforce stricter policies.
- Shop admin checks restrict administrative operations.
- Activity logging records changes to pricing rules and other sensitive actions.

Implementation notes:
- Apply explicit permission classes on every view.
- Use role checks for admin-only endpoints.

**Section sources**
- [settings.py:125-132](file://backend/print_service/settings.py#L125-L132)
- [views.py:1-41](file://backend/apps/accounts/views.py#L1-L41)

### Container Hardening and Secret Management
- Images run as an unprivileged user.
- Sensitive files (.env, logs, media, db.sqlite3) are excluded from the build context.
- Secrets are passed via environment variables; no secrets are baked into images.
- Health checks probe internal endpoints with appropriate headers.

Hardening checklist:
- Run containers as non-root.
- Use minimal base images.
- Pin dependencies and scan images regularly.
- Mount only necessary volumes.

**Section sources**
- [Dockerfile:40-55](file://backend/Dockerfile#L40-L55)
- [.dockerignore:1-19](file://backend/.dockerignore#L1-L19)
- [docker-compose.yml:10-90](file://docker-compose.yml#L10-L90)

### Vulnerability Scanning and Compliance
- Integrate image scanning into CI/CD pipelines.
- Scan Python dependencies and Node modules for known vulnerabilities.
- Enforce least privilege for service accounts and database credentials.
- Maintain audit trails for administrative changes.

Compliance considerations:
- Retain logs securely and redact sensitive fields.
- Encrypt backups and offsite storage keys.
- Align retention policies with business requirements.

[No sources needed since this section provides general guidance]

### Security Monitoring and Observability
- Structured JSON logging with request correlation IDs.
- Metrics endpoint protected by a token.
- Health checks for backend readiness and worker liveness.
- Exempt internal probes from HTTPS redirect to avoid dependency check failures.

Monitoring recommendations:
- Centralize logs and alert on error spikes.
- Track 4xx/5xx rates and throttle rejections.
- Monitor Redis and DB connectivity.

**Section sources**
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)
- [settings.py:381-426](file://backend/print_service/settings.py#L381-L426)
- [docker-compose.yml:109-124](file://docker-compose.yml#L109-L124)

## Dependency Analysis
The security controls span multiple layers:
- Nginx enforces proxy rules and blocks media exposure.
- Django middleware applies security headers, CORS, CSRF, and session handling.
- DRF authentication and throttling protect API endpoints.
- Redis supports caching, Celery, and token blacklisting.
- PostgreSQL stores application data with ORM-driven query safety.

```mermaid
graph LR
Nginx["Nginx"] --> Django["Django"]
Django --> DRF["DRF"]
DRF --> JWT["JWT"]
DRF --> Throttle["Throttling"]
Django --> Redis["Redis"]
Django --> DB["PostgreSQL"]
```

**Diagram sources**
- [nginx.conf:34-78](file://frontend/nginx.conf#L34-L78)
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [docker-compose.yml:91-124](file://docker-compose.yml#L91-L124)

**Section sources**
- [settings.py:58-68](file://backend/print_service/settings.py#L58-L68)
- [settings.py:125-149](file://backend/print_service/settings.py#L125-L149)
- [docker-compose.yml:91-124](file://docker-compose.yml#L91-L124)

## Performance Considerations
- Short-lived access tokens reduce exposure window and improve revocation effectiveness.
- Throttling protects expensive endpoints like uploads and estimates.
- Redis-backed cache and Celery broker ensure scalable background processing.
- Health checks and structured logging aid operational performance tuning.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- CORS errors on cookie endpoints: ensure Origin or Referer matches allowed origins and that CSRF_TRUSTED_ORIGINS includes the frontend origin.
- Missing CSRF token: call the CSRF token endpoint before state-changing requests.
- 401/403 on refresh: verify refresh token validity and that it has not been blacklisted.
- Health check failures: confirm X-Forwarded-Proto header and that the backend is reachable internally.
- Logging gaps: ensure request_id is propagated and that log levels are set appropriately.

**Section sources**
- [token_views.py:49-100](file://backend/apps/accounts/token_views.py#L49-L100)
- [token_views.py:127-152](file://backend/apps/accounts/token_views.py#L127-L152)
- [settings.py:358-374](file://backend/print_service/settings.py#L358-L374)
- [middleware.py:19-67](file://backend/print_service/middleware.py#L19-L67)

## Conclusion
The printingService deployment implements a layered security model: TLS termination at the tunnel, hardened Nginx proxy, Django security middleware, strict CORS and CSRF enforcement, JWT with secure refresh cookies, robust input validation, ORM-based SQL safety, comprehensive security headers, rate limiting, and access control. Containers run as unprivileged users, secrets are injected via environment variables, and observability is provided through structured logs, request IDs, and health checks. Following these practices helps maintain a secure, compliant, and observable production environment.