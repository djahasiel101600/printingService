# Checkout Options Configuration

<cite>
**Referenced Files in This Document**
- [AdminSettingsPage.tsx](file://frontend/src/pages/AdminSettingsPage.tsx)
- [QuickPrintPage.tsx](file://frontend/src/pages/QuickPrintPage.tsx)
- [OrderDetailPage.tsx](file://frontend/src/pages\OrderDetailPage.tsx)
- [views.py](file://backend/apps/payments/views.py)
- [checkout.py](file://backend/apps/payments/checkout.py)
- [services.py](file://backend/apps/payments/services.py)
- [models.py](file://backend/apps/orders/models.py)
- [payments_models.py](file://backend/apps/payments/models.py)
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
This document explains the checkout options configuration that controls customer payment methods, with a focus on the “Allow Pay upon pickup” toggle. Enabling this option lets customers skip online payment and settle their balance when collecting printouts. The setting affects order workflow by allowing orders to move directly into the review queue when pay-on-pickup is selected, while keeping QR Ph payments available as an alternative. The configuration saves immediately through a real-time API call and provides user feedback via toast notifications. Business implications include order status management, payment method recording, and how collected balances are recorded at the counter.

## Project Structure
The feature spans both frontend and backend:

- Frontend admin interface exposes the toggle under Checkout options.
- Frontend customer flows read the same settings and submit checkout requests.
- Backend validates the setting, transitions order state, and records the chosen payment method.
- Payment models and services manage QR Ph intent lifecycle and supersession when pickup is selected.

```mermaid
graph TB
Admin["Admin Settings Page<br/>Checkout options"] --> SettingsAPI["GET /payments/settings/<br/>PUT /payments/settings/"]
Customer["Customer Quick Print Flow"] --> SettingsAPI
Customer --> CheckoutAPI["POST /payments/checkout/"]
CheckoutAPI --> OrderModel["Order model<br/>payment_method, status"]
CheckoutAPI --> PaymentModels["Payment / PaymentSettings"]
CheckoutAPI --> Lifecycle["Order lifecycle transition"]
SettingsAPI --> PaymentSettings["PaymentSettings singleton"]
```

**Diagram sources**
- [AdminSettingsPage.tsx:94-108](file://frontend/src/pages/AdminSettingsPage.tsx#L94-L108)
- [AdminSettingsPage.tsx:316-347](file://frontend/src/pages/AdminSettingsPage.tsx#L316-L347)
- [QuickPrintPage.tsx:88-104](file://frontend/src/pages/QuickPrintPage.tsx#L88-L104)
- [QuickPrintPage.tsx:183-197](file://frontend/src/pages/QuickPrintPage.tsx#L183-L197)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)
- [payments_models.py:169-188](file://backend/apps/payments/models.py#L169-L188)
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)

**Section sources**
- [AdminSettingsPage.tsx:94-108](file://frontend/src/pages/AdminSettingsPage.tsx#L94-L108)
- [AdminSettingsPage.tsx:316-347](file://frontend/src/pages/AdminSettingsPage.tsx#L316-L347)
- [QuickPrintPage.tsx:88-104](file://frontend/src/pages/QuickPrintPage.tsx#L88-L104)
- [QuickPrintPage.tsx:183-197](file://frontend/src/pages/QuickPrintPage.tsx#L183-L197)
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)
- [payments_models.py:169-188](file://backend/apps/payments/models.py#L169-L188)
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)

## Core Components
- Admin toggle: A switch labeled “Allow ‘Pay upon pickup’” reads and updates shop-wide payment settings.
- Real-time update: On change, the UI calls PUT /payments/settings/, shows a success toast, and refreshes local query data.
- Customer flow integration: Quick Print and Order Detail pages read allow_pay_on_pickup and submit checkout requests accordingly.
- Backend validation: The checkout serializer enforces the setting before accepting pickup selection.
- Order workflow: Pickup selection sets the order’s payment method to pickup and moves it to pending_review without creating an online payment.
- QR Ph compatibility: Both options remain available; enabling pickup does not disable QR Ph.

**Section sources**
- [AdminSettingsPage.tsx:316-347](file://frontend/src/pages/AdminSettingsPage.tsx#L316-L347)
- [AdminSettingsPage.tsx:94-108](file://frontend/src/pages/AdminSettingsPage.tsx#L94-L108)
- [QuickPrintPage.tsx:88-104](file://frontend/src/pages/QuickPrintPage.tsx#L88-L104)
- [QuickPrintPage.tsx:183-197](file://frontend/src/pages/QuickPrintPage.tsx#L183-L197)
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)
- [payments_models.py:169-188](file://backend/apps/payments/models.py#L169-L188)
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)

## Architecture Overview
The checkout options configuration follows a simple request/response pattern with immediate persistence and reactive UI updates.

```mermaid
sequenceDiagram
participant Admin as "Admin Settings Page"
participant API as "Payments API"
participant DB as "PaymentSettings"
participant Customer as "Customer Pages"
participant Orders as "Order Model"
participant Payments as "Payment Services"
Admin->>API : PUT /payments/settings/{allow_pay_on_pickup}
API->>DB : Update allow_pay_on_pickup
DB-->>API : Updated settings
API-->>Admin : {allow_pay_on_pickup, updated_at}
Admin->>Admin : Show success toast + refresh cache
Customer->>API : GET /payments/settings/
API-->>Customer : Current settings
Customer->>API : POST /payments/checkout/{method=pickup|qrph}
API->>Orders : Validate order payable + processing ready
alt method == pickup
API->>Payments : choose_pay_on_pickup(order)
Payments->>Orders : Set payment_method = pickup
Payments->>Orders : Transition to pending_review
API-->>Customer : {method : "pickup", detail, order}
else method == qrph
API->>Payments : create_checkout(order, payment_type)
Payments->>Orders : Create QR Ph intent and set awaiting_payment
API-->>Customer : {method : "qrph", qr_image_url, ...}
end
```

**Diagram sources**
- [AdminSettingsPage.tsx:94-108](file://frontend/src/pages/AdminSettingsPage.tsx#L94-L108)
- [AdminSettingsPage.tsx:316-347](file://frontend/src/pages/AdminSettingsPage.tsx#L316-L347)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)
- [payments_models.py:169-188](file://backend/apps/payments/models.py#L169-L188)
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)

## Detailed Component Analysis

### Admin Toggle: Allow “Pay upon pickup”
- Location: Admin Settings page under Checkout options.
- Behavior:
  - Displays a label and description explaining that enabling allows customers to skip online payment and pay at collection.
  - Switch value reflects current allow_pay_on_pickup from GET /payments/settings/.
  - On change, sends PUT /payments/settings/ with allow_pay_on_pickup boolean.
  - On success, shows a toast notification and updates React Query cache for payment-settings.
  - Disabled while loading or during mutation.

```mermaid
flowchart TD
Start(["Admin toggles 'Allow Pay upon pickup'"]) --> Read["Read current settings"]
Read --> Change{"User checked?"}
Change --> |Yes| Save["PUT /payments/settings/{allow_pay_on_pickup}"]
Save --> Success{"Server accepted?"}
Success --> |Yes| Toast["Show 'Payment option updated.'"]
Toast --> Refresh["Refresh payment-settings cache"]
Refresh --> End(["UI reflects new value"])
Success --> |No| ErrorToast["Show error toast"]
ErrorToast --> End
Change --> |No| End
```

**Diagram sources**
- [AdminSettingsPage.tsx:94-108](file://frontend/src/pages/AdminSettingsPage.tsx#L94-L108)
- [AdminSettingsPage.tsx:316-347](file://frontend/src/pages/AdminSettingsPage.tsx#L316-L347)

**Section sources**
- [AdminSettingsPage.tsx:94-108](file://frontend/src/pages/AdminSettingsPage.tsx#L94-L108)
- [AdminSettingsPage.tsx:316-347](file://frontend/src/pages/AdminSettingsPage.tsx#L316-L347)

### Real-Time Update Mechanism and User Feedback
- Immediate save: The mutation performs a server-side write and returns updated settings.
- Optimistic UX: The UI updates its cached query data immediately after success.
- Feedback:
  - Success toast: “Payment option updated.”
  - Error toast: Uses shared error message helper for API errors.
- Guarded state: The switch is disabled while fetching settings or during mutation to prevent concurrent edits.

**Section sources**
- [AdminSettingsPage.tsx:94-108](file://frontend/src/pages/AdminSettingsPage.tsx#L94-L108)
- [AdminSettingsPage.tsx:316-347](file://frontend/src/pages/AdminSettingsPage.tsx#L316-L347)

### Interaction Between Pay-on-Pickup and QR Ph
- Both options remain available:
  - The admin description explicitly states QR Ph remains available either way.
  - The checkout endpoint accepts method “qrph” or “pickup”.
- Validation:
  - If method is “pickup”, the serializer checks PaymentSettings.allow_pay_on_pickup.
  - If disabled, the request fails with a descriptive error.
- QR Ph path:
  - Requires payment_type (full or partial).
  - Creates a QR Ph intent and transitions the order to awaiting_payment.
- Pickup path:
  - Supersedes any active QR Ph intents for the order.
  - Sets order.payment_method to pickup.
  - Transitions the order to pending_review without creating an online payment.

```mermaid
flowchart TD
Submit["POST /payments/checkout/"] --> Validate["Validate method + settings"]
Validate --> Method{"method"}
Method --> |qrph| QRPh["Create QR Ph intent<br/>Set awaiting_payment"]
Method --> |pickup| Pickup["choose_pay_on_pickup()<br/>Supersede active QR Ph intents<br/>Set payment_method=pickup<br/>Transition to pending_review"]
QRPh --> ResponseQR["Return QR image URL and metadata"]
Pickup --> ResponsePickup["Return pickup confirmation and order"]
```

**Diagram sources**
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)

**Section sources**
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)

### Order Workflow Impact When Pay-on-Pickup Is Selected
- Order state:
  - Moves from draft or awaiting_payment to pending_review.
  - Records payment_method as pickup.
  - Does not create a QR Ph payment row.
- Balance:
  - The note includes the balance due at the time of selection.
  - Staff record the collected balance later from the order page.
- Review queue:
  - The order appears in the review queue for staff handling.
  - Customers see a confirmation that they should pay upon collection.

```mermaid
stateDiagram-v2
[*] --> Draft
Draft --> PendingReview : "Choose Pay upon pickup"
PendingReview --> PrintedReady : "After printing"
PrintedReady --> Completed : "Balance recorded at counter"
PendingReview --> RevisionRequested : "If revision needed"
RevisionRequested --> PendingReview : "Resubmit"
```

**Diagram sources**
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)

**Section sources**
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)

### Customer-Side Handling and Edge Cases
- Quick Print page:
  - Reads allow_pay_on_pickup from settings.
  - If enabled but then disabled mid-flow, clears the stale choice and navigates back to the payment step with an error toast.
  - Before placing the order, re-fetches settings to ensure pickup is still allowed.
  - Submits checkout with method “pickup” or “qrph” based on the customer’s choice.
- Order Detail page:
  - Allows initiating checkout for an existing order.
  - On successful pickup selection, shows a success toast and closes the checkout dialog.
  - Invalidates order queries so the UI reflects the new state.

```mermaid
sequenceDiagram
participant QP as "QuickPrintPage"
participant API as "Payments API"
participant O as "Order"
QP->>QP : Read allow_pay_on_pickup
QP->>QP : placeOrder()
QP->>API : POST /payments/checkout/{method}
alt method == pickup
API-->>QP : {method : "pickup", order}
QP->>QP : Set pickupConfirmed = true
else method == qrph
API-->>QP : {method : "qrph", qr_image_url, ...}
QP->>QP : Show QR Ph flow
end
```

**Diagram sources**
- [QuickPrintPage.tsx:88-104](file://frontend/src/pages/QuickPrintPage.tsx#L88-L104)
- [QuickPrintPage.tsx:183-197](file://frontend/src/pages/QuickPrintPage.tsx#L183-L197)
- [QuickPrintPage.tsx:232-272](file://frontend/src/pages/QuickPrintPage.tsx#L232-L272)
- [OrderDetailPage.tsx:140-166](file://frontend/src/pages\OrderDetailPage.tsx#L140-L166)

**Section sources**
- [QuickPrintPage.tsx:88-104](file://frontend/src/pages/QuickPrintPage.tsx#L88-L104)
- [QuickPrintPage.tsx:183-197](file://frontend/src/pages/QuickPrintPage.tsx#L183-L197)
- [QuickPrintPage.tsx:232-272](file://frontend/src/pages/QuickPrintPage.tsx#L232-L272)
- [OrderDetailPage.tsx:140-166](file://frontend/src/pages\OrderDetailPage.tsx#L140-L166)

### Data Models and Persistence
- Order model:
  - payment_method can be qrph, pickup, or cash.
  - Status transitions are managed through lifecycle services.
- Payment settings:
  - Singleton row with allow_pay_on_pickup boolean and updated_at timestamp.
  - Public GET for UI; protected PUT for admins.
- Payment model:
  - Represents QR Ph intent rows; superseded when pickup is selected.
  - Maintains idempotency keys and gateway statuses.

```mermaid
classDiagram
class Order {
+string tracking_id
+string status
+string payment_method
+int subtotal
+int amount_paid
}
class PaymentSettings {
+bool allow_pay_on_pickup
+datetime updated_at
}
class Payment {
+string method
+string status
+int amount
+string qr_image_url
+datetime checkout_expires_at
}
Order "1" o-- "*" Payment : "has"
PaymentSettings "1" .. Order : "controls availability"
```

**Diagram sources**
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)
- [payments_models.py:8-58](file://backend/apps/payments/models.py#L8-L58)
- [payments_models.py:169-188](file://backend/apps/payments/models.py#L169-L188)

**Section sources**
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)
- [payments_models.py:8-58](file://backend/apps/payments/models.py#L8-L58)
- [payments_models.py:169-188](file://backend/apps/payments/models.py#L169-L188)

## Dependency Analysis
- Frontend dependencies:
  - AdminSettingsPage depends on React Query for payment-settings and uses sonner for toasts.
  - QuickPrintPage and OrderDetailPage depend on the same settings endpoint and checkout endpoint.
- Backend dependencies:
  - views.py orchestrates checkout and settings endpoints.
  - checkout.py contains transactional logic for QR Ph and pickup selection.
  - services.py provides compatibility wrappers for checkout and pickup.
  - models.py defines Order and Payment structures.
  - payments_models.py defines Payment, PaymentSettings, and sales ledger.

```mermaid
graph LR
AdminPage["AdminSettingsPage.tsx"] --> SettingsAPI["views.PaymentSettingsView"]
CustomerPages["QuickPrintPage.tsx / OrderDetailPage.tsx"] --> CheckoutAPI["views.CheckoutView"]
CheckoutAPI --> CheckoutLogic["checkout.choose_pay_on_pickup / get_or_create_checkout_intent"]
CheckoutLogic --> OrderModel["orders.models.Order"]
CheckoutLogic --> PaymentModels["payments.models.Payment / PaymentSettings"]
SettingsAPI --> PaymentModels
```

**Diagram sources**
- [AdminSettingsPage.tsx:94-108](file://frontend/src/pages/AdminSettingsPage.tsx#L94-L108)
- [QuickPrintPage.tsx:88-104](file://frontend/src/pages/QuickPrintPage.tsx#L88-L104)
- [OrderDetailPage.tsx:140-166](file://frontend/src/pages\OrderDetailPage.tsx#L140-L166)
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)
- [payments_models.py:169-188](file://backend/apps/payments/models.py#L169-L188)

**Section sources**
- [AdminSettingsPage.tsx:94-108](file://frontend/src/pages/AdminSettingsPage.tsx#L94-L108)
- [QuickPrintPage.tsx:88-104](file://frontend/src/pages/QuickPrintPage.tsx#L88-L104)
- [OrderDetailPage.tsx:140-166](file://frontend/src/pages\OrderDetailPage.tsx#L140-L166)
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [checkout.py:242-268](file://backend/apps/payments/checkout.py#L242-L268)
- [models.py:27-80](file://backend/apps/orders/models.py#L27-L80)
- [payments_models.py:169-188](file://backend/apps/payments/models.py#L169-L188)

## Performance Considerations
- Settings mutations are lightweight and return immediately, minimizing network overhead.
- React Query caching ensures the UI reflects changes without full page reloads.
- Checkout logic uses database locks and idempotency keys to avoid duplicate provider calls and race conditions.
- Superseding active QR Ph intents prevents conflicting payment attempts when switching to pickup.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Toggle has no effect:
  - Ensure you are authenticated as a shop admin; only admins can PUT settings.
  - Check the response body for validation errors if the field is not a boolean.
- “Pay upon pickup is currently disabled”:
  - The backend rejects pickup selection when allow_pay_on_pickup is false.
  - Enable the toggle in Admin Settings and retry.
- Stale pickup choice after disabling:
  - The Quick Print page detects the setting change and clears the choice, showing an error toast and returning to the payment step.
- QR Ph still required:
  - For QR Ph, payment_type must be provided; otherwise the serializer raises a validation error.
- Order stuck in review:
  - Pickup moves the order to pending_review; staff must record the collected balance at the counter to complete the order.

**Section sources**
- [views.py:35-157](file://backend/apps/payments/views.py#L35-L157)
- [views.py:160-204](file://backend/apps/payments/views.py#L160-L204)
- [QuickPrintPage.tsx:88-104](file://frontend/src/pages/QuickPrintPage.tsx#L88-L104)
- [QuickPrintPage.tsx:183-197](file://frontend/src/pages/QuickPrintPage.tsx#L183-L197)

## Conclusion
The “Allow Pay upon pickup” toggle provides a flexible payment option that complements QR Ph rather than replacing it. When enabled, customers can select pay-on-pickup, which immediately moves their order into the review queue and records the chosen payment method without creating an online payment. The configuration persists instantly and communicates clearly through toast notifications. Staff can record the collected balance at the counter, ensuring accurate order completion and financial recording.

[No sources needed since this section summarizes without analyzing specific files]