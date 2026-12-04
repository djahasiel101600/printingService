# Frontend Documentation

<cite>
**Referenced Files in This Document**
- [package.json](file://frontend/package.json)
- [vite.config.ts](file://frontend/vite.config.ts)
- [App.tsx](file://frontend/src/App.tsx)
- [main.tsx](file://frontend/src/main.tsx)
- [HomePage.tsx](file://frontend/src/pages/HomePage.tsx)
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
- [TrackOrderPage.tsx](file://frontend/src/pages/TrackOrderPage.tsx)
- [AdminOrdersPage.tsx](file://frontend/src/pages/AdminOrdersPage.tsx)
- [api.ts](file://frontend/src/lib/api.ts)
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
This document describes the React + TypeScript frontend for the printing service application. It explains the project structure, component architecture built with Shadcn UI and Tailwind CSS, state management using TanStack Query, routing configuration, page components for home, new order creation, order tracking, and admin interfaces, as well as API integration, error handling, loading states, form management, responsive design, accessibility, and the Vite build process.

## Project Structure
The frontend is a standard Vite + React + TypeScript application:
- Entry point renders the root app inside React Strict Mode.
- Routing is configured centrally with React Router.
- Global providers wrap the application: TanStack Query client, authentication provider, and toast notifications.
- Pages live under `src/pages`, shared UI primitives under `src/components/ui`, and utilities/API clients under `src/lib`.

```mermaid
graph TB
A["main.tsx"] --> B["App.tsx"]
B --> C["BrowserRouter"]
C --> D["AuthProvider"]
D --> E["QueryClientProvider"]
E --> F["Routes"]
F --> G["HomePage"]
F --> H["NewOrderPage"]
F --> I["TrackOrderPage"]
F --> J["AdminOrdersPage"]
F --> K["Other pages..."]
```

**Diagram sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

**Section sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Core Components
Key building blocks used across pages:
- UI primitives from Shadcn UI (Button, Card, Dialog, Input, Label, Tabs, Separator, Skeleton).
- Icons from Lucide React.
- Toast notifications via Sonner.
- Data fetching and caching via TanStack Query hooks (`useQuery`, `useMutation`).
- HTTP client wrapper around Axios for API calls.

Typical responsibilities:
- Presentational components render structured layouts and user interactions.
- Page components orchestrate data fetching, validation, mutations, and navigation.
- Shared logic (formatting, constants, helpers) lives in `src/lib`.

**Section sources**
- [package.json:14-36](file://frontend/package.json#L14-L36)
- [HomePage.tsx:1-557](file://frontend/src/pages/HomePage.tsx#L1-L557)
- [NewOrderPage.tsx:1-800](file://frontend/src/pages/NewOrderPage.tsx#L1-L800)
- [TrackOrderPage.tsx:1-175](file://frontend/src/pages/TrackOrderPage.tsx#L1-L175)
- [AdminOrdersPage.tsx:1-795](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L795)

## Architecture Overview
The application follows a layered approach:
- Presentation layer: React components styled with Tailwind CSS and Shadcn UI.
- State layer: TanStack Query manages server state; local state handles form inputs and UI flags.
- Integration layer: Axios-based client communicates with the backend API.
- Routing layer: React Router defines public and protected routes.

```mermaid
graph TB
subgraph "Presentation"
P1["HomePage"]
P2["NewOrderPage"]
P3["TrackOrderPage"]
P4["AdminOrdersPage"]
end
subgraph "State"
Q["TanStack Query<br/>useQuery / useMutation"]
L["Local state<br/>forms, UI flags"]
end
subgraph "Integration"
AX["Axios client"]
API["Backend API"]
end
P1 --> Q
P2 --> Q
P3 --> Q
P4 --> Q
Q --> AX
AX --> API
P1 --> L
P2 --> L
P3 --> L
P4 --> L
```

[No sources needed since this diagram shows conceptual workflow, not actual code structure]

## Detailed Component Analysis

### Application Shell and Routing
- The root component configures the global QueryClient, wraps the app with AuthProvider and BrowserRouter, and declares all routes.
- Public routes include home, login, register, catalogue, offers, setup, quick print, order creation, and order tracking.
- Protected routes enforce staff or admin roles through RequireAuth wrappers.
- A Toaster is mounted globally for success/error feedback.

```mermaid
sequenceDiagram
participant Browser as "Browser"
participant App as "App.tsx"
participant Router as "React Router"
participant Page as "Selected Page"
Browser->>App : Mount
App->>Router : Provide Routes
Router->>Page : Render matched route
Note over Page : HomePage | NewOrderPage | TrackOrderPage | AdminOrdersPage
```

**Diagram sources**
- [App.tsx:35-167](file://frontend/src/App.tsx#L35-L167)

**Section sources**
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

### Home Page
Responsibilities:
- Displays promotional banners, hero section, how-it-works steps, and a walkthrough embed.
- Loads active promotions and catalogue products using TanStack Query.
- Provides links to start an order, track an order, browse the catalogue, and visit the shop.
- Uses accessible headings, labels, and aria attributes throughout.

Data flow:
- Queries fetch promotions and catalogue products.
- Conditional rendering hides sections when data is unavailable or empty.
- Loading skeletons are shown while fetching.

```mermaid
flowchart TD
Start(["Mount HomePage"]) --> LoadPromos["Fetch active promotions"]
LoadPromos --> LoadCatalogue["Fetch catalogue products"]
LoadCatalogue --> RenderSections["Render hero, steps, services, visit, CTA"]
RenderSections --> End(["User interacts"])
```

**Diagram sources**
- [HomePage.tsx:150-161](file://frontend/src/pages/HomePage.tsx#L150-L161)
- [HomePage.tsx:163-557](file://frontend/src/pages/HomePage.tsx#L163-L557)

**Section sources**
- [HomePage.tsx:1-557](file://frontend/src/pages/HomePage.tsx#L1-L557)

### New Order Page
Responsibilities:
- Supports custom and catalogue order modes.
- Handles file uploads, preview, validation, and progress indication.
- Computes quotes via estimate and quote endpoints.
- Manages guest details or customer selection in admin mode.
- Submits orders with upload progress and displays success/error toasts.

Form management:
- Local state tracks files, specs, promotion inputs, and guest details.
- Debounced search and input updates reduce network calls.
- Validation produces field-level errors and focuses the first invalid control.

API integration:
- Estimates and quotes are fetched conditionally based on mode and inputs.
- Submission uses FormData and Axios upload progress callbacks.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "NewOrderPage"
participant Query as "TanStack Query"
participant API as "Backend API"
User->>Page : Upload files / select product
Page->>Query : Trigger estimate (custom mode)
Query->>API : POST /orders/estimate/
API-->>Query : Estimate response
Query-->>Page : Update estimate state
User->>Page : Adjust spec / enter promotion
Page->>Query : Trigger quote
Query->>API : POST /orders/quote/
API-->>Query : Quote response
Query-->>Page : Show price breakdown
User->>Page : Submit order
Page->>API : POST /orders/ (FormData)
API-->>Page : { order, quote }
Page->>User : Navigate to order details
```

**Diagram sources**
- [NewOrderPage.tsx:362-440](file://frontend/src/pages/NewOrderPage.tsx#L362-L440)
- [NewOrderPage.tsx:468-540](file://frontend/src/pages/NewOrderPage.tsx#L468-L540)

**Section sources**
- [NewOrderPage.tsx:1-800](file://frontend/src/pages/NewOrderPage.tsx#L1-L800)

### Track Order Page
Responsibilities:
- Accepts tracking ID and contact proof.
- Calls the tracking endpoint and displays status banner, summary, files, and history.
- Saves guest order reference locally for guests and navigates to order details.

Error handling:
- Shows inline error messages and toast notifications.
- Disables submit button during lookup.

```mermaid
flowchart TD
Start(["Mount TrackOrderPage"]) --> Input["Enter tracking ID and contact"]
Input --> Submit["POST /orders/track/"]
Submit --> Success{"Lookup succeeded?"}
Success --> |Yes| Display["Show banner, summary, files, history"]
Success --> |No| Error["Show error message and toast"]
Display --> OpenDetails["Open order details"]
```

**Diagram sources**
- [TrackOrderPage.tsx:25-53](file://frontend/src/pages/TrackOrderPage.tsx#L25-L53)
- [TrackOrderPage.tsx:55-175](file://frontend/src/pages/TrackOrderPage.tsx#L55-L175)

**Section sources**
- [TrackOrderPage.tsx:1-175](file://frontend/src/pages/TrackOrderPage.tsx#L1-L175)

### Admin Orders Page
Responsibilities:
- Lists paginated orders with status tabs and search.
- Highlights attention items (urgent/info) per order.
- Supports syncing printer statuses and completing catalogue orders in-house.
- Uses placeholders and skeletons for smooth transitions during refetches.

Data flow:
- Paginated query with placeholder data keeps previous results visible.
- Mutations trigger toast notifications and invalidate queries.

```mermaid
sequenceDiagram
participant Admin as "Admin"
participant Page as "AdminOrdersPage"
participant Query as "TanStack Query"
participant API as "Backend API"
Admin->>Page : Filter by status / search
Page->>Query : Refetch with params
Query->>API : GET /admin/orders/?status&search&page
API-->>Query : Paginated list
Query-->>Page : Render cards
Admin->>Page : Sync printers
Page->>API : POST /admin/print-jobs/
API-->>Page : Success
Page->>Query : Invalidate orders list
Admin->>Page : Complete in-house
Page->>API : POST /admin/orders/ : id/actions/complete_in_house/
API-->>Page : Updated order
Page->>Query : Invalidate orders list
```

**Diagram sources**
- [AdminOrdersPage.tsx:353-403](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L403)
- [AdminOrdersPage.tsx:418-795](file://frontend/src/pages/AdminOrdersPage.tsx#L418-L795)

**Section sources**
- [AdminOrdersPage.tsx:1-795](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L795)

## Dependency Analysis
Frontend dependencies include:
- React and React DOM for UI rendering.
- React Router for navigation.
- TanStack Query for server state management.
- Axios for HTTP requests.
- Shadcn UI primitives (Radix-based), Tailwind CSS, and utility libraries.
- Sonner for toast notifications.
- Testing and dev tooling (Vitest, jsdom, PostCSS, Autoprefixer).

```mermaid
graph LR
R["React"] --> RR["React Router"]
R --> TQ["TanStack Query"]
R --> AX["Axios"]
R --> SH["Shadcn UI"]
R --> SN["Sonner"]
SH --> TW["Tailwind CSS"]
AX --> BE["Backend API"]
```

**Diagram sources**
- [package.json:14-36](file://frontend/package.json#L14-L36)

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)

## Performance Considerations
- Use debouncing for search inputs and promotion codes to avoid excessive requests.
- Leverage TanStack Query’s placeholder data to prevent layout shifts during refetches.
- Show skeletons and loading indicators for better perceived performance.
- Revoke object URLs for previews to free memory.
- Limit uploaded files and validate types/extensions early.
- Keep queries idempotent and set appropriate retry/refetch options.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Network errors: The API client centralizes error formatting; pages display toast notifications and inline errors.
- Session expiration: The client exposes session events; ensure auth flows handle refresh or redirect appropriately.
- Guest order persistence: Guest orders are stored locally; verify localStorage availability and size limits.
- Form validation: Field-level errors guide users; focus moves to the first invalid control automatically.
- Build and dev server: Ensure environment variables are set and CORS allows the frontend origin.

**Section sources**
- [api.ts:1-71](file://frontend/src/lib/api.ts#L1-L71)

## Conclusion
The frontend combines a clear component architecture, robust state management, and thoughtful UX patterns. Pages implement consistent data fetching, validation, and error handling, while Shadcn UI and Tailwind CSS provide accessible, responsive interfaces. The Vite build pipeline supports development, testing, and production builds efficiently.

[No sources needed since this section summarizes without analyzing specific files]