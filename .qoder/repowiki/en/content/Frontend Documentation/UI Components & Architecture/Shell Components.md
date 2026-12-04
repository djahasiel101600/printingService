# Shell Components

<cite>
**Referenced Files in This Document**
- [AppShell.tsx](file://frontend/src/components/AppShell.tsx)
- [auth.tsx](file://frontend/src/components/auth.tsx)
- [index.css](file://frontend/src/index.css)
- [tailwind.config.js](file://frontend/tailwind.config.js)
- [AppShell.test.tsx](file://frontend/src/test/AppShell.test.tsx)
</cite>

## Update Summary
**Changes Made**
- Updated navigation header styling section to document solid blue gradient band and brand-aware design
- Enhanced Avatar and UserBadge component documentation with brand-aware tone system
- Added detailed explanation of CSS custom properties and brand tokens
- Updated responsive design patterns with new focus states and accessibility improvements
- Expanded troubleshooting guide with brand-specific styling considerations

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Brand Design System](#brand-design-system)
7. [Dependency Analysis](#dependency-analysis)
8. [Performance Considerations](#performance-considerations)
9. [Troubleshooting Guide](#troubleshooting-guide)
10. [Conclusion](#conclusion)

## Introduction
This document explains the shell layer that wraps application pages: the AppShell component, navigation configuration, role-based visibility, responsive layout, mobile drawer, and account controls. The shell features a redesigned navigation header with a solid blue gradient band, white text, gold base line, enhanced navigation link styling, brand-aware avatar and user badge components, updated logo implementation with gold accents, and improved focus states with white ring outlines. It also documents accessibility features such as skip links, keyboard navigation, and ARIA attributes. The goal is to help you extend navigation, add roles, and customize the shell without breaking existing behavior.

## Project Structure
The shell lives in a single React component file with small internal helpers for navigation rendering, user menu, avatar, and role badge. Authentication state comes from a context provider. Tests assert role-based visibility and mobile drawer behavior. Brand styling is defined through CSS custom properties and Tailwind configuration.

```mermaid
graph TB
subgraph "Frontend"
A["AppShell.tsx"]
B["auth.tsx"]
C["index.css"]
D["tailwind.config.js"]
E["AppShell.test.tsx"]
end
A --> B
A --> C
A --> D
E --> A
E --> B
```

**Diagram sources**
- [AppShell.tsx:1-585](file://frontend/src/components/AppShell.tsx#L1-L585)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [AppShell.test.tsx:1-183](file://frontend/src/test/AppShell.test.tsx#L1-L183)

**Section sources**
- [AppShell.tsx:1-585](file://frontend/src/components/AppShell.tsx#L1-L585)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [AppShell.test.tsx:1-183](file://frontend/src/test/AppShell.test.tsx#L1-L183)

## Core Components
- AppShell: Top-level layout with sticky header featuring brand gradient, main content area, footer, desktop navigation, mobile drawer, and user menu.
- NavItem: Interface describing a navigation entry (path, label, icon, exact match flag, and a show predicate).
- CUSTOMER_NAV and STAFF_NAV: Data-driven arrays of NavItem entries filtered by user role at render time.
- UserMenu: Dropdown for signed-in users with profile info, quick actions, and logout.
- Avatar: Displays user initials in a compact circle with brand-aware tones.
- UserBadge: Role indicator chip for staff/approver with brand-aware styling.

Key responsibilities:
- Filter navigation items based on user roles using predicates.
- Render different layouts for desktop vs mobile.
- Provide accessible landmarks, labels, and keyboard-friendly interactions.
- Apply brand-consistent styling across all interactive elements.

**Section sources**
- [AppShell.tsx:46-126](file://frontend/src/components/AppShell.tsx#L46-L126)
- [AppShell.tsx:145-193](file://frontend/src/components/AppShell.tsx#L145-L193)
- [AppShell.tsx:287-357](file://frontend/src/components/AppShell.tsx#L287-L357)
- [AppShell.tsx:359-585](file://frontend/src/components/AppShell.tsx#L359-L585)

## Architecture Overview
The shell composes several UI primitives and reads authentication state from context. Navigation is data-driven and role-filtered before rendering. On small screens, navigation moves into a slide-out drawer; on larger screens, it appears inline or inside a dropdown when space is limited. All components follow the brand design system with consistent color tokens and spacing.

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
Shell->>Shell : Render inline NavLinks with brand styling
Shell->>Menu : Render user menu if logged in
end
Shell-->>Router : Outlet renders page content
```

**Diagram sources**
- [AppShell.tsx:359-585](file://frontend/src/components/AppShell.tsx#L359-L585)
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
- [AppShell.tsx:414-415](file://frontend/src/components/AppShell.tsx#L414-L415)

**Section sources**
- [AppShell.tsx:46-126](file://frontend/src/components/AppShell.tsx#L46-L126)
- [AppShell.tsx:414-415](file://frontend/src/components/AppShell.tsx#L414-L415)

### Responsive design patterns
- Mobile (< md): navigation is hidden behind a left-side Sheet (drawer). The trigger button is visible only on small screens.
- Desktop (>= md):
  - Customer links appear inline with brand styling.
  - Staff tools collapse into a dropdown when there are multiple items; a single staff link stays inline.
  - Icons are shown on large screens to save horizontal space.

Accessibility highlights:
- Skip-to-content link with focus-visible styles and white ring outline.
- aria-labels on navigation triggers and menus.
- aria-current="page" on active dropdown items.
- sr-only descriptions for screen readers where appropriate.
- White ring focus states for brand background elements.

**Section sources**
- [AppShell.tsx:418-585](file://frontend/src/components/AppShell.tsx#L418-L585)

### Mobile drawer implementation
- Controlled by local drawerOpen state.
- SheetTrigger opens the drawer; SheetContent contains:
  - Brand link with gold accent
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
- [AppShell.tsx:432-535](file://frontend/src/components/AppShell.tsx#L432-L535)

**Section sources**
- [AppShell.tsx:432-535](file://frontend/src/components/AppShell.tsx#L432-L535)

### UserMenu, Avatar, and UserBadge
- UserMenu:
  - Trigger shows avatar, display name, role badge, and chevron with brand styling.
  - Dropdown includes My orders, Verify email (conditional), and Log out.
  - Uses aria-label for accessibility and conditional visibility based on user state.
- Avatar:
  - Renders initials derived from first_name or email.
  - Supports brand-aware tones (brand/light) for different backgrounds.
  - Decorative with aria-hidden.
- UserBadge:
  - Shows "Staff" or "Approver" chips depending on flags.
  - Hidden for regular customers.
  - Uses brand-aware tones for consistent appearance across different backgrounds.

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
+props.tone
}
class UserBadge {
+props.className
+props.tone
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

After adding, the item automatically appears in both desktop and mobile views with brand-consistent styling.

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
- Maintain brand gradient and gold base line styling
- Use brand-aware tone system for Avatar and UserBadge components

**Section sources**
- [AppShell.tsx:418-585](file://frontend/src/components/AppShell.tsx#L418-L585)

## Brand Design System
The shell implements a comprehensive brand design system with consistent visual identity across all components.

### Color Tokens and Gradients
- **Primary**: Royal blue (#3B82F6) used for brand actions
- **Gold**: Highlight color (#F59E0B) for premium elements
- **Brand Gradient**: Three-stop gradient from deep blue to bright blue
- **Brand Wash**: Subtle blue wash for panels
- **Status Colors**: Semantic colors for success, warning, error states

### Brand Components
- **brand-gradient**: Solid blue gradient background for headers
- **brand-base-line**: Gold accent line under brand surfaces
- **brand-shadow**: Blue-tinted elevation shadows
- **pill-gold**: Gold highlight pills for premium elements

### Focus States and Accessibility
- White ring outlines for brand background elements
- Consistent focus indicators across all interactive elements
- Screen reader support with proper ARIA attributes
- Keyboard navigation throughout the interface

**Section sources**
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)

## Dependency Analysis
AppShell depends on:
- react-router-dom for routing primitives (Link, NavLink, Outlet, useLocation)
- lucide-react for icons
- ui primitives (Button, Sheet, DropdownMenu)
- @/components/auth for user context
- CSS custom properties for brand styling

```mermaid
graph LR
AppShell["AppShell.tsx"] --> Router["react-router-dom"]
AppShell --> Icons["lucide-react"]
AppShell --> UI["ui components"]
AppShell --> Auth["@/components/auth"]
AppShell --> CSS["CSS Custom Properties"]
```

**Diagram sources**
- [AppShell.tsx:1-42](file://frontend/src/components/AppShell.tsx#L1-L42)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)

**Section sources**
- [AppShell.tsx:1-42](file://frontend/src/components/AppShell.tsx#L1-L42)
- [auth.tsx:1-150](file://frontend/src/components/auth.tsx#L1-L150)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)

## Performance Considerations
- Filtering is O(n) over nav arrays; arrays are small and stable, so cost is negligible.
- Icons are conditionally rendered based on size; this avoids unnecessary DOM nodes on small screens.
- Drawer state is local; no global state churn on route changes beyond closing the drawer.
- Avoid heavy computations inside show predicates; keep them simple boolean checks.
- Brand styling uses CSS custom properties for optimal performance.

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
- Brand styling issues:
  - Verify CSS custom properties are properly defined in index.css
  - Check that brand-gradient and brand-base-line classes are applied correctly
  - Ensure Avatar and UserBadge use appropriate tone values (brand/light)
- Focus state problems:
  - Confirm white ring outlines are visible on brand backgrounds
  - Test focus states across different browsers and devices

Validation via tests:
- Role-based visibility assertions cover visitor, customer, approver, and admin scenarios.
- Mobile drawer tests confirm open/close behavior and link availability.

**Section sources**
- [AppShell.tsx:418-585](file://frontend/src/components/AppShell.tsx#L418-L585)
- [AppShell.test.tsx:52-183](file://frontend/src/test/AppShell.test.tsx#L52-183)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)

## Conclusion
AppShell centralizes layout, navigation, and account controls while keeping role-based visibility declarative through NavItem predicates. Its responsive design adapts to mobile with a drawer and to desktop with inline links or a dropdown. The shell features a redesigned navigation header with brand-consistent styling including a solid blue gradient band, white text, gold base line, enhanced navigation link styling, brand-aware avatar and user badge components, updated logo implementation with gold accents, and improved focus states with white ring outlines. Accessibility is built in with skip links, ARIA attributes, and keyboard-friendly interactions. Extend navigation by editing CUSTOMER_NAV or STAFF_NAV and adding show predicates to control visibility.