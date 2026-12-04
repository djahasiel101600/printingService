# Admin Settings Page Component

<cite>
**Referenced Files in This Document**
- [App.tsx](file://frontend/src/App.tsx)
- [AdminSettingsPage.tsx](file://frontend/src/pages/AdminSettingsPage.tsx)
- [AdminPricingPage.tsx](file://frontend/src/pages/AdminPricingPage.tsx)
- [AdminCataloguePage.tsx](file://frontend/src/pages/AdminCataloguePage.tsx)
- [AdminPromotionsPage.tsx](file://frontend/src/pages/AdminPromotionsPage.tsx)
- [AdminUsersPage.tsx](file://frontend/src/pages/AdminUsersPage.tsx)
- [SetupPage.tsx](file://frontend/src/pages/SetupPage.tsx)
- [0001_initial.py (pricing)](file://backend/apps/pricing/migrations/0001_initial.py)
- [tests.py (pricing)](file://backend/apps/pricing/tests.py)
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
This document explains the Admin Settings Page component and its related administrative interfaces for shop configuration and business settings. It covers:
- Pricing rule configuration for custom pricing strategies
- Catalogue product management for printing services
- Promotion setup for marketing campaigns
- Backend API integration for saving settings
- Validation rules for configuration options
- Real-time preview of pricing changes
- Staff user management
- Epson printer device authorization
- Payment gateway testing and checkout options
- Quick-print poster generation

The goal is to make these features understandable for both technical and non-technical readers while providing precise references to source files.

## Project Structure
The admin pages are registered under protected routes requiring appropriate roles. The Admin Settings Page is one of several admin screens, alongside pricing, catalogue, promotions, users, sales, and customers.

```mermaid
graph TB
App["App Router"] --> Settings["Admin Settings Page"]
App --> Pricing["Admin Pricing Page"]
App --> Catalogue["Admin Catalogue Page"]
App --> Promotions["Admin Promotions Page"]
App --> Users["Admin Users Page"]
Settings --> Epson["Epson Connect Integration"]
Settings --> Paymongo["PayMongo Gateway"]
Settings --> Checkout["Checkout Options"]
Pricing --> Rules["Price Rules"]
Pricing --> Knobs["Global Pricing Knobs"]
Catalogue --> Products["Catalogue Products"]
Promotions --> Campaigns["Campaigns & Redemptions"]
Users --> Staff["Staff Accounts"]
```

**Diagram sources**
- [App.tsx:82-139](file://frontend/src/App.tsx#L82-L139)
- [AdminSettingsPage.tsx:110-395](file://frontend/src/pages/AdminSettingsPage.tsx#L110-L395)
- [AdminPricingPage.tsx:216-800](file://frontend/src/pages/AdminPricingPage.tsx#L216-L800)
- [AdminCataloguePage.tsx:89-395](file://frontend/src/pages/AdminCataloguePage.tsx#L89-L395)
- [AdminPromotionsPage.tsx:46-159](file://frontend/src/pages/AdminPromotionsPage.tsx#L46-L159)
- [AdminUsersPage.tsx:40-236](file://frontend/src/pages/AdminUsersPage.tsx#L40-L236)

**Section sources**
- [App.tsx:82-139](file://frontend/src/App.tsx#L82-L139)

## Core Components
- Admin Settings Page: Epson Connect authorization, connection tests, PayMongo connection tests, checkout option toggle, quick-print poster.
- Admin Pricing Page: Global pricing knobs (duplex discount factor, minimum partial payment percentage, fallback price per side), price rule CRUD with validation and real-time preview.
- Admin Catalogue Page: Product listing, search/filter, create/edit via form, archive/reactivate, feature/unfeature.
- Admin Promotions Page: Campaign list, status control, redemption history, create/edit via form.
- Admin Users Page: Create staff accounts, update roles, activate/deactivate.

These components integrate with backend APIs using React Query mutations and queries, toast notifications for feedback, and local state for forms and filters.

**Section sources**
- [AdminSettingsPage.tsx:41-395](file://frontend/src/pages/AdminSettingsPage.tsx#L41-L395)
- [AdminPricingPage.tsx:216-800](file://frontend/src/pages/AdminPricingPage.tsx#L216-L800)
- [AdminCataloguePage.tsx:89-395](file://frontend/src/pages/AdminCataloguePage.tsx#L89-L395)
- [AdminPromotionsPage.tsx:46-159](file://frontend/src/pages/AdminPromotionsPage.tsx#L46-L159)
- [AdminUsersPage.tsx:40-236](file://frontend/src/pages/AdminUsersPage.tsx#L40-L236)

## Architecture Overview
The Admin Settings Page orchestrates multiple integrations:
- Epson Connect: Authorization URL retrieval, code exchange, connection test with mock/live modes.
- PayMongo: Connection test with mock/live modes.
- Checkout options: Toggle pay-on-pickup setting persisted to backend.
- Quick-print poster: QR code generation and print helper.

```mermaid
sequenceDiagram
participant Admin as "Admin Browser"
participant Settings as "AdminSettingsPage"
participant EpsonAPI as "/admin/epson/*"
participant PaymongoAPI as "/admin/paymongo/*"
participant PaymentsAPI as "/payments/settings/"
Admin->>Settings : Open Settings page
Settings->>EpsonAPI : GET /admin/epson/status/
EpsonAPI-->>Settings : Device status
Admin->>Settings : Click "Test Epson Connection"
Settings->>EpsonAPI : POST /admin/epson/test-connection/ {mock_mode}
EpsonAPI-->>Settings : Test results
Admin->>Settings : Get auth URL
Settings->>EpsonAPI : GET /admin/epson/auth-url/
EpsonAPI-->>Settings : authorization_url + state
Admin->>Settings : Paste code from callback
Settings->>EpsonAPI : POST /admin/epson/exchange-code/ {code, state}
EpsonAPI-->>Settings : Success detail
Admin->>Settings : Click "Test PayMongo Connection"
Settings->>PaymongoAPI : POST /admin/paymongo/test-connection/ {mock_mode}
PaymongoAPI-->>Settings : Test results
Admin->>Settings : Toggle "Allow Pay upon pickup"
Settings->>PaymentsAPI : PUT /payments/settings/ {allow_pay_on_pickup}
PaymentsAPI-->>Settings : Updated settings
```

**Diagram sources**
- [AdminSettingsPage.tsx:49-108](file://frontend/src/pages/AdminSettingsPage.tsx#L49-L108)
- [AdminSettingsPage.tsx:138-163](file://frontend/src/pages/AdminSettingsPage.tsx#L138-L163)
- [AdminSettingsPage.tsx:176-262](file://frontend/src/pages/AdminSettingsPage.tsx#L176-L262)
- [AdminSettingsPage.tsx:287-313](file://frontend/src/pages/AdminSettingsPage.tsx#L287-L313)
- [AdminSettingsPage.tsx:324-347](file://frontend/src/pages/AdminSettingsPage.tsx#L324-L347)

## Detailed Component Analysis

### Admin Settings Page
Responsibilities:
- Epson Connect integration: mock mode toggle, connection test, authorization flow, code exchange.
- PayMongo integration: mock mode toggle, connection test.
- Checkout options: allow pay-on-pickup toggle persisted to backend.
- Quick-print poster: QR code and print link utilities.

Key behaviors:
- Mock mode toggles affect whether tests exercise live credentials or simulated responses.
- Status icons reflect success/failure/loading states for each test.
- Toast notifications provide immediate feedback on errors and successes.
- Clipboard copy helpers simplify sharing URLs and links.

```mermaid
flowchart TD
Start(["Open Settings"]) --> EpsonStatus["Fetch Epson status"]
EpsonStatus --> EpsonTest{"Test Epson?"}
EpsonTest --> |Yes| EpsonPost["POST test-connection"]
EpsonPost --> EpsonResults["Show overall + per-test results"]
EpsonTest --> |No| AuthFlow["Get authorization URL"]
AuthFlow --> OpenAuth["Open Epson sign-in"]
OpenAuth --> PasteCode["Paste returned code"]
PasteCode --> Exchange["POST exchange-code"]
Exchange --> Connected{"Device connected?"}
Connected --> |Yes| Done(["Ready"])
Connected --> |No| Prompt["Complete authorization"]
Prompt --> Done
```

**Diagram sources**
- [AdminSettingsPage.tsx:49-108](file://frontend/src/pages/AdminSettingsPage.tsx#L49-L108)
- [AdminSettingsPage.tsx:138-163](file://frontend/src/pages/AdminSettingsPage.tsx#L138-L163)
- [AdminSettingsPage.tsx:176-262](file://frontend/src/pages/AdminSettingsPage.tsx#L176-L262)

Validation and error handling:
- Errors surfaced via toast using a shared error formatter.
- Disabled buttons during pending mutations prevent duplicate requests.
- Alert banners clarify mock vs live behavior.

Backend integration points:
- Epson endpoints: status, auth-url, exchange-code, test-connection.
- PayMongo endpoint: test-connection.
- Payments settings: GET and PUT for checkout options.

**Section sources**
- [AdminSettingsPage.tsx:41-395](file://frontend/src/pages/AdminSettingsPage.tsx#L41-L395)

### Admin Pricing Page
Responsibilities:
- Global pricing knobs: duplex discount factor, minimum partial payment percentage, fallback price per side.
- Price rule CRUD: add/edit/delete, activate/deactivate, filter by color and quality, show inactive.
- Real-time preview: calculates duplex price based on current settings and input price.

Validation rules:
- Duplex factor must be between 0 and 100%.
- Minimum partial payment must be an integer between 0 and 100.
- Fallback price must be greater than ₱0.
- Price per side must be at least ₱0.01; sent to backend as centavos.

Real-time preview:
- Duplex price preview updates as the admin types the price and adjusts the duplex factor.
- Duplicate combination warning prevents accidental overlapping rules.

Backend integration points:
- GET /pricing/settings/ for global knobs.
- PUT /pricing/settings/ to save knobs.
- GET /admin/pricing-rules/ paginated list.
- POST /admin/pricing-rules/ to create.
- PATCH /admin/pricing-rules/{id}/ to edit or toggle active.
- DELETE /admin/pricing-rules/{id}/ to remove.

```mermaid
flowchart TD
Load(["Load pricing settings"]) --> KnobsForm["Edit global knobs"]
KnobsForm --> ValidateKnobs{"Valid?"}
ValidateKnobs --> |No| ShowErrors["Show inline errors"]
ValidateKnobs --> |Yes| SaveKnobs["PUT /pricing/settings/"]
SaveKnobs --> InvalidateQueries["Invalidate quote/order caches"]
Load --> RulesList["Load price rules"]
RulesList --> FilterRules["Filter by color/quality/inactive"]
FilterRules --> RuleActions["Add/Edit/Delete/Toggle Active"]
RuleActions --> SaveRule["POST/PATCH /admin/pricing-rules/"]
SaveRule --> RefreshRules["Refresh rules list"]
```

**Diagram sources**
- [AdminPricingPage.tsx:216-800](file://frontend/src/pages/AdminPricingPage.tsx#L216-L800)

Backend constraints and tests:
- Unique constraint on media_size, media_type, color_mode, print_quality.
- Tests enforce range validation for knobs and reject unknown vocabulary.
- Wildcard combinations allowed; deactivating rules falls back to configured fallback price.

**Section sources**
- [AdminPricingPage.tsx:216-800](file://frontend/src/pages/AdminPricingPage.tsx#L216-L800)
- [0001_initial.py (pricing):15-32](file://backend/apps/pricing/migrations/0001_initial.py#L15-L32)
- [tests.py (pricing):90-263](file://backend/apps/pricing/tests.py#L90-L263)

### Admin Catalogue Page
Responsibilities:
- List products with search, category, and status filters.
- Create/edit products via a shared form component.
- Archive/reactivate products without affecting historical orders.
- Feature/unfeature products for home page visibility.

Data flows:
- Fetch all products and derive categories.
- Debounced search reduces request frequency.
- Mutations update product fields and invalidate relevant query caches.

User experience:
- Skeleton loading states and retry buttons for error recovery.
- Clear empty-state messaging and guidance.

**Section sources**
- [AdminCataloguePage.tsx:89-395](file://frontend/src/pages/AdminCataloguePage.tsx#L89-L395)

### Admin Promotions Page
Responsibilities:
- List campaigns with benefit labels, budget, and time windows.
- Activate/pause campaigns; delete when allowed.
- View redemption history filtered by promotion and status.
- Create/edit campaigns via a shared form component.

Integration points:
- Fetch promotions and catalogue products for campaign targeting.
- Fetch redemptions with filters.
- Update promotion status and delete operations.

**Section sources**
- [AdminPromotionsPage.tsx:46-159](file://frontend/src/pages/AdminPromotionsPage.tsx#L46-L159)

### Admin Users Page
Responsibilities:
- Create staff accounts with email, name, phone, password, and role.
- Update roles and activation status.
- Enforce client-side validation (email required, password length).

Roles:
- Approver: can review, revise, and release print orders.
- Admin: full access including pricing, payments, printer credentials, and staff management.

**Section sources**
- [AdminUsersPage.tsx:40-236](file://frontend/src/pages/AdminUsersPage.tsx#L40-L236)

### Initial Setup Flow
Purpose:
- One-time creation of the shop administrator account.
- Requires out-of-band setup token; backend returns 403 once setup completes.

Flow:
- Check setup status.
- If not set up, present form with fields for personal details and setup token.
- On success, navigate to admin dashboard.

**Section sources**
- [SetupPage.tsx:16-105](file://frontend/src/pages/SetupPage.tsx#L16-L105)

## Dependency Analysis
Routing and protection:
- Admin routes require appropriate roles via RequireAuth wrappers.
- Settings, pricing, catalogue, promotions, users, sales, and customers are all protected.

Component coupling:
- Admin Settings Page depends on Epson and PayMongo endpoints and payments settings.
- Admin Pricing Page depends on pricing settings and pricing rules endpoints.
- Admin Catalogue Page depends on catalogue product endpoints and shared form.
- Admin Promotions Page depends on promotions and catalogue product endpoints.
- Admin Users Page depends on staff user endpoints.

External dependencies:
- React Query for data fetching and caching.
- Toast library for user feedback.
- QR code library for poster generation.

```mermaid
graph LR
App["App Router"] --> Settings["AdminSettingsPage"]
App --> Pricing["AdminPricingPage"]
App --> Catalogue["AdminCataloguePage"]
App --> Promotions["AdminPromotionsPage"]
App --> Users["AdminUsersPage"]
Settings --> Epson["Epson Endpoints"]
Settings --> Paymongo["PayMongo Endpoints"]
Settings --> Payments["Payments Settings"]
Pricing --> PricingAPI["Pricing Settings & Rules"]
Catalogue --> CatalogueAPI["Catalogue Products"]
Promotions --> PromoAPI["Promotions & Redemptions"]
Users --> StaffAPI["Staff Users"]
```

**Diagram sources**
- [App.tsx:82-139](file://frontend/src/App.tsx#L82-L139)
- [AdminSettingsPage.tsx:49-108](file://frontend/src/pages/AdminSettingsPage.tsx#L49-L108)
- [AdminPricingPage.tsx:216-800](file://frontend/src/pages/AdminPricingPage.tsx#L216-L800)
- [AdminCataloguePage.tsx:89-395](file://frontend/src/pages/AdminCataloguePage.tsx#L89-L395)
- [AdminPromotionsPage.tsx:46-159](file://frontend/src/pages/AdminPromotionsPage.tsx#L46-L159)
- [AdminUsersPage.tsx:40-236](file://frontend/src/pages/AdminUsersPage.tsx#L40-L236)

**Section sources**
- [App.tsx:82-139](file://frontend/src/App.tsx#L82-L139)

## Performance Considerations
- Use debounced search in catalogue to reduce network calls.
- Paginate price rules and collect all pages efficiently.
- Invalidate only affected query caches after mutations to avoid unnecessary refetches.
- Disable buttons during pending mutations to prevent duplicate submissions.
- Prefer client-side validation where possible to reduce round-trips.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Epson connection failures:
  - Verify mock mode selection; live mode exercises real credentials.
  - Ensure redirect URI is reachable from the tunnel hostname.
  - Complete authorization flow and paste the returned code.
- PayMongo test always passes in mock mode:
  - Switch off mock mode to validate live credentials.
- Pricing settings save rejected:
  - Check duplex factor range (0–100%), minimum partial percent (integer 0–100%), and fallback price > ₱0.
  - Ensure price per side ≥ ₱0.01; backend expects centavos.
- Catalogue product archive:
  - Archiving does not cancel or reprice existing orders; use reactivate to restore.
- Staff account creation:
  - Email required; password must be at least 8 characters.

**Section sources**
- [AdminSettingsPage.tsx:138-163](file://frontend/src/pages/AdminSettingsPage.tsx#L138-L163)
- [AdminSettingsPage.tsx:287-313](file://frontend/src/pages/AdminSettingsPage.tsx#L287-L313)
- [AdminPricingPage.tsx:143-173](file://frontend/src/pages/AdminPricingPage.tsx#L143-L173)
- [AdminPricingPage.tsx:361-392](file://frontend/src/pages/AdminPricingPage.tsx#L361-L392)
- [AdminCataloguePage.tsx:363-391](file://frontend/src/pages/AdminCataloguePage.tsx#L363-L391)
- [AdminUsersPage.tsx:72-83](file://frontend/src/pages/AdminUsersPage.tsx#L72-L83)

## Conclusion
The Admin Settings Page and its companion admin screens provide a comprehensive configuration surface for shop operations:
- Epson Connect authorization and testing ensure reliable printer integration.
- PayMongo testing and checkout options streamline payment workflows.
- Pricing rules and global knobs enable flexible, validated pricing strategies with real-time previews.
- Catalogue and promotions tools support service management and marketing campaigns.
- Staff user management enforces role-based access and operational separation.

Together, these components deliver a robust, user-friendly administration experience backed by clear validation, error handling, and efficient data flows.

[No sources needed since this section summarizes without analyzing specific files]