# Pre-Order Validation Criteria System

<cite>
**Referenced Files in This Document**
- [criteria.py](file://backend/apps/common/criteria.py)
- [validators.py](file://backend/apps/catalogue/validators.py)
- [models.py (catalogue)](file://backend/apps/catalogue/models.py)
- [models.py (promotions)](file://backend/apps/promotions/models.py)
- [validation.py](file://backend/apps/orders/services/validation.py)
- [views.py](file://backend/apps/orders/views.py)
- [criteria.ts](file://frontend/src/lib/criteria.ts)
- [CriteriaEditor.tsx](file://frontend/src/components/CriteriaEditor.tsx)
- [types.ts](file://frontend/src/lib/types.ts)
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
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
The Pre-Order Validation Criteria System enforces shop-defined requirements before an order can be placed. It allows administrators to attach typed rules to catalogue products and promotions, merges them into a single strict rule set, and evaluates those rules against customer uploads and form fields. The system is implemented on both the backend (Django) and frontend (React), with consistent merging logic and human-readable hints.

Key capabilities:
- Admin-configurable pre-order rules for minimum files, allowed file types, size bounds, image resolution, and required order fields.
- Additive merging of product and promotion rules with strictest-wins semantics.
- Request-time evaluation returning structured failures with customer-facing hints.
- Client-side gating that mirrors server behavior for better UX while deferring final enforcement to the backend.

## Project Structure
The criteria engine lives primarily in a shared backend module and is mirrored by lightweight frontend utilities.

```mermaid
graph TB
subgraph "Backend"
A["apps/common/criteria.py<br/>Schema validation, merge, evaluate"]
B["apps/catalogue/models.py<br/>Product.validation_criteria"]
C["apps/promotions/models.py<br/>Promotion.validation_criteria"]
D["apps/orders/services/validation.py<br/>Upload validation pipeline"]
E["apps/orders/views.py<br/>Quote criteria payload"]
F["apps/catalogue/validators.py<br/>Cover image & default spec"]
end
subgraph "Frontend"
G["src/lib/criteria.ts<br/>Merge, hint, check"]
H["src/components/CriteriaEditor.tsx<br/>Admin rule editor"]
I["src/lib/types.ts<br/>ValidationCriterion types"]
J["src/pages/NewOrderPage.tsx<br/>Submit gating using merged rules"]
end
B --> A
C --> A
E --> A
D --> A
G --> J
H --> B
H --> C
I --> G
I --> H
```

**Diagram sources**
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)
- [models.py (catalogue):23-58](file://backend/apps/catalogue/models.py#L23-L58)
- [models.py (promotions):11-65](file://backend/apps/promotions/models.py#L11-L65)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [views.py:242-248](file://backend/apps/orders/views.py#L242-L248)
- [criteria.ts:109-175](file://frontend/src/lib/criteria.ts#L109-L175)
- [CriteriaEditor.tsx:92-118](file://frontend/src/components/CriteriaEditor.tsx#L92-L118)
- [types.ts:177-224](file://frontend/src/lib/types.ts#L177-L224)
- [NewOrderPage.tsx:662-680](file://frontend/src/pages/NewOrderPage.tsx#L662-L680)

**Section sources**
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)
- [models.py (catalogue):23-58](file://backend/apps/catalogue/models.py#L23-L58)
- [models.py (promotions):11-65](file://backend/apps/promotions/models.py#L11-L65)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [views.py:242-248](file://backend/apps/orders/views.py#L242-L248)
- [criteria.ts:109-175](file://frontend/src/lib/criteria.ts#L109-L175)
- [CriteriaEditor.tsx:92-118](file://frontend/src/components/CriteriaEditor.tsx#L92-L118)
- [types.ts:177-224](file://frontend/src/lib/types.ts#L177-L224)
- [NewOrderPage.tsx:662-680](file://frontend/src/pages/NewOrderPage.tsx#L662-L680)

## Core Components
- Shared criteria engine (backend): schema validation, rule merging, request-time evaluation, and humanization.
- Product and Promotion models: store `validation_criteria` JSON lists validated by the shared engine.
- Upload validation pipeline: stages and validates uploaded files; integrates with criteria via dimension-aware checks.
- Frontend criteria utilities: client-side mirror of merging, hints, and submit gating.
- Admin UI: interactive editor for building and editing rule sets.

**Section sources**
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)
- [models.py (catalogue):23-58](file://backend/apps/catalogue/models.py#L23-L58)
- [models.py (promotions):11-65](file://backend/apps/promotions/models.py#L11-L65)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [criteria.ts:109-175](file://frontend/src/lib/criteria.ts#L109-L175)
- [CriteriaEditor.tsx:92-118](file://frontend/src/components/CriteriaEditor.tsx#L92-L118)

## Architecture Overview
The system follows a clear separation between configuration (admin rules), merging (product + promotion), and evaluation (request-time).

```mermaid
sequenceDiagram
participant Admin as "Admin UI"
participant Product as "Product Model"
participant Promo as "Promotion Model"
participant Engine as "criteria.py"
participant Quote as "Quote View"
participant Client as "Frontend"
participant Order as "Order Creation"
Admin->>Product : Save validation_criteria
Admin->>Promo : Save validation_criteria
Note over Product,Engine : validate_validation_criteria()
Note over Promo,Engine : validate_validation_criteria()
Client->>Quote : GET quote (product, optional promotion)
Quote->>Engine : merge_rules(product.rules, promo.rules)
Engine-->>Quote : merged rules + hints
Quote-->>Client : { criteria : { rules, hints } }
Client->>Client : checkCriteria(merged rules, files)
Client->>Order : POST create order
Order->>Engine : evaluate_rules(uploads, field_values)
Engine-->>Order : CriterionFailure[] or pass
Order-->>Client : 200 or 400 with failures
```

**Diagram sources**
- [criteria.py:148-223](file://backend/apps/common/criteria.py#L148-L223)
- [criteria.py:353-362](file://backend/apps/common/criteria.py#L353-L362)
- [views.py:242-248](file://backend/apps/orders/views.py#L242-L248)
- [criteria.ts:158-175](file://frontend/src/lib/criteria.ts#L158-L175)
- [criteria.ts:241-292](file://frontend/src/lib/criteria.ts#L241-L292)

## Detailed Component Analysis

### Backend Criteria Engine
The shared engine provides:
- Schema validation for rule lists attached to models.
- Strictest-wins merging across product and promotion rule sets.
- Request-time evaluation returning structured failures.
- Humanization for customer-facing hints.

```mermaid
classDiagram
class CriterionUpload {
+int size
+string content_type
+int width
+int height
+string name
}
class CriterionFailure {
+string type
+object required
+object actual
+string hint
+as_dict() dict
}
class CriteriaEngine {
+validate_validation_criteria(value) void
+merge_rules(*rule_lists) list
+evaluate_rules(rules, uploads, field_values) list
+humanize_rules(rules) list
+criterion_needs_dimensions(rules) bool
}
CriteriaEngine --> CriterionUpload : "consumes"
CriteriaEngine --> CriterionFailure : "produces"
```

**Diagram sources**
- [criteria.py:60-84](file://backend/apps/common/criteria.py#L60-L84)
- [criteria.py:148-223](file://backend/apps/common/criteria.py#L148-L223)
- [criteria.py:353-362](file://backend/apps/common/criteria.py#L353-L362)

Key behaviors:
- Rule types include minimum_files, required_file_type, minimum_file_size, maximum_file_size, min_resolution, required_fields.
- Merging applies strictest bounds per type; incompatible required_file_type sets raise a conflict error.
- Evaluation returns CriterionFailure objects with type, required, actual, and hint.

**Section sources**
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)

### Product and Promotion Models
Both models store a JSONField `validation_criteria` validated by the shared engine.

```mermaid
flowchart TD
Start(["Save Product/Promotion"]) --> Validate["validate_validation_criteria()"]
Validate --> Valid{"Valid?"}
Valid --> |No| Error["Raise ValidationError"]
Valid --> |Yes| Persist["Persist model"]
Persist --> End(["Done"])
```

**Diagram sources**
- [models.py (catalogue):49-58](file://backend/apps/catalogue/models.py#L49-L58)
- [models.py (promotions):57-65](file://backend/apps/promotions/models.py#L57-L65)
- [criteria.py:148-171](file://backend/apps/common/criteria.py#L148-L171)

**Section sources**
- [models.py (catalogue):23-58](file://backend/apps/catalogue/models.py#L23-L58)
- [models.py (promotions):11-65](file://backend/apps/promotions/models.py#L11-L65)
- [criteria.py:148-171](file://backend/apps/common/criteria.py#L148-L171)

### Upload Validation Pipeline
Before orders become payable, uploads are staged and validated. The pipeline detects file types, verifies signatures, and computes content types used by criteria checks.

```mermaid
flowchart TD
Entry(["validate_upload_batch(files)"]) --> Count["Check count & aggregate size"]
Count --> Stage["stage_upload(file)"]
Stage --> Detect["_validate_content(extension, bytes)"]
Detect --> Type{"Type"}
Type --> |PDF| PDF["Validate PDF structure"]
Type --> |Image| IMG["Verify image decode & dims"]
Type --> |Office| OFF["Zip + XML root checks"]
Type --> |Text| TXT["UTF-8 + control char checks"]
PDF --> Done(["ValidatedUpload[]"])
IMG --> Done
OFF --> Done
TXT --> Done
```

**Diagram sources**
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [validation.py:169-251](file://backend/apps/orders/services/validation.py#L169-L251)

Integration points:
- Content types produced here feed into criteria checks like required_file_type and min_resolution.
- Dimension decoding is deferred until needed by min_resolution rules.

**Section sources**
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [validation.py:169-251](file://backend/apps/orders/services/validation.py#L169-L251)

### Quote Criteria Payload
The quote endpoint merges product and promotion rules and returns hints for the client.

```mermaid
sequenceDiagram
participant Client as "Frontend"
participant Quote as "Quote View"
participant Engine as "criteria.py"
Client->>Quote : GET /quote?product_id&promotion_id
Quote->>Engine : merge_rules(product.validation_criteria, promotion.validation_criteria)
Engine-->>Quote : merged rules
Quote->>Engine : humanize_rules(merged rules)
Engine-->>Quote : hints
Quote-->>Client : { criteria : { rules, hints } }
```

**Diagram sources**
- [views.py:242-248](file://backend/apps/orders/views.py#L242-L248)
- [criteria.py:211-223](file://backend/apps/common/criteria.py#L211-L223)
- [criteria.py:266-273](file://backend/apps/common/criteria.py#L266-L273)

**Section sources**
- [views.py:242-248](file://backend/apps/orders/views.py#L242-L248)
- [criteria.py:211-223](file://backend/apps/common/criteria.py#L211-L223)
- [criteria.py:266-273](file://backend/apps/common/criteria.py#L266-L273)

### Frontend Criteria Utilities
The frontend mirrors backend merging and evaluation for immediate feedback.

```mermaid
flowchart TD
Rules["Merged rules from quote"] --> Snapshot["snapshotFiles(files, rules)"]
Snapshot --> Check["checkCriteria(rules, files)"]
Check --> Failures{"Failures?"}
Failures --> |Yes| Block["Block submit + show hints"]
Failures --> |No| Proceed["Allow submit"]
```

**Diagram sources**
- [criteria.ts:158-175](file://frontend/src/lib/criteria.ts#L158-L175)
- [criteria.ts:218-234](file://frontend/src/lib/criteria.ts#L218-L234)
- [criteria.ts:241-292](file://frontend/src/lib/criteria.ts#L241-L292)

Behavior highlights:
- Merge uses strictest-wins semantics identical to backend.
- Image dimensions are measured asynchronously when min_resolution rules exist; pending results do not block submission.
- Required fields are advisory on the client; server enforces them.

**Section sources**
- [criteria.ts:1-293](file://frontend/src/lib/criteria.ts#L1-L293)

### Admin Criteria Editor
The admin UI lets staff build and edit rule sets for products and promotions.

```mermaid
flowchart TD
Open(["Open CriteriaEditor"]) --> List["Render existing rules"]
List --> Add["Add rule (type selector)"]
Add --> Edit["Edit rule fields (inputs, checkboxes)"]
Edit --> Preview["Show hint preview"]
Preview --> Save["onChange -> parent saves to model"]
Save --> Validate["Server re-validates on save"]
```

**Diagram sources**
- [CriteriaEditor.tsx:92-118](file://frontend/src/components/CriteriaEditor.tsx#L92-L118)
- [CriteriaEditor.tsx:179-332](file://frontend/src/components/CriteriaEditor.tsx#L179-L332)

**Section sources**
- [CriteriaEditor.tsx:1-359](file://frontend/src/components/CriteriaEditor.tsx#L1-L359)

### New Order Page Integration
The order page gates submission using merged criteria and displays hints.

```mermaid
flowchart TD
Load["Load quote (with criteria)"] --> Merge["Use quote.criteria.rules if present,<br/>else fallback to product rules"]
Merge --> Check["checkCriteria(rules, files)"]
Check --> Errors{"failures.length > 0?"}
Errors --> |Yes| Show["Set next.criteria = hints.join(' ')"]
Errors --> |No| Submit["Proceed to submit"]
```

**Diagram sources**
- [NewOrderPage.tsx:662-680](file://frontend/src/pages/NewOrderPage.tsx#L662-L680)

**Section sources**
- [NewOrderPage.tsx:640-706](file://frontend/src/pages/NewOrderPage.tsx#L640-L706)

## Dependency Analysis
The criteria system has minimal coupling and clear extension points.

```mermaid
graph LR
CatalogueModel["catalogue.models.Product"] --> CriteriaEngine["common.criteria"]
PromoModel["promotions.models.Promotion"] --> CriteriaEngine
OrderViews["orders.views.quote"] --> CriteriaEngine
OrderValidation["orders.services.validation"] --> CriteriaEngine
FrontCriteria["frontend.lib.criteria"] --> Types["frontend.lib.types"]
FrontEditor["frontend.components.CriteriaEditor"] --> Types
FrontEditor --> FrontCriteria
```

**Diagram sources**
- [models.py (catalogue):49-58](file://backend/apps/catalogue/models.py#L49-L58)
- [models.py (promotions):57-65](file://backend/apps/promotions/models.py#L57-L65)
- [views.py:242-248](file://backend/apps/orders/views.py#L242-L248)
- [validation.py:69-147](file://backend/apps/orders/services/validation.py#L69-L147)
- [criteria.ts:1-293](file://frontend/src/lib/criteria.ts#L1-L293)
- [CriteriaEditor.tsx:1-359](file://frontend/src/components/CriteriaEditor.tsx#L1-L359)
- [types.ts:177-224](file://frontend/src/lib/types.ts#L177-L224)

Observations:
- The shared engine is intentionally model-free to avoid circular imports.
- Frontend types mirror backend structures to keep hints and errors aligned.
- Adding a new criterion type requires extending registries in both backend and frontend.

**Section sources**
- [criteria.py:1-419](file://backend/apps/common/criteria.py#L1-L419)
- [types.ts:177-224](file://frontend/src/lib/types.ts#L177-L224)

## Performance Considerations
- Dimension decoding is deferred: only triggered when min_resolution rules exist, avoiding unnecessary PIL passes.
- Merging is O(n) over rule lists with constant-time lookups by type.
- Client-side checks use snapshots and async measurement to prevent blocking UI.
- Upload validation batches checks and cleans up staged uploads on failure.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Duplicate rule types: ensure at most one rule per type per product/promotion.
- Incompatible file types: product and promotion accept-lists must intersect; otherwise a conflict error is raised during merge.
- Unknown MIME types: only allowlisted MIME types are accepted; update allowlists carefully.
- Missing required fields: enforce via required_fields rule; client shows hints but server enforces.
- Image resolution failures: ensure images meet min_resolution; unreadable images fail gracefully without blocking prematurely.

**Section sources**
- [criteria.py:148-171](file://backend/apps/common/criteria.py#L148-L171)
- [criteria.py:173-223](file://backend/apps/common/criteria.py#L173-L223)
- [criteria.py:353-362](file://backend/apps/common/criteria.py#L353-L362)

## Conclusion
The Pre-Order Validation Criteria System provides a robust, extensible framework for enforcing shop-defined requirements. Its design separates configuration, merging, and evaluation, ensuring consistency between admin setup, quote generation, and order creation. The frontend mirrors key behaviors for responsive UX while deferring final enforcement to the backend.

[No sources needed since this section summarizes without analyzing specific files]