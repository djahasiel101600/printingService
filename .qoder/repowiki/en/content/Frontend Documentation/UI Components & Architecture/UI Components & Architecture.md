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
This document explains the React UI component architecture for the printing service frontend, focusing on layout management with AppShell, authentication guards via ProtectedRoute, and the shared authentication context. It covers component composition patterns, prop interfaces, state management, styling with Tailwind CSS and Shadcn UI primitives, responsive design, accessibility, lifecycle considerations, error boundaries, and performance optimization techniques.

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
```

**Diagram sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

**Section sources**
- [main.tsx:1-11](file://frontend/src/main.tsx#L1-L11)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Core Components
- AppShell: Layout shell providing header navigation, mobile drawer, user menu, and main content area. It composes customer and staff navigation based on role predicates and integrates Shadcn UI primitives (Button, Sheet, DropdownMenu).
- ProtectedRoute: Route-level guard that enforces authentication and role-based access (staff-only vs admin-only).
- Authentication Context (auth.tsx): Provides user state, loading status, login/register/setup/logout/refresh operations, and session restoration logic.

Key responsibilities:
- AppShell manages layout, responsive navigation, skip-to-content link, and user actions.
- ProtectedRoute centralizes auth checks and redirects to login when needed.
- Auth context encapsulates token handling, CSRF, legacy session exchange, and current user profile.

**Section sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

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
Entry->>App : Render <App />
App->>Router : Wrap Routes
App->>AuthCtx : Provide auth context
Router->>Shell : Render layout wrapper
Shell->>Page : Render Outlet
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

### Styling Approach with Tailwind CSS and Shadcn UI
- Tailwind configuration extends semantic tokens (primary, secondary, destructive, muted, accent, card, info, progress, attention, success, danger) mapped to CSS variables.
- Global base styles define theme variables and apply border defaults.
- Print media queries hide app chrome and reveal print-specific regions.
- Shadcn UI components are used throughout AppShell (Button, Sheet, DropdownMenu) and other pages.

```mermaid
graph LR
CSS["index.css<br/>CSS variables + @layer base"] --> TW["tailwind.config.js<br/>theme.extend.colors"]
TW --> UTILS["Tailwind Utilities"]
UTILS --> SHELL["AppShell.tsx<br/>className composition"]
UTILS --> UI["Shadcn UI components"]
```

**Diagram sources**
- [index.css:1-78](file://frontend/src/index.css#L1-L78)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)

**Section sources**
- [index.css:1-78](file://frontend/src/index.css#L1-L78)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)

### Responsive Design Patterns
- Mobile-first: drawer navigation below md, inline nav above md.
- Icon visibility controlled by breakpoints (hidden lg:block).
- Top bar hides auth buttons on mobile; drawer contains login/signup.
- Scroll-to-top behavior on navigation changes, preserving hash anchors.

**Section sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)

### Accessibility Compliance
- Skip-to-content link with focus styles.
- aria-labels on interactive elements (menu triggers, buttons).
- aria-hidden on decorative icons.
- Focus-visible rings for keyboard navigation.
- Semantic roles via native HTML elements and Shadcn primitives.

**Section sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)

### Component Usage Examples
- AppShell wraps all routes to provide consistent layout and navigation.
- RequireAuth wraps admin and staff-only routes to enforce access control.
- AuthProvider wraps the entire app to supply user state and auth operations.

Reference paths:
- AppShell usage: [App.tsx:54-159](file://frontend/src/App.tsx#L54-L159)
- RequireAuth usage: [App.tsx:73-155](file://frontend/src/App.tsx#L73-L155)
- AuthProvider usage: [App.tsx:49-164](file://frontend/src/App.tsx#L49-L164)

**Section sources**
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)

## Dependency Analysis
External dependencies relevant to UI architecture:
- React Router DOM for routing and navigation.
- TanStack Query for data fetching and caching.
- Sonner for toast notifications.
- Lucide React for icons.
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
STY["tailwind.config.js"] --> TWM
```

**Diagram sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [App.tsx:1-167](file://frontend/src/App.tsx#L1-L167)
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)

## Performance Considerations
- Use memoization for context values and expensive computations (already applied in auth context).
- Avoid unnecessary re-renders by keeping handlers stable and passing computed arrays down.
- Leverage React Query default options to limit retries and refetch behavior.
- Prefer conditional rendering and lazy loading for heavy pages where applicable.
- Keep navigation state minimal; close drawers on route changes to prevent stale overlays.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Stuck in loading state: Ensure auth provider restores session correctly and handles refresh failures. Verify token storage and CSRF setup.
- Unauthorized redirects: Confirm RequireAuth props (adminOnly/staffOnly) match backend roles. Check user flags like is_shop_admin and can_review_orders.
- Drawer not closing on navigation: Ensure useEffect resets drawer state on pathname/hash changes.
- Styling inconsistencies: Verify CSS variables in index.css and Tailwind theme mapping in tailwind.config.js.

**Section sources**
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [ProtectedRoute.tsx:1-28](file://frontend/src/components/ProtectedRoute.tsx#L1-L28)
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [index.css:1-78](file://frontend/src/index.css#L1-L78)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)

## Conclusion
The frontend architecture centers around a robust layout shell (AppShell), strict route guards (ProtectedRoute), and a centralized authentication context. Styling leverages Tailwind CSS with semantic tokens and Shadcn UI components for consistency and accessibility. The design supports responsive layouts, role-based navigation, and clean separation of concerns, enabling scalable growth and maintainable code.

[No sources needed since this section summarizes without analyzing specific files]