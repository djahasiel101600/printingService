# Pricing Configuration

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/pricing/models.py)
- [views.py](file://backend/apps/pricing/views.py)
- [quotation.py](file://backend/apps/pricing/quotation.py)
- [urls.py](file://backend/apps/pricing/urls.py)
- [serializers.py](file://backend/apps/pricing/serializers.py)
- [0002_pricingsettings.py](file://backend/apps/pricing/migrations/0002_pricingsettings.py)
- [tests.py](file://backend/apps/pricing/tests.py)
- [AdminPricingPage.tsx](file://frontend/src/pages/AdminPricingPage.tsx)
- [settings.py](file://backend/print_service/settings.py)
- [docker-compose.yml](file://docker-compose.yml)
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
10. [Appendices](#appendices)

## Introduction
This document explains how global pricing configuration is implemented and used across the printing service. It focuses on the `PricingSettings` singleton, the three global pricing knobs (`duplex_discount_factor`, `min_partial_percent`, `fallback_price_per_side`), their impact on quoting and payments, the admin interface for managing settings, the API endpoints for reading and writing configuration, and the migration strategy from environment variables to database storage. It also includes common configuration scenarios, impact analysis, and security considerations for pricing administration.

## Project Structure
The pricing configuration spans backend models, views, URL routing, quotation logic, migrations, tests, and a frontend admin page:

```mermaid
graph TB
subgraph "Backend"
M["pricing.models.PricingSettings"]
V["pricing.views.PricingSettingsView"]
Q["pricing.quotation.compute_quote"]
U["pricing.urls"]
S["pricing.serializers.PriceRuleSerializer"]
T["pricing.tests"]
MS["migrations.0002_pricingsettings"]
ST["print_service.settings"]
DC["docker-compose.yml"]
end
subgraph "Frontend"
F["AdminPricingPage.tsx"]
end
U --> V
V --> M
Q --> M
F --> V
T --> V
T --> M
MS --> M
ST --> MS
DC --> ST
```

**Diagram sources**
- [urls.py:1-14](file://backend/apps/pricing/urls.py#L1-L14)
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [0002_pricingsettings.py:8-58](file://backend/apps/pricing/migrations/0002_pricingsettings.py#L8-L58)
- [settings.py:196-197](file://backend/print_service/settings.py#L196-L197)
- [docker-compose.yml:42-43](file://docker-compose.yml#L42-L43)
- [AdminPricingPage.tsx:216-261](file://frontend/src/pages/AdminPricingPage.tsx#L216-L261)

**Section sources**
- [urls.py:1-14](file://backend/apps/pricing/urls.py#L1-L14)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

## Core Components
- `PricingSettings` model: A shop-wide singleton row (always `pk=1`) that stores the global pricing knobs. The class exposes `get_solo()` for convenient access.
- Global knobs:
  - `duplex_discount_factor`: Multiplier applied to per-side price for double-sided jobs; must be between 0.0 and 1.0.
  - `min_partial_percent`: Minimum down payment as a percentage of subtotal; must be an integer between 0 and 100.
  - `fallback_price_per_side`: Default centavos per printed side when no price rule matches; must be at least 1 centavo.
- Quotation engine reads these knobs to compute unit prices and totals.
- Payment logic uses `min_partial_percent` to calculate minimum down payment.
- API endpoint `/api/pricing/settings/` provides public read and admin-only write access.
- Migration `0002_pricingsettings` seeds the singleton from legacy environment variables so behavior remains identical after cutover.

**Section sources**
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [0002_pricingsettings.py:8-58](file://backend/apps/pricing/migrations/0002_pricingsettings.py#L8-L58)

## Architecture Overview
The pricing configuration architecture centers around a single database row accessed via a singleton helper. The API layer enforces permissions and validates inputs before persisting changes. The quotation engine consumes the singleton to compute quotes, while the frontend admin UI reads and updates the same endpoint.

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant API as "PricingSettingsView"
participant DB as "PricingSettings (pk=1)"
participant Quote as "compute_quote"
Admin->>API : GET /api/pricing/settings/
API->>DB : get_solo()
DB-->>API : PricingSettings row
API-->>Admin : {duplex_discount_factor, min_partial_percent, fallback_price_per_side, ...}
Admin->>API : PUT /api/pricing/settings/ {validated fields}
API->>API : validate & authorize
API->>DB : save(update_fields=[...])
API-->>Admin : Updated settings payload
Quote->>DB : get_solo()
DB-->>Quote : PricingSettings row
Quote->>Quote : apply duplex factor and fallback price
Quote-->>Admin : Quote lines and subtotal
```

**Diagram sources**
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)
- [models.py:74-77](file://backend/apps/pricing/models.py#L74-L77)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)

## Detailed Component Analysis

### PricingSettings Singleton Pattern
- The singleton is implemented by `get_solo()`, which ensures exactly one row with primary key `1` exists.
- The model’s docstring documents the migration path from environment variables to database storage and clarifies that after migration, the database is the single source of truth.

```mermaid
classDiagram
class PricingSettings {
+float duplex_discount_factor
+int min_partial_percent
+int fallback_price_per_side
+datetime updated_at
+get_solo() PricingSettings
}
```

**Diagram sources**
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

**Section sources**
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)

### Global Pricing Knobs and Their Impact
- `duplex_discount_factor`: Applied to per-side price for double-sided jobs during quote computation. Changing this affects all double-sided quotes immediately.
- `min_partial_percent`: Used by order/payment logic to compute the minimum down payment as a percentage of subtotal. Increasing it raises the required initial payment.
- `fallback_price_per_side`: Used when no matching price rule is found. Lowering it reduces fallback charges; raising it increases them.

```mermaid
flowchart TD
Start(["Quotation Entry"]) --> LoadKnobs["Load PricingSettings.get_solo()"]
LoadKnobs --> FindRule["Find PriceRule or use fallback_price_per_side"]
FindRule --> DoubleSided{"Double-sided?"}
DoubleSided --> |Yes| ApplyDuplex["unit_price = round(unit_price × duplex_discount_factor)"]
DoubleSided --> |No| KeepUnit["Keep unit_price"]
ApplyDuplex --> ComputeAmount["amount = sides × unit_price"]
KeepUnit --> ComputeAmount
ComputeAmount --> Aggregate["Aggregate lines into subtotal"]
Aggregate --> End(["Return Quote"])
```

**Diagram sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)

**Section sources**
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)

### API Endpoints for Reading and Writing Configuration
- Endpoint: `/api/pricing/settings/`
- Methods:
  - `GET`: Publicly returns current settings.
  - `PUT`: Requires authentication and shop admin role; validates each field and persists only provided keys.
- Validation rules:
  - `duplex_discount_factor`: Must be a number between 0.0 and 1.0.
  - `min_partial_percent`: Must be an integer between 0 and 100.
  - `fallback_price_per_side`: Must be an integer ≥ 1 centavo.
- Response includes both raw values and a peso representation for `fallback_price_per_side`.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Router as "URL Router"
participant View as "PricingSettingsView"
participant Perm as "IsShopAdmin"
participant Model as "PricingSettings"
Client->>Router : GET /api/pricing/settings/
Router->>View : Dispatch GET
View->>Model : get_solo()
Model-->>View : Settings row
View-->>Client : 200 JSON
Client->>Router : PUT /api/pricing/settings/
Router->>View : Dispatch PUT
View->>Perm : Check IsAuthenticated + IsShopAdmin
Perm-->>View : Authorized?
View->>View : Validate fields
View->>Model : save(update_fields=[...])
View-->>Client : 200 JSON or 400 errors
```

**Diagram sources**
- [urls.py:1-14](file://backend/apps/pricing/urls.py#L1-L14)
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)

**Section sources**
- [urls.py:1-14](file://backend/apps/pricing/urls.py#L1-L14)
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)

### Admin Interface for Managing Settings
- The frontend admin page fetches settings via `/pricing/settings/`, displays the three knobs, validates input locally using the same rules enforced by the backend, and submits updates through a `PUT` request.
- The UI converts percentages and pesos for display and sends normalized values back to the API.

```mermaid
flowchart TD
UIStart(["AdminPricingPage loads"]) --> Fetch["GET /pricing/settings/"]
Fetch --> Display["Display duplex%, min partial%, fallback ₱"]
Display --> Edit["User edits knobs"]
Edit --> Validate["Local validation mirrors backend rules"]
Validate --> Save{"Valid?"}
Save --> |No| ShowErrors["Show inline errors"]
Save --> |Yes| Submit["PUT /pricing/settings/"]
Submit --> UpdateUI["Refetch and update UI"]
```

**Diagram sources**
- [AdminPricingPage.tsx:216-261](file://frontend/src/pages/AdminPricingPage.tsx#L216-L261)

**Section sources**
- [AdminPricingPage.tsx:216-261](file://frontend/src/pages/AdminPricingPage.tsx#L216-L261)

### Migration Strategy from Environment Variables to Database Storage
- Migration `0002_pricingsettings` creates the `PricingSettings` table and seeds the singleton row from legacy environment variables `DUPLEX_DISCOUNT_FACTOR` and `MIN_PARTIAL_PERCENT`, with a hardcoded default fallback of 500 centavos.
- After migration, the database is the single source of truth; environment variables remain documented but do not affect runtime behavior.

```mermaid
flowchart TD
Deploy["Deploy with env vars"] --> RunMigration["Run migration 0002"]
RunMigration --> Seed["Seed PricingSettings from DUPLEX_DISCOUNT_FACTOR / MIN_PARTIAL_PERCENT"]
Seed --> DBOnly["DB becomes single source of truth"]
DBOnly --> Runtime["Runtime reads PricingSettings.get_solo()"]
```

**Diagram sources**
- [0002_pricingsettings.py:8-58](file://backend/apps/pricing/migrations/0002_pricingsettings.py#L8-L58)
- [settings.py:196-197](file://backend/print_service/settings.py#L196-L197)
- [docker-compose.yml:42-43](file://docker-compose.yml#L42-L43)

**Section sources**
- [0002_pricingsettings.py:8-58](file://backend/apps/pricing/migrations/0002_pricingsettings.py#L8-L58)
- [settings.py:196-197](file://backend/print_service/settings.py#L196-L197)
- [docker-compose.yml:42-43](file://docker-compose.yml#L42-L43)

## Dependency Analysis
- `PricingSettingsView` depends on `PricingSettings` model and activity logging services.
- `compute_quote` depends on `PricingSettings` and `PriceRule` lookup logic.
- Frontend admin page depends on the `/pricing/settings/` endpoint.
- Tests assert public read behavior, admin-only write enforcement, validation, and quote usage of the duplex factor.

```mermaid
graph LR
Views["PricingSettingsView"] --> Models["PricingSettings"]
Quotation["compute_quote"] --> Models
Frontend["AdminPricingPage.tsx"] --> Views
Tests["pricing.tests"] --> Views
Tests --> Models
```

**Diagram sources**
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [AdminPricingPage.tsx:216-261](file://frontend/src/pages/AdminPricingPage.tsx#L216-L261)
- [tests.py:39-116](file://backend/apps/pricing/tests.py#L39-L116)

**Section sources**
- [views.py:97-185](file://backend/apps/pricing/views.py#L97-L185)
- [models.py:39-78](file://backend/apps/pricing/models.py#L39-L78)
- [quotation.py:110-154](file://backend/apps/pricing/quotation.py#L110-L154)
- [AdminPricingPage.tsx:216-261](file://frontend/src/pages/AdminPricingPage.tsx#L216-L261)
- [tests.py:39-116](file://backend/apps/pricing/tests.py#L39-L116)

## Performance Considerations
- Singleton access via `get_solo()` uses `get_or_create(pk=1)`, which is efficient and safe for concurrent reads/writes.
- Quotation computes unit prices and applies the duplex discount in constant time per line; overall complexity is linear in the number of specification lines.
- Field-level validation in the API avoids unnecessary database writes and reduces latency on invalid payloads.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unauthorized or forbidden PUT requests: Ensure the user is authenticated and has shop admin privileges. Anonymous or non-admin users receive 401 or 403 respectively.
- Validation failures: Check that `duplex_discount_factor` is a float between 0.0 and 1.0, `min_partial_percent` is an integer between 0 and 100, and `fallback_price_per_side` is an integer ≥ 1.
- No change after updating settings: Confirm only provided keys are updated; other fields retain previous values.
- Quote discrepancy after changing duplex factor: Verify the new factor is persisted and re-run quote computation; tests confirm quotes reflect the latest DB value.

**Section sources**
- [views.py:126-185](file://backend/apps/pricing/views.py#L126-L185)
- [tests.py:58-116](file://backend/apps/pricing/tests.py#L58-L116)

## Conclusion
The pricing configuration system centralizes critical business rules in a single database row, ensuring consistent quoting and payment calculations across the application. The admin interface and API provide secure, validated control over global knobs, while the migration strategy guarantees a smooth transition from environment variables to persistent storage. Proper understanding of these components enables safe, predictable adjustments to pricing behavior.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Common Configuration Scenarios
- Adjust duplex discount for promotional campaigns: Set `duplex_discount_factor` closer to 0.7–0.85 to offer double-sided discounts while preserving margins.
- Increase minimum down payment for high-value orders: Raise `min_partial_percent` to reduce risk exposure.
- Handle unmatched print configurations: Tune `fallback_price_per_side` to ensure reasonable fallback pricing when no explicit rule matches.

[No sources needed since this section provides general guidance]

### Security Considerations for Pricing Administration
- Only shop admins can modify pricing settings; the API enforces authentication and role checks.
- All updates are logged with before/after snapshots for auditability.
- Input validation prevents out-of-range or malformed values from being persisted.

**Section sources**
- [views.py:11-31](file://backend/apps/pricing/views.py#L11-L31)
- [views.py:126-185](file://backend/apps/pricing/views.py#L126-L185)