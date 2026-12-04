# Pagination and Navigation

<cite>
**Referenced Files in This Document**
- [AdminOrdersPage.tsx](file://frontend/src/pages/AdminOrdersPage.tsx)
- [MyOrdersPage.tsx](file://frontend/src/pages/MyOrdersPage.tsx)
- [api.ts](file://frontend/src/lib/api.ts)
- [types.ts](file://frontend/src/lib/types.ts)
- [constants.ts](file://frontend/src/lib/constants.ts)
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
This document explains the pagination system used to efficiently display large order datasets. It covers page state management, previous and next navigation, the page counter, backend integration for paginated responses, the configured page size of 25 orders per page, total-page calculations, loading states during transitions, disabled button behavior at boundaries, smooth user experience patterns, error handling, and retry mechanisms.

## Project Structure
The pagination logic is implemented primarily in the admin orders page and the customer orders page. The shared HTTP client handles authentication, CSRF, token refresh, and error formatting. Types define the paginated response shape consumed by both pages.

```mermaid
graph TB
Admin["AdminOrdersPage.tsx"] --> API["api.ts"]
Customer["MyOrdersPage.tsx"] --> API
Admin --> Types["types.ts"]
Customer --> Types
Admin --> Constants["constants.ts"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)
- [MyOrdersPage.tsx:41-53](file://frontend/src/pages/MyOrdersPage.tsx#L41-L53)
- [api.ts:138-237](file://frontend/src/lib/api.ts#L138-L237)
- [types.ts:601-607](file://frontend/src/lib/types.ts#L601-L607)

**Section sources**
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)
- [MyOrdersPage.tsx:41-53](file://frontend/src/pages/MyOrdersPage.tsx#L41-L53)
- [api.ts:138-237](file://frontend/src/lib/api.ts#L138-L237)
- [types.ts:601-607](file://frontend/src/lib/types.ts#L601-L607)

## Core Components
- Page state: current page number, status tab, search input, and debounced search value.
- Query configuration: query key includes filters and page; placeholder data keeps the previous list visible while fetching.
- Backend request: builds URL parameters including `page` and `page_size`, then calls the orders endpoint.
- UI controls: Previous and Next buttons with disabled states based on `previous`/`next` links and ongoing fetches.
- Page counter: displays current page and computed total pages using `count` and a fixed page size of 25.
- Loading and error states: skeleton placeholders, refreshing opacity, error banners, and retry actions.

Key responsibilities:
- AdminOrdersPage manages the primary pagination flow for administrative order lists.
- MyOrdersPage demonstrates an alternative pattern where `page_size` is passed as an object parameter.
- api.ts centralizes HTTP concerns, including automatic CSRF, bearer tokens, and 401 refresh/retry.
- types.ts defines the `Paginated<T>` contract that both pages consume.

**Section sources**
- [AdminOrdersPage.tsx:304-318](file://frontend/src/pages/AdminOrdersPage.tsx#L304-L318)
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)
- [AdminOrdersPage.tsx:727-754](file://frontend/src/pages/AdminOrdersPage.tsx#L727-L754)
- [MyOrdersPage.tsx:41-53](file://frontend/src/pages/MyOrdersPage.tsx#L41-L53)
- [api.ts:138-237](file://frontend/src/lib/api.ts#L138-L237)
- [types.ts:601-607](file://frontend/src/lib/types.ts#L601-L607)

## Architecture Overview
The frontend uses React Query to manage server state. Each change to the query key triggers a new request. The backend returns a standard paginated envelope containing `count`, `next`, `previous`, and `results`. The UI computes total pages from `count` and the fixed page size.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "AdminOrdersPage"
participant Query as "React Query"
participant Client as "api.ts"
participant Server as "Backend Orders API"
User->>Page : Click "Next" or change filter
Page->>Query : Update query key (tab, search, page)
Query->>Client : GET /admin/orders?page=...&page_size=25
Client->>Server : HTTP request with auth + CSRF
Server-->>Client : Paginated response { count, next, previous, results }
Client-->>Query : Resolved data
Query->>Page : Provide isLoading/isFetching/isError/refetch
Page->>User : Render list, update buttons, show page counter
```

**Diagram sources**
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)
- [AdminOrdersPage.tsx:727-754](file://frontend/src/pages/AdminOrdersPage.tsx#L727-L754)
- [api.ts:138-237](file://frontend/src/lib/api.ts#L138-L237)
- [types.ts:601-607](file://frontend/src/lib/types.ts#L601-L607)

## Detailed Component Analysis

### Admin Orders Pagination Flow
The admin orders page implements the core pagination UX:
- State variables include `tab`, `searchInput`, `search`, and `page`.
- A debounced effect updates the effective search value after typing pauses.
- Changing tabs or search resets `page` to 1.
- The query key includes `["admin-orders", tab, search, page]`, ensuring cache isolation per filter/page combination.
- The query function builds a URLSearchParams with `status`, `search`, `page`, and `page_size=25`, then calls the orders endpoint.
- Placeholder data keeps the previous list visible while a new page loads, avoiding flash-of-empty-state.
- The footer renders Previous/Next buttons and a page counter showing `Page X of ceil(count / 25)`.
- Buttons are disabled when there is no `previous`/`next` link or when a fetch is in progress.
- Error handling shows a banner with a Retry button when a refresh fails but cached data exists; otherwise it shows a full error card with a Try again action.

```mermaid
flowchart TD
Start(["User interaction"]) --> ChangeState{"Change tab/search/page?"}
ChangeState --> |Yes| ResetPage["Reset page to 1"]
ResetPage --> BuildQuery["Build query key and params<br/>page, page_size=25, status, search"]
BuildQuery --> Fetch["Fetch via React Query"]
Fetch --> HasData{"Has cached data?"}
HasData --> |Yes| ShowPrevious["Show previous list while loading"]
HasData --> |No| ShowSkeleton["Show skeleton cards"]
Fetch --> Success{"Request success?"}
Success --> |Yes| RenderList["Render results"]
Success --> |No| HandleError{"Is there cached data?"}
HandleError --> |Yes| ShowRetryBanner["Show 'Couldn't refresh' banner with Retry"]
HandleError --> |No| ShowErrorCard["Show error card with Try again"]
RenderList --> UpdateUI["Update Previous/Next disabled state<br/>and page counter"]
UpdateUI --> End(["Stable UI"])
```

**Diagram sources**
- [AdminOrdersPage.tsx:311-318](file://frontend/src/pages/AdminOrdersPage.tsx#L311-L318)
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)
- [AdminOrdersPage.tsx:620-657](file://frontend/src/pages/AdminOrdersPage.tsx#L620-L657)
- [AdminOrdersPage.tsx:727-754](file://frontend/src/pages/AdminOrdersPage.tsx#L727-L754)

**Section sources**
- [AdminOrdersPage.tsx:311-318](file://frontend/src/pages/AdminOrdersPage.tsx#L311-L318)
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)
- [AdminOrdersPage.tsx:620-657](file://frontend/src/pages/AdminOrdersPage.tsx#L620-L657)
- [AdminOrdersPage.tsx:727-754](file://frontend/src/pages/AdminOrdersPage.tsx#L727-L754)

### Customer Orders Pagination Pattern
The customer orders page uses a similar approach but passes `page_size` as part of the request config object rather than building a query string manually. It also leverages `keepPreviousData` to avoid flashing empty content during transitions.

```mermaid
sequenceDiagram
participant Page as "MyOrdersPage"
participant Query as "React Query"
participant Client as "api.ts"
participant Server as "Backend Orders API"
Page->>Query : useQuery({ queryKey : ["my-orders", page], params : { page, page_size : PAGE_SIZE } })
Query->>Client : GET /orders/mine/?page=...&page_size=PAGE_SIZE
Client->>Server : HTTP request with auth + CSRF
Server-->>Client : Paginated response
Client-->>Query : Resolved data
Query->>Page : Provide data and loading/error flags
```

**Diagram sources**
- [MyOrdersPage.tsx:41-53](file://frontend/src/pages/MyOrdersPage.tsx#L41-L53)
- [api.ts:138-237](file://frontend/src/lib/api.ts#L138-L237)

**Section sources**
- [MyOrdersPage.tsx:41-53](file://frontend/src/pages/MyOrdersPage.tsx#L41-L53)

### Page Size Configuration and Total Pages Calculation
- Page size: Both pages use a fixed page size of 25 orders per page. The admin page sets `page_size=25` explicitly in the query string; the customer page passes `page_size` through the request config.
- Total pages: The UI calculates total pages as `Math.max(1, Math.ceil(count / 25))`, ensuring at least one page is shown even if the count is zero.

```mermaid
flowchart LR
Count["orders.count"] --> Divide["Divide by page size (25)"]
Divide --> Ceil["Ceiling division"]
Ceil --> Max["Ensure at least 1"]
Max --> Display["Display 'Page X of N'"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:368-373](file://frontend/src/pages/AdminOrdersPage.tsx#L368-L373)
- [AdminOrdersPage.tsx:741-743](file://frontend/src/pages/AdminOrdersPage.tsx#L741-L743)

**Section sources**
- [AdminOrdersPage.tsx:368-373](file://frontend/src/pages/AdminOrdersPage.tsx#L368-L373)
- [AdminOrdersPage.tsx:741-743](file://frontend/src/pages/AdminOrdersPage.tsx#L741-L743)

### Button States and Boundary Handling
- Previous button is disabled when `orders.previous` is falsy or when a fetch is in progress (`isFetching`).
- Next button is disabled when `orders.next` is falsy or when a fetch is in progress.
- Disabling during fetch prevents rapid double-navigation and ensures stable transitions.

```mermaid
stateDiagram-v2
[*] --> Idle
Idle --> Navigating : "Click Previous/Next"
Navigating --> Disabled : "isFetching = true"
Disabled --> Idle : "Request completes"
Idle --> Disabled : "Boundary reached (no previous/next)"
```

**Diagram sources**
- [AdminOrdersPage.tsx:733-751](file://frontend/src/pages/AdminOrdersPage.tsx#L733-L751)

**Section sources**
- [AdminOrdersPage.tsx:733-751](file://frontend/src/pages/AdminOrdersPage.tsx#L733-L751)

### Loading States and Smooth Transitions
- Initial load shows skeleton cards for each row.
- While a background refresh occurs, the list fades slightly to indicate activity without replacing content.
- `placeholderData: keepPreviousData` ensures the previous page remains visible until the new data arrives, preventing layout jumps.

```mermaid
flowchart TD
LoadStart["Start load"] --> Skeleton["Show skeleton rows"]
Skeleton --> Fetching{"Background fetch"}
Fetching --> Faded["Fade existing list"]
Faded --> DataReady{"Data received?"}
DataReady --> |Yes| Replace["Replace with new results"]
DataReady --> |No| KeepOld["Keep old results"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:361-362](file://frontend/src/pages/AdminOrdersPage.tsx#L361-L362)
- [AdminOrdersPage.tsx:637-642](file://frontend/src/pages/AdminOrdersPage.tsx#L637-L642)
- [AdminOrdersPage.tsx:658-663](file://frontend/src/pages/AdminOrdersPage.tsx#L658-L663)

**Section sources**
- [AdminOrdersPage.tsx:361-362](file://frontend/src/pages/AdminOrdersPage.tsx#L361-L362)
- [AdminOrdersPage.tsx:637-642](file://frontend/src/pages/AdminOrdersPage.tsx#L637-L642)
- [AdminOrdersPage.tsx:658-663](file://frontend/src/pages/AdminOrdersPage.tsx#L658-L663)

### Error Handling and Retry Mechanisms
- If a refresh fails but cached data exists, a banner appears with a Retry button that calls `refetch()`.
- If there is no cached data and the initial load fails, a full error card is shown with a Try again button.
- The HTTP client automatically retries once on 401 by refreshing the access token and reissuing the request. Network errors surface a friendly message.

```mermaid
flowchart TD
Request["API request"] --> Status{"Response status"}
Status --> |2xx| Success["Resolve data"]
Status --> |401| Refresh["Refresh access token"]
Refresh --> Retry["Retry original request once"]
Retry --> Success
Status --> |Other| Reject["Reject with AxiosError"]
Reject --> Message["Format user-friendly error"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:620-657](file://frontend/src/pages/AdminOrdersPage.tsx#L620-L657)
- [api.ts:209-237](file://frontend/src/lib/api.ts#L209-L237)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)

**Section sources**
- [AdminOrdersPage.tsx:620-657](file://frontend/src/pages/AdminOrdersPage.tsx#L620-L657)
- [api.ts:209-237](file://frontend/src/lib/api.ts#L209-L237)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)

### Page Selector Component Note
The `PageSelector` component is not related to list pagination; it allows selecting specific document pages for printing. It parses and formats page ranges, validates input, and provides selection helpers. Its validation and formatting utilities live in the constants module.

```mermaid
classDiagram
class PageSelector {
+number pageCount
+number[] selected
+onSave(pages)
+boolean saving
+boolean disabled
+string disabledReason
}
class Constants {
+parsePageRange(input, maxPage)
+formatPageRange(pages)
}
PageSelector --> Constants : "uses parsing/formatting"
```

**Diagram sources**
- [PageSelector.tsx:1-157](file://frontend/src/components/PageSelector.tsx#L1-L157)
- [constants.ts:284-305](file://frontend/src/lib/constants.ts#L284-L305)

**Section sources**
- [PageSelector.tsx:1-157](file://frontend/src/components/PageSelector.tsx#L1-L157)
- [constants.ts:284-305](file://frontend/src/lib/constants.ts#L284-L305)

## Dependency Analysis
- AdminOrdersPage depends on:
  - React Query for caching, placeholder data, and refetch.
  - api.ts for authenticated requests and error formatting.
  - types.ts for the `Paginated<T>` structure.
  - constants.ts indirectly via other components, though pagination itself does not rely on page-range helpers.
- MyOrdersPage depends on:
  - React Query and api.ts similarly.
  - types.ts for list item shapes.
- api.ts depends on:
  - axios for HTTP transport.
  - Environment variable for base URL.
  - Cookie/header reading for CSRF.
  - Token storage and refresh logic.

```mermaid
graph LR
AdminOrdersPage --> "@tanstack/react-query"
AdminOrdersPage --> api_ts
AdminOrdersPage --> types_ts
MyOrdersPage --> "@tanstack/react-query"
MyOrdersPage --> api_ts
api_ts --> axios
api_ts --> env
api_ts --> cookie_header
api_ts --> token_refresh
```

**Diagram sources**
- [AdminOrdersPage.tsx:1-7](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L7)
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)
- [MyOrdersPage.tsx:41-53](file://frontend/src/pages/MyOrdersPage.tsx#L41-L53)
- [api.ts:1-14](file://frontend/src/lib/api.ts#L1-L14)
- [api.ts:138-237](file://frontend/src/lib/api.ts#L138-L237)
- [types.ts:601-607](file://frontend/src/lib/types.ts#L601-L607)

**Section sources**
- [AdminOrdersPage.tsx:1-7](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L7)
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)
- [MyOrdersPage.tsx:41-53](file://frontend/src/pages/MyOrdersPage.tsx#L41-L53)
- [api.ts:1-14](file://frontend/src/lib/api.ts#L1-L14)
- [api.ts:138-237](file://frontend/src/lib/api.ts#L138-L237)
- [types.ts:601-607](file://frontend/src/lib/types.ts#L601-L607)

## Performance Considerations
- Fixed page size of 25 balances memory usage and network payload for large order datasets.
- Debounced search reduces unnecessary requests during typing.
- `keepPreviousData` avoids re-renders caused by empty intermediate states.
- Disabling buttons during fetch prevents redundant requests and race conditions.
- Skeleton loaders provide perceived performance improvements during first load.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Stuck on a page: Ensure the query key includes all filters and the current page. Verify that `page` updates correctly and that `page_size` is set to 25.
- Buttons not enabling: Check that `orders.previous` and `orders.next` are present in the response and that `isFetching` is false.
- Empty list after filter change: Confirm that `placeholderData: keepPreviousData` is enabled so the previous list persists while loading.
- Network errors: Use the Retry/Try again actions. Inspect the formatted error message produced by the API helper.
- Authentication issues: The client automatically refreshes the access token on 401 and retries once; if it still fails, session expiry is signaled.

**Section sources**
- [AdminOrdersPage.tsx:620-657](file://frontend/src/pages/AdminOrdersPage.tsx#L620-L657)
- [api.ts:209-237](file://frontend/src/lib/api.ts#L209-L237)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)

## Conclusion
The pagination system combines clear page state management, robust query configuration, and thoughtful UI feedback to deliver a smooth experience over large order datasets. With a fixed page size of 25, precise total-page calculation, boundary-aware buttons, and resilient error handling with retry, users can navigate confidently across many pages while maintaining visibility and responsiveness.

[No sources needed since this section summarizes without analyzing specific files]