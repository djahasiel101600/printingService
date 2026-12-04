# Order Submission & Processing

<cite>
**Referenced Files in This Document**
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
- [api.ts](file://frontend/src/lib/api.ts)
- [attribution.ts](file://frontend/src/lib/attribution.ts)
- [OrderDetailPage.tsx](file://frontend/src/pages/OrderDetailPage.tsx)
- [TrackOrderPage.tsx](file://frontend/src/pages/TrackOrderPage.tsx)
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

This document explains the order submission and processing workflow implemented by the `NewOrderPage` component. It focuses on how a user creates an order, how the form validates input, how the request is built for both custom and catalogue modes, how large uploads are reported, how guest orders are persisted locally, how attribution data is attached to the request, and where the user is navigated after success.

The page supports two primary workflows:

- **Custom print order**: The user uploads one or more files, optionally applies a promotion, and submits a dynamic print specification.
- **Catalogue order**: The user selects a fixed-price product, enters a valid quantity, uploads exactly one source file, and submits a simplified specification containing only customer notes.

After successful creation, the component persists guest order references when needed, shows a success toast, and navigates to the order detail page. Errors are surfaced through React Query error handling and a shared API error formatter.

## Project Structure

The submission logic lives primarily in the new-order page, with supporting utilities for API calls, guest persistence, and attribution capture.

```mermaid
graph TB
subgraph "Frontend Pages"
NewOrder["NewOrderPage.tsx"]
OrderDetail["OrderDetailPage.tsx"]
TrackOrder["TrackOrderPage.tsx"]
end
subgraph "Frontend Libraries"
ApiLib["api.ts"]
Attribution["attribution.ts"]
end
subgraph "Backend Endpoints"
Estimate["POST /orders/estimate/"]
Quote["POST /orders/quote/"]
Orders["POST /orders/"]
Track["POST /orders/track/"]
end
NewOrder --> Estimate
NewOrder --> Quote
NewOrder --> Orders
NewOrder --> Attribution
NewOrder --> ApiLib
NewOrder --> OrderDetail
TrackOrder --> Track
TrackOrder --> ApiLib
OrderDetail --> ApiLib
```

**Diagram sources**
- [NewOrderPage.tsx:367-438](file://frontend/src/pages/NewOrderPage.tsx#L367-L438)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [api.ts:14-53](file://frontend/src/lib/api.ts#L14-L53)
- [attribution.ts:30-64](file://frontend/src/lib/attribution.ts#L30-L64)
- [TrackOrderPage.tsx:25-52](file://frontend/src/pages/TrackOrderPage.tsx#L25-L52)

**Section sources**
- [NewOrderPage.tsx:1-75](file://frontend/src/pages/NewOrderPage.tsx#L1-L75)
- [api.ts:1-71](file://frontend/src/lib/api.ts#L1-L71)
- [attribution.ts:1-65](file://frontend/src/lib/attribution.ts#L1-L65)

## Core Components

### NewOrderPage

`NewOrderPage` is the main entry point for creating orders. It manages:

- Mode selection between custom and catalogue orders.
- File upload state, validation, duplicates, and rejected extensions.
- Print specification state for custom orders.
- Catalogue product selection, minimum/maximum quantity validation, and instructions.
- Guest details for unauthenticated users and admin-created orders.
- Promotion input and debounced quote updates.
- Pre-order estimate and quote requests.
- Final submission through `submitMutation`.
- Success navigation and guest order persistence.

Key responsibilities include:

| Responsibility | Implementation location |
|---|---|
| Mode detection from URL parameters | Lines 273–283 |
| File acceptance and duplicate handling | Lines 559–601 |
| Validation before submission | Lines 621–668 |
| Submit mutation and FormData construction | Lines 468–540 |
| Upload progress reporting | Lines 507–512 |
| Success navigation and guest persistence | Lines 516–539 |
| Attribution capture from search params | Lines 281–283 |

**Section sources**
- [NewOrderPage.tsx:266–312:266-312](file://frontend/src/pages/NewOrderPage.tsx#L266-L312)
- [NewOrderPage.tsx:468–540:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [NewOrderPage.tsx:559–601:559-601](file://frontend/src/pages/NewOrderPage.tsx#L559-L601)
- [NewOrderPage.tsx:621–698:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)

### API Library

The API library provides Axios configuration, authentication helpers, and guest order persistence functions used across pages.

Important exports for this workflow:

| Export | Purpose |
|---|---|
| `API_URL` | Base backend URL |
| `loadGuestOrders` | Reads saved guest order references from local storage |
| `saveGuestOrder` | Adds or updates a guest order reference |
| `removeGuestOrder` | Removes a guest order reference |
| `apiErrorMessage` | Formats network or server errors for UI display |

**Section sources**
- [api.ts:14–53:14-53](file://frontend/src/lib/api.ts#L14-L53)

### Attribution Library

Attribution captures marketing and campaign information from the current URL and stores it in session storage. On order submission, the relevant fields are appended to the request body.

| Function | Behavior |
|---|---|
| `captureAttribution` | Reads UTM parameters and optional promotion from the URL and writes normalized attribution to session storage |
| `getOrderAttribution` | Returns a flat record of UTM fields sent with the order |

**Section sources**
- [attribution.ts:1–65:1-65](file://frontend/src/lib/attribution.ts#L1-L65)

## Architecture Overview

The submission flow begins with user interaction, proceeds through client-side validation, builds a mode-specific `FormData`, attaches attribution and guest data, posts to `/orders/`, and then navigates to the order detail page.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "NewOrderPage"
participant Form as "Form Validation"
participant Mutation as "submitMutation"
participant Api as "axios api"
participant Backend as "Orders API"
participant Storage as "localStorage"
participant Detail as "OrderDetailPage"
User->>Page : "Open NewOrderPage"
Page->>Page : "Capture attribution from URL"
User->>Page : "Upload files and set spec or catalogue values"
User->>Page : "Submit order"
Page->>Form : "validate()"
Form-->>Page : "Errors or empty object"
alt "Validation fails"
Page->>User : "Show field errors and toast"
else "Validation passes"
Page->>Mutation : "mutate()"
Mutation->>Api : "POST /orders/ with FormData"
Api->>Backend : "Send files, spec, promotion, attribution, guest data"
Backend-->>Api : "{ order, quote }"
Api-->>Mutation : "order object"
Mutation->>Storage : "saveGuestOrder if not authenticated"
Mutation->>User : "Show success toast"
Mutation->>Detail : "navigate to /orders/ : id"
end
```

**Diagram sources**
- [NewOrderPage.tsx:281–283:281-283](file://frontend/src/pages/NewOrderPage.tsx#L281-L283)
- [NewOrderPage.tsx:468–540:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)
- [NewOrderPage.tsx:621–698:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)
- [api.ts:43–53:43-53](file://frontend/src/lib/api.ts#L43-L53)

## Detailed Component Analysis

### submitMutation and FormData Construction

`submitMutation` is the central function that builds and sends the order request. Its behavior differs based on whether the order is a custom order or a catalogue order.

#### Custom Order FormData

For custom orders, the payload includes:

- All selected files under the `files` key.
- A JSON-encoded print specification under the `spec` key.
- Optional promotion and promotion code.
- Attribution fields from `getOrderAttribution()`.
- Guest contact fields when the user is not authenticated or when an admin is creating an order without selecting a registered customer.

#### Catalogue Order FormData

For catalogue orders, the payload includes:

- One or more files under the `files` key.
- `order_mode` set to `"catalogue"`.
- `product_id` from the selected catalogue product.
- `product_quantity` from validated catalogue quantity input.
- A minimal `spec` containing only free-text instructions.
- Optional promotion and promotion code.
- Attribution fields from `getOrderAttribution()`.
- Guest contact fields when required.

```mermaid
flowchart TD
Start(["submitMutation"]) --> Build["Create FormData"]
Build --> AppendFiles["Append all selected files"]
AppendFiles --> Mode{"isCatalogue?"}
Mode --> |Yes| Catalogue["Append order_mode, product_id, product_quantity,<br/>and minimal spec with instructions"]
Mode --> |No| Custom["Append full spec"]
Catalogue --> Promotion{"Promotion present?"}
Custom --> Promotion
Promotion --> |Yes| AddPromo["Append promotion and promotion_code"]
Promotion --> |No| Attribution
AddPromo --> Attribution["Append UTM attribution fields"]
Attribution --> Guest{"Guest or admin without selected customer?"}
Guest --> |Yes| AddGuest["Append guest_name, guest_contact_method, guest_contact_value"]
Guest --> |No| Post
AddGuest --> Post["POST /orders/ with onUploadProgress"]
Post --> Response{"Response received?"}
Response --> |Success| HandleSuccess["Persist guest order if needed,<br/>show toast, navigate to order detail"]
Response --> |Error| HandleError["Show API error message"]
```

**Diagram sources**
- [NewOrderPage.tsx:468–540:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)

**Section sources**
- [NewOrderPage.tsx:468–540:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)

### Validation Process Before Submission

The `validate` function runs before `submitMutation.mutate()` is called. It returns an object describing which fields failed. If any field fails, the component displays field-level errors, shows a toast, moves focus to the first invalid control, and does not submit.

Validation rules include:

| Rule | Applies To | Error Message Behavior |
|---|---|---|
| Exactly one source file | Catalogue | Requires one file; rejects zero or multiple files |
| Selected catalogue product | Catalogue | Requires a product selection |
| Valid quantity range | Catalogue | Enforces minimum and optional maximum |
| Fixed price available | Catalogue | Blocks submission until quote settles |
| At least one file | Custom | Requires files |
| Promotion settled | Non-admin with promotion | Blocks submission until promotion quote settles |
| Guest name | Guest or admin without selected customer | Required |
| Guest contact value | Guest or admin without selected customer | Required and email format checked when method is email |

```mermaid
flowchart TD
Submit(["onSubmit"]) --> Validate["validate()"]
Validate --> HasErrors{"Any errors?"}
HasErrors --> |Yes| ShowErrors["Set errors state<br/>Show toast<br/>Focus first invalid field"]
HasErrors --> |No| Mutate["submitMutation.mutate()"]
ShowErrors --> End(["Stop"])
Mutate --> End
```

**Diagram sources**
- [NewOrderPage.tsx:621–698:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)

**Section sources**
- [NewOrderPage.tsx:621–698:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)

### onUploadProgress Handling for Large Files

Large PDFs can take time to upload. The mutation configures `onUploadProgress` so that the percentage of uploaded bytes is computed and stored in component state. This allows the UI to show progress while the backend processes the files.

When the upload completes or fails, `onSettled` clears the progress indicator.

| Progress State | Trigger |
|---|---|
| Percentage calculated | Axios reports `loaded` and `total` during upload |
| Percentage cleared | Mutation settles |

**Section sources**
- [NewOrderPage.tsx:507–512:507-512](file://frontend/src/pages/NewOrderPage.tsx#L507-L512)
- [NewOrderPage.tsx:539](file://frontend/src/pages/NewOrderPage.tsx#L539)

### Success and Error Handlers

#### Success Handler

On success, the handler branches based on context:

- **Admin mode**: Shows a success toast including the tracking ID and client name, then navigates to the admin order detail route.
- **Authenticated user**: Shows a success toast and navigates to the public order detail route.
- **Guest user**: Persists the order reference using `saveGuestOrder`, shows a success toast, and navigates to the public order detail route.

The navigation carries `justCreated` and `trackingId` in router state so the detail page can highlight recent creation and support tracking-related UX.

#### Error Handler

On error, the handler uses `apiErrorMessage` to convert the underlying Axios or server error into a user-friendly message and displays it via toast.

```mermaid
flowchart TD
Success(["Order created"]) --> Admin{"adminMode?"}
Admin --> |Yes| AdminNav["Toast with tracking ID and client name<br/>Navigate to admin order detail"]
Admin --> |No| Authenticated{"user exists?"}
Authenticated --> |Yes| PublicNav["Toast with tracking ID<br/>Navigate to order detail"]
Authenticated --> |No| Persist["saveGuestOrder(order ref)<br/>Toast with tracking ID<br/>Navigate to order detail"]
Error(["Submission error"]) --> Toast["toast.error(apiErrorMessage(err))"]
```

**Diagram sources**
- [NewOrderPage.tsx:516–539:516-539](file://frontend/src/pages/NewOrderPage.tsx#L516-L539)

**Section sources**
- [NewOrderPage.tsx:516–539:516-539](file://frontend/src/pages/NewOrderPage.tsx#L516-L539)

### Guest Order Persistence with saveGuestOrder

Guest orders are stored in browser local storage under a dedicated key. Each entry contains:

- `id`: numeric order identifier.
- `tracking_id`: order tracking string.
- `created_at`: ISO timestamp.

`saveGuestOrder` adds the new reference at the front of the list, removes duplicates by `id`, and keeps at most 50 entries. This allows guests to reopen their confirmation page and view past guest orders without signing in.

The same helper is also used by the track flow when a guest successfully looks up an order.

**Section sources**
- [api.ts:20–53:20-53](file://frontend/src/lib/api.ts#L20-L53)
- [NewOrderPage.tsx:524–530:524-530](file://frontend/src/pages/NewOrderPage.tsx#L524-L530)
- [TrackOrderPage.tsx:47–52:47-52](file://frontend/src/pages/TrackOrderPage.tsx#L47-L52)

### Attribution Data Collection

Attribution is captured when the page mounts and the search string changes. The function reads UTM parameters and an optional promotion parameter, normalizes them, and stores them in session storage. When the order is submitted, `getOrderAttribution()` returns a flat map of UTM fields that are appended to the request.

This design ensures marketing signals are preserved even if the user navigates away and returns before submitting.

**Section sources**
- [NewOrderPage.tsx:281–283:281-283](file://frontend/src/pages/NewOrderPage.tsx#L281-L283)
- [NewOrderPage.tsx:486–488:486-488](file://frontend/src/pages/NewOrderPage.tsx#L486-L488)
- [attribution.ts:30–64:30-64](file://frontend/src/lib/attribution.ts#L30-L64)

### Integration With the Orders API Endpoint

The final POST request targets `/orders/` and expects an envelope containing both `order` and `quote`. The mutation extracts `data.order` and ignores the envelope wrapper.

Pre-order steps use related endpoints:

| Endpoint | Purpose |
|---|---|
| `POST /orders/estimate/` | Estimates page counts from uploaded files for custom orders |
| `POST /orders/quote/` | Computes pricing for custom or catalogue orders |
| `POST /orders/` | Creates the order and returns `{ order, quote }` |

```mermaid
sequenceDiagram
participant Page as "NewOrderPage"
participant Estimate as "/orders/estimate/"
participant Quote as "/orders/quote/"
participant Create as "/orders/"
Page->>Estimate : "POST files for custom estimate"
Estimate-->>Page : "EstimateResponse"
Page->>Quote : "POST files + spec + promotion"
Quote-->>Page : "Quote"
Page->>Create : "POST FormData with files, spec, promotion, attribution, guest data"
Create-->>Page : "{ order, quote }"
```

**Diagram sources**
- [NewOrderPage.tsx:367–438:367-438](file://frontend/src/pages/NewOrderPage.tsx#L367-L438)
- [NewOrderPage.tsx:468–515:468-515](file://frontend/src/pages/NewOrderPage.tsx#L468-L515)

**Section sources**
- [NewOrderPage.tsx:367–438:367-438](file://frontend/src/pages/NewOrderPage.tsx#L367-L438)
- [NewOrderPage.tsx:468–515:468-515](file://frontend/src/pages/NewOrderPage.tsx#L468-L515)

### Navigation Logic After Successful Order Creation

After a successful order creation:

1. Admin mode navigates to `/admin/orders/:id`.
2. Guest or authenticated users navigate to `/orders/:id`.
3. Router state includes `justCreated` and `trackingId`.
4. The detail page reads `justCreated` and can adjust initial UI behavior.
5. For guest users, the order reference is already persisted, allowing later access through “My Orders” or the track flow.

```mermaid
flowchart TD
Created(["Order created"]) --> Navigate["navigate('/orders/:id', { state })"]
Navigate --> Detail["OrderDetailPage"]
Detail --> CheckState{"location.state.justCreated?"}
CheckState --> |Yes| Highlight["Highlight recent creation"]
CheckState --> |No| Normal["Normal order view"]
```

**Diagram sources**
- [NewOrderPage.tsx:516–534:516-534](file://frontend/src/pages/NewOrderPage.tsx#L516-L534)
- [OrderDetailPage.tsx:87–89:87-89](file://frontend/src/pages/OrderDetailPage.tsx#L87-L89)

**Section sources**
- [NewOrderPage.tsx:516–534:516-534](file://frontend/src/pages/NewOrderPage.tsx#L516-L534)
- [OrderDetailPage.tsx:87–89:87-89](file://frontend/src/pages/OrderDetailPage.tsx#L87-L89)

## Dependency Analysis

The submission workflow depends on several modules:

- **React Query**: Provides `useMutation` and `useQuery` for estimate, quote, and submission flows.
- **React Router**: Provides `useNavigate` and `useSearchParams` for routing and mode detection.
- **Axios API wrapper**: Provides HTTP transport, authentication, and error formatting.
- **Attribution module**: Provides UTM capture and order attribution mapping.
- **Local storage**: Persists guest order references.
- **Toast library**: Displays success and error feedback.

```mermaid
graph LR
NewOrder["NewOrderPage.tsx"] --> ReactQuery["@tanstack/react-query"]
NewOrder --> Router["react-router-dom"]
NewOrder --> ApiWrapper["lib/api.ts"]
NewOrder --> Attribution["lib/attribution.ts"]
NewOrder --> Toast["sonner"]
ApiWrapper --> Axios["axios"]
Attribution --> Session["sessionStorage"]
ApiWrapper --> Local["localStorage"]
```

**Diagram sources**
- [NewOrderPage.tsx:1–75:1-75](file://frontend/src/pages/NewOrderPage.tsx#L1-L75)
- [api.ts:1–14:1-14](file://frontend/src/lib/api.ts#L1-L14)
- [attribution.ts:1–14:1-14](file://frontend/src/lib/attribution.ts#L1-L14)

**Section sources**
- [NewOrderPage.tsx:1–75:1-75](file://frontend/src/pages/NewOrderPage.tsx#L1-L75)
- [api.ts:1–71:1-71](file://frontend/src/lib/api.ts#L1-L71)
- [attribution.ts:1–65:1-65](file://frontend/src/lib/attribution.ts#L1-L65)

## Performance Considerations

- **Debounced inputs**: Promotion and customer search inputs debounce to avoid excessive network calls.
- **Estimate-driven quoting**: The estimate endpoint supplies real page counts, reducing guesswork and improving quote accuracy.
- **Single-file catalogue constraint**: Catalogue mode restricts uploads to one file, reducing payload size and simplifying backend processing.
- **Upload progress**: `onUploadProgress` avoids blocking the UI while large files upload.
- **Local storage limits**: Guest order references are capped at 50 entries to prevent unbounded growth.
- **Object URL cleanup**: Preview URLs are revoked when the preview changes or the component unmounts to free memory.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

Common issues and their likely causes:

| Symptom | Likely Cause | Where to Inspect |
|---|---|---|
| Submission blocked by validation | Missing file, invalid quantity, missing guest details, or unsettled promotion quote | `validate` function |
| No upload progress shown | `onUploadProgress` not triggered or `total` missing | `submitMutation` upload config |
| Guest order disappears after refresh | Local storage unavailable or corrupted | `saveGuestOrder` and `loadGuestOrders` |
| Attribution not included | UTM keys missing or session storage unavailable | `captureAttribution` and `getOrderAttribution` |
| Network error displayed | Server returned non-success status or malformed response | `apiErrorMessage` and toast |
| Wrong navigation after success | Admin mode or guest branch misread | Success handler |

**Section sources**
- [NewOrderPage.tsx:536–539:536-539](file://frontend/src/pages/NewOrderPage.tsx#L536-L539)
- [api.ts:43–53:43-53](file://frontend/src/lib/api.ts#L43-L53)
- [attribution.ts:12–28:12-28](file://frontend/src/lib/attribution.ts#L12-L28)

## Conclusion

The `NewOrderPage` component implements a clear, mode-aware order submission workflow. It validates input before submission, builds a correct `FormData` payload for both custom and catalogue orders, attaches attribution and guest data, reports upload progress, handles success and error cases, persists guest order references, and navigates to the appropriate order detail page. The integration points with `/orders/estimate/`, `/orders/quote/`, and `/orders/` provide a complete pre-order and creation pipeline suitable for both authenticated and guest users.

[No sources needed since this section summarizes without analyzing specific files]