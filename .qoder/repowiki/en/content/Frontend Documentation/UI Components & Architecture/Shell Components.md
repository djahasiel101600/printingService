# Shell Components

<cite>
**Referenced Files in This Document**
- [AppShell.tsx](file://frontend/src/components/AppShell.tsx)
- [auth.tsx](file://frontend/src/components/auth.tsx)
- [AppShell.test.tsx](file://frontend/src/test/AppShell.test.tsx)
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
This document explains the shell layer that wraps application pages: the AppShell component, navigation configuration, role-based visibility, responsive layout, mobile drawer, and account controls. It also documents accessibility features such as skip links, keyboard navigation, and ARIA attributes. The goal is to help you extend navigation, add roles, and customize the shell without breaking existing behavior.

## Project Structure
The shell lives in a single React component file with small internal helpers for navigation rendering, user menu, avatar, and role badge. Authentication state comes from a context provider. Tests assert role-based visibility and mobile drawer behavior.

```mermaid
graph TB
subgraph "Frontend"
A["AppShell.tsx"]
B["auth.tsx"]
C["AppShell.test.tsx"]
end
A --> B
C --> A
C --> B
```

**Diagram sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [AppShell.test.tsx:1-183](file://frontend/src/test/AppShell.test.tsx#L1-L183)

**Section sources**
- [AppShell.tsx:1-531](file://frontend/src/components/AppShell.tsx#L1-L531)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [AppShell.test.tsx:1-183](file://frontend/src/test/AppShell.test.tsx#L1-L183)

## Core Components
- AppShell: Top-level layout with sticky header, main content area, footer, desktop navigation, mobile drawer, and user menu.
- NavItem: Interface describing a navigation entry (path, label, icon, exact match flag, and a show predicate).
- CUSTOMER_NAV and STAFF_NAV: Data-driven arrays of NavItem entries filtered by user role at render time.
- UserMenu: Dropdown for signed-in users with profile info, quick actions, and logout.
- Avatar: Displays user initials in a compact circle.
- UserBadge: Role indicator chip for staff/approver.

Key responsibilities:
- Filter navigation items based on user roles using predicates.
- Render different layouts for desktop vs mobile.
- Provide accessible landmarks, labels, and keyboard-friendly interactions.

**Section sources**
- [AppShell.tsx:46-126](file://frontend/src/components/AppShell.tsx#L46-L126)
- [AppShell.tsx:145-193](file://frontend/src/components/AppShell.tsx#L145-L193)
- [AppShell.tsx:287-357](file://frontend/src/components/AppShell.tsx#L287-L357)
- [AppShell.tsx:359-531](file://frontend/src/components/AppShell.tsx#L359-L531)

## Architecture Overview
The shell composes several UI primitives and reads authentication state from context. Navigation is data-driven and role-filtered before rendering. On small screens, navigation moves into a slide-out drawer; on larger screens, it appears inline or inside a dropdown when space is limited.

```mermaid
sequenceDiagram
participant Router as "React Router"
participant Shell as "AppShell"
participant Auth as "useAuth()"
participant Drawer as "Sheet/Drawer"
participant Menu as "UserMenu"
Router->>Shell : Mount shell
Shell->>Auth : Read current user
Auth-->>Shell : { user, loading }
Shell->>Shell : Filter CUSTOMER_NAV / STAFF_NAV via show()
alt Mobile
Shell->>Drawer : Render SheetContent with nav + auth
else Desktop
Shell->>Shell : Render inline NavLinks
Shell->>Menu : Render user menu if logged in
end
Shell-->>Router : Outlet renders page content
```

**Diagram sources**
- [AppShell.tsx:359-531](file://frontend/src/components/AppShell.tsx#L359-L531)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

## Detailed Component Analysis

### NavItem interface and navigation filtering
NavItem defines:
- to: target route path
- label: visible text
- icon: Lucide icon component
- end: whether to match only the exact path
- show(user): predicate returning true if the item should be visible for the current user

Filtering happens once per render:
- customerNav = CUSTOMER_NAV.filter(item => item.show(user))
- staffNav = STAFF_NAV.filter(item => item.show(user))

Role checks include:
- is_shop_admin
- is_approver
- can_review_orders
- presence of user (for guest handling)

```mermaid
flowchart TD
Start(["Render AppShell"]) --> LoadUser["Read user from useAuth()"]
LoadUser --> FilterC["Filter CUSTOMER_NAV with show(user)"]
FilterC --> FilterS["Filter STAFF_NAV with show(user)"]
FilterS --> Decide{"Any staff items?"}
Decide --> |No| RenderCustomer["Render customer links"]
Decide --> |Yes| RenderStaff["Render staff links or dropdown"]
RenderCustomer --> End(["Mount <Outlet />"])
RenderStaff --> End
```

**Diagram sources**
- [AppShell.tsx:46-126](file://frontend/src/components/AppShell.tsx#L46-L126)
- [AppShell.tsx:371-373](file://frontend/src/components/AppShell.tsx#L371-L373)

**Section sources**
- [AppShell.tsx:46-126](file://frontend/src/components/AppShell.tsx#L46-L126)
- [AppShell.tsx:371-373](file://frontend/src/components/AppShell.tsx#L371-L373)

### Responsive design patterns
- Mobile (< md): navigation is hidden behind a left-side Sheet (drawer). The trigger button is visible only on small screens.
- Desktop (>= md):
  - Customer links appear inline.
  - Staff tools collapse into a dropdown when there are multiple items; a single staff link stays inline.
  - Icons are shown on large screens to save horizontal space.

Accessibility highlights:
- Skip-to-content link with focus-visible styles.
- aria-labels on navigation triggers and menus.
- aria-current="page" on active dropdown items.
- sr-only descriptions for screen readers where appropriate.

**Section sources**
- [AppShell.tsx:375-516](file://frontend/src/components/AppShell.tsx#L375-L516)

### Mobile drawer implementation
- Controlled by local drawerOpen state.
- SheetTrigger opens the drawer; SheetContent contains:
  - Brand link
  - Scrollable navigation sections (customer and staff)
  - Account section (avatar, name, email, role badge, logout) or login/signup buttons for guests
- Closing behaviors:
  - Clicking a link closes the drawer
  - Route changes close the drawer and scroll to top unless a hash is present

```mermaid
stateDiagram-v2
[*] --> Closed
Closed --> Open : "Click menu button"
Open --> Closed : "Click link / Escape / Route change"
```

**Diagram sources**
- [AppShell.tsx:385-491](file://frontend/src/components/AppShell.tsx#L385-L491)

**Section sources**
- [AppShell.tsx:385-491](file://frontend/src/components/AppShell.tsx#L385-L491)

### UserMenu, Avatar, and UserBadge
- UserMenu:
  - Trigger shows avatar, display name, role badge, and chevron.
  - Dropdown includes My orders, Verify email (conditional), and Log out.
  - Uses aria-label for accessibility and conditional visibility based on user state.
- Avatar:
  - Renders initials derived from first_name or email.
  - Decorative with aria-hidden.
- UserBadge:
  - Shows “Staff” or “Approver” chips depending on flags.
  - Hidden for regular customers.

```mermaid
classDiagram
class AppShell {
+render()
}
class UserMenu {
+props.user
+props.logout()
}
class Avatar {
+props.user
}
class UserBadge {
+props.className
}
AppShell --> UserMenu : "renders when logged in"
UserMenu --> Avatar : "uses"
UserMenu --> UserBadge : "uses"
```

**Diagram sources**
- [AppShell.tsx:145-193](file://frontend/src/components/AppShell.tsx#L145-L193)
- [AppShell.tsx:287-357](file://frontend/src/components/AppShell.tsx#L287-L357)

**Section sources**
- [AppShell.tsx:145-193](file://frontend/src/components/AppShell.tsx#L145-L193)
- [AppShell.tsx:287-357](file://frontend/src/components/AppShell.tsx#L287-L357)

### Adding new navigation items
To add a new navigation item:
- Choose the correct array:
  - CUSTOMER_NAV for customer-facing routes
  - STAFF_NAV for staff/admin routes
- Add an object with:
  - to: route path
  - label: visible text
  - icon: a Lucide icon component
  - end: set true for parent-like paths that should not highlight children
  - show: a predicate checking user flags (e.g., is_shop_admin, is_approver, can_review_orders)

Examples:
- New customer link visible to all authenticated users:
  - Add to CUSTOMER_NAV with show: (u) => !!u
- New admin setting visible only to shop admins:
  - Add to STAFF_NAV with show: (u) => !!u?.is_shop_admin

After adding, the item automatically appears in both desktop and mobile views.

**Section sources**
- [AppShell.tsx:57-126](file://frontend/src/components/AppShell.tsx#L57-L126)

### Implementing role-based visibility
Visibility is controlled entirely by the show predicate. Keep logic centralized in these predicates rather than scattering conditionals across JSX. Common checks:
- Guest vs authenticated: !!user
- Approver access: user.is_approver && user.can_review_orders
- Admin access: user.is_shop_admin

Tests verify that:
- Signed-out visitors see only public customer links
- Regular customers do not see staff links
- Approvers see review queue but not pricing/staff management
- Shop admins see all staff destinations

**Section sources**
- [AppShell.tsx:57-126](file://frontend/src/components/AppShell.tsx#L57-L126)
- [AppShell.test.tsx:52-136](file://frontend/src/test/AppShell.test.tsx#L52-L136)

### Customizing the shell layout
You can adjust:
- Header height and spacing classes
- Max width and padding around content
- Breakpoints for showing/hiding icons and menus
- Drawer width and content ordering
- Footer content and branding

When customizing:
- Preserve skip-to-content link and its focus styles
- Keep aria-labels on navigation and triggers
- Ensure route changes still close the drawer and reset scroll position

**Section sources**
- [AppShell.tsx:375-531](file://frontend/src/components/AppShell.tsx#L375-L531)

## Dependency Analysis
AppShell depends on:
- react-router-dom for routing primitives (Link, NavLink, Outlet, useLocation)
- lucide-react for icons
- ui primitives (Button, Sheet, DropdownMenu)
- @/components/auth for user context

```mermaid
graph LR
AppShell["AppShell.tsx"] --> Router["react-router-dom"]
AppShell --> Icons["lucide-react"]
AppShell --> UI["ui components"]
AppShell --> Auth["@/components/auth"]
```

**Diagram sources**
- [AppShell.tsx:1-42](file://frontend/src/components/AppShell.tsx#L1-L42)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

**Section sources**
- [AppShell.tsx:1-42](file://frontend/src/components/AppShell.tsx#L1-L42)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)

## Performance Considerations
- Filtering is O(n) over nav arrays; arrays are small and stable, so cost is negligible.
- Icons are conditionally rendered based on size; this avoids unnecessary DOM nodes on small screens.
- Drawer state is local; no global state churn on route changes beyond closing the drawer.
- Avoid heavy computations inside show predicates; keep them simple boolean checks.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and fixes:
- Navigation does not update after login:
  - Ensure useAuth returns the updated user object; AppShell filters on each render.
- Links not highlighted:
  - Use end: true for parent routes like /admin to avoid highlighting child pages.
- Drawer remains open after navigation:
  - Route change handler closes the drawer and scrolls to top unless a hash is present.
- Accessibility warnings:
  - Confirm aria-labels on triggers and navigation landmarks.
  - Ensure skip-to-content link is present and focusable.

Validation via tests:
- Role-based visibility assertions cover visitor, customer, approver, and admin scenarios.
- Mobile drawer tests confirm open/close behavior and link availability.

**Section sources**
- [AppShell.tsx:359-531](file://frontend/src/components/AppShell.tsx#L359-L531)
- [AppShell.test.tsx:52-183](file://frontend/src/test/AppShell.test.tsx#L52-L183)

## Conclusion
AppShell centralizes layout, navigation, and account controls while keeping role-based visibility declarative through NavItem predicates. Its responsive design adapts to mobile with a drawer and to desktop with inline links or a dropdown. Accessibility is built in with skip links, ARIA attributes, and keyboard-friendly interactions. Extend navigation by editing CUSTOMER_NAV or STAFF_NAV and adding show predicates to control visibility.

[No sources needed since this section summarizes without analyzing specific files]