# Guest & Customer Management

<cite>
**Referenced Files in This Document**
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
- [App.tsx](file://frontend/src/App.tsx)
- [MyOrdersPage.tsx](file://frontend/src/pages/MyOrdersPage.tsx)
- [orders tests.py](file://backend/apps/orders/tests.py)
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

This document explains how guest and customer management works inside the `NewOrderPage` component. It covers:

- The shared `GuestDetailsCard` used for both walk-in guests and admin-entered walk-in customers.
- Contact method selection for email, phone, and Facebook.
- Validation rules for name and contact value.
- Admin-mode customer search with debounced API calls.
- State management for `selectedCustomer`, `guestName`, `guestMethod`, and `guestValue`.
- The `needsGuestDetails` decision that controls whether guest details are required.
- How authenticated users differ from guest orders.
- How selected or entered customer data is submitted to the backend.
- Examples of customer selection workflows, validation scenarios, and the transition from guest to registered customer flow.

The goal is to make this accessible to readers who are not deeply familiar with the codebase while still providing precise file-level references.

## Project Structure

The guest and customer features live primarily in one React page:

| Area | Responsibility |
|---|---|
| `frontend/src/pages/NewOrderPage.tsx` | Main order form, guest card, admin customer search, validation, submission, and quote integration. |
| `frontend/src/App.tsx` | Renders `NewOrderPage` in admin mode for staff workflows. |
| `frontend/src/pages/MyOrdersPage.tsx` | Shows how guest orders can be claimed by an authenticated user after creation. |
| `backend/apps/orders/tests.py` | Demonstrates the expected backend payload for walk-in guest orders created by admins. |

```mermaid
graph TB
App["App.tsx"] --> NewOrderPage["NewOrderPage.tsx"]
NewOrderPage --> GuestDetailsCard["GuestDetailsCard<br/>name + contact method + value"]
NewOrderPage --> AdminSearch["Admin customer search"]
NewOrderPage --> QuoteAPI["Quote and estimate APIs"]
NewOrderPage --> OrderAPI["POST /orders/"]
MyOrders["MyOrdersPage.tsx"] --> OrderAPI
```

**Diagram sources**
- [App.tsx:144-144](file://frontend/src/App.tsx#L144-L144)
- [NewOrderPage.tsx:167-264](file://frontend/src/pages/NewOrderPage.tsx#L167-L264)
- [NewOrderPage.tsx:350-360](file://frontend/src/pages/NewOrderPage.tsx#L350-L360)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [MyOrdersPage.tsx:33-78](file://frontend/src/pages/MyOrdersPage.tsx#L33-L78)

**Section sources**
- [NewOrderPage.tsx:1-1555](file://frontend/src/pages/NewOrderPage.tsx#L1-L1555)
- [App.tsx:144-144](file://frontend/src/App.tsx#L144-L144)
- [MyOrdersPage.tsx:33-78](file://frontend/src/pages/MyOrdersPage.tsx#L33-L78)

## Core Components

### GuestDetailsCard

`GuestDetailsCard` is a reusable card that collects:

- A display name.
- A contact method: email, phone, or Facebook.
- A contact value whose input type and placeholder change based on the selected method.

It also renders inline validation errors for the name and contact value. The same component is used for:

- Anonymous guests filling their own details.
- Admins entering walk-in customer details when no registered customer is selected.

Key behaviors:

- The label and placeholder come from a method-specific field map.
- Email inputs use the browser email type and autocomplete hint.
- Phone inputs use the browser tel type and autocomplete hint.
- Facebook inputs use plain text input without autocomplete.
- Errors highlight the affected field and provide an accessible error message.

```mermaid
flowchart TD
Start["GuestDetailsCard rendered"] --> NameField["Render name input"]
NameField --> MethodRadio["Render email, phone, and Facebook radio options"]
MethodRadio --> ValueField["Render method-specific contact input"]
ValueField --> HasError{"Validation error present?"}
HasError --> |Yes| ShowError["Show field error message"]
HasError --> |No| Ready["Ready for parent validation"]
ShowError --> Ready
```

**Diagram sources**
- [NewOrderPage.tsx:167-264](file://frontend/src/pages/NewOrderPage.tsx#L167-L264)

**Section sources**
- [NewOrderPage.tsx:86-102](file://frontend/src/pages/NewOrderPage.tsx#L86-L102)
- [NewOrderPage.tsx:167-264](file://frontend/src/pages/NewOrderPage.tsx#L167-L264)

### Contact Methods

The supported contact methods are:

| Method | Label | Input Type | Placeholder Meaning |
|---|---|---|---|
| `email` | Email | `email` | An email address |
| `phone` | Phone | `tel` | A mobile number |
| `facebook` | Facebook | `text` | The name shown on a Facebook profile |

The UI changes the input type and placeholder dynamically. Validation currently requires:

- A non-empty name.
- A non-empty contact value.
- A valid email format when the selected method is email.

Phone and Facebook values are validated only for presence at this time.

**Section sources**
- [NewOrderPage.tsx:86-102](file://frontend/src/pages/NewOrderPage.tsx#L86-L102)
- [NewOrderPage.tsx:654-666](file://frontend/src/pages/NewOrderPage.tsx#L654-L666)

### Admin Mode Customer Search

When `adminMode` is enabled, the page shows a customer search section before the walk-in details card.

Behavior:

- Typing into the search box updates local state.
- A debounced hook delays the query by approximately 250 milliseconds.
- The query is enabled only when:
  - The page is in admin mode.
  - The trimmed search string has at least one character.
  - No customer is already selected.
- The query calls `/admin/customers/` with the `search` parameter.
- Results show the customer name, email, and optional phone.
- Selecting a result sets `selectedCustomer` and clears the search box.
- Clearing the selected customer returns control to the walk-in details card.

```mermaid
sequenceDiagram
participant Admin as "Admin User"
participant Page as "NewOrderPage"
participant Debounce as "useDebounced"
participant API as "/admin/customers/"
participant List as "Results List"
Admin->>Page : Type search text
Page->>Debounce : Update debounced value
Debounce-->>Page : Delayed trimmed value
Page->>API : GET with search parameter
API-->>Page : Customer list
Page->>List : Render matching customers
Admin->>List : Click customer row
List->>Page : setSelectedCustomer(customer)
Page->>Page : Clear search input
Page->>Page : needsGuestDetails becomes false
```

**Diagram sources**
- [NewOrderPage.tsx:114-122](file://frontend/src/pages/NewOrderPage.tsx#L114-L122)
- [NewOrderPage.tsx:300-360](file://frontend/src/pages/NewOrderPage.tsx#L300-L360)
- [NewOrderPage.tsx:1192-1298](file://frontend/src/pages/NewOrderPage.tsx#L1192-L1298)

**Section sources**
- [NewOrderPage.tsx:114-122](file://frontend/src/pages/NewOrderPage.tsx#L114-L122)
- [NewOrderPage.tsx:300-360](file://frontend/src/pages/NewOrderPage.tsx#L300-L360)
- [NewOrderPage.tsx:1192-1298](file://frontend/src/pages/NewOrderPage.tsx#L1192-L1298)

### Selected Customer State Management

The admin workflow uses three related pieces of state:

| State | Purpose |
|---|---|
| `customerSearch` | Raw typed text in the search box. |
| `debouncedSearch` | Delayed value used for the API call. |
| `selectedCustomer` | Registered customer linked to the order, if any. |

When a customer is selected:

- The search results list is hidden.
- A confirmation banner shows the selected customer's name and email.
- The user can clear the selection to return to searching or entering walk-in details.
- On submit, `customer_user_id` is sent instead of guest fields.

When no customer is selected:

- The walk-in details card is shown.
- Guest fields are validated.
- On submit, `guest_name`, `guest_contact_method`, and `guest_contact_value` are sent.

**Section sources**
- [NewOrderPage.tsx:300-360](file://frontend/src/pages/NewOrderPage.tsx#L300-L360)
- [NewOrderPage.tsx:489-501](file://frontend/src/pages/NewOrderPage.tsx#L489-L501)
- [NewOrderPage.tsx:1203-1298](file://frontend/src/pages/NewOrderPage.tsx#L1203-L1298)

### needsGuestDetails Logic

`needsGuestDetails` decides whether the guest details card must be filled out:

| Scenario | `adminMode` | Authenticated User | `needsGuestDetails` |
|---|---|---|---|
| Public guest order | `false` | Not logged in | `true` |
| Logged-in customer order | `false` | Logged in | `false` |
| Admin walk-in order | `true` | Any admin | `true` unless `selectedCustomer` exists |
| Admin order for registered customer | `true` | Any admin | `false` because `selectedCustomer` is set |

This means:

- Anonymous users always enter guest details.
- Logged-in users do not need guest details.
- Admins must either select a registered customer or fill walk-in details.

**Section sources**
- [NewOrderPage.tsx:619-619](file://frontend/src/pages/NewOrderPage.tsx#L619-L619)
- [NewOrderPage.tsx:654-666](file://frontend/src/pages/NewOrderPage.tsx#L654-L666)
- [NewOrderPage.tsx:1300-1326](file://frontend/src/pages/NewOrderPage.tsx#L1300-L1326)

### Form Validation for Guest Details

Validation runs before submission and adds errors for:

- Missing name.
- Missing contact value.
- Invalid email format when the method is email.

The validation function also handles catalogue product, quantity, quote, and promotion errors. When validation fails:

- Error messages are stored in local state.
- A toast notification is shown.
- Focus moves to the first invalid field.
- Submission is blocked until errors are cleared.

For guest details specifically:

- In admin mode, the error message refers to the customer.
- For anonymous users, the message refers to the current user.
- Email validation uses a simple pattern check.
- Phone and Facebook validation only require a non-empty value.

```mermaid
flowchart TD
Submit["User clicks Place order"] --> Validate["Run validate()"]
Validate --> CheckFiles{"Files valid?"}
CheckFiles --> |No| ShowFileError["Set files error"]
CheckFiles --> |Yes| CheckCatalogue{"Catalogue mode?"}
CheckCatalogue --> |Yes| CheckProduct["Check product and quantity"]
CheckCatalogue --> |No| CheckPromotion{"Promotion active?"}
CheckProduct --> CheckPromotion
CheckPromotion --> |Yes| CheckQuote["Check quote availability"]
CheckPromotion --> |No| CheckGuest{"needsGuestDetails?"}
CheckQuote --> CheckGuest
CheckGuest --> |No| SubmitOrder["Submit order"]
CheckGuest --> |Yes| CheckName{"Name empty?"}
CheckName --> |Yes| SetNameError["Set name error"]
CheckName --> |No| CheckValue{"Contact value empty?"}
CheckValue --> |Yes| SetValueError["Set value error"]
CheckValue --> |No| CheckEmail{"Method is email?"}
CheckEmail --> |Yes| ValidateEmail["Validate email format"]
CheckEmail --> |No| SubmitOrder
ValidateEmail --> |Invalid| SetValueError
ValidateEmail --> |Valid| SubmitOrder
```

**Diagram sources**
- [NewOrderPage.tsx:621-668](file://frontend/src/pages/NewOrderPage.tsx#L621-L668)
- [NewOrderPage.tsx:670-698](file://frontend/src/pages/NewOrderPage.tsx#L670-L698)

**Section sources**
- [NewOrderPage.tsx:621-668](file://frontend/src/pages/NewOrderPage.tsx#L621-L668)
- [NewOrderPage.tsx:670-698](file://frontend/src/pages/NewOrderPage.tsx#L670-L698)

### Integration with the Orders API

On successful validation, the page builds a `FormData` object and posts it to `/orders/`.

For admin mode:

- If `selectedCustomer` exists, `customer_user_id` is appended.
- Otherwise, `guest_name`, `guest_contact_method`, and `guest_contact_value` are appended.

For non-admin mode:

- If the user is not authenticated, guest fields are appended.
- If the user is authenticated, no guest fields are appended.

After success:

- Admin mode navigates to the admin order detail page.
- Guest orders are saved locally so they can be tracked later.
- All flows navigate to the order detail page.

```mermaid
sequenceDiagram
participant Form as "Order Form"
participant Validator as "validate()"
participant Mutation as "submitMutation"
participant API as "POST /orders/"
participant Router as "Navigation"
Form->>Validator : onSubmit()
Validator-->>Form : Errors or clean state
alt Validation passes
Form->>Mutation : mutate()
Mutation->>API : FormData with files, spec, and customer data
API-->>Mutation : { order, quote }
Mutation->>Router : Navigate to order detail
alt Admin mode
Router->>Router : /admin/orders/{id}
else Guest order
Mutation->>Mutation : Save guest order reference
Router->>Router : /orders/{id}
else Authenticated customer
Router->>Router : /orders/{id}
end
else Validation fails
Form->>Form : Show errors and focus first field
end
```

**Diagram sources**
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [NewOrderPage.tsx:670-698](file://frontend/src/pages/NewOrderPage.tsx#L670-L698)

**Section sources**
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [NewOrderPage.tsx:670-698](file://frontend/src/pages/NewOrderPage.tsx#L670-L698)

## Architecture Overview

The guest and customer architecture separates three concerns:

1. **Identity context** — whether the user is authenticated and whether the page is in admin mode.
2. **Customer selection** — either pick a registered customer or collect walk-in details.
3. **Submission contract** — send either a registered customer ID or guest fields depending on context.

```mermaid
graph TB
subgraph "Frontend Context"
Auth["useAuth()<br/>user"]
AdminFlag["adminMode prop"]
end
subgraph "State Layer"
Selected["selectedCustomer"]
GuestName["guestName"]
GuestMethod["guestMethod"]
GuestValue["guestValue"]
NeedsGuest["needsGuestDetails"]
end
subgraph "UI Layer"
Search["Admin customer search"]
Card["GuestDetailsCard"]
Summary["Order summary"]
end
subgraph "Backend Contract"
Register["customer_user_id"]
GuestFields["guest_name<br/>guest_contact_method<br/>guest_contact_value"]
end
Auth --> NeedsGuest
AdminFlag --> NeedsGuest
Selected --> NeedsGuest
Selected --> Register
GuestName --> GuestFields
GuestMethod --> GuestFields
GuestValue --> GuestFields
NeedsGuest --> Card
Search --> Selected
Card --> Summary
Register --> Backend["POST /orders/"]
GuestFields --> Backend
```

**Diagram sources**
- [NewOrderPage.tsx:266-305](file://frontend/src/pages/NewOrderPage.tsx#L266-L305)
- [NewOrderPage.tsx:619-619](file://frontend/src/pages/NewOrderPage.tsx#L619-L619)
- [NewOrderPage.tsx:489-501](file://frontend/src/pages/NewOrderPage.tsx#L489-L501)

## Detailed Component Analysis

### GuestDetailsCard Analysis

`GuestDetailsCard` receives controlled props from `NewOrderPage`:

| Prop | Type | Purpose |
|---|---|---|
| `name` | `string` | Display name for the guest or walk-in customer. |
| `method` | `GuestMethod` | Selected contact method. |
| `value` | `string` | Contact value for the selected method. |
| `onName` | `(v: string) => void` | Updates name and clears the name error. |
| `onMethod` | `(v: GuestMethod) => void` | Updates method and clears the value error. |
| `onValue` | `(v: string) => void` | Updates contact value and clears its error. |
| `title` | `string?` | Card heading; differs between guest and admin modes. |
| `description` | `string?` | Explains why details are needed. |
| `step` | `number?` | Step badge shown in the numbered workflow. |
| `errors` | `{ name?: string; value?: string }` | Field-level validation messages. |

The component does not perform business validation itself. It displays errors passed down from the parent and exposes callbacks that update parent state. This keeps validation logic centralized in `NewOrderPage`.

```mermaid
classDiagram
class GuestDetailsCard {
+string name
+GuestMethod method
+string value
+onName(value)
+onMethod(method)
+onValue(value)
+string title
+string description
+number step
+object errors
}
class CONTACT_METHODS {
+array email
+array phone
+array facebook
}
class CONTACT_FIELD {
+object email
+object phone
+object facebook
}
GuestDetailsCard --> CONTACT_METHODS : "renders radio options"
GuestDetailsCard --> CONTACT_FIELD : "reads label and placeholder"
```

**Diagram sources**
- [NewOrderPage.tsx:86-102](file://frontend/src/pages/NewOrderPage.tsx#L86-L102)
- [NewOrderPage.tsx:150-162](file://frontend/src/pages/NewOrderPage.tsx#L150-L162)
- [NewOrderPage.tsx:167-264](file://frontend/src/pages/NewOrderPage.tsx#L167-L264)

**Section sources**
- [NewOrderPage.tsx:86-102](file://frontend/src/pages/NewOrderPage.tsx#L86-L102)
- [NewOrderPage.tsx:150-162](file://frontend/src/pages/NewOrderPage.tsx#L150-L162)
- [NewOrderPage.tsx:167-264](file://frontend/src/pages/NewOrderPage.tsx#L167-L264)

### Admin Customer Selection Workflow

The admin workflow supports two paths:

1. **Registered customer path**
   - Admin types into the search box.
   - After debounce, the `/admin/customers/` endpoint is called.
   - Matching customers appear in a scrollable list.
   - Clicking a customer sets `selectedCustomer`.
   - The walk-in details card is hidden.
   - On submit, `customer_user_id` is sent.

2. **Walk-in customer path**
   - Admin leaves the search empty or clears the selection.
   - The walk-in details card appears.
   - Admin enters name, contact method, and contact value.
   - On submit, guest fields are sent.

```mermaid
stateDiagram-v2
[*] --> Searching
Searching --> Results : "Debounced search returns matches"
Searching --> WalkIn : "No search or empty result"
Results --> Selected : "Click customer"
Selected --> Searching : "Clear selection"
Selected --> Submitted : "Place order"
WalkIn --> Submitted : "Fill and submit walk-in details"
Submitted --> [*]
```

**Diagram sources**
- [NewOrderPage.tsx:300-360](file://frontend/src/pages/NewOrderPage.tsx#L300-L360)
- [NewOrderPage.tsx:1192-1298](file://frontend/src/pages/NewOrderPage.tsx#L1192-L1298)
- [NewOrderPage.tsx:489-501](file://frontend/src/pages/NewOrderPage.tsx#L489-L501)

**Section sources**
- [NewOrderPage.tsx:300-360](file://frontend/src/pages/NewOrderPage.tsx#L300-L360)
- [NewOrderPage.tsx:1192-1298](file://frontend/src/pages/NewOrderPage.tsx#L1192-L1298)

### Validation Scenarios

| Scenario | Expected Behavior |
|---|---|
| Anonymous user submits without name | Name error is shown. |
| Anonymous user submits without email but selects email method | Email format error is shown. |
| Anonymous user submits without phone but selects phone method | Contact value error is shown. |
| Anonymous user submits without Facebook name but selects Facebook method | Contact value error is shown. |
| Admin submits without selecting a customer and without walk-in details | Name and value errors are shown. |
| Admin selects a customer | Walk-in details are skipped and no guest fields are sent. |
| Admin fills walk-in details | Guest fields are sent instead of `customer_user_id`. |
| Logged-in customer submits | No guest details are required and no guest fields are sent. |

**Section sources**
- [NewOrderPage.tsx:654-666](file://frontend/src/pages/NewOrderPage.tsx#L654-L666)
- [NewOrderPage.tsx:489-501](file://frontend/src/pages/NewOrderPage.tsx#L489-L501)

### Transition from Guest to Registered Customer Flow

A guest order can later become associated with a registered account through the claim flow.

Steps:

1. A guest places an order without logging in.
2. The frontend saves a guest order reference locally.
3. The guest signs up or logs in.
4. The guest claims the guest order using their tracking ID.
5. The backend associates the guest order with the authenticated user.
6. The order then appears under the user's account.

```mermaid
sequenceDiagram
participant Guest as "Guest User"
participant OrderPage as "NewOrderPage"
participant OrderAPI as "POST /orders/"
participant LocalStorage as "Guest Order Reference"
participant AccountAPI as "Claim Guest Orders"
participant MyOrders as "MyOrdersPage"
Guest->>OrderPage : Fill files and guest details
OrderPage->>OrderAPI : Create guest order
OrderAPI-->>OrderPage : Return order
OrderPage->>LocalStorage : Save guest order reference
Guest->>AccountAPI : Claim order by tracking ID
AccountAPI-->>MyOrders : Mark order as owned
MyOrders-->>Guest : Show order under account
```

**Diagram sources**
- [NewOrderPage.tsx:516-535](file://frontend/src/pages/NewOrderPage.tsx#L516-L535)
- [MyOrdersPage.tsx:33-78](file://frontend/src/pages/MyOrdersPage.tsx#L33-L78)

**Section sources**
- [NewOrderPage.tsx:516-535](file://frontend/src/pages/NewOrderPage.tsx#L516-L535)
- [MyOrdersPage.tsx:33-78](file://frontend/src/pages/MyOrdersPage.tsx#L33-L78)

## Dependency Analysis

The guest and customer features depend on several internal and external layers:

| Dependency | Role |
|---|---|
| `useAuth` | Provides the current user to decide whether guest details are required. |
| `react-query` | Manages capabilities, catalogue products, quotes, estimates, and customer search. |
| `@/lib/api` | Sends requests to `/orders/quote/`, `/orders/estimate/`, `/admin/customers/`, and `/orders/`. |
| `GuestDetailsCard` | Reusable UI for name and contact method collection. |
| `SpecFields` | Print specification fields used by custom orders. |
| `CatalogueOrderFields` | Catalogue service selection and quantity handling. |
| `PromotionOrderFields` | Promotion code and discount handling. |
| Backend order endpoints | Accept either `customer_user_id` or guest fields. |

```mermaid
graph LR
NewOrderPage["NewOrderPage.tsx"] --> UseAuth["useAuth"]
NewOrderPage --> Query["@tanstack/react-query"]
NewOrderPage --> Api["@/lib/api"]
NewOrderPage --> GuestDetailsCard["GuestDetailsCard"]
NewOrderPage --> SpecFields["SpecFields"]
NewOrderPage --> CatalogueOrderFields["CatalogueOrderFields"]
NewOrderPage --> PromotionOrderFields["PromotionOrderFields"]
Api --> OrderEndpoints["/orders/<br/>/orders/quote/<br/>/orders/estimate/<br/>/admin/customers/"]
```

**Diagram sources**
- [NewOrderPage.tsx:1-74](file://frontend/src/pages/NewOrderPage.tsx#L1-L74)
- [NewOrderPage.tsx:313-438](file://frontend/src/pages/NewOrderPage.tsx#L313-L438)
- [NewOrderPage.tsx:350-360](file://frontend/src/pages/NewOrderPage.tsx#L350-L360)

**Section sources**
- [NewOrderPage.tsx:1-74](file://frontend/src/pages/NewOrderPage.tsx#L1-L74)
- [NewOrderPage.tsx:313-438](file://frontend/src/pages/NewOrderPage.tsx#L313-L438)

## Performance Considerations

The implementation includes several performance-friendly patterns:

| Pattern | Benefit |
|---|---|
| `useDebounced` for customer search | Avoids firing an API request on every keystroke. |
| Query enabled flags | Prevents unnecessary `/admin/customers/` calls when no search text exists or a customer is already selected. |
| Debounced promotion inputs | Reduces repeated quote recalculations. |
| Debounced quote input | Combines spec and estimate changes before requesting a new quote. |
| Upload progress callback | Keeps large uploads responsive without blocking the UI. |
| Object URL revocation | Releases memory when file previews are closed or unmounted. |

Recommendations for future work:

- Consider adding pagination or virtualization if the customer search returns many results.
- Cache customer search results per trimmed search term to avoid duplicate network calls.
- Add retry logic for failed customer searches similar to other queries.
- Keep email validation consistent with backend constraints if stricter formats are added later.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Common Issues

| Symptom | Likely Cause | Resolution |
|---|---|---|
| Guest details card never appears for anonymous users | `needsGuestDetails` should be true for unauthenticated users. | Confirm the user is not logged in and the page is not in admin mode with a selected customer. |
| Admin customer search never fires | Search text is empty, query is disabled, or a customer is already selected. | Enter at least one character and ensure no customer is selected. |
| Email validation rejects valid addresses | Simple regex may not match all real-world formats. | Use a standard email format and avoid spaces or unusual characters. |
| Phone or Facebook validation always fails | Only presence is checked; empty values fail. | Enter a non-empty value for the selected method. |
| Walk-in details appear even though a customer was selected | `selectedCustomer` was cleared or never set. | Re-select the customer from the search results. |
| Guest order disappears after refresh | Local guest reference may not persist across sessions. | Use the tracking ID to claim the order after signing in. |

### Debugging Tips

- Open the browser network tab and confirm `/admin/customers/?search=...` is called only after typing pauses.
- Inspect the final `FormData` payload to verify whether `customer_user_id` or guest fields were sent.
- Check the toast messages produced by validation failures.
- Verify that the order summary shows the correct customer name or guest name.
- Use the backend test payload as a reference for expected walk-in fields.

**Section sources**
- [NewOrderPage.tsx:350-360](file://frontend/src/pages/NewOrderPage.tsx#L350-L360)
- [NewOrderPage.tsx:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)
- [NewOrderPage.tsx:489-501](file://frontend/src/pages/NewOrderPage.tsx#L489-L501)
- [orders tests.py:520-529](file://backend/apps/orders/tests.py#L520-L529)

## Conclusion

The `NewOrderPage` component centralizes guest and customer management around a small set of clear rules:

- Anonymous users must provide guest details.
- Logged-in users do not need guest details.
- Admins must either select a registered customer or provide walk-in details.
- Contact methods include email, phone, and Facebook.
- Email validation checks presence and basic format.
- Admin customer search is debounced and conditional.
- Submission sends either a registered customer ID or guest fields depending on context.
- Guest orders can later be claimed by authenticated users.

This design keeps the UI reusable, the validation predictable, and the backend contract simple. Future enhancements should preserve these boundaries while improving scalability, caching, and validation precision.

[No sources needed since this section summarizes without analyzing specific files]