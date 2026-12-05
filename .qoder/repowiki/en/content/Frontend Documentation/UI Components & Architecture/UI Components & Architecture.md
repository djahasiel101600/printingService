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
- [PromotionOrderFields.tsx](file://frontend/src/components/PromotionOrderFields.tsx)
- [HomePage.tsx](file://frontend/src/pages/HomePage.tsx)
- [OfferPage.tsx](file://frontend/src/pages/OfferPage.tsx)
- [AdminPromotionsPage.tsx](file://frontend/src/pages/AdminPromotionsPage.tsx)
</cite>

## Update Summary
**Changes Made**
- Added new section documenting the PromotionBenefitBadge component for Buy 1 Take 1 promotional messaging
- Updated component composition patterns to include promotion badge integration
- Enhanced styling approach section with gold pill badge CSS implementation
- Added usage examples showing how the component integrates across different pages
- Updated dependency analysis to reflect new component relationships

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
This document explains the React UI component architecture for the printing service frontend, focusing on layout management with AppShell, authentication guards via ProtectedRoute, and the shared authentication context. It covers component composition patterns, prop interfaces, state management, styling with Tailwind CSS and Shadcn UI primitives, responsive design, accessibility, lifecycle considerations, error boundaries, and performance optimization techniques. The architecture now includes specialized components for promotional messaging, including the new PromotionBenefitBadge for Buy 1 Take 1 offers.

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
```

**Diagram sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)

**Section sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Core Components
- AppShell: Layout shell providing header navigation, mobile drawer, user menu, and main content area. It composes customer and staff navigation based on role predicates and integrates Shadcn UI primitives (Button, Sheet, DropdownMenu).
- ProtectedRoute: Route-level guard that enforces authentication and role-based access (staff-only vs admin-only).
- Authentication Context (auth.tsx): Provides user state, loading status, login/register/setup/logout/refresh operations, and session restoration logic.
- **PromotionBenefitBadge**: Specialized component for displaying Buy 1 Take 1 promotional messaging with gold pill badge interface. Renders conditional benefit labels and optional free units suffix.

Key responsibilities:
- AppShell manages layout, responsive navigation, skip-to-content link, and user actions.
- ProtectedRoute centralizes auth checks and redirects to login when needed.
- Auth context encapsulates token handling, CSRF, legacy session exchange, and current user profile.
- **PromotionBenefitBadge provides consistent promotional messaging across customer-facing surfaces with accessible gift iconography.**

**Section sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)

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
Entry->>App : Render <App />
App->>Router : Wrap Routes
App->>AuthCtx : Provide auth context
Router->>Shell : Render layout wrapper
Shell->>Page : Render Outlet
Page->>Badge : Render promotional badges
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
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)

## Detailed Component Analysis

### AppShell Component
AppShell provides:
- Sticky header with brand logo, primary navigation, staff tools dropdown, and user menu.
- Mobile drawer navigation using Sheet, with separate sections for customer and staff links.
- Skip-to-content link for keyboard accessibility.
- Role-aware navigation filtering using show predicates.
- Responsive behavior: icons hidden on small screens, drawer toggle visible below md.

Composition patterns:
- NavLinks renders NavLink items with consistent classes and icon visibility rules.
- StaffMenu collapses multiple staff links into a DropdownMenu when space is limited.
- UserMenu shows account details, email verification prompt, and logout action.

Prop interfaces and internal types:
- NavItem defines route target, label, icon, exact match flag, and show predicate.
- Internal helpers compute active states and display names/initials.

State management:
- Drawer open state toggled by SheetTrigger and onNavigate callbacks.
- Navigation filters derived from useAuth user object.

Accessibility:
- Skip link, aria-labels on triggers and menus, aria-hidden on decorative icons, focus-visible ring styles.

Styling approach:
- Tailwind utility classes combined with cn helper for conditional classes.
- Semantic color tokens defined in index.css and extended in tailwind.config.js.

Responsive design:
- Hidden/md:flex patterns for desktop nav; drawer for mobile.
- Icons hidden on small screens within top bar.

Lifecycle:
- useEffect closes drawer and scrolls to top on route change unless hash present.

Error handling:
- No direct network calls; relies on auth context for errors.

Performance:
- Memoized computations for filtered nav arrays.
- Avoids re-renders by passing stable handlers and computed values.

```mermaid
classDiagram
class AppShell {
+state drawerOpen
+render()
}
class NavLinks {
+props items
+props size
+props onNavigate
}
class StaffMenu {
+props items
}
class UserMenu {
+props user
+props logout
}
class AuthContext {
+user
+loading
+logout()
}
AppShell --> NavLinks : "renders"
AppShell --> StaffMenu : "renders"
AppShell --> UserMenu : "renders"
AppShell --> AuthContext : "consumes"
```

**Diagram sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

**Section sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)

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

### Styling Approach with Tailwind CSS and Shadcn UI
- Tailwind configuration extends semantic tokens (primary, secondary, destructive, muted, accent, card, info, progress, attention, success, danger) mapped to CSS variables.
- Global base styles define theme variables and apply border defaults.
- Print media queries hide app chrome and reveal print-specific regions.
- Shadcn UI components are used throughout AppShell (Button, Sheet, DropdownMenu) and other pages.
- **Gold pill styling (.pill-gold) provides consistent promotional badge appearance with brand colors and typography.**

```mermaid
graph LR
CSS["index.css<br/>CSS variables + @layer base"] --> TW["tailwind.config.js<br/>theme.extend.colors"]
TW --> UTILS["Tailwind Utilities"]
UTILS --> SHELL["AppShell.tsx<br/>className composition"]
UTILS --> UI["Shadcn UI components"]
UTILS --> BADGE["PromotionBenefitBadge<br/>.pill-gold styling"]
```

**Diagram sources**
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)

**Section sources**
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)

### Responsive Design Patterns
- Mobile-first: drawer navigation below md, inline nav above md.
- Icon visibility controlled by breakpoints (hidden lg:block).
- Top bar hides auth buttons on mobile; drawer contains login/signup.
- Scroll-to-top behavior on navigation changes, preserving hash anchors.
- **Promotion badges adapt to container width with w-fit class for flexible pill sizing.**

**Section sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)

### Accessibility Compliance
- Skip-to-content link with focus styles.
- aria-labels on interactive elements (menu triggers, buttons).
- aria-hidden on decorative icons.
- Focus-visible rings for keyboard navigation.
- Semantic roles via native HTML elements and Shadcn primitives.
- **PromotionBenefitBadge uses aria-hidden="true" on decorative Gift icon for screen reader compatibility.**

**Section sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)

### Component Usage Examples
- AppShell wraps all routes to provide consistent layout and navigation.
- RequireAuth wraps admin and staff-only routes to enforce access control.
- AuthProvider wraps the entire app to supply user state and auth operations.
- **PromotionBenefitBadge integrates across customer-facing surfaces:**
  - HomePage hero section for active promotions
  - OfferPage landing sections for detailed offer information
  - PromotionOrderFields for applied promotion display
  - AdminPromotionsPage through b1t1BenefitLabel helper

Reference paths:
- AppShell usage: [App.tsx:54-159](file://frontend/src/App.tsx#L54-L159)
- RequireAuth usage: [App.tsx:73-155](file://frontend/src/App.tsx#L73-L155)
- AuthProvider usage: [App.tsx:49-164](file://frontend/src/App.tsx#L49-L164)
- **PromotionBenefitBadge usage: [HomePage.tsx:177-180](file://frontend/src/pages/HomePage.tsx#L177-L180), [OfferPage.tsx:54-58](file://frontend/src/pages/OfferPage.tsx#L54-L58), [PromotionOrderFields.tsx:83](file://frontend/src/components/PromotionOrderFields.tsx#L83)**

**Section sources**
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [HomePage.tsx:170-195](file://frontend/src/pages/HomePage.tsx#L170-L195)
- [OfferPage.tsx:50-70](file://frontend/src/pages/OfferPage.tsx#L50-L70)
- [PromotionOrderFields.tsx:79-90](file://frontend/src/components/PromotionOrderFields.tsx#L79-L90)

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
STY["tailwind.config.js"] --> TWM
```

**Diagram sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)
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

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Stuck in loading state: Ensure auth provider restores session correctly and handles refresh failures. Verify token storage and CSRF setup.
- Unauthorized redirects: Confirm RequireAuth props (adminOnly/staffOnly) match backend roles. Check user flags like is_shop_admin and can_review_orders.
- Drawer not closing on navigation: Ensure useEffect resets drawer state on pathname/hash changes.
- Styling inconsistencies: Verify CSS variables in index.css and Tailwind theme mapping in tailwind.config.js.
- **Promotion badge not displaying: Check that benefit_type equals "buy1take1" and verify b1t1_quantity_threshold is properly passed. Ensure .pill-gold CSS class is available in index.css.**

**Section sources**
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)
- [PromotionBenefitBadge.tsx:1-47](file://frontend/src/components/PromotionBenefitBadge.tsx#L1-L47)

## Conclusion
The frontend architecture centers around a robust layout shell (AppShell), strict route guards (ProtectedRoute), and a centralized authentication context. The addition of specialized components like PromotionBenefitBadge enhances the promotional messaging system with consistent gold pill badge styling and accessible design. Styling leverages Tailwind CSS with semantic tokens and Shadcn UI components for consistency and accessibility. The design supports responsive layouts, role-based navigation, clean separation of concerns, and scalable growth with maintainable code patterns.

[No sources needed since this section summarizes without analyzing specific files]