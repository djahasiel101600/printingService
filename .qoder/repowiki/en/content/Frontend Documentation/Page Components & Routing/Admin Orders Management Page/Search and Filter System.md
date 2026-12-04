# Search and Filter System

<cite>
**Referenced Files in This Document**
- [AdminOrdersPage.tsx](file://frontend/src/pages/AdminOrdersPage.tsx)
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
This document explains the search and filtering system used by staff to locate specific orders efficiently. It covers:
- Debounced search input with keyboard shortcuts (press “/” to focus)
- Real-time search behavior and result highlighting through server-side filtering
- Status filter tabs with horizontal scrolling, active state management, and needs-action indicators for pending review, revision requested, and print cancelled statuses
- Filter combination logic, URL parameter handling, and query optimization
- Clear filters functionality, active filter display with individual removal options
- Performance considerations for large datasets

The implementation is centered on a single page component that composes UI controls, local state, and a paginated API query.

## Project Structure
The search and filter feature lives in the admin orders page. The relevant file contains:
- State for search text, debounced search term, selected status tab, and pagination
- Keyboard shortcut handler for focusing the search field
- Horizontal scrollable status tabs with active state and needs-action dots
- A sticky filter bar containing the search input, tabs, and active filter chips
- A React Query hook that builds URL parameters from the current filters and page

```mermaid
graph TB
A["AdminOrdersPage.tsx"] --> B["Search Input<br/>Debounced Term"]
A --> C["Status Tabs<br/>Horizontal Scroll + Active State"]
A --> D["Active Filters<br/>Chips + Remove Buttons"]
A --> E["React Query Hook<br/>URL Params + Pagination"]
E --> F["Backend Orders API"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:300-375](file://frontend/src/pages/AdminOrdersPage.tsx#L300-L375)
- [AdminOrdersPage.tsx:484-618](file://frontend/src/pages/AdminOrdersPage.tsx#L484-L618)

**Section sources**
- [AdminOrdersPage.tsx:1-795](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L795)

## Core Components
- Debounced search input: Captures user keystrokes into a local value and updates a debounced search term after a short delay. This prevents a network request per keystroke.
- Keyboard shortcut: Pressing “/” focuses the search input when not already inside an editable element.
- Status filter tabs: A horizontally scrollable pill list where each tab corresponds to a status. The active tab is visually highlighted and scrolled into view. Needs-action tabs show a small dot indicator.
- Active filter chips: When filters are active, chips display the current status and search term with individual remove buttons and a clear-all option.
- Query composition: The selected status, debounced search term, and page number are combined into URL parameters sent to the backend. Results are paginated at 25 items per page.

Key behaviors:
- Typing in the search box updates the UI immediately but only triggers a query after the debounce window elapses.
- Changing tabs or the search term resets pagination to page 1.
- The header shows the total count, active label, matching search term, and a spinner while refreshing or typing.

**Section sources**
- [AdminOrdersPage.tsx:300-375](file://frontend/src/pages/AdminOrdersPage.tsx#L300-L375)
- [AdminOrdersPage.tsx:484-618](file://frontend/src/pages/AdminOrdersPage.tsx#L484-L618)
- [AdminOrdersPage.tsx:405-416](file://frontend/src/pages/AdminOrdersPage.tsx#L405-L416)

## Architecture Overview
The page orchestrates user interactions and data fetching as follows:
- User types in the search input → local state updates immediately
- After debounce, the search term changes → page resets to 1 and the query key changes
- React Query fetches orders with status, search, and page parameters
- The results are rendered as cards; pagination controls update the page number and refetch

```mermaid
sequenceDiagram
participant U as "User"
participant P as "AdminOrdersPage"
participant Q as "React Query"
participant S as "Backend Orders API"
U->>P : Type in search input
P->>P : Update local searchInput
Note over P : Debounce 350ms
P->>Q : setSearch(debouncedTerm), setPage(1)
Q->>S : GET /admin/orders?status&search&page=1&page_size=25
S-->>Q : Paginated results
Q-->>P : Data available
P->>P : Render order cards
```

**Diagram sources**
- [AdminOrdersPage.tsx:310-318](file://frontend/src/pages/AdminOrdersPage.tsx#L310-L318)
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)

## Detailed Component Analysis

### Debounced Search Input and Keyboard Shortcuts
- Local input state holds the raw typed value for instant feedback.
- A timeout-based debounce updates the canonical search term after 350 milliseconds.
- Pressing “/” anywhere (except inside inputs, textareas, or contenteditable elements) focuses the search input.
- Escape clears the input when it has content.

```mermaid
flowchart TD
Start(["User types"]) --> Local["Update local searchInput"]
Local --> Debounce{"Debounce timer"}
Debounce --> |350ms| SetTerm["Set debounced search term"]
SetTerm --> ResetPage["Reset page to 1"]
ResetPage --> Query["Trigger query with new params"]
Query --> End(["Render updated results"])
```

**Diagram sources**
- [AdminOrdersPage.tsx:310-318](file://frontend/src/pages/AdminOrdersPage.tsx#L310-L318)
- [AdminOrdersPage.tsx:316-318](file://frontend/src/pages/AdminOrdersPage.tsx#L316-L318)
- [AdminOrdersPage.tsx:320-337](file://frontend/src/pages/AdminOrdersPage.tsx#L320-L337)
- [AdminOrdersPage.tsx:499-504](file://frontend/src/pages/AdminOrdersPage.tsx#L499-L504)

**Section sources**
- [AdminOrdersPage.tsx:310-337](file://frontend/src/pages/AdminOrdersPage.tsx#L310-L337)
- [AdminOrdersPage.tsx:491-528](file://frontend/src/pages/AdminOrdersPage.tsx#L491-L528)

### Status Filter Tabs with Horizontal Scrolling and Active State
- Status options include All and several operational states.
- Tabs render as pills in a horizontally scrollable container with masked edges on smaller screens.
- The active tab receives a distinct visual style and is automatically scrolled into view when changed.
- Needs-action tabs (pending review, revision requested, print cancelled) show a small amber dot and an accessible label.

```mermaid
flowchart TD
SelectTab["User selects status tab"] --> UpdateState["setTab(value)"]
UpdateState --> ScrollIntoView["Scroll active tab into view"]
ScrollIntoView --> ResetPage["Reset page to 1"]
ResetPage --> Query["Refetch with status param"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:44-56](file://frontend/src/pages/AdminOrdersPage.tsx#L44-L56)
- [AdminOrdersPage.tsx:58-63](file://frontend/src/pages/AdminOrdersPage.tsx#L58-L63)
- [AdminOrdersPage.tsx:339-351](file://frontend/src/pages/AdminOrdersPage.tsx#L339-L351)
- [AdminOrdersPage.tsx:531-566](file://frontend/src/pages/AdminOrdersPage.tsx#L531-L566)

**Section sources**
- [AdminOrdersPage.tsx:44-63](file://frontend/src/pages/AdminOrdersPage.tsx#L44-L63)
- [AdminOrdersPage.tsx:339-351](file://frontend/src/pages/AdminOrdersPage.tsx#L339-L351)
- [AdminOrdersPage.tsx:531-566](file://frontend/src/pages/AdminOrdersPage.tsx#L531-L566)

### Filter Combination Logic and URL Parameter Handling
- The query composes a URLSearchParams object:
  - status is included when a tab is selected
  - search is included when the debounced term is non-empty
  - page and page_size are always included
- The resulting query string is appended to the orders endpoint.
- Placeholder data keeps the previous list visible while a new query loads, avoiding flicker.

```mermaid
flowchart TD
Inputs["tab, search, page"] --> BuildParams["Build URLSearchParams"]
BuildParams --> AppendQS["Append ?query to endpoint"]
AppendQS --> Fetch["GET /admin/orders"]
Fetch --> Render["Render results"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)

**Section sources**
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)

### Clear Filters and Active Filter Display
- Active filters are shown as chips:
  - Status chip includes a remove button to reset the tab
  - Search chip includes a remove button to clear both local and debounced search values
  - A “Clear all” link removes both filters together
- The header displays the active label and matching search term, along with a spinner while refreshing or typing.

```mermaid
flowchart TD
HasFilters{"Any filters active?"} --> |Yes| ShowChips["Show status and/or search chips"]
ShowChips --> RemoveOne["Remove individual filter"]
RemoveOne --> UpdateState["Update state and refetch"]
ShowChips --> ClearAll["Clear all filters"]
ClearAll --> UpdateState
HasFilters --> |No| HideChips["Hide filter chips"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:405-416](file://frontend/src/pages/AdminOrdersPage.tsx#L405-L416)
- [AdminOrdersPage.tsx:568-618](file://frontend/src/pages/AdminOrdersPage.tsx#L568-L618)

**Section sources**
- [AdminOrdersPage.tsx:405-416](file://frontend/src/pages/AdminOrdersPage.tsx#L405-L416)
- [AdminOrdersPage.tsx:568-618](file://frontend/src/pages/AdminOrdersPage.tsx#L568-L618)

### Search Result Highlighting
- The search term is displayed in the header and empty-state messaging to confirm what matched.
- Actual text highlighting within order cards is performed server-side by the orders API based on the search parameter. The frontend passes the search term and renders the returned results accordingly.

[No sources needed since this section describes frontend behavior without additional code beyond the referenced file]

## Dependency Analysis
- The page depends on:
  - React hooks for state and effects
  - React Query for caching, placeholder data, and background refetching
  - UI primitives for input, tabs, and buttons
  - Authentication context for role-based actions
  - An API client for requests and error formatting

```mermaid
graph LR
Page["AdminOrdersPage.tsx"] --> Hooks["useState/useEffect/useQuery/useMutation"]
Page --> UI["Input/Tabs/Button/Card components"]
Page --> Auth["useAuth()"]
Page --> API["api.get/api.post"]
Page --> Utils["cn utility"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:1-42](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L42)
- [AdminOrdersPage.tsx:300-375](file://frontend/src/pages/AdminOrdersPage.tsx#L300-L375)

**Section sources**
- [AdminOrdersPage.tsx:1-42](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L42)
- [AdminOrdersPage.tsx:300-375](file://frontend/src/pages/AdminOrdersPage.tsx#L300-L375)

## Performance Considerations
- Debouncing reduces unnecessary network calls during rapid typing.
- Placeholder data preserves the last successful response while loading new data, preventing layout shifts.
- Pagination limits the payload to 25 items per page, improving initial load and rendering performance.
- Sticky filter bar keeps controls accessible without re-rendering the entire list.
- Spinner indicators reflect refresh and typing states to avoid perceived lag.

Recommendations for very large datasets:
- Keep page_size reasonable (currently 25) and rely on server-side filtering and indexing.
- Avoid heavy client-side computations; keep filtering on the backend.
- Use skeleton loaders for predictable perceived performance.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- If no results appear:
  - Verify the search term is non-empty and the status tab selection is correct.
  - Check the header’s active label and matching search text.
  - Use the individual remove buttons or “Clear all” to reset filters.
- If the list does not refresh:
  - Observe the spinner in the header while typing or refreshing.
  - Use the retry control if a refresh failed but previous results remain cached.
- Keyboard shortcut issues:
  - Ensure you are not focused inside an input, textarea, or contenteditable element when pressing “/”.
  - Confirm the browser is not intercepting the key due to extensions or OS-level shortcuts.

**Section sources**
- [AdminOrdersPage.tsx:320-337](file://frontend/src/pages/AdminOrdersPage.tsx#L320-L337)
- [AdminOrdersPage.tsx:422-456](file://frontend/src/pages/AdminOrdersPage.tsx#L422-L456)
- [AdminOrdersPage.tsx:620-634](file://frontend/src/pages/AdminOrdersPage.tsx#L620-L634)

## Conclusion
The search and filter system combines a responsive debounced search input, accessible keyboard shortcuts, horizontal status tabs with active state and needs-action indicators, and robust URL parameter composition. It delivers fast, predictable interactions through placeholder data, pagination, and clear filter management. For large datasets, server-side filtering and pagination ensure efficient performance, while the UI communicates state clearly through headers, spinners, and actionable chips.