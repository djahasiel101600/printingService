# API Reference

<cite>
**Referenced Files in This Document**
- [openapi.spec](file://openapi.spec)
- [backend/apps/printing/urls.py](file://backend/apps/printing/urls.py)
- [backend/apps/printing/views.py](file://backend/apps/printing/views.py)
- [backend/apps/orders/urls.py](file://backend/apps/orders/urls.py)
- [backend/apps/orders/views.py](file://backend/apps/orders/views.py)
- [backend/apps/payments/urls.py](file://backend/apps/payments/urls.py)
- [backend/apps/payments/views.py](file://backend/apps/payments/views.py)
- [backend/apps/pricing/urls.py](file://backend/apps/pricing/urls.py)
- [backend/apps/pricing/views.py](file://backend/apps/pricing/views.py)
- [frontend/src/lib/constants.ts](file://frontend/src/lib/constants.ts)
- [frontend/src/components/StatusBadge.tsx](file://frontend/src/components/StatusBadge.tsx)
- [frontend/src/components/OrderStatusBanner.tsx](file://frontend/src/components/OrderStatusBanner.tsx)
</cite>

## Update Summary
**Changes Made**
- Updated status display documentation to reflect semantic color token system improvements
- Added information about consistent status color presentation across the application
- Enhanced status response documentation with semantic tone information
- Updated troubleshooting section to include status color consistency guidance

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
This document provides a comprehensive REST API reference for the printing service. It covers authentication endpoints for JWT token management, order management APIs (CRUD and status transitions), payment processing endpoints for QR Ph integration, pricing calculation APIs, and printing service endpoints. It also documents webhook endpoints for payment confirmations, health check endpoints, and administrative APIs. Each endpoint includes HTTP methods, URL patterns, request/response schemas, authentication requirements, parameter validation rules, error responses, and rate limiting information where applicable.

**Updated** Status display now uses semantic color tokens (info, progress, success, attention, danger) ensuring consistent visual presentation across all client applications when themes change.

## Project Structure
The backend is organized into feature apps:
- Printing app: Epson Connect device authorization, capabilities, print job listing/sync, and admin utilities.
- Orders app: Order creation, quoting, file handling, tracking, and admin operations.
- Payments app: QR Ph checkout via PayMongo, webhooks, settings, sales dashboard, and simulation helpers.
- Pricing app: Price rule management and global pricing settings.

```mermaid
graph TB
subgraph "Printing"
P_URLS["printing/urls.py"]
P_VIEWS["printing/views.py"]
end
subgraph "Orders"
O_URLS["orders/urls.py"]
O_VIEWS["orders/views.py"]
end
subgraph "Payments"
PAY_URLS["payments/urls.py"]
PAY_VIEWS["payments/views.py"]
end
subgraph "Pricing"
PR_URLS["pricing/urls.py"]
PR_VIEWS["pricing/views.py"]
end
P_URLS --> P_VIEWS
O_URLS --> O_VIEWS
PAY_URLS --> PAY_VIEWS
PR_URLS --> PR_VIEWS
```

**Diagram sources**
- [backend/apps/printing/urls.py](file://backend/apps/printing/urls.py)
- [backend/apps/printing/views.py](file://backend/apps/printing/views.py)
- [backend/apps/orders/urls.py](file://backend/apps/orders/urls.py)
- [backend/apps/orders/views.py](file://backend/apps/orders/views.py)
- [backend/apps/payments/urls.py](file://backend/apps/payments/urls.py)
- [backend/apps/payments/views.py](file://backend/apps/payments/views.py)
- [backend/apps/pricing/urls.py](file://backend/apps/pricing/urls.py)
- [backend/apps/pricing/views.py](file://backend/apps/pricing/views.py)

**Section sources**
- [backend/apps/printing/urls.py](file://backend/apps/printing/urls.py)
- [backend/apps/orders/urls.py](file://backend/apps/orders/urls.py)
- [backend/apps/payments/urls.py](file://backend/apps/payments/urls.py)
- [backend/apps/pricing/urls.py](file://backend/apps/pricing/urls.py)

## Core Components
- Authentication: JWT-based access tokens are used by authenticated endpoints; Epson Connect uses OAuth2 flows for device/application tokens.
- Orders: Public and staff/admin endpoints for creating orders, quoting, file editing/preview, tracking, and admin actions.
- Payments: QR Ph checkout with PayMongo, webhook verification, settings, sales dashboards, and dev-only simulation.
- Pricing: Public read and admin write for global pricing knobs; CRUD for price rules.
- Printing: Epson device info, capabilities, auth flow helpers, connection tests, and print job sync/list.

**Updated** Status display now uses semantic color tokens ensuring consistent visual presentation across all client applications.

**Section sources**
- [backend/apps/orders/views.py](file://backend/apps/orders/views.py)
- [backend/apps/payments/views.py](file://backend/apps/payments/views.py)
- [backend/apps/pricing/views.py](file://backend/apps/pricing/views.py)
- [backend/apps/printing/views.py](file://backend/apps/printing/views.py)

## Architecture Overview
The service exposes REST endpoints grouped by domain. Clients authenticate using JWT where required. Payment webhooks are signed and verified server-side. Epson Connect device authorization is initiated through admin endpoints and completed via an external OAuth flow.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Orders as "Orders API"
participant Payments as "Payments API"
participant PayMongo as "PayMongo"
participant Webhook as "Webhook Receiver"
Client->>Orders : POST /orders/ (create)
Orders-->>Client : 201 Created + order + quote
Client->>Payments : POST /payments/checkout/ (QR Ph or pickup)
Payments->>PayMongo : Create intent/method/attach
PayMongo-->>Payments : QR image URL + metadata
Payments-->>Client : 201 Checkout result
PayMongo-->>Webhook : Signed event (payment.paid/failed/expired)
Webhook-->>Payments : Verify signature + persist
Payments-->>Webhook : 200 Received
```

**Diagram sources**
- [backend/apps/orders/views.py](file://backend/apps/orders/views.py)
- [backend/apps/payments/views.py](file://backend/apps/payments/views.py)

## Detailed Component Analysis

### Authentication Endpoints (JWT and Epson Connect)
- JWT Authentication
  - Used by all endpoints requiring authentication.
  - Include Authorization header with Bearer token.
  - No explicit login endpoint is exposed here; assume standard JWT issuance elsewhere.

- Epson Connect Device Authorization (Admin)
  - GET /admin/epson/auth-url/
    - Purpose: Start device authorization-code flow.
    - Auth: IsAuthenticated + IsShopAdmin.
    - Response: authorization_url, redirect_uri, state.
    - Errors: 400 if credentials not configured or preflight fails.
  - POST /admin/epson/exchange-code/
    - Purpose: Exchange authorization code and store refresh token.
    - Auth: IsAuthenticated + IsShopAdmin.
    - Request: code, state.
    - Response: Success message.
    - Errors: 400 on missing code or state mismatch.

- Epson Connection Test (Admin)
  - POST /admin/epson/test-connection/
    - Purpose: Validate application token, device token, device info, and capabilities.
    - Auth: IsAuthenticated + IsShopAdmin.
    - Request: optional mock_mode boolean.
    - Response: Per-test results and overall status.
    - Errors: 403 if mock requested in production.

- Epson Status (Admin)
  - GET /admin/epson/status/
    - Purpose: Report configuration and connection readiness.
    - Auth: IsAuthenticated + IsShopAdmin.
    - Response: mock_mode, client_configured, redirect_uri, device_connected, refresh_token_source.

- Epson Device Info (Admin)
  - GET /admin/printer/
    - Purpose: Retrieve connected printer info.
    - Auth: IsAuthenticated + IsShopAdmin.
    - Response: Printer details.
    - Errors: 503 if temporarily unavailable.

- Epson Capabilities (Public)
  - GET /printing/capabilities/?print_mode=document|photo
    - Purpose: Return supported paper sizes/types/qualities per mode.
    - Auth: AllowAny.
    - Response: printMode + capability payload.
    - Errors: 503 if printer unavailable.

**Section sources**
- [backend/apps/printing/urls.py](file://backend/apps/printing/urls.py)
- [backend/apps/printing/views.py](file://backend/apps/printing/views.py)

### Order Management APIs
- Create Order
  - POST /orders/
    - Auth: AllowAny (guests supported).
    - Content-Type: multipart/form-data or application/json.
    - Required: files array; spec object; optional promotion fields; optional customer_user_id for admin proxy.
    - Validation: At least one file; order_mode custom/catalogue; catalogue requires exactly one file and product_id/product_quantity; per_file_specs must be array; spec JSON validated.
    - Response: 201 Created with order, quote (if applicable), processing flag; guest cookie issued when applicable.
    - Errors: 400 invalid input; 404 promotion not found; 409 promotion conflict; 500 internal.

- Quote Preview
  - POST /orders/quote/
    - Auth: AllowAny.
    - Body: order_mode, optional product fields (catalogue), or specs for custom.
    - Response: lines, gross_subtotal_peso, discount_total_peso, subtotal_peso, min_partial_peso, applied_promotions.
    - Errors: 400 invalid payload; 409 promotion conflict.

- Page Count Estimate
  - POST /orders/estimate/
    - Auth: AllowAny.
    - Rate Limit: 60/min scoped to estimate.
    - Body: files array.
    - Response: files[] with page_count, size, color_analysis, print_ready; total_pages.
    - Errors: 400 invalid upload.

- List My Orders
  - GET /orders/mine/
    - Auth: IsAuthenticated.
    - Response: Paginated list of current user's orders.

- Track Order
  - POST /orders/track/
    - Auth: AllowAny.
    - Body: tracking_id, contact (for guests).
    - Response: Order summary, history, files, balance info; issues guest cookie for verified guests.
    - Errors: 400 missing fields; 404 order not found.

- Order Detail
  - GET /orders/<pk>/
    - Auth: AllowAny (access controlled by ownership/guest cookie).
    - Response: Order detail (owner or staff view).

- File Edit
  - POST /orders/<order_pk>/files/<file_pk>/edit/
    - Auth: AllowAny (ownership enforced).
    - Body: action, params (JSON string or object).
    - Behavior: Applies edits, reprocesses if async enabled, reprice order.
    - Errors: 400 invalid params; 409 order not editable; 409 pricing locked.

- File Preview
  - GET /orders/<order_pk>/files/<file_pk>/preview/?variant=edited|original|final&download=0|1
    - Auth: AllowAny (ownership enforced).
    - Response: Streamed file content.
    - Errors: 400 unknown variant; 404 version unavailable.

- File Text Preview
  - GET /orders/<order_pk>/files/<file_pk>/contents/
    - Auth: AllowAny (ownership enforced).
    - Response: Extracted text preview and page count.
    - Errors: 415 unsupported format.

- Reupload File
  - POST /orders/<order_pk>/files/<file_pk>/reupload/
    - Auth: AllowAny (ownership enforced).
    - Behavior: Replace file and reprocess.

- Resubmit Order
  - POST /orders/<pk>/resubmit/
    - Auth: Owner or staff.
    - Behavior: Re-enter review/payment pipeline.

- Admin Order List
  - GET /admin/orders/
    - Auth: IsAuthenticated + IsShopAdmin.
    - Response: Paginated admin view.

- Admin Order Detail
  - GET /admin/orders/<pk>/
    - Auth: IsAuthenticated + IsShopAdmin.

- Admin Order Actions
  - POST /admin/orders/<pk>/actions/<action>/
    - Auth: IsAuthenticated + IsShopAdmin.
    - Purpose: Perform administrative actions on orders.

- Financial Adjustment
  - POST /admin/orders/<pk>/adjustments/
    - Auth: IsAuthenticated + IsShopAdmin.

- Notes
  - POST /admin/orders/<pk>/notes/
    - Auth: IsAuthenticated + IsShopAdmin.

- Product Snapshot
  - GET /admin/orders/<pk>/product/
    - Auth: IsAuthenticated + IsShopAdmin.

- Spec Update
  - PUT /admin/orders/<order_pk>/specs/<spec_pk>/
    - Auth: IsAuthenticated + IsShopAdmin.

- File Color/Pages/Replace (Admin)
  - GET/PUT /admin/orders/<order_pk>/files/<file_pk>/color/
  - GET/PUT /admin/orders/<order_pk>/files/<file_pk>/pages/
  - POST /admin/orders/<order_pk>/files/<file_pk>/replace/
    - Auth: IsAuthenticated + IsShopAdmin.

- Admin Resubmit
  - POST /admin/orders/<pk>/resubmit/
    - Auth: IsAuthenticated + IsShopAdmin.

**Updated** Order status responses now consistently use semantic color tokens for display, ensuring theme consistency across all client applications.

**Section sources**
- [backend/apps/orders/urls.py](file://backend/apps/orders/urls.py)
- [backend/apps/orders/views.py](file://backend/apps/orders/views.py)

### Payment Processing Endpoints (QR Ph Integration)
- Checkout
  - POST /payments/checkout/
    - Auth: AllowAny (ownership enforced).
    - Body: order_id, method (qrph|pickup), payment_type (full|partial for qrph), optional tracking_id/contact for guests.
    - Behavior: For QR Ph, creates PayMongo intent/method/attach and returns QR image URL and expiry; for pickup, records choice.
    - Rate Limit: CheckoutThrottle.
    - Response: 201 with method, payment_id, amount_peso, payment_type, qr_image_url, expires_at, status, mock_mode.
    - Errors: 400 validation errors; 409 order not payable or files still processing; 400/503 gateway errors surfaced safely.

- Payment Settings
  - GET /payments/settings/
    - Auth: AllowAny.
    - Response: allow_pay_on_pickup, updated_at.
  - PUT /payments/settings/
    - Auth: IsAuthenticated + IsShopAdmin.
    - Body: allow_pay_on_pickup (boolean).
    - Response: Updated settings.

- Webhook
  - POST /payments/webhook/
    - Auth: None (signature verification required).
    - Header: Paymongo-Signature.
    - Behavior: Verifies signature with tolerance window, persists event, handles paid/failed/expired.
    - Response: 200 with event_id and duplicate flag.
    - Errors: 503 secret missing; 400 invalid signature; 409 event conflict.

- PayMongo Test Connection
  - POST /admin/paymongo/test-connection/
    - Auth: IsAuthenticated + IsShopAdmin.
    - Body: optional mock_mode.
    - Response: Tests create_intent, create_payment_method, attach_payment_method; overall success/failure.
    - Errors: 403 mock in production.

- Simulate Payment (Dev Only)
  - POST /payments/webhook/simulate/
    - Auth: IsAuthenticated + IsShopAdmin.
    - Body: payment_id.
    - Behavior: Marks payment paid in mock mode only.
    - Errors: 404 simulation disabled; 403 not mock mode; 404 payment not found.

- Sales Dashboard
  - GET /admin/sales/dashboard/?from=YYYY-MM-DD&to=YYYY-MM-DD
    - Auth: IsAuthenticated + IsShopAdmin.
    - Response: Aggregated totals, daily breakdown, recent entries.
    - Errors: 400 invalid date range.

- Sales Entries
  - GET /admin/sales/entries/?kind=&method=&search=&from=&to=
    - Auth: IsAuthenticated + IsShopAdmin.
    - Response: Paginated ledger entries.

**Section sources**
- [backend/apps/payments/urls.py](file://backend/apps/payments/urls.py)
- [backend/apps/payments/views.py](file://backend/apps/payments/views.py)

### Pricing Calculation APIs
- Global Pricing Settings
  - GET /pricing/settings/
    - Auth: AllowAny.
    - Response: duplex_discount_factor, min_partial_percent, fallback_price_per_side_peso, updated_at.
  - PUT /pricing/settings/
    - Auth: IsAuthenticated + IsShopAdmin.
    - Body: duplex_discount_factor (0.0–1.0), min_partial_percent (0–100), fallback_price_per_side (≥1 centavo).
    - Response: Updated settings.

- Price Rules (CRUD)
  - GET/POST /admin/pricing-rules/
  - GET/PUT/DELETE /admin/pricing-rules/<id>/
    - Auth: IsAuthenticated + IsShopAdmin.
    - Behavior: Full CRUD with audit logging.

**Section sources**
- [backend/apps/pricing/urls.py](file://backend/apps/pricing/urls.py)
- [backend/apps/pricing/views.py](file://backend/apps/pricing/views.py)

### Printing Service Endpoints
- Capabilities
  - GET /printing/capabilities/?print_mode=document|photo
    - Auth: AllowAny.
    - Response: printMode + capability payload.
    - Errors: 503 printer unavailable.

- Admin Print Jobs
  - GET /admin/print-jobs/?order=<id>
    - Auth: IsAuthenticated + IsShopStaff.
    - Response: Paginated print jobs with order/file relations.
  - POST /admin/print-jobs/?order=<id>
    - Auth: IsAuthenticated + IsShopStaff.
    - Behavior: Sync print job statuses from Epson.

- Epson Status/Auth/Test
  - See Authentication section above.

**Section sources**
- [backend/apps/printing/urls.py](file://backend/apps/printing/urls.py)
- [backend/apps/printing/views.py](file://backend/apps/printing/views.py)

### Health Check Endpoints
- The repository does not expose a dedicated health endpoint. Use existing public endpoints such as /printing/capabilities/ or /payments/settings/ to verify service availability.

[No sources needed since this section doesn't analyze specific source files]

## Dependency Analysis
- Orders depend on:
  - Catalogue services for product resolution and instructions.
  - Pricing quotation engine for line items and discounts.
  - Promotions evaluation and reservation.
  - Printing services for print preparation and submission.
  - Activity logging for audit trails.
- Payments depend on:
  - PayMongo client for intents, methods, attachments.
  - Webhook handler for idempotent event processing.
  - SalesEntry ledger for append-only financial records.
- Printing depends on:
  - Epson client for device tokens, capabilities, and device info.
  - Cache for capabilities retrieval.
- Pricing depends on:
  - PricingSettings singleton for global knobs.
  - Activity logging for rule changes.

```mermaid
graph LR
Orders["Orders Views"] --> Pricing["Pricing Quotation"]
Orders --> Promotions["Promotions"]
Orders --> Printing["Printing Services"]
Orders --> Activity["Activity Log"]
Payments["Payments Views"] --> PayMongo["PayMongo Client"]
Payments --> Webhook["Webhook Handler"]
Payments --> Ledger["SalesEntry Ledger"]
Printing["Printing Views"] --> Epson["Epson Client"]
Pricing["Pricing Views"] --> Settings["PricingSettings"]
```

**Diagram sources**
- [backend/apps/orders/views.py](file://backend/apps/orders/views.py)
- [backend/apps/payments/views.py](file://backend/apps/payments/views.py)
- [backend/apps/printing/views.py](file://backend/apps/printing/views.py)
- [backend/apps/pricing/views.py](file://backend/apps/pricing/views.py)

**Section sources**
- [backend/apps/orders/views.py](file://backend/apps/orders/views.py)
- [backend/apps/payments/views.py](file://backend/apps/payments/views.py)
- [backend/apps/printing/views.py](file://backend/apps/printing/views.py)
- [backend/apps/pricing/views.py](file://backend/apps/pricing/views.py)

## Performance Considerations
- Throttling
  - Upload throttle on order creation and file edit.
  - Estimate throttle at 60/min for page counting.
  - Preview throttle on file previews.
  - Tracking throttle on order tracking.
  - Checkout throttle on payment checkout.
- Caching
  - Epson capabilities cached with configurable TTL; cache failures degrade gracefully.
- Asynchronous Processing
  - Async file processing toggled by settings; reduces request latency during creation.
- Database Access
  - Select-related queries and pagination reduce load on large lists.
- External Calls
  - PayMongo calls wrapped with safe error mapping to avoid opaque 500s.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Epson Credentials
  - If /admin/epson/auth-url/ returns credential rejection, verify API Key, Client ID, and Client Secret in the Epson developer portal and update backend configuration.
- Epson Connection
  - Use /admin/epson/test-connection/ to validate application token, device token, device info, and capabilities.
- PayMongo Connectivity
  - Use /admin/paymongo/test-connection/ to validate intent creation, payment method creation, and attachment producing QR image.
- Webhook Signature Failures
  - Ensure PAYMONGO_WEBHOOK_SECRET is configured and Paymongo-Signature header matches expected HMAC within tolerance.
- Order Not Payable
  - Ensure order status is DRAFT or AWAITING_PAYMENT and processing_status is ready before checkout.
- Invalid Promotion Codes
  - Promotion lookup returns 404 if not found; ensure valid identifier or code.
- **Status Display Issues**
  - Status colors now use semantic tokens (info, progress, success, attention, danger) instead of hardcoded values. If status colors appear inconsistent, verify that client applications are using the latest status badge components that consume semantic tokens from constants.ts.
  - All status displays should automatically adapt to theme changes without requiring code updates.

**Updated** Added guidance for status display consistency issues related to the new semantic color token system.

**Section sources**
- [backend/apps/printing/views.py](file://backend/apps/printing/views.py)
- [backend/apps/payments/views.py](file://backend/apps/payments/views.py)
- [backend/apps/orders/views.py](file://backend/apps/orders/views.py)
- [frontend/src/lib/constants.ts](file://frontend/src/lib/constants.ts)

## Conclusion
This API reference consolidates the printing service's endpoints across authentication, orders, payments, pricing, and printing domains. It emphasizes secure authentication, robust validation, clear error signaling, and operational tooling such as connection tests and webhooks. Clients should respect throttling limits, handle error codes, and use admin endpoints for configuration and diagnostics.

**Updated** The status display system now uses semantic color tokens ensuring consistent visual presentation across all client applications, making theme changes seamless and maintaining accessibility standards throughout the application.