# Order Listing Interface

<cite>
**Referenced Files in This Document**
- [AdminOrdersPage.tsx](file://frontend/src/pages/AdminOrdersPage.tsx)
- [StatusBadge.tsx](file://frontend/src/components/StatusBadge.tsx)
- [card.tsx](file://frontend/src/components/ui/card.tsx)
- [utils.ts](file://frontend/src/lib/utils.ts)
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
This document explains the order listing interface that displays orders as cards. It focuses on the OrderCard component, which shows tracking ID, client name, status badge, file and page counts, relative time formatting, currency formatting, and an attention flags system that highlights urgent items such as printer cancellations, files needing PDF conversion, page selection, revised files, and reprint counts. It also covers visual hierarchy, hover and focus states, accessibility features, and responsive design patterns used across the list.

## Project Structure
The order listing is implemented in a single React page that composes reusable UI primitives:
- AdminOrdersPage.tsx contains the page-level logic, data fetching, filters, pagination, and the OrderCard component.
- StatusBadge.tsx renders human-friendly status labels with styling derived from constants.
- card.tsx provides the Card and CardContent primitives used by OrderCard.
- utils.ts includes shared utilities like cn for class merging and formatPeso for currency formatting.

```mermaid
graph TB
A["AdminOrdersPage.tsx"] --> B["OrderCard (in AdminOrdersPage.tsx)"]
B --> C["StatusBadge.tsx"]
B --> D["card.tsx"]
B --> E["utils.ts"]
```

**Diagram sources**
- [AdminOrdersPage.tsx:131-277](file://frontend/src/pages/AdminOrdersPage.tsx#L131-L277)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)
- [card.tsx:1-52](file://frontend/src/components/ui/card.tsx#L1-L52)
- [utils.ts:1-21](file://frontend/src/lib/utils.ts#L1-L21)

**Section sources**
- [AdminOrdersPage.tsx:1-795](file://frontend/src/pages/AdminOrdersPage.tsx#L1-L795)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)
- [card.tsx:1-52](file://frontend/src/components/ui/card.tsx#L1-L52)
- [utils.ts:1-21](file://frontend/src/lib/utils.ts#L1-L21)

## Core Components
- OrderCard: Renders each order card with tracking ID, client name, status badge, file/page counts, relative time, currency, and attention flags. It also handles urgent highlighting and a conditional “Complete In-House” action for catalogue orders.
- StatusBadge: Displays a readable status label with appropriate styling.
- Card/CardContent: Base layout primitives for the card container and content area.
- Utilities: Class merging (cn) and currency formatting helpers.

Key responsibilities:
- Attention flags computation and sorting to prioritize urgent items first.
- File count and selected page count aggregation.
- Relative time formatting with fallback to short date after a week.
- Currency formatting using Philippine Peso conventions.
- Hover and focus affordances for keyboard and mouse users.
- Responsive layout using Tailwind classes.

**Section sources**
- [AdminOrdersPage.tsx:65-100](file://frontend/src/pages/AdminOrdersPage.tsx#L65-L100)
- [AdminOrdersPage.tsx:102-129](file://frontend/src/pages/AdminOrdersPage.tsx#L102-L129)
- [AdminOrdersPage.tsx:131-277](file://frontend/src/pages/AdminOrdersPage.tsx#L131-L277)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)
- [card.tsx:1-52](file://frontend/src/components/ui/card.tsx#L1-L52)
- [utils.ts:1-21](file://frontend/src/lib/utils.ts#L1-L21)

## Architecture Overview
The page fetches paginated orders, applies status tabs and search, and renders a list of OrderCard components. Each card computes its own attention flags and formats display values locally. The StatusBadge abstracts status label mapping and styling.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "AdminOrdersPage"
participant API as "Backend API"
participant Card as "OrderCard"
participant Badge as "StatusBadge"
User->>Page : Open Orders page
Page->>API : GET /admin/orders?status&search&page
API-->>Page : Paginated results
Page->>Card : Render each order
Card->>Card : Compute flags, counts, time, price
Card->>Badge : Render status label
Badge-->>Card : Styled label
Card-->>User : Visible card with info and flags
```

**Diagram sources**
- [AdminOrdersPage.tsx:353-375](file://frontend/src/pages/AdminOrdersPage.tsx#L353-L375)
- [AdminOrdersPage.tsx:658-678](file://frontend/src/pages/AdminOrdersPage.tsx#L658-L678)
- [AdminOrdersPage.tsx:131-277](file://frontend/src/pages/AdminOrdersPage.tsx#L131-L277)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)

## Detailed Component Analysis

### OrderCard Implementation
OrderCard is responsible for:
- Displaying the tracking ID as a link to the order detail page.
- Showing the client name below the tracking ID.
- Rendering the status badge via StatusBadge.
- Calculating and showing file count and total selected pages across all files.
- Formatting created_at as relative time and providing a full date in title.
- Formatting subtotal_peso as Philippine Peso.
- Computing and rendering attention flags sorted so urgent items appear first.
- Highlighting the card left border when any flag is urgent.
- Providing hover and focus states for better interaction feedback.
- Optionally showing a “Complete In-House” button for catalogue orders pending review.

```mermaid
flowchart TD
Start(["Render OrderCard"]) --> Flags["Compute attention flags"]
Flags --> SortFlags["Sort flags: urgent first"]
SortFlags --> Counts["Compute fileCount and pageCount"]
Counts --> TimePrice["Format relative time and peso"]
TimePrice --> Layout["Build card layout<br/>tracking ID, client name, status badge"]
Layout --> FlagsList{"Any flags?"}
FlagsList --> |Yes| UrgentBorder["Apply urgent left border if needed"]
UrgentBorder --> RenderFlags["Render flag badges"]
FlagsList --> |No| RenderFlags
RenderFlags --> CatalogueCheck{"Catalogue + pending_review?"}
CatalogueCheck --> |Yes| InHouse["Show product snapshot and optional Complete In-House"]
CatalogueCheck --> |No| End(["Card complete"])
InHouse --> End
```

**Diagram sources**
- [AdminOrdersPage.tsx:77-100](file://frontend/src/pages/AdminOrdersPage.tsx#L77-L100)
- [AdminOrdersPage.tsx:131-277](file://frontend/src/pages/AdminOrdersPage.tsx#L131-L277)

#### Attention Flags System
The attentionFor function derives flags from order state:
- Printer cancelled: urgent flag indicating reprint is needed.
- Files not print-ready: urgent flag with count of files needing PDF conversion.
- Page selection active: info flag indicating page selection applied.
- Revised files: info flag with count of files updated by the client.
- Reprint count: info flag showing how many times reprinted.

Flags are sorted so urgent items come first, ensuring they are noticed immediately.

```mermaid
flowchart TD
A["Input: order"] --> B["Check status === 'print_cancelled'"]
B --> |Yes| U1["Add urgent: 'Printer cancelled — reprint needed'"]
B --> |No| C["Filter files where !print_ready"]
C --> D{"blocked.length > 0?"}
D --> |Yes| U2["Add urgent: '{count} file(s) need converting to PDF'"]
D --> |No| E["Check any file.page_selection_active"]
E --> |Yes| I1["Add info: 'Page selection applied'"]
E --> |No| F["Count files with current_version > 1"]
F --> G{"revised.length > 0?"}
G --> |Yes| I2["Add info: '{count} file(s) revised by client'"]
G --> |No| H["Check reprint_count > 0"]
H --> |Yes| I3["Add info: 'Reprinted {count}×'"]
H --> |No| Z["Return flags"]
U1 --> Z
U2 --> Z
I1 --> Z
I2 --> Z
I3 --> Z
```

**Diagram sources**
- [AdminOrdersPage.tsx:77-100](file://frontend/src/pages/AdminOrdersPage.tsx#L77-L100)

#### Visual Hierarchy and Interaction States
- Urgent highlight: When any flag is urgent, the card gets a left accent border.
- Hover effects: Subtle lift, background tint, and underline on the tracking link; chevron arrow appears on larger screens.
- Focus states: The card supports focus-within ring for keyboard navigation.
- Accessibility: Tracking link uses sr-only text to announce client name; icons use aria-hidden; flags list has aria-label.

**Section sources**
- [AdminOrdersPage.tsx:157-163](file://frontend/src/pages/AdminOrdersPage.tsx#L157-L163)
- [AdminOrdersPage.tsx:169-186](file://frontend/src/pages/AdminOrdersPage.tsx#L169-L186)
- [AdminOrdersPage.tsx:211-235](file://frontend/src/pages/AdminOrdersPage.tsx#L211-L235)

#### File and Page Count Calculations
- File count: Derived from order.files.length.
- Page count: Sum of selected_page_count across all files.

These values are displayed together with a file icon and pluralized labels.

**Section sources**
- [AdminOrdersPage.tsx:150-154](file://frontend/src/pages/AdminOrdersPage.tsx#L150-L154)
- [AdminOrdersPage.tsx:189-196](file://frontend/src/pages/AdminOrdersPage.tsx#L189-L196)

#### Relative Time Formatting
Created at is shown as a relative string (“just now”, “5 minutes ago”, “yesterday”) with a full date in the title attribute. After a week, it falls back to a short localized date.

**Section sources**
- [AdminOrdersPage.tsx:105-129](file://frontend/src/pages/AdminOrdersPage.tsx#L105-L129)
- [AdminOrdersPage.tsx:197-208](file://frontend/src/pages/AdminOrdersPage.tsx#L197-L208)

#### Currency Formatting
Subtotal is formatted as Philippine Peso with two decimal places.

**Section sources**
- [AdminOrdersPage.tsx:102-103](file://frontend/src/pages/AdminOrdersPage.tsx#L102-L103)
- [AdminOrdersPage.tsx:205-207](file://frontend/src/pages/AdminOrdersPage.tsx#L205-L207)
- [utils.ts:8-13](file://frontend/src/lib/utils.ts#L8-L13)

#### Catalogue In-House Completion
When the order is a catalogue order and pending review, the card can show a “Complete In-House” button for shop admins. The button is disabled until required conditions are met and shows a loading spinner while pending.

**Section sources**
- [AdminOrdersPage.tsx:67-74](file://frontend/src/pages/AdminOrdersPage.tsx#L67-L74)
- [AdminOrdersPage.tsx:237-273](file://frontend/src/pages/AdminOrdersPage.tsx#L237-L273)

### StatusBadge Component
StatusBadge maps internal status codes to friendly labels and applies consistent styling. It accepts a display override for foreign states and supports audience-specific labeling.

**Section sources**
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)

### Card Primitives
Card and CardContent provide the base structure and spacing for OrderCard.

**Section sources**
- [card.tsx:1-52](file://frontend/src/components/ui/card.tsx#L1-L52)

## Dependency Analysis
OrderCard depends on:
- StatusBadge for status label rendering.
- Card and CardContent for layout.
- Utility functions for class merging and currency formatting.
- Local helper functions for attention flags, relative time, and currency formatting.

```mermaid
classDiagram
class AdminOrdersPage {
+renders OrderCard()
+fetches orders()
+filters and paginates()
}
class OrderCard {
+attentionFor(order)
+formatRelative(iso)
+peso(n)
+renders status badge
+renders flags
}
class StatusBadge {
+statusLabel(status, audience)
+statusBadgeClass(status)
}
class Card {
+base styles
}
class CardContent {
+content padding
}
class Utils {
+cn(...)
+formatPeso(amount)
}
AdminOrdersPage --> OrderCard : "uses"
OrderCard --> StatusBadge : "uses"
OrderCard --> Card : "uses"
OrderCard --> CardContent : "uses"
OrderCard --> Utils : "uses"
```

**Diagram sources**
- [AdminOrdersPage.tsx:131-277](file://frontend/src/pages/AdminOrdersPage.tsx#L131-L277)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)
- [card.tsx:1-52](file://frontend/src/components/ui/card.tsx#L1-L52)
- [utils.ts:1-21](file://frontend/src/lib/utils.ts#L1-L21)

**Section sources**
- [AdminOrdersPage.tsx:131-277](file://frontend/src/pages/AdminOrdersPage.tsx#L131-L277)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)
- [card.tsx:1-52](file://frontend/src/components/ui/card.tsx#L1-L52)
- [utils.ts:1-21](file://frontend/src/lib/utils.ts#L1-L21)

## Performance Considerations
- Debounced search input reduces unnecessary network requests while typing.
- Placeholder data keeps previous results visible during refetches to avoid flicker.
- Pagination limits results per page to improve initial load performance.
- Reduced-motion preferences are respected for animations and transitions.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- If attention flags do not appear, verify that order.status and order.files fields match expected shapes (e.g., print_ready, page_selection_active, current_version).
- If relative time shows unexpected values, ensure created_at is a valid ISO timestamp.
- If currency formatting looks incorrect, confirm subtotal_peso is a number and locale settings are correct.
- For missing status labels, check that statusBadgeClass and statusLabel map the provided status code correctly.

**Section sources**
- [AdminOrdersPage.tsx:77-100](file://frontend/src/pages/AdminOrdersPage.tsx#L77-L100)
- [AdminOrdersPage.tsx:105-129](file://frontend/src/pages/AdminOrdersPage.tsx#L105-L129)
- [AdminOrdersPage.tsx:102-103](file://frontend/src/pages/AdminOrdersPage.tsx#L102-L103)
- [StatusBadge.tsx:1-33](file://frontend/src/components/StatusBadge.tsx#L1-L33)

## Conclusion
The OrderCard component delivers a clear, accessible, and responsive order listing experience. It prioritizes urgent attention items, provides concise summaries of files and pages, formats time and currency appropriately, and integrates smoothly with the surrounding page controls for filtering, searching, and pagination. Its modular dependencies keep the implementation maintainable and testable.