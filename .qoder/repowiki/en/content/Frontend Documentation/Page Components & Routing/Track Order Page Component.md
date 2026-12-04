# Track Order Page Component

<cite>
**Referenced Files in This Document**
- [TrackOrderPage.tsx](file://frontend/src/pages/TrackOrderPage.tsx)
- [OrderStatusBanner.tsx](file://frontend/src/components/OrderStatusBanner.tsx)
- [StatusBadge.tsx](file://frontend/src/components/StatusBadge.tsx)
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
The Track Order Page component allows customers to look up an order by tracking ID and contact information, view the current status with a visual timeline, and navigate to the full order details page. It integrates with the orders API for secure lookup, displays status history, and uses shared components for consistent status messaging and badges. The design is mobile-friendly and focuses on clarity over color alone.

## Project Structure
The track order feature lives in the frontend application:
- Page entry point: `frontend/src/pages/TrackOrderPage.tsx`
- Shared UI components: `frontend/src/components/OrderStatusBanner.tsx`, `frontend/src/components/StatusBadge.tsx`
- API client and utilities: `frontend/src/lib/api.ts`
- Data models and constants: `frontend/src/lib/types.ts`, `frontend/src/lib/constants.ts`

```mermaid
graph TB
A["TrackOrderPage.tsx"] --> B["api.ts"]
A --> C["OrderStatusBanner.tsx"]
A --> D["StatusBadge.tsx"]
C --> E["constants.ts"]
D --> E
A --> F["types.ts"]
```

**Diagram sources**
- [TrackOrderPage.tsx:1-175](file://frontend/src/pages/TrackOrderPage.tsx#L1-L175)
- [OrderStatusBanner.tsx:1-234](file://frontend/src/components/OrderStatusBanner.tsx#L1-L234)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:554-570](file://frontend/src/lib/types.ts#L554-L570)
- [constants.ts:39-199](file://frontend/src/lib/constants.ts#L39-L199)

**Section sources**
- [TrackOrderPage.tsx:1-175](file://frontend/src/pages/TrackOrderPage.tsx#L1-L175)
- [OrderStatusBanner.tsx:1-234](file://frontend/src/components/OrderStatusBanner.tsx#L1-L234)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:554-570](file://frontend/src/lib/types.ts#L554-L570)
- [constants.ts:39-199](file://frontend/src/lib/constants.ts#L39-L199)

## Core Components
- TrackOrderPage: Renders the search form, handles submission, shows results, and navigates to order details.
- OrderStatusBanner: Displays human-friendly status messaging and a visual stepper of order phases.
- StatusBadge: Renders compact status labels with tone-aware styling.
- api: Centralized HTTP client with CSRF handling, token refresh, and error message normalization.
- types: TypeScript definitions for the track result and related data.
- constants: Single source of truth for status labels, tones, and phase ordering.

Key responsibilities:
- Form validation and submission flow
- Secure API call with CSRF and optional access token
- Error presentation via toast and inline alert
- Visual timeline using ORDER_PHASES
- Guest order persistence for navigation

**Section sources**
- [TrackOrderPage.tsx:17-175](file://frontend/src/pages/TrackOrderPage.tsx#L17-L175)
- [OrderStatusBanner.tsx:55-205](file://frontend/src/components/OrderStatusBanner.tsx#L55-L205)
- [StatusBadge.tsx:9-32](file://frontend/src/components/StatusBadge.tsx#L9-L32)
- [api.ts:114-252](file://frontend/src/lib/api.ts#L114-L252)
- [types.ts:554-570](file://frontend/src/lib/types.ts#L554-L570)
- [constants.ts:39-199](file://frontend/src/lib/constants.ts#L39-L199)

## Architecture Overview
The track order flow is a simple request/response interaction with clear separation between UI, data models, and API integration.

```mermaid
sequenceDiagram
participant User as "Customer"
participant Page as "TrackOrderPage.tsx"
participant API as "api.ts"
participant Backend as "Orders API"
User->>Page : Enter Tracking ID + Contact
Page->>API : POST /orders/track/ {tracking_id, contact}
API->>Backend : Request with CSRF header
Backend-->>API : TrackResult or error
API-->>Page : Data or normalized error
Page->>Page : Render banner, stepper, history
Page->>User : Show status and next actions
```

**Diagram sources**
- [TrackOrderPage.tsx:25-45](file://frontend/src/pages/TrackOrderPage.tsx#L25-L45)
- [api.ts:138-150](file://frontend/src/lib/api.ts#L138-L150)
- [api.ts:209-237](file://frontend/src/lib/api.ts#L209-L237)
- [types.ts:554-570](file://frontend/src/lib/types.ts#L554-L570)

## Detailed Component Analysis

### TrackOrderPage
Responsibilities:
- Collects tracking ID and contact input
- Submits to `/orders/track/`
- Displays status banner, summary, files list, and status history
- Persists guest order reference and navigates to order details

Data model used:
- TrackResult from types.ts includes id, tracking_id, status, client_name, totals, files, history, created_at

Error handling:
- Uses apiErrorMessage to normalize server errors
- Shows toast and inline alert for failed lookups

Navigation:
- saveGuestOrder persists minimal order metadata for guest sessions
- Navigates to `/orders/:id`

Responsive design:
- Uses Tailwind utility classes for spacing, layout, and typography
- Mobile-first card layout with responsive grid for summary fields

```mermaid
flowchart TD
Start(["onTrack submitted"]) --> Validate["Trim inputs<br/>Set loading=true"]
Validate --> CallAPI["POST /orders/track/<br/>with CSRF"]
CallAPI --> Success{"Response OK?"}
Success --> |Yes| SetResult["Set result = TrackResult"]
Success --> |No| HandleError["setError + toast.error(apiErrorMessage)"]
SetResult --> Render["Render banner, summary, files, history"]
HandleError --> End(["loading=false"])
Render --> End
```

**Diagram sources**
- [TrackOrderPage.tsx:25-45](file://frontend/src/pages/TrackOrderPage.tsx#L25-L45)
- [TrackOrderPage.tsx:101-171](file://frontend/src/pages/TrackOrderPage.tsx#L101-L171)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)

**Section sources**
- [TrackOrderPage.tsx:17-175](file://frontend/src/pages/TrackOrderPage.tsx#L17-L175)
- [types.ts:554-570](file://frontend/src/lib/types.ts#L554-L570)

### OrderStatusBanner and Stepper
Responsibilities:
- Provides customer-friendly status messaging based on STATUS_META
- Renders a visual stepper showing order phases (Placed, Review, Printing, Ready, Done)
- Supports optional staff note display and tracking ID visibility

Design principles:
- Tone-driven visuals (neutral, info, progress, attention, success, danger)
- Accessibility: aria-labels, sr-only text, role attributes
- Graceful degradation for unknown statuses

```mermaid
classDiagram
class OrderStatusBanner {
+status : string
+trackingId? : string
+note? : string | null
+className? : string
}
class OrderStepper {
+status : string
+className? : string
}
class StatusMeta {
+customerLabel : string
+customerHelp : string
+staffLabel : string
+tone : StatusTone
+phase : number
+needsCustomer : boolean
+needsStaff : boolean
}
OrderStatusBanner --> StatusMeta : "reads via statusMeta()"
OrderStepper --> StatusMeta : "reads via statusMeta()"
```

**Diagram sources**
- [OrderStatusBanner.tsx:55-205](file://frontend/src/components/OrderStatusBanner.tsx#L55-L205)
- [constants.ts:21-199](file://frontend/src/lib/constants.ts#L21-L199)

**Section sources**
- [OrderStatusBanner.tsx:55-205](file://frontend/src/components/OrderStatusBanner.tsx#L55-L205)
- [constants.ts:39-199](file://frontend/src/lib/constants.ts#L39-L199)

### StatusBadge
Responsibilities:
- Renders compact status label with tone-aware styling
- Defaults to customer-facing vocabulary; supports staff audience override

Behavior:
- Uses statusBadgeClass for styling
- Uses statusLabel for display text

**Section sources**
- [StatusBadge.tsx:9-32](file://frontend/src/components/StatusBadge.tsx#L9-L32)
- [constants.ts:186-199](file://frontend/src/lib/constants.ts#L186-L199)

### API Integration and Security
Responsibilities:
- Base URL configuration
- CSRF token acquisition and injection for non-safe methods
- Access token management and automatic refresh on 401
- Normalized error messages for user feedback

Integration points:
- TrackOrderPage posts to `/orders/track/`
- Response contains TrackResult shape

```mermaid
sequenceDiagram
participant Page as "TrackOrderPage.tsx"
participant Client as "api.ts axios instance"
participant Interceptor as "Request/Response interceptors"
participant Server as "Backend"
Page->>Client : POST /orders/track/
Client->>Interceptor : Attach Authorization (if present)
Interceptor->>Server : Add X-CSRFToken (ensured)
Server-->>Interceptor : 401 (optional)
Interceptor->>Server : Refresh access token if needed
Server-->>Client : TrackResult or error payload
Client-->>Page : Data or normalized error
```

**Diagram sources**
- [api.ts:114-150](file://frontend/src/lib/api.ts#L114-L150)
- [api.ts:156-179](file://frontend/src/lib/api.ts#L156-L179)
- [api.ts:209-237](file://frontend/src/lib/api.ts#L209-L237)
- [TrackOrderPage.tsx:31-45](file://frontend/src/pages/TrackOrderPage.tsx#L31-L45)

**Section sources**
- [api.ts:114-252](file://frontend/src/lib/api.ts#L114-L252)
- [TrackOrderPage.tsx:31-45](file://frontend/src/pages/TrackOrderPage.tsx#L31-L45)

### Data Models and Status Timeline
- TrackResult defines the minimal set returned by the track endpoint: id, tracking_id, status, client_name, totals, files, history, timestamps.
- ORDER_PHASES define the canonical customer journey used by the stepper.
- STATUS_META maps each status to labels, tone, phase index, and action flags.

```mermaid
erDiagram
TRACK_RESULT {
number id
string tracking_id
string status
string client_name
number subtotal_peso
number amount_paid_peso
number balance_due_peso
number reprint_count
string created_at
string updated_at
}
FILE_SUMMARY {
number id
string file_name
number page_count
string file_type
number current_version
}
HISTORY_ENTRY {
string to_status
string to_status_display
string note
string created_at
}
TRACK_RESULT ||--o{ FILE_SUMMARY : "files"
TRACK_RESULT ||--o{ HISTORY_ENTRY : "history"
```

**Diagram sources**
- [types.ts:554-570](file://frontend/src/lib/types.ts#L554-L570)
- [constants.ts:39-199](file://frontend/src/lib/constants.ts#L39-L199)

**Section sources**
- [types.ts:554-570](file://frontend/src/lib/types.ts#L554-L570)
- [constants.ts:39-199](file://frontend/src/lib/constants.ts#L39-L199)

## Dependency Analysis
- TrackOrderPage depends on:
  - api.ts for network requests and error normalization
  - OrderStatusBanner and StatusBadge for status visualization
  - types.ts for TrackResult shape
  - constants.ts indirectly through banner/badge components
- OrderStatusBanner depends on constants.ts for status meta and phases
- StatusBadge depends on constants.ts for badge styling and labels
- api.ts provides CSRF, token refresh, and error utilities used across the app

```mermaid
graph LR
TrackOrderPage["TrackOrderPage.tsx"] --> Api["api.ts"]
TrackOrderPage --> Banner["OrderStatusBanner.tsx"]
TrackOrderPage --> Badge["StatusBadge.tsx"]
Banner --> Constants["constants.ts"]
Badge --> Constants
TrackOrderPage --> Types["types.ts"]
```

**Diagram sources**
- [TrackOrderPage.tsx:1-175](file://frontend/src/pages/TrackOrderPage.tsx#L1-L175)
- [OrderStatusBanner.tsx:1-234](file://frontend/src/components/OrderStatusBanner.tsx#L1-L234)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:554-570](file://frontend/src/lib/types.ts#L554-L570)
- [constants.ts:39-199](file://frontend/src/lib/constants.ts#L39-L199)

**Section sources**
- [TrackOrderPage.tsx:1-175](file://frontend/src/pages/TrackOrderPage.tsx#L1-L175)
- [OrderStatusBanner.tsx:1-234](file://frontend/src/components/OrderStatusBanner.tsx#L1-L234)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)
- [api.ts:1-252](file://frontend/src/lib/api.ts#L1-L252)
- [types.ts:554-570](file://frontend/src/lib/types.ts#L554-L570)
- [constants.ts:39-199](file://frontend/src/lib/constants.ts#L39-L199)

## Performance Considerations
- Network calls are single-shot per lookup; no polling or WebSocket logic is implemented in this page.
- Avoid unnecessary re-renders by keeping state minimal (trackingId, contact, result, loading, error).
- Use lightweight components (banner, badge) that derive visuals from constants rather than heavy computations.
- For future real-time updates, consider debounced polling or WebSockets only when necessary to reduce server load.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid order reference:
  - The backend returns an error; apiErrorMessage normalizes it into a readable message.
  - The page shows an inline alert and a toast notification.
- Missing CSRF token:
  - The client ensures a CSRF token before non-safe requests; ensure the server sets the cookie or returns it in the response.
- Session expired:
  - On 401, the client attempts to refresh the access token; if refresh fails, it clears the token and notifies the app.

Actionable checks:
- Verify tracking ID format and that the contact matches the one used at order time.
- Confirm the API base URL and that cookies are enabled in the browser.
- Inspect toast and inline error messages for server-provided details.

**Section sources**
- [TrackOrderPage.tsx:31-45](file://frontend/src/pages/TrackOrderPage.tsx#L31-L45)
- [api.ts:116-136](file://frontend/src/lib/api.ts#L116-L136)
- [api.ts:209-237](file://frontend/src/lib/api.ts#L209-L237)
- [api.ts:239-251](file://frontend/src/lib/api.ts#L239-L251)

## Conclusion
The Track Order Page provides a clear, accessible way for customers to look up their orders, understand their current status, and proceed to detailed management. It leverages shared components for consistent status messaging and relies on a robust API client for security and error handling. The design emphasizes clarity and responsiveness, making it suitable for both desktop and mobile users. Future enhancements can include real-time updates via polling or WebSockets and richer file previews within the order detail view.