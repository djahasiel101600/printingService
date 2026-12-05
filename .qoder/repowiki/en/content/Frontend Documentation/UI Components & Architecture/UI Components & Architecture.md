# UI Components & Architecture

<cite>
**Referenced Files in This Document**
- [main.tsx](file://frontend/src/main.tsx)
- [App.tsx](file://frontend/src/App.tsx)
- [index.css](file://frontend/src/index.css)
- [tailwind.config.js](file://frontend/tailwind.config.js)
- [package.json](file://frontend/package.json)
- [AppShell.tsx](file://frontend/src/components/AppShell.tsx)
- [ProtectedRoute.tsx](file://frontend/src/components/ProtectedRoute.tsx)
- [auth.tsx](file://frontend/src/components/auth.tsx)
- [PromotionBenefitBadge.tsx](file://frontend/src/components/PromotionBenefitBadge.tsx)
- [QuoteBreakdown.tsx](file://frontend/src/components/QuoteBreakdown.tsx)
- [PromotionOrderFields.tsx](file://frontend/src/components/PromotionOrderFields.tsx)
- [HomePage.tsx](file://frontend/src/pages/HomePage.tsx)
- [OfferPage.tsx](file://frontend/src/pages/OfferPage.tsx)
- [AdminPromotionsPage.tsx](file://frontend/src/pages/AdminPromotionsPage.tsx)
</cite>

## Update Summary
**Changes Made**
- Enhanced AppShell component with grouped staff navigation menu support using `groupItems` function for better organization
- Added scroll-aware header shadows that only appear when content scrolls beneath the header
- Improved avatar sizing with configurable sizes (sm/md) and enhanced visual hierarchy
- Better focus management with improved keyboard navigation and accessibility features
- Enhanced mobile drawer layouts with grouped staff navigation sections and improved touch targets
- Updated QuoteBreakdown component to display B1T1 delivery notes and bonus quantities with free piece indicators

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
This document explains the React UI component architecture for the printing service frontend, focusing on layout management with AppShell, authentication guards via ProtectedRoute, and the shared authentication context. It covers component composition patterns, prop interfaces, state management, styling with Tailwind CSS and Shadcn UI primitives, responsive design, accessibility, lifecycle considerations, error boundaries, and performance optimization techniques. The architecture now includes specialized components for promotional messaging, including the new PromotionBenefitBadge for Buy 1 Take 1 offers, and enhanced navigation with grouped staff menus and scroll-aware interactions.

## Project Structure
The frontend is a Vite + React application using TypeScript, Tailwind CSS, and Shadcn UI components built on Radix primitives. The entry point renders the root App component, which configures providers (React Query, Auth), sets up routing, and mounts the AppShell layout that wraps all pages.

```mermaid
graph TB
A["main.tsx"] --> B["App.tsx"]
B --> C["BrowserRouter"]
C --> D["AuthProvider"]
D --> E["AppShell.tsx"]
E --> F["Outlet (pages)"]
B --> G["RequireAuth (ProtectedRoute.tsx)"]
B --> H["QueryClientProvider"]
E --> I["PromotionBenefitBadge.tsx"]
I --> J["PromotionOrderFields.tsx"]
I --> K["HomePage.tsx"]
I --> L["OfferPage.tsx"]
E --> M["QuoteBreakdown.tsx"]
M --> N["B1T1 Bonus Display"]
```

**Diagram sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)

**Section sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Core Components
- AppShell: Layout shell providing header navigation, mobile drawer, user menu, and main content area. It composes customer and staff navigation based on role predicates and integrates Shadcn UI primitives (Button, Sheet, DropdownMenu). **Enhanced with grouped staff navigation, scroll-aware shadows, improved avatars, and better focus management.**
- ProtectedRoute: Route-level guard that enforces authentication and role-based access (staff-only vs admin-only).
- Authentication Context (auth.tsx): Provides user state, loading status, login/register/setup/logout/refresh operations, and session restoration logic.
- **PromotionBenefitBadge**: Specialized component for displaying Buy 1 Take 1 promotional messaging with gold pill badge interface. Renders conditional benefit labels and optional free units suffix.
- **QuoteBreakdown**: Enhanced quote breakdown component that displays B1T1 delivery notes and bonus quantities with free piece indicators.

Key responsibilities:
- AppShell manages layout, responsive navigation, skip-to-content link, and user actions with enhanced grouping and scroll awareness.
- ProtectedRoute centralizes auth checks and redirects to login when needed.
- Auth context encapsulates token handling, CSRF, legacy session exchange, and current user profile.
- **PromotionBenefitBadge provides consistent promotional messaging across customer-facing surfaces with accessible gift iconography.**
- **QuoteBreakdown handles both standard pricing and B1T1 bonus quantity display with contextual formatting.**

**Section sources**
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)

## Architecture Overview
High-level flow from app bootstrap to authenticated routes:

```mermaid
sequenceDiagram
participant Entry as "main.tsx"
participant App as "App.tsx"
participant Router as "BrowserRouter"
participant AuthCtx as "AuthProvider"
participant Shell as "AppShell"
participant Guard as "RequireAuth"
participant Page as "Page Component"
participant Badge as "PromotionBenefitBadge"
participant Quote as "QuoteBreakdown"
Entry->>App : Render <App />
App->>Router : Wrap Routes
App->>AuthCtx : Provide auth context
Router->>Shell : Render layout wrapper
Shell->>Page : Render Outlet
Page->>Badge : Render promotional badges
Page->>Quote : Render quote breakdown with B1T1
Router->>Guard : Wrap protected routes
Guard->>AuthCtx : Read user/loading
alt Not authenticated or insufficient role
Guard-->>Router : Navigate to /login
else Authenticated and authorized
Guard-->>Page : Render page
end
```

**Diagram sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)

## Detailed Component Analysis

### AppShell Component
AppShell provides:
- Sticky header with brand logo, primary navigation, staff tools dropdown, and user menu.
- Mobile drawer navigation using Sheet, with separate sections for customer and staff links.
- Skip-to-content link for keyboard accessibility.
- Role-aware navigation filtering using show predicates.
- Responsive behavior: icons hidden on small screens, drawer toggle visible below md.
- **Grouped staff navigation menu support with `groupItems` function for better organization.**
- **Scroll-aware header shadows that only appear when content scrolls beneath the header.**
- **Improved avatar sizing with configurable sizes (sm/md) and enhanced visual hierarchy.**
- **Better focus management with improved keyboard navigation and accessibility features.**
- **Enhanced mobile drawer layouts with grouped staff navigation sections and improved touch targets.**

Composition patterns:
- NavLinks renders NavLink items with consistent classes and icon visibility rules.
- StaffMenu collapses multiple staff links into a DropdownMenu when space is limited, **now with grouped organization**.
- UserMenu shows account details, email verification prompt, and logout action with **enhanced avatar sizing**.
- **groupItems function clusters consecutive staff navigation items by group label for better scannability.**

Prop interfaces and internal types:
- NavItem defines route target, label, icon, exact match flag, show predicate, and **optional group property for clustering**.
- Internal helpers compute active states and display names/initials.
- **Avatar component supports size variants (sm/md) for different contexts.**

State management:
- Drawer open state toggled by SheetTrigger and onNavigate callbacks.
- Navigation filters derived from useAuth user object.
- **Scroll state tracking for shadow effects with passive event listeners.**

Accessibility:
- Skip link, aria-labels on triggers and menus, aria-hidden on decorative icons, focus-visible ring styles.
- **Enhanced focus management with proper keyboard navigation and screen reader support.**

Styling approach:
- Tailwind utility classes combined with cn helper for conditional classes.
- Semantic color tokens defined in index.css and extended in tailwind.config.js.
- **Scroll-aware shadow transitions with smooth animations.**

Responsive design:
- Hidden/md:flex patterns for desktop nav; drawer for mobile.
- Icons hidden on small screens within top bar.
- **Enhanced mobile drawer with grouped navigation sections and improved touch targets.**

Lifecycle:
- useEffect closes drawer and scrolls to top on route change unless hash present.
- **Scroll event listener for header shadow effects with cleanup on unmount.**

Error handling:
- No direct network calls; relies on auth context for errors.

Performance:
- Memoized computations for filtered nav arrays.
- Avoids re-renders by passing stable handlers and computed values.
- **Passive scroll event listeners for optimal performance.**

```mermaid
classDiagram
class AppShell {
+state drawerOpen
+state scrolled
+render()
}
class NavLinks {
+props items
+props size
+props onNavigate
}
class StaffMenu {
+props items
+props groups
}
class UserMenu {
+props user
+props logout
+props avatarSize
}
class Avatar {
+props user
+props tone
+props size
}
class groupItems {
+params items
+returns groups
}
class AuthContext {
+user
+loading
+logout()
}
AppShell --> NavLinks : "renders"
AppShell --> StaffMenu : "renders"
AppShell --> UserMenu : "renders"
AppShell --> Avatar : "renders"
AppShell --> groupItems : "uses"
AppShell --> AuthContext : "consumes"
```

**Diagram sources**
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

**Section sources**
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)

### ProtectedRoute Component
ProtectedRoute enforces:
- Loading state while auth initializes.
- Redirect to login if no user.
- Admin-only check for owner-level configuration.
- Staff-only check for approvers and admins.

Props:
- children: ReactNode to render when authorized.
- adminOnly?: boolean to restrict to shop admins.
- staffOnly?: boolean to restrict to reviewers or admins.

Behavior:
- Uses useAuth to read user and loading.
- Uses useLocation to preserve destination for post-login redirect.

```mermaid
flowchart TD
Start(["Render RequireAuth"]) --> CheckLoading{"loading?"}
CheckLoading --> |Yes| ShowLoading["Show loading indicator"]
CheckLoading --> |No| CheckUser{"user exists?"}
CheckUser --> |No| RedirectLogin["Navigate to /login with state.from"]
CheckUser --> |Yes| CheckAdmin{"adminOnly?"}
CheckAdmin --> |Yes && !is_shop_admin| ShowAdminError["Show 'Admin access required'"]
CheckAdmin --> |No| CheckStaff{"staffOnly?"}
CheckStaff --> |Yes && !(can_review_orders || is_shop_admin)| ShowStaffError["Show 'Staff access required'"]
CheckStaff --> |No| RenderChildren["Render children"]
```

**Diagram sources**
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

**Section sources**
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)

### Authentication Context (auth.tsx)
Provides:
- Current user state and loading flag.
- login, register, setupAdmin, logout, refresh methods.
- Session restoration on mount, including legacy token exchange.
- Event listener for session expiration to clear local state.

Interfaces:
- AuthContextValue exposes user, loading, and CRUD-like auth operations.
- RegisterPayload and SetupPayload define form shapes for registration and first-run setup.

Integration points:
- Uses api client utilities for CSRF, token storage, and HTTP requests.
- Integrates with React Router via Navigate in ProtectedRoute.

Lifecycle:
- On mount, attempts to restore session via legacy token or refresh.
- Cleans up event listeners on unmount.

Error handling:
- Clears token and user on failures during refresh or logout.
- Graceful fallback when legacy session exchange fails.

```mermaid
sequenceDiagram
participant App as "App.tsx"
participant Provider as "AuthProvider"
participant API as "api client"
participant Storage as "token storage"
App->>Provider : Mount
Provider->>Storage : takeLegacyToken()
alt Legacy token present
Provider->>API : exchangeLegacySession(legacyToken)
API-->>Provider : session.user
Provider->>Storage : setToken(access)
else No legacy token
Provider->>API : GET /auth/me/
API-->>Provider : user
end
Provider->>Provider : setUser(user), setLoading(false)
Note over Provider : Expose login/register/setupAdmin/logout/refresh
```

**Diagram sources**
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

**Section sources**
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

### PromotionBenefitBadge Component
**New** The PromotionBenefitBadge component provides a specialized interface for displaying Buy 1 Take 1 promotional messaging with a gold pill badge design. It renders conditionally based on promotion benefit types and includes accessible gift iconography.

Key features:
- Conditional rendering: Only displays for `buy1take1` benefit type, returning null for other benefits (percentage, fixed_amount, free_product) to maintain existing page wording.
- Dynamic labeling: Uses `b1t1BenefitLabel()` helper to generate "Buy N, Get N Free" text based on quantity threshold.
- Optional free units suffix: Shows additional "· X free" text when free_units are known and greater than zero.
- Accessible design: Includes Gift icon with aria-hidden="true" and semantic pill styling.

Props interface:
- `benefit_type?: string`: Promotion benefit type (only "buy1take1" renders the badge)
- `b1t1_quantity_threshold?: number | null`: Quantity threshold for Buy 1 Take 1 calculation
- `free_units?: number`: Already applied free units shown as suffix
- `className?: string`: Additional CSS classes for customization

Usage patterns:
- Integrated in HomePage hero section for active promotions
- Used in OfferPage landing sections for detailed offer information  
- Applied in PromotionOrderFields to show applied promotions with discount amounts
- Utilized in AdminPromotionsPage through b1t1BenefitLabel for administrative views

```mermaid
classDiagram
class PromotionBenefitBadge {
+props benefit_type
+props b1t1_quantity_threshold
+props free_units
+props className
+render()
}
class b1t1BenefitLabel {
+params threshold
+returns string
}
class GoldPill {
+styles pill-gold
+colors gold theme
+accessibility aria-hidden
}
PromotionBenefitBadge --> b1t1BenefitLabel : "uses"
PromotionBenefitBadge --> GoldPill : "renders"
```

**Diagram sources**
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)

**Section sources**
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)

### QuoteBreakdown Component
**Enhanced** The QuoteBreakdown component provides itemized centavo-to-peso quote lines shared by estimates, orders and receipts. **Updated to display B1T1 delivery notes and bonus quantities with free piece indicators.**

Key features:
- **Bonus quantity display**: Shows additional free pieces from Buy 1 Take 1 offers with contextual formatting.
- **B1T1 delivery notes**: Displays "Free pieces included" for buy1take1 line items.
- **Conditional formatting**: Handles different line types (catalogue, promotion, buy1take1, standard) with appropriate labels and calculations.
- **Accessible presentation**: Uses semantic HTML structure with proper contrast and typography.

Props interface:
- `lines: QuoteLine[]`: Array of quote line items to display
- `className?: string`: Additional CSS classes for container customization
- `tone?: "default" | "receipt"`: Visual style variant for different contexts
- `title?: string`: Section title (defaults to "Price breakdown")
- `bonusQuantity?: number`: Free pieces from B1T1 offer to display as suffix

Behavior:
- **Early return pattern**: Returns null for empty line arrays to avoid unnecessary DOM nodes.
- **Smart discount detection**: Identifies both promotion and buy1take1 discounts with success styling.
- **Flexible unit formatting**: Handles different unit labels and quantity formatting.
- **Responsive design**: Adapts to different screen sizes with appropriate spacing and typography.

```mermaid
classDiagram
class QuoteBreakdown {
+props lines
+props className
+props tone
+props title
+props bonusQuantity
+render()
}
class baseLabel {
+params label
+returns cleanedLabel
}
class DiscountFormatter {
+handles promotion
+handles buy1take1
+formats negative values
}
QuoteBreakdown --> baseLabel : "uses"
QuoteBreakdown --> DiscountFormatter : "uses"
```

**Diagram sources**
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)

**Section sources**
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)

### Styling Approach with Tailwind CSS and Shadcn UI
- Tailwind configuration extends semantic tokens (primary, secondary, destructive, muted, accent, card, info, progress, attention, success, danger) mapped to CSS variables.
- Global base styles define theme variables and apply border defaults.
- Print media queries hide app chrome and reveal print-specific regions.
- Shadcn UI components are used throughout AppShell (Button, Sheet, DropdownMenu) and other pages.
- **Gold pill styling (.pill-gold) provides consistent promotional badge appearance with brand colors and typography.**
- **Scroll-aware shadow system with transition animations for header elements.**

```mermaid
graph LR
CSS["index.css<br/>CSS variables + @layer base"] --> TW["tailwind.config.js<br/>theme.extend.colors"]
TW --> UTILS["Tailwind Utilities"]
UTILS --> SHELL["AppShell.tsx<br/>className composition"]
UTILS --> UI["Shadcn UI components"]
UTILS --> BADGE["PromotionBenefitBadge<br/>.pill-gold styling"]
UTILS --> QUOTE["QuoteBreakdown<br/>discount styling"]
UTILS --> SHADOW["scroll-aware shadows"]
```

**Diagram sources**
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)

**Section sources**
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)

### Responsive Design Patterns
- Mobile-first: drawer navigation below md, inline nav above md.
- Icon visibility controlled by breakpoints (hidden lg:block).
- Top bar hides auth buttons on mobile; drawer contains login/signup.
- Scroll-to-top behavior on navigation changes, preserving hash anchors.
- **Promotion badges adapt to container width with w-fit class for flexible pill sizing.**
- **Enhanced mobile drawer with grouped navigation sections and improved touch targets.**
- **Scroll-aware header that adapts shadow presence based on content position.**

**Section sources**
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)

### Accessibility Compliance
- Skip-to-content link with focus styles.
- aria-labels on interactive elements (menu triggers, buttons).
- aria-hidden on decorative icons.
- Focus-visible rings for keyboard navigation.
- Semantic roles via native HTML elements and Shadcn primitives.
- **PromotionBenefitBadge uses aria-hidden="true" on decorative Gift icon for screen reader compatibility.**
- **Enhanced focus management with proper keyboard navigation and screen reader support.**
- **QuoteBreakdown uses semantic HTML structure with proper contrast and typography.**

**Section sources**
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)

### Component Usage Examples
- AppShell wraps all routes to provide consistent layout and navigation.
- RequireAuth wraps admin and staff-only routes to enforce access control.
- AuthProvider wraps the entire app to supply user state and auth operations.
- **PromotionBenefitBadge integrates across customer-facing surfaces:**
  - HomePage hero section for active promotions
  - OfferPage landing sections for detailed offer information
  - PromotionOrderFields for applied promotion display
  - AdminPromotionsPage through b1t1BenefitLabel helper
- **QuoteBreakdown displays pricing with B1T1 bonus quantities:**
  - CatalogueOrderFields for order quotes with bonus quantities
  - Order detail pages for final pricing breakdown
  - Receipt generation with formatted discount display

Reference paths:
- AppShell usage: [App.tsx:54-159](file://frontend/src/App.tsx#L54-L159)
- RequireAuth usage: [App.tsx:73-155](file://frontend/src/App.tsx#L73-L155)
- AuthProvider usage: [App.tsx:49-164](file://frontend/src/App.tsx#L49-L164)
- **PromotionBenefitBadge usage: [HomePage.tsx:177-180](file://frontend/src/pages/HomePage.tsx#L177-L180), [OfferPage.tsx:54-58](file://frontend/src/pages/OfferPage.tsx#L54-L58), [PromotionOrderFields.tsx:83](file://frontend/src/components/PromotionOrderFields.tsx#L83)**
- **QuoteBreakdown usage: [CatalogueOrderFields.tsx:292](file://frontend/src/components/CatalogueOrderFields.tsx#L292)**

**Section sources**
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [HomePage.tsx:170-195](file://frontend/src/pages/HomePage.tsx#L170-L195)
- [OfferPage.tsx:50-70](file://frontend/src/pages/OfferPage.tsx#L50-L70)
- [PromotionOrderFields.tsx:79-90](file://frontend/src/components/PromotionOrderFields.tsx#L79-L90)
- [CatalogueOrderFields.tsx:290-295](file://frontend/src/components/CatalogueOrderFields.tsx#L290-L295)

## Dependency Analysis
External dependencies relevant to UI architecture:
- React Router DOM for routing and navigation.
- TanStack Query for data fetching and caching.
- Sonner for toast notifications.
- Lucide React for icons (including Gift icon for promotional badges).
- Radix UI primitives powering Shadcn components.
- Tailwind CSS for styling.

```mermaid
graph TB
PKG["package.json<br/>dependencies"] --> RR["react-router-dom"]
PKG --> RQ["@tanstack/react-query"]
PKG --> SON["sonner"]
PKG --> LUC["lucide-react"]
PKG --> RADIX["@radix-ui/*"]
PKG --> TWM["tailwindcss"]
APP["App.tsx"] --> RR
APP --> RQ
APP --> SON
SHELL["AppShell.tsx"] --> LUC
SHELL --> RADIX
BADGE["PromotionBenefitBadge.tsx"] --> LUC
QUOTE["QuoteBreakdown.tsx"] --> UTILS
STY["tailwind.config.js"] --> TWM
```

**Diagram sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)

## Performance Considerations
- Use memoization for context values and expensive computations (already applied in auth context).
- Avoid unnecessary re-renders by keeping handlers stable and passing computed arrays down.
- Leverage React Query default options to limit retries and refetch behavior.
- Prefer conditional rendering and lazy loading for heavy pages where applicable.
- Keep navigation state minimal; close drawers on route changes to prevent stale overlays.
- **PromotionBenefitBadge uses early return pattern for non-buy1take1 benefits to avoid unnecessary rendering.**
- **QuoteBreakdown uses early return pattern for empty line arrays to optimize DOM rendering.**
- **AppShell uses passive scroll event listeners for optimal performance.**
- **Grouped navigation reduces re-rendering overhead by organizing staff links efficiently.**

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Stuck in loading state: Ensure auth provider restores session correctly and handles refresh failures. Verify token storage and CSRF setup.
- Unauthorized redirects: Confirm RequireAuth props (adminOnly/staffOnly) match backend roles. Check user flags like is_shop_admin and can_review_orders.
- Drawer not closing on navigation: Ensure useEffect resets drawer state on pathname/hash changes.
- Styling inconsistencies: Verify CSS variables in index.css and Tailwind theme mapping in tailwind.config.js.
- **Promotion badge not displaying: Check that benefit_type equals "buy1take1" and verify b1t1_quantity_threshold is properly passed. Ensure .pill-gold CSS class is available in index.css.**
- **Quote breakdown not showing bonus quantities: Verify bonusQuantity prop is passed correctly and formatQuantityUnit helper is working. Check that B1T1 line items have proper kind classification.**
- **Header shadow not appearing: Ensure scroll event listener is attached and window.scrollY is being tracked. Verify shadow-brand CSS variable is defined.**
- **Grouped navigation not working: Check that NavItem objects have proper group properties and groupItems function is processing them correctly.**

**Section sources**
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [AppShell.tsx:1-710](file://frontend/src/components/AppShell.tsx#L1-L710)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)
- [QuoteBreakdown.tsx:1-93](file://frontend/src/components/QuoteBreakdown.tsx#L1-L93)

## Conclusion
The frontend architecture centers around a robust layout shell (AppShell), strict route guards (ProtectedRoute), and a centralized authentication context. The recent enhancements include grouped staff navigation menus for better organization, scroll-aware header shadows for improved visual feedback, enhanced avatar sizing for better visual hierarchy, improved focus management for accessibility, and enhanced mobile drawer layouts with organized navigation sections. The addition of specialized components like PromotionBenefitBadge and the enhanced QuoteBreakdown component further strengthens the promotional messaging system with consistent gold pill badge styling, accessible design, and B1T1 bonus quantity display. Styling leverages Tailwind CSS with semantic tokens and Shadcn UI components for consistency and accessibility. The design supports responsive layouts, role-based navigation, clean separation of concerns, and scalable growth with maintainable code patterns.

[No sources needed since this section summarizes without analyzing specific files]