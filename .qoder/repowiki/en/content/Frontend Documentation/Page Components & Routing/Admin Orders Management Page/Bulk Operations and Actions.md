# Bulk Operations and Actions

<cite>
**Referenced Files in This Document**
- [AdminOrdersPage.tsx](file://frontend/src/pages/AdminOrdersPage.tsx)
- [AdminOrderDetailPage.tsx](file://frontend/src/pages/AdminOrderDetailPage.tsx)
- [api.ts](file://frontend/src/lib/api.ts)
- [FileReviewCard.tsx](file://frontend/src/components/FileReviewCard.tsx)
- [AsyncBoundary.tsx](file://frontend/src/components/AsyncBoundary.tsx)
- [models.py](file://backend/apps/accounts/models.py)
- [serializers.py](file://backend/apps/accounts/serializers.py)
- [views.py](file://backend/apps/accounts/views.py)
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

This document explains the bulk operations and administrative actions available in the order management interface. It focuses on:

- **Sync printers**: fetching the latest printer job status from Epson devices.
- **Complete In-House**: marking a catalogue order complete after shop-prepared printing without creating an Epson print job.
- **New order creation workflow**: navigating to and preparing a new order from the admin orders list.
- **Mutation hooks**: how `useMutation` drives server changes, optimistic updates, toast notifications, and query cache invalidation.
- **Error handling**: user-facing messages, retry behavior, and session recovery.
- **Role-based access control**: shop administrators versus approvers.
- **Confirmation dialogs**: protection for destructive or irreversible actions.
- **Optimistic updates**: immediate UI feedback before the server confirms the change.

The goal is to help both technical and non-technical readers understand how these features work together while keeping the documentation grounded in the actual frontend and backend files.

## Project Structure

The relevant implementation spans two main areas:

| Area | Responsibility | Key Files |
|---|---|---|
| Admin orders list | Filters, pagination, sync printers, new order link, and per-order completion controls | [AdminOrdersPage.tsx](file://frontend/src/pages/AdminOrdersPage.tsx) |
| Admin order detail | Actions, confirmation dialogs, notes, quantity editing, file review, and mutation orchestration | [AdminOrderDetailPage.tsx](file://frontend/src/pages/AdminOrderDetailPage.tsx) |
| HTTP client | Axios instance, CSRF handling, token refresh, error normalization, and guest order references | [api.ts](file://frontend/src/lib/api.ts) |
| File review | Per-file mutations such as replacing layouts and updating orientation | [FileReviewCard.tsx](file://frontend/src/components/FileReviewCard.tsx) |
| Async boundary | Shared loading, empty, and error presentation with retry support | [AsyncBoundary.tsx](file://frontend/src/components/AsyncBoundary.tsx) |
| Account roles | Shop administrator role, staff flags, and serialized user capabilities | [models.py](file://backend/apps/accounts/models.py), [serializers.py](file://backend/apps/accounts/serializers.py), [views.py](file://backend/apps/accounts/views.py) |

```mermaid
graph TB
AdminOrders["Admin Orders Page"] --> ApiClient["Axios API Client"]
AdminDetail["Admin Order Detail Page"] --> ApiClient
FileReview["File Review Card"] --> ApiClient
ApiClient --> AuthEndpoints["Auth and CSRF Endpoints"]
ApiClient --> AdminEndpoints["Admin Order and Print Job Endpoints"]
AdminOrders --> QueryCache["React Query Cache"]
AdminDetail --> QueryCache
FileReview --> QueryCache
```

**Diagram sources**
- [AdminOrdersPage.tsx:353-403](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L403)
- [AdminOrderDetailPage.tsx:143-234](file://frontend/src/pages/AdminOrderDetailPage.tsx#L143-L234)
- [FileReviewCard.tsx:66-96](file://frontend/src/components/FileReviewCard.tsx#L66-L96)
- [api.ts:138-251](file://frontend/src/lib/api.ts#L138-L251)

**Section sources**
- [AdminOrdersPage.tsx:1-795](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L795)
- [AdminOrderDetailPage.tsx:1-800](file://frontend/src/pages/AdminOrderDetailPage.tsx#L1-L800)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)

## Core Components

### Sync Printers

The **Sync printers** button triggers a background request that asks the backend to fetch the latest status from connected Epson printers. The operation is implemented as a React Query mutation rather than a simple GET request because it performs a side effect.

Key behaviors:

- Calls the `/admin/print-jobs/` endpoint.
- Shows a pending state while the request is in flight.
- Displays a success toast when the sync completes.
- Invalidates the `admin-orders` query cache so the list reflects updated printer statuses.
- Shows an error toast using the normalized API error message helper.

```mermaid
sequenceDiagram
participant Admin as "Shop Administrator"
participant OrdersPage as "AdminOrdersPage"
participant Mutation as "syncMutation"
participant Api as "API Client"
participant Backend as "Admin Print Jobs Endpoint"
Admin->>OrdersPage : Click "Sync printers"
OrdersPage->>Mutation : mutate()
Mutation->>Api : POST /admin/print-jobs/
Api->>Backend : Request with CSRF and credentials
Backend-->>Api : Success response
Api-->>Mutation : Resolved promise
Mutation->>OrdersPage : onSuccess callback
OrdersPage->>OrdersPage : Show success toast
OrdersPage->>OrdersPage : Invalidate admin-orders cache
```

**Diagram sources**
- [AdminOrdersPage.tsx:377-386](file://frontend/src/pages/AdminOrdersPage.tsx#L377-L386)
- [AdminOrdersPage.tsx:458-475](file://frontend/src/pages/AdminOrdersPage.tsx#L458-L475)
- [api.ts:138-150](file://frontend/src/lib/api.ts#L138-L150)

**Section sources**
- [AdminOrdersPage.tsx:377-386](file://frontend/src/pages/AdminOrdersPage.tsx#L377-L386)
- [AdminOrdersPage.tsx:458-475](file://frontend/src/pages/AdminOrdersPage.tsx#L458-L475)

### Complete In-House Action

The **Complete In-House** action allows a shop administrator to mark a catalogue order complete after the shop prints it internally. No Epson print job is created.

The action has several guards:

- The order must be a catalogue order.
- The order must currently be in `pending_review`.
- At least one file must exist.
- Every file must have been replaced by an administrator and marked as having a final file.

When the action succeeds, the interface:

- Shows a success toast.
- Closes the confirmation dialog.
- Optimistically updates the single order query.
- Invalidates the orders list cache.

```mermaid
flowchart TD
Start["Click Complete In-House"] --> CheckCatalogue{"Is order a catalogue order?"}
CheckCatalogue --> |No| Disabled["Button disabled"]
CheckCatalogue --> |Yes| CheckStatus{"Is status pending_review?"}
CheckStatus --> |No| Disabled
CheckStatus --> |Yes| CheckFiles{"Are files present and finalized?"}
CheckFiles --> |No| Disabled
CheckFiles --> |Yes| Confirm["Show confirmation dialog"]
Confirm --> Execute["POST complete_in_house action"]
Execute --> Success{"Server accepted?"}
Success --> |Yes| UpdateUI["Toast success<br/>Close dialog<br/>Update order cache<br/>Invalidate orders list"]
Success --> |No| Error["Show error toast"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:67-74](file://frontend/src/pages/AdminOrdersPage.tsx#L67-L74)
- [AdminOrdersPage.tsx:388-403](file://frontend/src/pages/AdminOrdersPage.tsx#L388-L403)
- [AdminOrdersPage.tsx:756-791](file://frontend/src/pages/AdminOrdersPage.tsx#L756-L791)

**Section sources**
- [AdminOrdersPage.tsx:67-74](file://frontend/src/pages/AdminOrdersPage.tsx#L67-L74)
- [AdminOrdersPage.tsx:388-403](file://frontend/src/pages/AdminOrdersPage.tsx#L388-L403)
- [AdminOrdersPage.tsx:756-791](file://frontend/src/pages/AdminOrdersPage.tsx#L756-L791)

### New Order Creation Workflow

The new order workflow begins from the admin orders page. A **New order** button navigates to `/admin/orders/new`. The same route is also offered from the empty-state card when no filters are active.

The flow is intentionally minimal at this layer:

1. The user clicks **New order**.
2. The router navigates to the new order page.
3. The new order form collects customer, product, and file information.
4. The form submits through the shared API client.
5. On success, the user is guided toward payment or order confirmation.

Because the navigation target is a route rather than an inline mutation, the detailed form logic lives outside this document. What matters here is that the admin orders page exposes the entry point consistently and keeps the primary action visible in the header and empty state.

```mermaid
flowchart TD
User["Shop Administrator"] --> Header["Header New Order Button"]
User --> EmptyState["Empty State Create Order Button"]
Header --> Route["Navigate to /admin/orders/new"]
EmptyState --> Route
Route --> Form["New Order Form"]
Form --> Submit["Submit via API Client"]
Submit --> Result["Payment or Confirmation Flow"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:476-480](file://frontend/src/pages/AdminOrdersPage.tsx#L476-L480)
- [AdminOrdersPage.tsx:714-721](file://frontend/src/pages/AdminOrdersPage.tsx#L714-L721)

**Section sources**
- [AdminOrdersPage.tsx:476-480](file://frontend/src/pages/AdminOrdersPage.tsx#L476-L480)
- [AdminOrdersPage.tsx:714-721](file://frontend/src/pages/AdminOrdersPage.tsx#L714-L721)

## Architecture Overview

The bulk operations follow a consistent pattern:

1. A user action triggers a React Query mutation.
2. The mutation calls the shared Axios API client.
3. The API client attaches authentication, CSRF tokens, and credentials.
4. The backend validates permissions and business rules.
5. On success, the component shows a toast, updates local state, and invalidates or optimistically sets cached queries.
6. On error, the component shows a normalized error toast.

```mermaid
graph LR
UserAction["User Action"] --> MutationHook["useMutation Hook"]
MutationHook --> ApiClient["Shared API Client"]
ApiClient --> Server["Admin API Endpoint"]
Server --> Response["Success or Error"]
Response --> Toast["Toast Notification"]
Response --> Cache["Query Cache Update"]
Cache --> List["Admin Orders List"]
Cache --> Detail["Admin Order Detail"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:353-403](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L403)
- [AdminOrderDetailPage.tsx:162-234](file://frontend/src/pages/AdminOrderDetailPage.tsx#L162-L234)
- [api.ts:138-251](file://frontend/src/lib/api.ts#L138-L251)

## Detailed Component Analysis

### Admin Orders Page

The admin orders page is the central hub for bulk operations. It manages:

- Status tabs.
- Debounced search.
- Pagination.
- Printer sync.
- New order navigation.
- Per-order completion controls.
- Confirmation dialog for completing catalogue orders in-house.

#### Query and Cache Strategy

The orders list uses a paginated query keyed by tab, search input, and page. It uses `keepPreviousData` so the existing list remains visible while a new filter loads. After successful mutations, the list cache is invalidated so the next render fetches fresh data.

#### Mutation Hooks

Two primary mutations are defined:

| Mutation | Purpose | Success Behavior | Error Behavior |
|---|---|---|---|
| `syncMutation` | Fetch latest printer job statuses | Show success toast and invalidate `admin-orders` | Show normalized error toast |
| `inHouseMutation` | Complete a catalogue order in-house | Show success toast, close dialog, update single order cache, invalidate orders list | Show normalized error toast |

#### Role-Based Visibility

The completion button is only shown when the current user is a shop administrator. The `canCompleteCatalogueInHouse` function enforces catalogue mode, pending review status, and finalized files.

#### Confirmation Dialog

The confirmation dialog prevents accidental completion. It stays open during the pending mutation and closes automatically only when the user cancels or the mutation finishes successfully.

```mermaid
classDiagram
class AdminOrdersPage {
+useQuery orders
+useMutation syncMutation
+useMutation inHouseMutation
+state tab
+state searchInput
+state page
+state inHouseOrder
+render()
}
class OrderCard {
+order
+isShopAdmin
+canCompleteInHouse
+completionPending
+onCompleteInHouse
+render()
}
class ConfirmationDialog {
+open
+inHouseOrder
+inHouseMutation
+confirm()
+cancel()
}
AdminOrdersPage --> OrderCard : "renders"
AdminOrdersPage --> ConfirmationDialog : "controls"
OrderCard --> ConfirmationDialog : "opens"
```

**Diagram sources**
- [AdminOrdersPage.tsx:131-277](file://frontend/src/pages/AdminOrdersPage.tsx#L131-L277)
- [AdminOrdersPage.tsx:299-403](file://frontend/src/pages/AdminOrdersPage.tsx#L299-L403)
- [AdminOrdersPage.tsx:756-791](file://frontend/src/pages/AdminOrdersPage.tsx#L756-L791)

**Section sources**
- [AdminOrdersPage.tsx:299-403](file://frontend/src/pages/AdminOrdersPage.tsx#L299-L403)
- [AdminOrdersPage.tsx:458-480](file://frontend/src/pages/AdminOrdersPage.tsx#L458-L480)
- [AdminOrdersPage.tsx:756-791](file://frontend/src/pages/AdminOrdersPage.tsx#L756-L791)

### Admin Order Detail Page

The admin order detail page handles most administrative actions. It includes:

- Order query.
- Generic action mutation.
- Catalogue quantity mutation.
- Internal notes mutation.
- Delete mutation.
- Confirmation dialog for destructive actions.
- Role-aware action filtering.

#### Available Actions

Actions depend on the current order status. For example, `pending_review` can approve, reject, request revision, or complete in-house for catalogue orders. Destructive actions like reject and cancel are separated visually and confirmed explicitly.

#### Role-Based Access Control

The detail page filters actions based on `user.is_shop_admin`. Approvers can manage the print queue but cannot cancel orders, record payments, or complete catalogue jobs in-house. Shop administrators see the full action set plus delete.

#### Optimistic Updates

Mutations do not use stale optimistic values. Instead, they immediately update the single order query with the returned server data and invalidate the orders list. This keeps the detail view accurate while ensuring the list reflects the latest server state.

```mermaid
sequenceDiagram
participant Admin as "Shop Administrator"
participant Detail as "AdminOrderDetailPage"
participant ActionMutation as "actionMutation"
participant Api as "API Client"
participant Backend as "Admin Order Actions Endpoint"
Admin->>Detail : Click action
Detail->>Detail : Validate note and context
Detail->>ActionMutation : mutate({ action, extra })
ActionMutation->>Api : POST /admin/orders/{id}/actions/{action}/
Api->>Backend : Request with CSRF and credentials
Backend-->>Api : Updated order
Api-->>ActionMutation : Resolved order
ActionMutation->>Detail : onSuccess
Detail->>Detail : Show toast
Detail->>Detail : Set single order cache
Detail->>Detail : Invalidate admin-orders cache
```

**Diagram sources**
- [AdminOrderDetailPage.tsx:162-188](file://frontend/src/pages/AdminOrderDetailPage.tsx#L162-L188)
- [AdminOrderDetailPage.tsx:262-271](file://frontend/src/pages/AdminOrderDetailPage.tsx#L262-L271)
- [AdminOrderDetailPage.tsx:770-800](file://frontend/src/pages/AdminOrderDetailPage.tsx#L770-L800)

**Section sources**
- [AdminOrderDetailPage.tsx:43-110](file://frontend/src/pages/AdminOrderDetailPage.tsx#L43-L110)
- [AdminOrderDetailPage.tsx:162-234](file://frontend/src/pages/AdminOrderDetailPage.tsx#L162-L234)
- [AdminOrderDetailPage.tsx:262-271](file://frontend/src/pages/AdminOrderDetailPage.tsx#L262-L271)
- [AdminOrderDetailPage.tsx:770-800](file://frontend/src/pages/AdminOrderDetailPage.tsx#L770-L800)

### File Review Mutations

Per-file operations such as replacing a layout or updating orientation also use `useMutation`. They show success toasts, invalidate the single order query, and invalidate the orders list.

This consistency means every administrative write follows the same UX contract:

- Pending state disables the triggering control.
- Success shows a clear toast.
- Failure shows a normalized error.
- Related caches are invalidated so lists and details stay consistent.

**Section sources**
- [FileReviewCard.tsx:66-96](file://frontend/src/components/FileReviewCard.tsx#L66-L96)

### API Client and Error Recovery

The shared API client centralizes authentication, CSRF handling, token refresh, and error normalization.

Important responsibilities include:

- Attaching Bearer tokens when present.
- Adding CSRF tokens to non-safe requests.
- Refreshing expired access tokens once.
- Dispatching a session-expired event when refresh fails.
- Normalizing DRF validation errors, network errors, and generic failures into user-friendly strings.

```mermaid
flowchart TD
Request["Outgoing Request"] --> TokenCheck{"Has access token?"}
TokenCheck --> |Yes| AttachToken["Attach Authorization header"]
TokenCheck --> |No| SkipToken["Skip token attachment"]
AttachToken --> CsrfCheck{"Non-safe method?"}
SkipToken --> CsrfCheck
CsrfCheck --> |Yes| AddCsrf["Add X-CSRFToken"]
CsrfCheck --> |No| SendRequest["Send request"]
AddCsrf --> SendRequest
SendRequest --> Response{"Response status"}
Response --> |2xx| Success["Return response"]
Response --> |401| TryRefresh["Try refreshAccessToken"]
TryRefresh --> RefreshSuccess{"Refresh succeeded?"}
RetryRequest["Retry original request"]
RefreshSuccess --> |Yes| RetryRequest
RefreshSuccess --> |No| ExpireSession["Clear token and notify session expired"]
Response --> |Other| NormalizeError["Normalize error message"]
```

**Diagram sources**
- [api.ts:138-150](file://frontend/src/lib/api.ts#L138-L150)
- [api.ts:156-179](file://frontend/src/lib/api.ts#L156-L179)
- [api.ts:196-237](file://frontend/src/lib/api.ts#L196-L237)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)

**Section sources**
- [api.ts:138-150](file://frontend/src/lib/api.ts#L138-L150)
- [api.ts:156-179](file://frontend/src/lib/api.ts#L156-L179)
- [api.ts:196-237](file://frontend/src/lib/api.ts#L196-L237)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)

### Role-Based Access Control

Role-based access control is enforced on both the backend and the frontend.

On the backend:

- The user model defines shop administrator and approver roles.
- Staff flags are derived from role.
- The serialized user object includes `is_shop_admin`, `is_approver`, and `can_review_orders`.
- Views and services check `is_shop_admin` for sensitive operations such as cancellation, recording payments, and deleting orders.

On the frontend:

- The auth hook provides the current user.
- Pages filter visible actions based on `user.is_shop_admin`.
- Buttons are conditionally rendered or disabled.

```mermaid
classDiagram
class User {
+role
+is_staff
+is_superuser
+is_shop_admin()
+can_review_orders()
}
class MeSerializer {
+is_shop_admin
+is_approver
+can_review_orders
}
class AdminOrdersPage {
+user
+isShopAdmin
}
class AdminOrderDetailPage {
+user
+visibleActions
}
User --> MeSerializer : "serialized"
AdminOrdersPage --> User : "reads"
AdminOrderDetailPage --> User : "reads"
```

**Diagram sources**
- [models.py:48-53](file://backend/apps/accounts/models.py#L48-L53)
- [models.py:55-75](file://backend/apps/accounts/models.py#L55-L75)
- [serializers.py:91-97](file://backend/apps/accounts/serializers.py#L91-L97)
- [AdminOrdersPage.tsx:301-301](file://frontend/src/pages/AdminOrdersPage.tsx#L301-L301)
- [AdminOrderDetailPage.tsx:262-271](file://frontend/src/pages/AdminOrderDetailPage.tsx#L262-L271)

**Section sources**
- [models.py:48-53](file://backend/apps/accounts/models.py#L48-L53)
- [models.py:55-75](file://backend/apps/accounts/models.py#L55-L75)
- [serializers.py:91-97](file://backend/apps/accounts/serializers.py#L91-L97)
- [AdminOrdersPage.tsx:301-301](file://frontend/src/pages/AdminOrdersPage.tsx#L301-L301)
- [AdminOrderDetailPage.tsx:262-271](file://frontend/src/pages/AdminOrderDetailPage.tsx#L262-L271)

## Dependency Analysis

The following diagram shows how the key components depend on each other and on shared infrastructure.

```mermaid
graph TB
AdminOrders["AdminOrdersPage.tsx"] --> ApiClient["lib/api.ts"]
AdminDetail["AdminOrderDetailPage.tsx"] --> ApiClient
FileReview["FileReviewCard.tsx"] --> ApiClient
AdminOrders --> ReactQuery["@tanstack/react-query"]
AdminDetail --> ReactQuery
FileReview --> ReactQuery
AdminOrders --> Sonner["sonner toast"]
AdminDetail --> Sonner
FileReview --> Sonner
AdminOrders --> AuthHook["components/auth useAuth"]
AdminDetail --> AuthHook
ApiClient --> Axios["axios"]
ApiClient --> SessionEvents["session expired events"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:1-42](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L42)
- [AdminOrderDetailPage.tsx:1-41](file://frontend/src/pages/AdminOrderDetailPage.tsx#L1-L41)
- [FileReviewCard.tsx:1-96](file://frontend/src/components/FileReviewCard.tsx#L1-L96)
- [api.ts:1-12](file://frontend/src/lib/api.ts#L1-L12)

**Section sources**
- [AdminOrdersPage.tsx:1-42](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L42)
- [AdminOrderDetailPage.tsx:1-41](file://frontend/src/pages/AdminOrderDetailPage.tsx#L1-L41)
- [FileReviewCard.tsx:1-96](file://frontend/src/components/FileReviewCard.tsx#L1-L96)
- [api.ts:1-12](file://frontend/src/lib/api.ts#L1-L12)

## Performance Considerations

The implementation already includes several performance-conscious patterns:

- **Debounced search**: typing does not trigger a request per keystroke.
- **Placeholder data**: `keepPreviousData` avoids flashing empty content while filters load.
- **Pagination**: the orders list loads 25 items per page.
- **Targeted cache invalidation**: mutations invalidate only the affected query keys.
- **Single-order optimistic update**: the detail view updates immediately instead of waiting for a full list refetch.
- **Pending states**: buttons disable themselves during mutations to prevent duplicate requests.

Recommended additional considerations:

- Avoid unnecessary re-renders by keeping mutation callbacks stable.
- Keep toast messages short so they do not block important UI.
- Prefer targeted invalidation over global cache resets.
- Monitor long-running printer sync operations and consider progress feedback if the backend supports it.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Common Issues

| Symptom | Likely Cause | Recommended Fix |
|---|---|---|
| Sync printers does nothing | Network failure or backend unavailable | Check connection and retry; verify the admin print jobs endpoint is reachable |
| Complete In-House button is disabled | Missing shop-prepared layout or wrong status | Open the order, upload the prepared layout, and confirm the order is still pending review |
| Error toast shows a generic message | Unknown error shape | Inspect the axios error and ensure the backend returns a DRF-compatible error body |
| Session expires mid-operation | Access token expired and refresh failed | Clear browser state, sign in again, and retry the action |
| List shows stale data after mutation | Cache not invalidated | Ensure the mutation invalidates `admin-orders` and updates the single order cache |

### Error Handling Patterns

The API client normalizes errors before showing them to users. It prefers:

- A DRF `detail` string.
- The first field error array item.
- A network error message.
- A generic fallback message.

Pages complement this with retry buttons, empty states, and loading skeletons.

**Section sources**
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)
- [AsyncBoundary.tsx:81-100](file://frontend/src/components/AsyncBoundary.tsx#L81-L100)
- [AdminOrdersPage.tsx:620-657](file://frontend/src/pages/AdminOrdersPage.tsx#L620-L657)

## Conclusion

The bulk operations and administrative actions in the order management interface follow a consistent, predictable pattern. Mutations drive server changes, toast notifications communicate outcomes, and React Query caches keep the list and detail views synchronized. Role-based access control ensures that only shop administrators can perform sensitive actions such as cancelling orders, recording payments, completing catalogue jobs in-house, and deleting orders. Confirmation dialogs protect destructive workflows, while targeted cache invalidation and single-order updates provide fast, reliable feedback.

For future improvements, consider adding explicit progress indicators for long-running printer syncs, expanding retry options for failed mutations, and documenting backend permission checks alongside the frontend visibility rules.

[No sources needed since this section summarizes without analyzing specific files]