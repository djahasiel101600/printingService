# Promotions System

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/promotions/models.py)
- [services.py](file://backend/apps/promotions/services.py)
- [views.py](file://backend/apps/promotions/views.py)
- [serializers.py](file://backend/apps/promotions/serializers.py)
- [urls.py](file://backend/apps/promotions/urls.py)
- [admin.py](file://backend/apps/promotions/admin.py)
- [web_views.py](file://backend/apps/promotions/web_views.py)
- [0001_initial.py](file://backend/apps/promotions/migrations/0001_initial.py)
- [0002_orderpromotion_order_promotion_one_per_order.py](file://backend/apps/promotions/migrations/0002_orderpromotion_order_promotion_one_per_order.py)
- [0003_promotion_validation_criteria.py](file://backend/apps/promotions/migrations/0003_promotion_validation_criteria.py)
- [0004_promotion_buy1take1.py](file://backend/apps/promotions/migrations/0004_promotion_buy1take1.py)
- [0005_alter_promotion_b1t1_quantity_threshold.py](file://backend/apps/promotions/migrations/0005_alter_promotion_b1t1_quantity_threshold.py)
- [0006_promotionredemption_free_units_and_more.py](file://backend/apps/promotions/migrations/0006_promotionredemption_free_units_and_more.py)
- [tests.py](file://backend/apps/promotions/tests.py)
- [test_url_contract.py](file://backend/apps/common/test_url_contract.py)
- [types.ts](file://frontend/src/lib/types.ts)
- [promotions.ts](file://frontend/src/lib/promotions.ts)
- [HomePage.tsx](file://frontend/src/pages/HomePage.tsx)
- [AdminPromotionsPage.tsx](file://frontend/src/pages/AdminPromotionsPage.tsx)
</cite>

## Update Summary
**Changes Made**
- Fixed URL parameter naming mismatch in admin promotion codes endpoint by changing `<int:pk>` to `<int:promotion_pk>` to prevent generic 500 errors.
- Added comprehensive URL contract testing infrastructure in `backend/apps/common/test_url_contract.py` to validate URL capture names match view method parameters.
- Enhanced promotion code API test coverage with seven new test cases covering CRUD operations, validation, authentication, and error handling scenarios.
- Improved error handling for URL parameter mismatches to provide actionable feedback instead of generic server errors.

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
The Promotions System enables the printing service to create, publish, and apply limited-time offers to orders. It supports percentage discounts, fixed amount discounts, free catalogue products, and a Buy 1 Take 1 benefit that can increase the number of printed pieces while keeping the customer's paid quantity unchanged. The system enforces scheduling, codes, per-customer limits, global redemption caps, budget caps, minimum spend or quantity rules, email verification requirements, and product eligibility. It also records promotion events for analytics and preserves historical snapshots so quotes remain accurate after promotions change.

Enhanced Buy 1 Take 1 functionality now uses sophisticated block-based quantity calculation with improved delivered quantity resolution, precise free units computation methods, and comprehensive redemption tracking through the new `free_units` field that tracks gifted pieces per claim. Recent improvements include URL parameter validation to prevent generic 500 errors and comprehensive test coverage for promotion code management.

## Project Structure
The backend is a Django application under `backend/apps/promotions`. It exposes REST endpoints through DRF views, serializes data with DRF serializers, persists state in models, and implements business logic in services. A small set of web views renders a crawler-friendly landing page. Migrations evolve the schema over time. The frontend consumes public and admin endpoints from React pages and shared library helpers.

```mermaid
graph TB
subgraph "Frontend"
Home["HomePage.tsx"]
Admin["AdminPromotionsPage.tsx"]
Types["types.ts"]
Lib["promotions.ts"]
end
subgraph "Backend Promotions App"
URLs["urls.py"]
Views["views.py"]
Serializers["serializers.py"]
Services["services.py"]
Models["models.py"]
WebViews["web_views.py"]
AdminUI["admin.py"]
Tests["tests.py"]
end
subgraph "Common Testing Infrastructure"
URLContract["test_url_contract.py"]
end
subgraph "External Apps"
Orders["orders.models.Order"]
Catalogue["catalogue.Product"]
CommonCriteria["common.criteria"]
end
Home --> Lib
Admin --> Lib
Lib --> URLs
URLs --> Views
Views --> Serializers
Views --> Services
Services --> Models
Services --> Orders
Models --> Catalogue
Models --> CommonCriteria
WebViews --> Models
AdminUI --> Models
URLContract --> URLs
```

**Diagram sources**
- [urls.py:1-30](file://backend/apps/promotions/urls.py#L1-L30)
- [views.py:1-236](file://backend/apps/promotions/views.py#L1-L236)
- [serializers.py:1-149](file://backend/apps/promotions/serializers.py#L1-L149)
- [services.py:1-726](file://backend/apps/promotions/services.py#L1-L726)
- [models.py:1-311](file://backend/apps/promotions/models.py#L1-L311)
- [web_views.py:1-28](file://backend/apps/promotions/web_views.py#L1-L28)
- [admin.py:1-55](file://backend/apps/promotions/admin.py#L1-L55)
- [test_url_contract.py:1-56](file://backend/apps/common/test_url_contract.py#L1-L56)
- [types.ts:432-631](file://frontend/src/lib/types.ts#L432-L631)
- [promotions.ts:49-127](file://frontend/src/lib/promotions.ts#L49-L127)
- [HomePage.tsx:150-171](file://frontend/src/pages/HomePage.tsx#L150-L171)
- [AdminPromotionsPage.tsx:91-118](file://frontend/src/pages/AdminPromotionsPage.tsx#L91-L118)

**Section sources**
- [urls.py:1-30](file://backend/apps/promotions/urls.py#L1-L30)
- [views.py:1-236](file://backend/apps/promotions/views.py#L1-L236)
- [serializers.py:1-149](file://backend/apps/promotions/serializers.py#L1-L149)
- [services.py:1-726](file://backend/apps/promotions/services.py#L1-L726)
- [models.py:1-311](file://backend/apps/promotions/models.py#L1-L311)
- [web_views.py:1-28](file://backend/apps/promotions/web_views.py#L1-L28)
- [admin.py:1-55](file://backend/apps/promotions/admin.py#L1-L55)
- [test_url_contract.py:1-56](file://backend/apps/common/test_url_contract.py#L1-L56)
- [types.ts:432-631](file://frontend/src/lib/types.ts#L432-L631)
- [promotions.ts:49-127](file://frontend/src/lib/promotions.ts#L49-L127)
- [HomePage.tsx:150-171](file://frontend/src/pages/HomePage.tsx#L150-L171)
- [AdminPromotionsPage.tsx:91-118](file://frontend/src/pages/AdminPromotionsPage.tsx#L91-L118)

## Core Components
- Promotion model: Defines offer metadata, benefit type, thresholds, scheduling, limits, budgets, code requirement, email verification, featured flag, landing content, and validation criteria.
- PromotionCode: Optional per-offer codes with activity flags and per-code redemption caps.
- PromotionRedemption: Tracks reserved, redeemed, and released states per order, including discount and budget hold accounting plus the new `free_units` field for tracking gifted pieces.
- OrderPromotion: Immutable snapshot attached to an order preserving applied benefit details and discount amount.
- PromotionEvent: Analytics log for views, signups, orders, reservations, redemptions, releases, and rejections with UTM fields.
- Services: Pure evaluation and reservation logic, B1T1 delivered quantity computation, quote line generation, event recording, and comprehensive free units tracking.
- Views: Public listing and detail, event recording, admin CRUD for promotions and codes, criteria endpoint, and redemption listing with free units visibility.
- Serializers: Input/output contracts for admin and public APIs, including computed live status, counts, remaining budget, and free units exposure.
- Web view: Renders a landing page with promotion context and optional display code.
- Admin UI: Django admin configuration for quick inspection and filtering.

**Section sources**
- [models.py:11-311](file://backend/apps/promotions/models.py#L11-L311)
- [services.py:14-726](file://backend/apps/promotions/services.py#L14-L726)
- [views.py:24-236](file://backend/apps/promotions/views.py#L24-L236)
- [serializers.py:10-149](file://backend/apps/promotions/serializers.py#L10-L149)
- [web_views.py:8-28](file://backend/apps/promotions/web_views.py#L8-L28)
- [admin.py:9-55](file://backend/apps/promotions/admin.py#L9-L55)

## Architecture Overview
The system separates concerns into models (schema), services (business rules), views (HTTP layer), and serializers (data contracts). Evaluation is idempotent and safe for retries; reservation uses database locks to prevent double spending of budgets and codes. Historical snapshots ensure quotes remain stable even if the underlying promotion changes later.

```mermaid
sequenceDiagram
participant Client as "Frontend"
participant API as "Promotions API"
participant Service as "Promotion Services"
participant DB as "Database"
participant Orders as "Order Model"
Client->>API : "GET /promotions/active/"
API->>DB : "Query active promotions"
DB-->>API : "Promotion list"
API-->>Client : "Public promotion payloads"
Client->>API : "POST /promotions/{slug}/events/"
API->>Service : "record_event(...)"
Service->>DB : "Insert PromotionEvent"
DB-->>Service : "Created"
Service-->>API : "OK"
API-->>Client : "Recorded"
Client->>API : "POST /admin/promotions/"
API->>Service : "Validation via serializer"
API->>DB : "Create Promotion"
DB-->>API : "Created"
API-->>Client : "Admin promotion payload"
Client->>API : "POST /admin/promotions/{id}/codes/"
API->>DB : "Create PromotionCode"
DB-->>API : "Created"
API-->>Client : "Code payload"
Note over Client,Orders : "Checkout flow"
Client->>API : "Reserve promotion on order"
API->>Service : "reserve_order_promotion(order, gross_subtotal)"
Service->>DB : "SELECT FOR UPDATE on order and promotion"
Service->>Service : "_evaluate_locked(...)"
Service->>DB : "Create PromotionRedemption + OrderPromotion"
DB-->>Service : "Persisted with free_units"
Service-->>API : "Redemption"
API-->>Client : "Applied discount and lines"
```

**Diagram sources**
- [views.py:72-112](file://backend/apps/promotions/views.py#L72-L112)
- [views.py:115-183](file://backend/apps/promotions/views.py#L115-L183)
- [views.py:186-218](file://backend/apps/promotions/views.py#L186-L218)
- [services.py:542-600](file://backend/apps/promotions/services.py#L542-L600)
- [services.py:48-60](file://backend/apps/promotions/services.py#L48-L60)

## Detailed Component Analysis

### Data Model
The promotion domain centers around five entities with enhanced free units tracking:
- Promotion: Offer definition with benefit type, value, thresholds, eligibility, scheduling, limits, budget, code requirement, email verification, featured flag, landing text, and validation criteria.
- PromotionCode: Optional activation key tied to a promotion with activity and per-code cap.
- PromotionRedemption: Per-order reservation lifecycle with discount and budget hold tracking plus the new `free_units` field that tracks gifted pieces per claim.
- OrderPromotion: Snapshot of applied promotion on an order, ensuring one promotion per order.
- PromotionEvent: Event log with UTM parameters and optional user/order references.

```mermaid
classDiagram
class Promotion {
+string name
+string slug
+string description
+string benefit_type
+int value
+Product free_product
+int free_quantity
+int b1t1_quantity_threshold
+Product eligible_product
+string eligible_category
+int min_spend
+int min_quantity
+datetime starts_at
+datetime ends_at
+string status
+int total_redemption_limit
+int per_customer_limit
+int budget_amount
+bool requires_code
+bool requires_email_verified
+bool is_featured
+string landing_title
+string landing_message
+string banner_text
+string terms_text
+string cta_label
+json validation_criteria
+is_live() bool
+redemption_count() int
+budget_used() int
+b1t1_earned_free_units(paid_quantity) int
+b1t1_delivered_quantity(paid_quantity, max_quantity) int
+b1t1_free_units(quantity) int
}
class PromotionCode {
+Promotion promotion
+string code
+bool is_active
+int max_redemptions
+redemption_count() int
}
class PromotionRedemption {
+Promotion promotion
+PromotionCode code
+Order order
+User customer
+string customer_email
+string status
+int discount_amount
+int free_units
+int reserved_budget_amount
+datetime reserved_at
+datetime redeemed_at
+datetime released_at
+string release_reason
}
class OrderPromotion {
+Order order
+Promotion promotion
+PromotionCode code
+string name_snapshot
+string benefit_type_snapshot
+int value_snapshot
+int discount_amount
+json snapshot
}
class PromotionEvent {
+Promotion promotion
+Order order
+User user
+string event_type
+string utm_source
+string utm_medium
+string utm_campaign
+string utm_content
+json metadata
}
Promotion "1" o-- "*" PromotionCode : "has"
Promotion "1" o-- "*" PromotionRedemption : "reservations"
Promotion "1" o-- "*" OrderPromotion : "snapshots"
Promotion "1" o-- "*" PromotionEvent : "logs"
PromotionCode "1" o-- "*" PromotionRedemption : "used by"
PromotionCode "1" o-- "*" OrderPromotion : "snapshot"
OrderPromotion "1" o-- "1" Order : "attached"
PromotionRedemption "1" o-- "1" Order : "one-to-one"
```

**Diagram sources**
- [models.py:11-311](file://backend/apps/promotions/models.py#L11-L311)

**Section sources**
- [models.py:11-311](file://backend/apps/promotions/models.py#L11-L311)

### Business Logic and Evaluation
Services implement promotion evaluation, code resolution, eligibility checks, budget holds, and B1T1 delivered quantity computation with comprehensive free units tracking. Key behaviors include:
- Code normalization and association with promotion.
- Live status enforcement and scheduling constraints.
- Product/category eligibility and free-product matching.
- Minimum quantity and spend validation.
- Global and per-customer redemption limits.
- Budget exhaustion checks using reserved budget aggregation.
- Snapshot creation for historical accuracy.
- Reservation lifecycle with atomic transactions and row-level locking.
- **Enhanced** Free units calculation and tracking throughout the entire promotion lifecycle.

```mermaid
flowchart TD
Start(["Evaluate Promotion"]) --> Resolve["Resolve identifier and code"]
Resolve --> CheckLive{"Promotion live?"}
CheckLive --> |No| ErrorInactive["Raise inactive error"]
CheckLive --> |Yes| CheckCode{"Requires code?"}
CheckCode --> |Yes & missing| ErrorCodeRequired["Raise code required"]
CheckCode --> |No or provided| CheckEmail{"Requires verified email?"}
CheckEmail --> |Yes & not verified| ErrorVerification["Raise verification error"]
CheckEmail --> |No or satisfied| CheckEligibility["Check product/category/free-product rules"]
CheckEligibility --> CheckQuantity["Check min quantity and B1T1 threshold"]
CheckQuantity --> CheckSpend["Check min spend"]
CheckSpend --> CheckLimits["Check total and per-customer limits"]
CheckLimits --> CheckCodeLimit{"Code has limit?"}
CheckCodeLimit --> |Yes & exhausted| ErrorCodeExhausted["Raise code exhausted"]
CheckCodeLimit --> |No| ComputeDiscount["Compute discount and budget hold"]
ComputeDiscount --> CheckBudget{"Budget sufficient?"}
CheckBudget --> |No| ErrorBudget["Raise budget exhausted"]
CheckBudget --> |Yes| CreateSnapshot["Create evaluation snapshot"]
CreateSnapshot --> ReturnEval["Return PromotionEvaluation"]
ErrorInactive --> End(["Exit"])
ErrorCodeRequired --> End
ErrorVerification --> End
ErrorCodeExhausted --> End
ErrorBudget --> End
ReturnEval --> End
```

**Diagram sources**
- [services.py:68-96](file://backend/apps/promotions/services.py#L68-L96)
- [services.py:275-426](file://backend/apps/promotions/services.py#L275-L426)

**Section sources**
- [services.py:14-726](file://backend/apps/promotions/services.py#L14-L726)

### Buy 1 Take 1 Quantity Handling
B1T1 increases the number of printed pieces while preserving the customer's paid quantity. The service computes delivered quantity, validates the grown basket before applying it, and returns a distinct quote line label showing how many free units are included.

Enhanced with sophisticated block-based quantity calculation where customers earn free units in complete blocks of the threshold value. The system now provides three core methods: `b1t1_earned_free_units()` calculates bonus pieces based on purchased quantity, `b1t1_delivered_quantity()` determines total production quantity, and `b1t1_free_units()` computes free units within a delivered basket.

```mermaid
flowchart TD
Start(["resolve_b1t1_delivered_quantity"]) --> ValidatePaid["Validate paid_quantity"]
ValidatePaid --> HasProduct{"Product present?"}
HasProduct --> |No| ReturnPaid["Return paid_quantity"]
HasProduct --> |Yes| ResolvePromo["Resolve promotion by identifier/code"]
ResolvePromo --> IsB1T1{"Benefit is buy1take1?"}
IsB1T1 --> |No| ReturnPaid
IsB1T1 --> |Yes| FreeProductMatch{"Free product matches ordered product?"}
FreeProductMatch --> |No| ReturnPaid
FreeProductMatch --> |Yes| Delivered["Compute delivered = paid + bonus"]
Delivered --> CapMax{"Delivered <= paid or exceeds product max?"}
CapMax --> |Yes| ReturnPaid
CapMax --> |No| TrialEval["Trial evaluate with delivered quantity"]
TrialEval --> EvalOk{"Evaluation succeeds?"}
EvalOk --> |No| ReturnPaid
EvalOk --> |Yes| ReturnDelivered["Return delivered quantity"]
```

**Diagram sources**
- [services.py:456-524](file://backend/apps/promotions/services.py#L456-L524)

**Section sources**
- [services.py:456-524](file://backend/apps/promotions/services.py#L456-L524)

### Block-Based Quantity Calculation
The enhanced Buy 1 Take 1 system now uses sophisticated block-based calculations to determine free units and delivered quantities with precise control over promotional quantities.

New block-based calculation methods provide precise control over promotional quantities:

- **Block Calculation**: Free units are awarded only for complete blocks of purchased items. For example, a "Buy 2 Take 2" promotion gives no free items for single purchases but awards 2 free items for every 2 purchased.
- **Delivered Quantity Resolution**: The system calculates total production quantity by adding earned free units to purchased quantity, respecting product maximum limits.
- **Free Units Computation**: The `b1t1_free_units()` method determines how many free units exist within a delivered basket, always returning exactly half of complete blocks.
- **Bonus Units Calculation**: The `b1t1_bonus_units()` method applies allowance and max_quantity constraints to calculate actual gifted pieces.

```mermaid
flowchart TD
Start(["Block Calculation"]) --> GetThreshold["Get b1t1_quantity_threshold"]
GetThreshold --> CalculateBlocks["Calculate complete blocks: floor(purchased / threshold)"]
CalculateBlocks --> EarnedUnits["Earned units = blocks × threshold"]
EarnedUnits --> ApplyConstraints["Apply allowance and max_quantity constraints"]
ApplyConstraints --> DeliveredCalc["Delivered = purchased + bonus"]
DeliveredCalc --> FinalResult["Final delivered quantity"]
```

**Diagram sources**
- [models.py:121-175](file://backend/apps/promotions/models.py#L121-L175)
- [services.py:456-524](file://backend/apps/promotions/services.py#L456-L524)

**Section sources**
- [models.py:121-175](file://backend/apps/promotions/models.py#L121-L175)
- [services.py:456-524](file://backend/apps/promotions/services.py#L456-L524)

### Migration and Field Clarification
New migrations enhance the Buy 1 Take 1 functionality with clearer field semantics and improved validation.

Migration `0005_alter_promotion_b1t1_quantity_threshold` clarifies the `b1t1_quantity_threshold` field behavior:

- **Enhanced Help Text**: Provides clear explanation that free pieces are added on top of ordered quantity, so shops print them while customers pay only for what they requested.
- **Validation Constraints**: Maintains positive integer validation with default value of 1.
- **Semantic Clarity**: Explicitly documents that this field controls how many pieces customers must buy to earn the same number free.

Migration `0006_promotionredemption_free_units_and_more.py` adds critical tracking capabilities:

- **New free_units Field**: Adds `PositiveIntegerField` to track gifted pieces per redemption claim.
- **Enhanced per_customer_limit Help Text**: Clarifies that for Buy 1 Take 1, the limit also caps the free pieces themselves, so a limit of 2 gives away at most 2 pieces regardless of purchase volume.
- **Comprehensive Tracking**: Enables detailed reporting of free units distributed across customer budgets and orders.

**Section sources**
- [0005_alter_promotion_b1t1_quantity_threshold.py:1-19](file://backend/apps/promotions/migrations/0005_alter_promotion_b1t1_quantity_threshold.py#L1-L19)
- [0006_promotionredemption_free_units_and_more.py:1-24](file://backend/apps/promotions/migrations/0006_promotionredemption_free_units_and_more.py#L1-L24)

### Reservation and Redemption Lifecycle
Reservation is atomic and idempotent. It resolves the promotion and code under lock, evaluates eligibility and budget, creates or updates a redemption record with free units tracking, writes an order promotion snapshot, and records a reserved event. Finalization reuses reservation and releases on failure. Marking redeemed transitions reserved to redeemed and records the event. Releasing transitions reserved to released and records the reason.

Enhanced with comprehensive free units tracking throughout the reservation lifecycle, ensuring accurate accounting of gifted pieces across customer budgets.

```mermaid
sequenceDiagram
participant Caller as "Order Flow"
participant Service as "reserve_order_promotion"
participant DB as "Database"
participant Events as "PromotionEvent"
Caller->>Service : "reserve_order_promotion(order, gross_subtotal)"
Service->>DB : "SELECT FOR UPDATE on order"
Service->>DB : "SELECT FOR UPDATE on promotion"
Service->>Service : "_evaluate_locked(...)"
alt No existing redemption
Service->>DB : "Create PromotionRedemption (reserved) with free_units"
Service->>Events : "record_event(RESERVED)"
else Existing redemption
Service->>DB : "Update discount/budget_hold/free_units"
end
Service->>DB : "Write OrderPromotion snapshot"
Service-->>Caller : "Redemption with free units"
```

**Diagram sources**
- [services.py:542-600](file://backend/apps/promotions/services.py#L542-L600)
- [services.py:610-650](file://backend/apps/promotions/services.py#L610-L650)

**Section sources**
- [services.py:542-650](file://backend/apps/promotions/services.py#L542-L650)

### API Surface
Public endpoints expose active promotions, individual promotion details, and landing-page view events. Admin endpoints manage promotions, codes, criteria, and redemptions with free units visibility. All admin mutations are protected by authentication and shop-admin permission.

| Endpoint | Method | Purpose | Access |
|---|---|---|---|
| `/promotions/active/` | GET | List currently active promotions | Public |
| `/promotions/{slug}/` | GET | Fetch promotion detail by slug | Public |
| `/promotions/{slug}/events/` | POST | Record landing page view with UTM | Public (throttled) |
| `/admin/promotions/` | GET, POST | List and create promotions | Shop admin |
| `/admin/promotions/{id}/` | PATCH, DELETE | Update or delete promotion | Shop admin |
| `/admin/promotions/{id}/criteria/` | GET, PUT | Read/write validation criteria | Shop admin |
| `/admin/promotions/{id}/codes/` | GET, POST | List and create codes | Shop admin |
| `/admin/promotions/codes/{id}/` | PATCH, DELETE | Update or delete code | Shop admin |
| `/admin/promotions/redemptions/` | GET | List redemptions with filters and free units | Shop admin |

**Updated** The admin promotion codes endpoint now uses explicit parameter naming (`promotion_pk`) to prevent URL parameter mismatches that could cause generic 500 errors.

**Section sources**
- [views.py:72-236](file://backend/apps/promotions/views.py#L72-L236)
- [urls.py:15-25](file://backend/apps/promotions/urls.py#L15-L25)

### Frontend Integration
The frontend fetches active promotions for the homepage hero, displays promotion cards in the admin, and provides helper functions for creating, updating, and deleting promotions and codes. TypeScript types mirror backend structures, including benefit kinds, B1T1 threshold, and the new free_units field for redemption tracking.

```mermaid
graph LR
Home["HomePage.tsx"] --> FetchActive["fetchActivePromotions()"]
Admin["AdminPromotionsPage.tsx"] --> AdminAPI["fetchAdminPromotions()"]
Admin --> Create["createPromotion()"]
Admin --> Update["updatePromotion()"]
Admin --> Delete["deletePromotion()"]
Admin --> Codes["createPromotionCode()"]
FetchActive --> Types["types.ts Promotion"]
AdminAPI --> Types
```

**Diagram sources**
- [promotions.ts:49-127](file://frontend/src/lib/promotions.ts#L49-L127)
- [types.ts:432-631](file://frontend/src/lib/types.ts#L432-L631)
- [HomePage.tsx:150-171](file://frontend/src/pages/HomePage.tsx#L150-L171)
- [AdminPromotionsPage.tsx:91-118](file://frontend/src/pages/AdminPromotionsPage.tsx#L91-L118)

**Section sources**
- [promotions.ts:49-127](file://frontend/src/lib/promotions.ts#L49-L127)
- [types.ts:432-631](file://frontend/src/lib/types.ts#L432-L631)
- [HomePage.tsx:150-171](file://frontend/src/pages/HomePage.tsx#L150-L171)
- [AdminPromotionsPage.tsx:91-118](file://frontend/src/pages/AdminPromotionsPage.tsx#L91-L118)

### Comprehensive Test Coverage
The test suite provides extensive coverage for all Buy 1 Take 1 scenarios, ensuring robust functionality across different configurations and edge cases.

Enhanced test coverage includes:

- **Block-Based Calculations**: Tests verify that free units are calculated correctly for various thresholds (1, 2, 3) and purchased quantities.
- **Delivered Quantity Validation**: Ensures delivered quantities respect product maximum limits and maintain pricing fairness.
- **Free Units Computation**: Validates that free units are always exactly half of complete blocks in delivered baskets.
- **Pricing Integration**: Confirms that Buy 1 Take 1 promotions integrate correctly with the overall pricing system.
- **API Contract Testing**: Verifies that public and admin APIs properly handle Buy 1 Take 1 promotions.
- **Edge Case Handling**: Tests cover boundary conditions like zero quantities, maximum limits, and alternative target products.
- **Per-Customer Budget Testing**: Validates that free units are tracked correctly across multiple orders and customer budgets.
- **Redemption Lifecycle Testing**: Ensures free units are properly accounted for during reservation, redemption, and release operations.

**Updated** New comprehensive promotion code API tests provide full CRUD coverage including:

- **Admin CRUD Operations**: Tests verify listing and creating codes on promotions work correctly.
- **Validation Scenarios**: Tests ensure duplicate codes return validation errors (400) rather than server errors (500).
- **Authentication Protection**: Tests confirm code endpoints require admin authentication and reject unauthorized access.
- **Error Handling**: Tests verify proper 404 responses for missing promotions and rejection of blank codes.
- **URL Parameter Validation**: Tests ensure URL parameter naming matches view signatures to prevent generic 500 errors.

**Section sources**
- [tests.py:611-943](file://backend/apps/promotions/tests.py#L611-L943)
- [tests.py:1150-1224](file://backend/apps/promotions/tests.py#L1150-L1224)

### URL Contract Testing Infrastructure
A new comprehensive URL contract testing system ensures that URL capture names match the view method parameters they're passed to, preventing generic 500 errors that were previously difficult to diagnose.

The URL contract test infrastructure walks the entire URL configuration tree and validates that every named capture in URL patterns corresponds to a parameter in the corresponding view method. This prevents the common Django issue where a route written as `<int:pk>` cannot serve a method declared `def post(self, request, promotion_pk)`, which would raise a TypeError that escapes DRF's exception handling and results in a generic "request could not be completed" 500 error.

```mermaid
flowchart TD
Start(["URL Contract Test"]) --> WalkPatterns["Walk URL patterns recursively"]
WalkPatterns --> ExtractCaptures["Extract named captures from regex"]
ExtractCaptures --> FindViewClass["Find view class from callback"]
FindViewClass --> CheckHandlers["Check each HTTP handler method"]
CheckHandlers --> InspectSignature["Inspect method signature parameters"]
InspectSignature --> CompareNames["Compare capture names vs parameters"]
CompareNames --> ReportProblems["Report mismatches as test failures"]
ReportProblems --> FixRequired["Fix URL pattern or view parameter"]
```

**Diagram sources**
- [test_url_contract.py:21-56](file://backend/apps/common/test_url_contract.py#L21-L56)

**Section sources**
- [test_url_contract.py:1-56](file://backend/apps/common/test_url_contract.py#L1-L56)

## Dependency Analysis
The promotions app depends on:
- `apps.orders.models.Order`: One-to-one redemption linkage and order snapshots.
- `apps.catalogue.Product`: Eligible and free product references.
- `apps.common.criteria.validate_validation_criteria`: JSON rule validation reused across serializers and models.
- `apps.activitylog.services.log_activity`: Audit logging for admin mutations.
- `apps.pricing.views.IsShopAdmin`: Permission mixin for admin routes.

```mermaid
graph TB
Promotions["Promotions App"] --> Orders["orders.models.Order"]
Promotions --> Catalogue["catalogue.Product"]
Promotions --> Criteria["common.criteria"]
Promotions --> Activity["activitylog.services"]
Promotions --> PricingPerm["pricing.views.IsShopAdmin"]
```

**Diagram sources**
- [services.py:9-11](file://backend/apps/promotions/services.py#L9-L11)
- [models.py:8-8](file://backend/apps/promotions/models.py#L8-L8)
- [views.py:10-12](file://backend/apps/promotions/views.py#L10-L12)

**Section sources**
- [services.py:9-11](file://backend/apps/promotions/services.py#L9-L11)
- [models.py:8-8](file://backend/apps/promotions/models.py#L8-L8)
- [views.py:10-12](file://backend/apps/promotions/views.py#L10-L12)

## Performance Considerations
- Use indexes already defined on redemptions and events for fast lookups by promotion/status and customer/email combinations.
- Prefer read-only queries for public endpoints; avoid heavy prefetch unless needed.
- Keep evaluation pure and side-effect free until reservation; this allows cheap preview without locking.
- Batch admin listings with select_related/prefetch_related where appropriate to reduce N+1 queries.
- Avoid repeated SELECT FOR UPDATE outside reservation paths; reserve only when committing a redemption.
- **Enhanced** Block-based quantity calculations are optimized with simple arithmetic operations that scale efficiently with large quantities.
- **Enhanced** Free units tracking uses efficient aggregate queries to minimize database load during budget calculations.
- **Enhanced** URL contract testing runs at test time only and doesn't impact runtime performance.

## Troubleshooting Guide
Common errors and their meanings:
- `promotion_inactive`: The promotion is not currently active or outside its scheduled window.
- `code_required`: The promotion requires a code but none was supplied.
- `invalid_code`: The code is missing, inactive, belongs to another promotion, or has reached its redemption limit.
- `product_not_eligible`: The product or category does not match the promotion's eligibility rules.
- `quantity_not_eligible`: The order quantity is below the minimum or insufficient to unlock B1T1 blocks.
- `minimum_spend`: The order subtotal is below the promotion's minimum spend.
- `already_redeemed`: The customer has already used the promotion within the per-customer limit.
- `promotion_exhausted`: The global redemption limit has been reached.
- `budget_exhausted`: Reserved budget plus current hold would exceed the promotion's budget.
- `redemption_released`: The reservation was previously released and is no longer available.

Resolution tips:
- Verify promotion status, start/end times, and whether a code is required.
- Ensure the correct code is associated with the promotion and remains active.
- Confirm product eligibility and category casing.
- Increase quantity or subtotal to meet thresholds.
- Check per-customer and global redemption counters.
- Review budget usage and reserved amounts.
- Inspect redemption history for released reasons.
- **Enhanced** For Buy 1 Take 1 issues, verify that purchased quantities form complete blocks according to the threshold setting and check free_units tracking in redemption records.
- **Enhanced** For free units problems, examine the `free_units` field in redemption records and verify per_customer_limit calculations.
- **Enhanced** For URL parameter issues, run the URL contract tests to identify mismatches between URL capture names and view method parameters. The tests will report specific parameter name conflicts that need to be resolved.

**Section sources**
- [services.py:275-426](file://backend/apps/promotions/services.py#L275-L426)
- [services.py:542-650](file://backend/apps/promotions/services.py#L542-L650)
- [test_url_contract.py:1-56](file://backend/apps/common/test_url_contract.py#L1-L56)

## Conclusion
The Promotions System provides a robust, auditable, and extensible framework for managing promotional offers in the printing service. Its clear separation of concerns, strong validation, atomic reservation semantics, and historical snapshots make it suitable for high-stakes checkout flows. The enhanced Buy 1 Take 1 feature uniquely adjusts production quantities while preserving pricing fairness through sophisticated block-based calculations and comprehensive free units tracking. With well-defined APIs, admin controls, analytics events, and comprehensive test coverage, operators can launch campaigns confidently and track outcomes accurately.

Recent enhancements include URL parameter validation to prevent generic 500 errors, comprehensive promotion code API testing, and a robust URL contract testing infrastructure that catches parameter naming mismatches before they reach production. These improvements make the system more reliable and easier to debug while maintaining accurate accounting of gifted pieces across customer budgets and order lifecycles.