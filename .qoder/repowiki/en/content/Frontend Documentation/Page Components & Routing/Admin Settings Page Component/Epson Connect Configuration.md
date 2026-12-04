# Epson Connect Configuration

<cite>
**Referenced Files in This Document**
- [AdminSettingsPage.tsx](file://frontend/src/pages/AdminSettingsPage.tsx)
- [EpsonCallbackPage.tsx](file://frontend/src/pages/EpsonCallbackPage.tsx)
- [views.py](file://backend/apps/printing/views.py)
- [epson.py](file://backend/apps/printing/epson.py)
- [SETUP.md](file://SETUP.md)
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
This document explains the Epson Connect configuration section on the Admin Settings page. It covers:
- The mock mode toggle that simulates printer responses without a real device.
- The connection test that validates Epson API credentials and printer connectivity.
- The two-step Epson Connect v2 device authorization flow using an OAuth-like code exchange.
- Status monitoring for device connection state, refresh token source, and redirect URI requirements.
- Troubleshooting guidance for integration issues, network problems, and credential validation failures.

## Project Structure
The Epson Connect configuration spans the frontend settings page, the Epson callback page, and backend views plus the Epson client implementation.

```mermaid
graph TB
subgraph "Frontend"
A["AdminSettingsPage.tsx"]
B["EpsonCallbackPage.tsx"]
end
subgraph "Backend"
C["views.py<br/>EpsonStatusView / EpsonAuthUrlView / EpsonExchangeCodeView / EpsonTestConnectionView"]
D["epson.py<br/>EpsonClient<br/>authorization URL, code exchange, token caching"]
end
E["Epson Connect API v2"]
A --> C
B --> C
C --> D
D --> E
```

**Diagram sources**
- [AdminSettingsPage.tsx:41-262](file://frontend/src/pages/AdminSettingsPage.tsx#L41-L262)
- [EpsonCallbackPage.tsx:21-130](file://frontend/src/pages/EpsonCallbackPage.tsx#L21-L130)
- [views.py:77-228](file://backend/apps/printing/views.py#L77-L228)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)

**Section sources**
- [AdminSettingsPage.tsx:41-262](file://frontend/src/pages/AdminSettingsPage.tsx#L41-L262)
- [EpsonCallbackPage.tsx:21-130](file://frontend/src/pages/EpsonCallbackPage.tsx#L21-L130)
- [views.py:77-228](file://backend/apps/printing/views.py#L77-L228)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)

## Core Components
- Mock Mode Toggle
  - Located in the Epson Connect card. When enabled, tests and printing use simulated responses instead of contacting Epson.
  - The switch value is passed to the connection test endpoint so the same UI can validate either live or mock behavior.

- Connection Testing
  - Calls the backend test endpoint with the current mock mode flag.
  - Returns per-test results for application token, device token, device info, and capabilities, plus an overall status.

- Device Authorization Flow
  - Step 1: Generate an authorization URL backed by Epson’s auth server. The backend pre-flights application credentials before returning the URL.
  - Step 2: Exchange the returned code for access and refresh tokens. On success, the refresh token is persisted and the pending state is cleared.

- Status Monitoring
  - Displays whether a device is connected, where the refresh token comes from (database or environment), and the redirect URI that must match the registered Epson app.

**Section sources**
- [AdminSettingsPage.tsx:41-262](file://frontend/src/pages/AdminSettingsPage.tsx#L41-L262)
- [views.py:77-228](file://backend/apps/printing/views.py#L77-L228)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)

## Architecture Overview
The configuration UI communicates with admin endpoints that orchestrate the Epson client. The client handles token acquisition, caching, and optional mock simulation.

```mermaid
sequenceDiagram
participant Admin as "Admin Browser"
participant Frontend as "AdminSettingsPage.tsx"
participant Backend as "views.py"
participant Client as "epson.py<br/>EpsonClient"
participant Epson as "Epson Connect API v2"
Admin->>Frontend : Open API Settings
Frontend->>Backend : GET /admin/epson/status/
Backend->>Client : stored_refresh_token()
Client-->>Backend : refresh token or empty
Backend-->>Frontend : {mock_mode, client_configured, redirect_uri,<br/>device_connected, refresh_token_source}
Admin->>Frontend : Click "Get authorization URL"
Frontend->>Backend : GET /admin/epson/auth-url/
Backend->>Client : get_application_token(force_refresh=True)
Client->>Epson : POST /auth/token (client_credentials)
Epson-->>Client : application access token
Client-->>Backend : application token
Backend->>Client : get_authorization_url(state)
Client-->>Backend : authorization URL + redirect_uri
Backend-->>Frontend : {authorization_url, redirect_uri, state}
Admin->>Epson : Open authorization URL and sign in
Epson-->>Frontend : Redirect to callback with ?code&state
Frontend->>Backend : POST /admin/epson/exchange-code/ {code, state}
Backend->>Client : exchange_code(code)
Client->>Epson : POST /auth/token (authorization_code)
Epson-->>Client : {access_token, refresh_token, expires_in}
Client->>Backend : save_refresh_token(refresh_token)
Backend-->>Frontend : Success message
```

**Diagram sources**
- [AdminSettingsPage.tsx:49-71](file://frontend/src/pages/AdminSettingsPage.tsx#L49-L71)
- [EpsonCallbackPage.tsx:21-42](file://frontend/src/pages/EpsonCallbackPage.tsx#L21-L42)
- [views.py:77-169](file://backend/apps/printing/views.py#L77-L169)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)

## Detailed Component Analysis

### Mock Mode Toggle
- Purpose: Simulate printer responses without requiring a real Epson device.
- Behavior:
  - The UI stores the selected mode locally and passes it to the connection test endpoint.
  - In production, the backend rejects requests to enable mock mode through the test endpoint.
  - When enabled, the Epson client returns mock tokens, device info, capabilities, and job lifecycle states.

```mermaid
flowchart TD
Start(["User toggles Mock Mode"]) --> Test["Click 'Test Epson Connection'"]
Test --> Send{"Send mock_mode flag?"}
Send --> |Yes| Backend["POST /admin/epson/test-connection/"]
Send --> |No| Live["Use configured credentials"]
Backend --> Result["Return per-test results and overall status"]
Live --> Result
Result --> Display["Show pass/fail details in UI"]
```

**Diagram sources**
- [AdminSettingsPage.tsx:78-84](file://frontend/src/pages/AdminSettingsPage.tsx#L78-L84)
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [epson.py:203-209](file://backend/apps/printing/epson.py#L203-L209)

**Section sources**
- [AdminSettingsPage.tsx:117-163](file://frontend/src/pages/AdminSettingsPage.tsx#L117-L163)
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [epson.py:203-209](file://backend/apps/printing/epson.py#L203-L209)

### Connection Testing
- Endpoints:
  - `POST /admin/epson/test-connection/` accepts `{ mock_mode }`.
- Tests performed:
  - Application token via client-credentials grant.
  - Device token via refresh token or authorization code.
  - Device info retrieval.
  - Capabilities lookup for the “document” print mode.
- Results:
  - Each test reports `status`, optional `code`, and sometimes `data`.
  - An `overall` field indicates whether all tests passed.

```mermaid
flowchart TD
Entry(["POST /admin/epson/test-connection/"]) --> CheckMock{"Production mode<br/>and requested mock?"}
CheckMock --> |Yes| Deny["Return 403 mock_unavailable"]
CheckMock --> |No| Init["Create EpsonClient(mock_mode)"]
Init --> AppToken["Test application token"]
AppToken --> DeviceToken["Test device token"]
DeviceToken --> DeviceInfo["Test device info"]
DeviceInfo --> Capabilities["Test capabilities"]
Capabilities --> Overall["Compute overall status"]
Overall --> Response["Return tests + overall"]
```

**Diagram sources**
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)

**Section sources**
- [AdminSettingsPage.tsx:78-163](file://frontend/src/pages/AdminSettingsPage.tsx#L78-L163)
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)

### Device Authorization Flow
- Step 1 — Generate Authorization URL
  - Validates that `EPSON_CLIENT_ID` and `EPSON_CLIENT_SECRET` are configured.
  - Pre-flights the application token against Epson to catch invalid credentials early.
  - Stores a one-time `pending_state` and returns the authorization URL, redirect URI, and state.

- Step 2 — Exchange Code for Refresh Token
  - Requires the authorization code and matching state.
  - Exchanges the code for access and refresh tokens.
  - Persists the refresh token and clears the pending state.

```mermaid
sequenceDiagram
participant Admin as "Admin Browser"
participant Frontend as "AdminSettingsPage.tsx"
participant Backend as "views.py"
participant Client as "epson.py"
participant Epson as "Epson Auth Server"
Admin->>Frontend : Click "Get authorization URL"
Frontend->>Backend : GET /admin/epson/auth-url/
Backend->>Client : get_application_token(force_refresh=True)
Client->>Epson : POST /auth/token (client_credentials)
Epson-->>Client : application access token
Client-->>Backend : application token
Backend->>Client : get_authorization_url(state)
Client-->>Backend : authorization URL
Backend-->>Frontend : {authorization_url, redirect_uri, state}
Admin->>Epson : Open authorization URL and sign in
Epson-->>Frontend : Redirect with ?code&state
Frontend->>Backend : POST /admin/epson/exchange-code/ {code, state}
Backend->>Client : exchange_code(code)
Client->>Epson : POST /auth/token (authorization_code)
Epson-->>Client : {access_token, refresh_token, expires_in}
Client->>Backend : save_refresh_token(refresh_token)
Backend-->>Frontend : Success
```

**Diagram sources**
- [AdminSettingsPage.tsx:54-71](file://frontend/src/pages/AdminSettingsPage.tsx#L54-L71)
- [EpsonCallbackPage.tsx:21-42](file://frontend/src/pages/EpsonCallbackPage.tsx#L21-L42)
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)

**Section sources**
- [AdminSettingsPage.tsx:165-262](file://frontend/src/pages/AdminSettingsPage.tsx#L165-L262)
- [EpsonCallbackPage.tsx:14-42](file://frontend/src/pages/EpsonCallbackPage.tsx#L14-L42)
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)

### Status Monitoring
- Endpoint: `GET /admin/epson/status/`
- Fields:
  - `mock_mode`: Whether mock mode is active.
  - `client_configured`: Whether client ID and secret are set.
  - `redirect_uri`: The redirect URI used for the authorization flow.
  - `device_connected`: True if a refresh token exists in the database or environment.
  - `refresh_token_source`: Indicates whether the refresh token comes from the database or environment.

```mermaid
flowchart TD
Request(["GET /admin/epson/status/"]) --> Load["Load EpsonCredential.refresh_token"]
Load --> Source{"Refresh token present?"}
Source --> |Database| DB["Source = database"]
Source --> |Environment| ENV["Source = environment"]
Source --> |None| NONE["Source = none"]
DB --> Build["Build response with redirect_uri and flags"]
ENV --> Build
NONE --> Build
Build --> Response["Return status object"]
```

**Diagram sources**
- [views.py:77-91](file://backend/apps/printing/views.py#L77-L91)

**Section sources**
- [AdminSettingsPage.tsx:49-52](file://frontend/src/pages/AdminSettingsPage.tsx#L49-L52)
- [AdminSettingsPage.tsx:177-196](file://frontend/src/pages/AdminSettingsPage.tsx#L177-L196)
- [views.py:77-91](file://backend/apps/printing/views.py#L77-L91)

## Dependency Analysis
- Frontend dependencies:
  - `AdminSettingsPage.tsx` calls `/admin/epson/status/`, `/admin/epson/auth-url/`, `/admin/epson/exchange-code/`, and `/admin/epson/test-connection/`.
  - `EpsonCallbackPage.tsx` posts the authorization code and state to `/admin/epson/exchange-code/`.

- Backend dependencies:
  - Views depend on `EpsonClient` for token handling, device info, capabilities, and mock behavior.
  - `EpsonClient` reads configuration from Django settings and interacts with Epson Connect API v2.

```mermaid
graph LR
ASP["AdminSettingsPage.tsx"] --> V1["views.py<br/>EpsonStatusView"]
ASP --> V2["views.py<br/>EpsonAuthUrlView"]
ASP --> V3["views.py<br/>EpsonExchangeCodeView"]
ASP --> V4["views.py<br/>EpsonTestConnectionView"]
ECP["EpsonCallbackPage.tsx"] --> V3
V1 --> EC["epson.py<br/>EpsonClient"]
V2 --> EC
V3 --> EC
V4 --> EC
EC --> EPSON["Epson Connect API v2"]
```

**Diagram sources**
- [AdminSettingsPage.tsx:49-84](file://frontend/src/pages/AdminSettingsPage.tsx#L49-L84)
- [EpsonCallbackPage.tsx:21-42](file://frontend/src/pages/EpsonCallbackPage.tsx#L21-L42)
- [views.py:77-228](file://backend/apps/printing/views.py#L77-L228)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)

**Section sources**
- [AdminSettingsPage.tsx:49-84](file://frontend/src/pages/AdminSettingsPage.tsx#L49-L84)
- [EpsonCallbackPage.tsx:21-42](file://frontend/src/pages/EpsonCallbackPage.tsx#L21-L42)
- [views.py:77-228](file://backend/apps/printing/views.py#L77-L228)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)

## Performance Considerations
- Token caching:
  - Device and application tokens are cached with short TTLs derived from provider expiration values.
  - Concurrent token refreshes are serialized using cache-backed locks; a local fallback is used when distributed locking is unavailable.

- Capability caching:
  - Printer capabilities are cached per print mode and environment (mock vs live) to reduce repeated API calls.

- Upload timeouts:
  - File uploads use a configurable timeout to accommodate large documents.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:

- Invalid or missing credentials
  - Symptom: Authorization URL generation fails with a credentials rejection error.
  - Action: Verify `EPSON_CLIENT_ID`, `EPSON_CLIENT_SECRET`, and `EPSON_API_KEY` in the backend configuration. Ensure they match the Epson developer portal.

- Redirect URI mismatch
  - Symptom: Epson returns `invalid_request` or `Forbidden`; token exchange returns `invalid_client`.
  - Action: Set `EPSON_REDIRECT_URI` to the exact registered URI. If left blank, it defaults to `<FRONTEND_URL>/epson/callback`. Confirm the hostname is reachable by Epson.

- Printer not registered
  - Symptom: Callback returns `error=not_registered`.
  - Action: Register the printer under the Epson account that owns the print jobs, then retry the flow.

- No device refresh token
  - Symptom: Device token request fails because no refresh token is available.
  - Action: Complete the device authorization flow in Admin → API Settings, or temporarily enable mock mode for development.

- Network connectivity problems
  - Symptom: Connection test fails on application token, device token, device info, or capabilities.
  - Action: Verify outbound HTTPS to Epson endpoints, proxy settings, and DNS resolution. Retry after ensuring the backend can reach Epson.

- Production mock mode restriction
  - Symptom: Test endpoint returns `mock_unavailable`.
  - Action: Use real credentials in production; mock mode is intentionally disabled.

- State mismatch during code exchange
  - Symptom: Exchange fails due to state mismatch.
  - Action: Restart the authorization flow to generate a fresh state and code.

**Section sources**
- [views.py:94-169](file://backend/apps/printing/views.py#L94-L169)
- [views.py:172-228](file://backend/apps/printing/views.py#L172-L228)
- [epson.py:210-378](file://backend/apps/printing/epson.py#L210-L378)
- [SETUP.md:381-411](file://SETUP.md#L381-L411)

## Conclusion
The Epson Connect configuration section provides a complete workflow for validating credentials, testing connectivity, and authorizing devices using Epson Connect v2’s authorization-code flow. Mock mode enables safe development without a physical printer, while status monitoring and clear error messages help operators diagnose integration issues quickly. For production, ensure credentials and redirect URIs are correct, register the printer, and rely on automatic refresh token rotation for long-term reliability.