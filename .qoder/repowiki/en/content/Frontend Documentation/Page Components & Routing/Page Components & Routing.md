# Page Components & Routing

<cite>
**Referenced Files in This Document**
- [App.tsx](file://frontend/src/App.tsx)
- [HomePage.tsx](file://frontend/src/pages/HomePage.tsx)
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
- [TrackOrderPage.tsx](file://frontend/src/pages/TrackOrderPage.tsx)
- [AdminOrdersPage.tsx](file://frontend/src/pages/AdminOrdersPage.tsx)
- [CataloguePage.tsx](file://frontend/src/pages/CataloguePage.tsx)
- [CatalogueProductPage.tsx](file://frontend/src/pages/CatalogueProductPage.tsx)
</cite>

## Update Summary
**Changes Made**
- Updated CataloguePage section to document the aspect ratio fix from 16:9 to 4:3 for product images and placeholders
- Added information about consistent image handling across catalogue-related pages
- Enhanced responsive behavior documentation to include image aspect ratio considerations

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
This document explains the React page components and routing for the printing service application. It focuses on:
- Landing interface: HomePage
- Order creation workflow: NewOrderPage
- Order status tracking: TrackOrderPage
- Admin shop management: AdminOrdersPage and related admin routes
It also covers routing configuration, navigation patterns, page-specific state management, form handling, validation, business logic integration, error handling, and responsive behavior.

## Project Structure
The application uses React Router v6 with a single shell layout. Routes are declared in the root component, which wraps pages inside a shared AppShell. Authentication and data fetching are provided by context and React Query.

```mermaid
graph TB
A["App.tsx<br/>Routes + Providers"] --> B["AppShell<br/>Layout wrapper"]
B --> C["HomePage.tsx"]
B --> D["NewOrderPage.tsx"]
B --> E["TrackOrderPage.tsx"]
B --> F["AdminOrdersPage.tsx"]
B --> G["Other pages under /admin/*"]
B --> H["CataloguePage.tsx"]
B --> I["CatalogueProductPage.tsx"]
```

**Diagram sources**
- [App.tsx:47-166](file://frontend/src/App.tsx#L47-L166)

**Section sources**
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Core Components
- HomePage: Marketing landing, active promotions, catalogue highlights, shop visit section, and calls to action.
- NewOrderPage: Multi-step order creation supporting custom and catalogue modes, file upload, live quote estimation, promotion application, guest/admin flows, and submission.
- TrackOrderPage: Public order lookup using tracking ID and contact proof, then navigation to order details.
- AdminOrdersPage: Paginated, filterable order list with status tabs, search, printer sync, and in-house completion actions.
- CataloguePage: Product browsing interface with search functionality and consistent 4:3 image aspect ratios.
- CatalogueProductPage: Individual product detail view with fixed pricing and ordering capabilities.

Key cross-cutting concerns:
- Routing is centralized in App.tsx; protected routes use RequireAuth with staffOnly or adminOnly guards.
- Data fetching uses @tanstack/react-query with query keys that include filters and mode flags.
- Form validation is local and inline, with accessible error messages and focus management.
- Toast notifications provide user feedback for success and errors.
- Image aspect ratios are standardized to 4:3 across all catalogue pages to prevent cropping issues.

**Section sources**
- [App.tsx:53-158](file://frontend/src/App.tsx#L53-L158)
- [HomePage.tsx:149-557](file://frontend/src/pages/HomePage.tsx#L149-L557)
- [NewOrderPage.tsx:266-1555](file://frontend/src/pages/NewOrderPage.tsx#L266-L1555)
- [TrackOrderPage.tsx:17-175](file://frontend/src/pages/TrackOrderPage.tsx#L17-L175)
- [AdminOrdersPage.tsx:299-795](file://frontend/src/pages/AdminOrdersPage.tsx#L299-L795)
- [CataloguePage.tsx:15-80](file://frontend/src/pages/CataloguePage.tsx#L15-L80)
- [CatalogueProductPage.tsx:12-85](file://frontend/src/pages/CatalogueProductPage.tsx#L12-L85)

## Architecture Overview
Routing and providers are configured at the app level. Pages render inside AppShell and rely on shared UI primitives and hooks.

```mermaid
sequenceDiagram
participant User as "User"
participant Router as "React Router"
participant Shell as "AppShell"
participant Page as "Selected Page"
participant API as "Backend API"
User->>Router : Navigate to route
Router->>Shell : Render <Routes>
Shell->>Page : Mount page component
Page->>API : Fetch data (queries/mutations)
API-->>Page : Data or error
Page-->>User : Render UI with loading/success/error states
```

**Diagram sources**
- [App.tsx:47-166](file://frontend/src/App.tsx#L47-L166)

## Detailed Component Analysis

### HomePage
Purpose:
- Introduce the service, show active promotions, highlight catalogue services, explain how it works, and drive users to start an order or track one.

State and data:
- Active promotions and catalogue products are fetched via React Query with dedicated query keys.
- Promotions and catalogue sections degrade gracefully when requests fail or return empty.

Navigation:
- Links to /order, /track, /catalogue, /catalogue/:slug, and /offers/:slug.
- CTAs guide first-time visitors toward account creation and ordering.

Responsive behavior:
- Uses Tailwind breakpoints to stack content on mobile and switch to multi-column layouts on larger screens.
- Images and embedded media scale fluidly with consistent 4:3 aspect ratios for product images.

Error handling:
- Catalogue section hides if the request fails.
- Promotion banner shows only when data exists.

Accessibility:
- Semantic headings, aria labels, and descriptive links.

```mermaid
flowchart TD
Start(["Mount HomePage"]) --> LoadPromos["Query active promotions"]
LoadPromos --> LoadCatalogue["Query all catalogue products"]
LoadCatalogue --> RenderBanner{"Active promotion?"}
RenderBanner --> |Yes| ShowBanner["Show offer banner"]
RenderBanner --> |No| SkipBanner["Skip banner"]
ShowBanner --> RenderSections["Render How it Works + Catalogue + Visit Shop"]
SkipBanner --> RenderSections
RenderSections --> End(["User navigates to order/track/catalogue"])
```

**Diagram sources**
- [HomePage.tsx:149-557](file://frontend/src/pages/HomePage.tsx#L149-L557)

**Section sources**
- [HomePage.tsx:1-557](file://frontend/src/pages/HomePage.tsx#L1-L557)

### NewOrderPage
Purpose:
- Create orders in two modes:
  - Custom print: upload files, choose print settings, get a live estimate, apply promotions, and submit.
  - Catalogue service: select a fixed-price product, set quantity, upload exactly one source file, and submit.

Props:
- adminMode: boolean — when true, the page acts as an admin creating orders on behalf of customers.

Key state:
- Mode selection (custom vs catalogue), files, print specification, guest details, selected customer (admin), promotion inputs, and quote results.

Business logic:
- File acceptance and duplicate detection.
- Live page count estimation and quote calculation.
- Catalogue price computation based on product and quantity.
- Promotion code resolution and discount display.
- Guest vs authenticated vs admin flows for customer identity.

Form handling and validation:
- Centralized validate() function returns structured errors.
- Inline field-level errors with accessible descriptions.
- Focus moves to the first invalid field on submit.

Submission:
- Upload progress shown during large file uploads.
- On success, navigates to order detail or admin order detail depending on mode.
- Guest orders saved locally for later access.

Error handling:
- API errors surfaced via toast and inline alerts.
- Graceful fallbacks when capabilities or quotes cannot be loaded.

Responsive behavior:
- Two-column layout on desktop with sticky summary; stacked on mobile.
- Collapsible advanced settings panel.

```mermaid
flowchart TD
A["Mount NewOrderPage"] --> B{"adminMode?"}
B --> |Yes| C["Load capabilities (if not catalogue)"]
B --> |No| D["Load capabilities (if not catalogue)"]
C --> E["Select mode: custom or catalogue"]
D --> E
E --> F{"Catalogue?"}
F --> |Yes| G["Load catalogue products"]
F --> |No| H["Upload files"]
G --> I["Choose product + quantity"]
I --> J["Request catalogue quote"]
H --> K["Estimate page counts"]
K --> L["Request quote"]
J --> M["Apply promotion (optional)"]
L --> M
M --> N["Validate form"]
N --> O{"Valid?"}
O --> |No| P["Show errors + focus first field"]
O --> |Yes| Q["Submit order"]
Q --> R{"adminMode?"}
R --> |Yes| S["Navigate to admin order detail"]
R --> |No| T{"Authenticated?"}
T --> |No| U["Save guest order locally"]
T --> |Yes| V["Navigate to order detail"]
```

**Diagram sources**
- [NewOrderPage.tsx:266-1555](file://frontend/src/pages/NewOrderPage.tsx#L266-L1555)

**Section sources**
- [NewOrderPage.tsx:1-1555](file://frontend/src/pages/NewOrderPage.tsx#L1-L1555)

### TrackOrderPage
Purpose:
- Allow guests and signed-in users to look up an order's current status using a tracking ID and contact proof.

State and flow:
- Local state holds tracking ID, contact, result, loading, and error.
- POST to the tracking endpoint, then display status banner, summary, files, and history.
- Navigates to the order detail page and persists guest order info for private navigation.

Validation and error handling:
- Required tracking ID.
- Contact field optional for signed-in users but required otherwise.
- Errors displayed inline and via toast.

Responsive behavior:
- Single-column card layout optimized for small screens.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "TrackOrderPage"
participant API as "Backend API"
participant Router as "React Router"
User->>Page : Enter tracking ID + contact
Page->>API : POST /orders/track/
API-->>Page : TrackResult or error
Page-->>User : Show status banner + details
User->>Page : Click Open order details
Page->>Router : Navigate to /orders/ : id
```

**Diagram sources**
- [TrackOrderPage.tsx:17-175](file://frontend/src/pages/TrackOrderPage.tsx#L17-L175)

**Section sources**
- [TrackOrderPage.tsx:1-175](file://frontend/src/pages/TrackOrderPage.tsx#L1-L175)

### AdminOrdersPage
Purpose:
- Provide an administrative queue to view, search, filter, and act on orders.

Features:
- Status tabs for queues such as pending review, revision, approved/queued, printing, ready, completed, rejected, cancelled.
- Debounced search across tracking ID, name, email, phone.
- Pagination with previous/next controls.
- Printer status sync button.
- In-house completion for eligible catalogue orders.

State and data:
- Tab, search input, debounced search, page number, and in-house dialog state.
- Orders fetched with placeholder data to avoid flashing while switching filters.

Business logic:
- Attention flags highlight urgent issues like missing PDF conversion or client revisions.
- Eligibility check for in-house completion enforces required conditions.

Error handling:
- Retry on refresh failure with last-loaded data.
- Empty states for no matches or no orders.

Responsive behavior:
- Sticky filter bar with horizontal scrolling tabs on mobile.
- Cards adapt from compact lists to richer detail on larger screens.

```mermaid
flowchart TD
A["Mount AdminOrdersPage"] --> B["Set tab/search/page"]
B --> C["Fetch paginated orders with filters"]
C --> D{"Loading?"}
D --> |Yes| E["Show skeletons"]
D --> |No| F{"Has data?"}
F --> |No| G["Show empty state"]
F --> |Yes| H["Render order cards"]
H --> I{"Needs action?"}
I --> |Yes| J["Show attention flags"]
I --> |No| K["Normal card"]
H --> L{"Catalogue + pending_review?"}
L --> |Yes| M["Offer Complete In-House"]
L --> |No| N["No in-house action"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:299-795](file://frontend/src/pages/AdminOrdersPage.tsx#L299-L795)

**Section sources**
- [AdminOrdersPage.tsx:1-795](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L795)

### CataloguePage
Purpose:
- Browse available printing services with search functionality and consistent visual presentation.

State and data:
- Search term filtering for products, categories, and descriptions.
- All catalogue products fetched via React Query with dedicated query key.
- Products filtered client-side based on search input.

Navigation:
- Links to individual product detail pages via `/catalogue/:slug`.
- Integration with order creation flow for direct ordering.

Image handling:
- **Updated**: Product images and placeholders now use consistent 4:3 aspect ratio (`aspect-[4/3]`) to prevent cropping issues and maintain consistency with cover-photo guide specifications.
- Recommended upload size of 1600x1200 pixels ensures full visibility without losing top/bottom portions.
- Placeholder images match the same aspect ratio for visual consistency.

Responsive behavior:
- Grid layout adapts from 2 columns on small screens to 3 columns on larger screens.
- Images scale fluidly while maintaining aspect ratio constraints.
- Cards have hover effects with subtle elevation changes.

Error handling:
- Async boundary handles loading states, errors, and empty results.
- Skeleton loaders provide visual feedback during data fetching.
- Empty state message guides users when no products match search criteria.

Accessibility:
- Proper alt text for product images.
- Keyboard navigation support throughout the interface.
- ARIA labels for interactive elements.

```mermaid
flowchart TD
A["Mount CataloguePage"] --> B["Query all catalogue products"]
B --> C["Filter products by search term"]
C --> D{"Products found?"}
D --> |Yes| E["Render product grid"]
D --> |No| F["Show empty state"]
E --> G["Display 4:3 aspect ratio images"]
G --> H["Handle hover effects"]
H --> I["Link to product details"]
```

**Diagram sources**
- [CataloguePage.tsx:15-80](file://frontend/src/pages/CataloguePage.tsx#L15-L80)

**Section sources**
- [CataloguePage.tsx:1-80](file://frontend/src/pages/CataloguePage.tsx#L1-L80)

### CatalogueProductPage
Purpose:
- Display detailed information about individual catalogue products with fixed pricing and ordering capabilities.

State and data:
- Product details fetched via React Query using slug parameter.
- Default print specifications included with product data.

Navigation:
- Back button to return to main catalogue.
- Direct link to order creation with pre-selected product.

Image handling:
- **Updated**: Consistent 4:3 aspect ratio for product images and placeholders, matching the catalogue listing page.
- Large hero image displays product visuals prominently.
- Placeholder maintains brand consistency when no image is available.

Responsive behavior:
- Two-column layout on desktop with sticky pricing sidebar.
- Single column layout on mobile devices.
- Images scale appropriately while maintaining aspect ratio.

Business logic:
- Fixed pricing display with unit label.
- Quantity range display based on product constraints.
- Print specification details (paper size, type, color, quality, sides).

Error handling:
- Async boundary handles loading and error states.
- Retry functionality for failed product fetches.

**Section sources**
- [CatalogueProductPage.tsx:1-85](file://frontend/src/pages/CatalogueProductPage.tsx#L1-L85)

## Dependency Analysis
- Routing: All page imports and route definitions are centralized in App.tsx. Protected routes wrap admin-only and staff-only endpoints with RequireAuth.
- Data layer: Pages depend on React Query for caching, retries, and refetch strategies. Query keys encode filters and mode flags to ensure cache isolation.
- UI primitives: Shared components (Button, Card, Dialog, Input, Tabs, Skeleton) standardize appearance and accessibility.
- Utilities: Formatting helpers, constants, and API wrappers keep pages focused on business logic.
- Image handling: Consistent 4:3 aspect ratio implementation across all catalogue-related pages ensures visual consistency.

```mermaid
graph LR
App["App.tsx"] --> Home["HomePage.tsx"]
App --> Order["NewOrderPage.tsx"]
App --> Track["TrackOrderPage.tsx"]
App --> Admin["AdminOrdersPage.tsx"]
App --> Catalogue["CataloguePage.tsx"]
App --> Product["CatalogueProductPage.tsx"]
Home --> Utils["lib/utils + lib/catalogue + lib/promotions"]
Order --> Api["lib/api + lib/types + lib/constants"]
Track --> Api
Admin --> Api
Catalogue --> Api
Product --> Api
```

**Diagram sources**
- [App.tsx:11-33](file://frontend/src/App.tsx#L11-L33)
- [HomePage.tsx:1-23](file://frontend/src/pages/HomePage.tsx#L1-L23)
- [NewOrderPage.tsx:1-74](file://frontend/src/pages/NewOrderPage.tsx#L1-L74)
- [TrackOrderPage.tsx:1-16](file://frontend/src/pages/TrackOrderPage.tsx#L1-L16)
- [AdminOrdersPage.tsx:1-43](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L43)
- [CataloguePage.tsx:1-14](file://frontend/src/pages/CataloguePage.tsx#L1-L14)
- [CatalogueProductPage.tsx:1-11](file://frontend/src/pages/CatalogueProductPage.tsx#L1-L11)

**Section sources**
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Performance Considerations
- Defer non-critical queries: Catalogue and promotion queries are disabled unless needed by the current mode.
- Debounce inputs: Search and promotion inputs debounce to reduce network churn.
- Placeholder data: Admin orders use keepPreviousData to avoid flicker during filter changes.
- Lazy assets: Images and embedded media use lazy loading and appropriate aspect ratios.
- Upload progress: Large file uploads show percentage progress to improve perceived performance.
- **Updated**: Consistent 4:3 aspect ratios optimize image loading and rendering performance across all catalogue pages.

## Troubleshooting Guide
Common issues and resolutions:
- Quote not updating: Ensure files are uploaded and specifications changed; the quote depends on both. Check for promotion errors before submitting.
- Catalogue price unavailable: Refetch catalogue products and reselect product/quantity. The page offers retry buttons where applicable.
- Tracking lookup fails: Confirm tracking ID format and contact value used when ordering. Signed-in users may skip contact if it matches their account.
- Admin list stale: Use the "Sync printers" action to refresh statuses from printers.
- Validation loops: Clear fields and retry; the form focuses the first invalid field automatically.
- **Updated**: Product images appear cropped: Verify that images follow the 4:3 aspect ratio guideline (1600x1200 recommended) to prevent unwanted cropping in the 4:3 display containers.

**Section sources**
- [NewOrderPage.tsx:621-698](file://frontend/src/pages/NewOrderPage.tsx#L621-L698)
- [TrackOrderPage.tsx:25-45](file://frontend/src/pages/TrackOrderPage.tsx#L25-L45)
- [AdminOrdersPage.tsx:377-403](file://frontend/src/pages/AdminOrdersPage.tsx#L377-L403)
- [CataloguePage.tsx:52-59](file://frontend/src/pages/CataloguePage.tsx#L52-L59)

## Conclusion
The page components implement clear, user-friendly workflows for landing, ordering, tracking, and administration. Routing is centralized, authentication guards protect sensitive areas, and data fetching is declarative with React Query. Forms are validated locally with accessible feedback, and responsive design ensures usability across devices. Error handling is consistent and informative, improving reliability and user trust. The recent update to standardize 4:3 aspect ratios across all catalogue-related pages ensures consistent visual presentation and prevents image cropping issues, maintaining alignment with the cover-photo guide specifications.