# UI Design System

<cite>
**Referenced Files in This Document**
- [tailwind.config.js](file://frontend/tailwind.config.js)
- [index.css](file://frontend/src/index.css)
- [package.json](file://frontend/package.json)
- [utils.ts](file://frontend/src/lib/utils.ts)
- [button.tsx](file://frontend/src/components/ui/button.tsx)
- [card.tsx](file://frontend/src/components/ui/card.tsx)
- [input.tsx](file://frontend/src/components/ui/input.tsx)
- [textarea.tsx](file://frontend/src/components/ui/textarea.tsx)
- [label.tsx](file://frontend/src/components/ui/label.tsx)
- [badge.tsx](file://frontend/src/components/ui/badge.tsx)
- [switch.tsx](file://frontend/src/components/ui/switch.tsx)
- [EmptyState.tsx](file://frontend/src/components/EmptyState.tsx)
- [QuoteBreakdown.tsx](file://frontend/src/components/QuoteBreakdown.tsx)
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
This document describes the UI design system built with Shadcn-style components, Tailwind CSS, and Radix primitives. It explains the component architecture, styling conventions, theme configuration, and how to use base UI components such as Button, Card, Input, and others. It also covers customization options, prop interfaces, styling approaches, guidelines for maintaining consistency, creating new components, extending the system, color schemes, typography, spacing, responsive breakpoints, and examples of composition and advanced usage patterns.

## Project Structure
The frontend is a Vite + React application using TypeScript. The design system lives under src/components/ui and is styled via Tailwind CSS with CSS custom properties for theming. Utility functions live under src/lib.

```mermaid
graph TB
A["frontend/package.json"] --> B["Tailwind CSS<br/>v3"]
A --> C["Radix Primitives"]
A --> D["class-variance-authority"]
A --> E["clsx / tailwind-merge"]
F["src/index.css"] --> G["CSS variables (theme tokens)"]
H["tailwind.config.js"] --> I["Semantic color mapping"]
J["src/components/ui/*"] --> K["Button, Card, Input, Badge, Switch, Label, Textarea"]
L["src/lib/utils.ts"] --> M["cn() utility"]
J --> L
```

**Diagram sources**
- [package.json:14-37](file://frontend/package.json#L14-L37)
- [index.css:5-40](file://frontend/src/index.css#L5-L40)
- [tailwind.config.js:1-68](file://frontend/tailwind.config.js#L1-L68)
- [utils.ts:1-6](file://frontend/src/lib/utils.ts#L1-L6)

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [index.css:1-78](file://frontend/src/index.css#L1-L78)
- [tailwind.config.js:1-68](file://frontend/tailwind.config.js#L1-L68)

## Core Components
Base components are implemented as small, focused React components that compose Tailwind classes through a shared cn utility. They follow consistent patterns:
- ForwardRef for accessibility and DOM refs
- className merging via cn
- Variant-driven styling where applicable (e.g., Button, Badge)
- Semantic color tokens from CSS variables

Key primitives include:
- Button: variant and size variants, optional asChild composition
- Card: container with header/title/description/content/footer parts
- Input and Textarea: form fields with focus ring and disabled states
- Label: accessible label primitive
- Badge: status chips with multiple variants
- Switch: toggle control using Radix

These components rely on semantic tokens defined in index.css and mapped into Tailwind colors in tailwind.config.js.

**Section sources**
- [button.tsx:1-47](file://frontend/src/components/ui/button.tsx#L1-L47)
- [card.tsx:1-51](file://frontend/src/components/ui/card.tsx#L1-L51)
- [input.tsx:1-22](file://frontend/src/components/ui/input.tsx#L1-L22)
- [textarea.tsx:1-21](file://frontend/src/components/ui/textarea.tsx#L1-L21)
- [label.tsx:1-17](file://frontend/src/components/ui/label.tsx#L1-L17)
- [badge.tsx:1-29](file://frontend/src/components/ui/badge.tsx#L1-L29)
- [switch.tsx:1-27](file://frontend/src/components/ui/switch.tsx#L1-L27)

## Architecture Overview
The design system follows a layered approach:
- Theme layer: CSS custom properties define brand and semantic tokens.
- Configuration layer: Tailwind maps those tokens to named utilities.
- Primitive layer: Small components encapsulate visual and interaction behavior.
- Composition layer: Higher-level features combine primitives (e.g., EmptyState, QuoteBreakdown).

```mermaid
graph TB
subgraph "Theme"
T1["CSS Variables<br/>--background, --primary, ..."]
T2["Semantic Tokens<br/>--info, --success, --danger, ..."]
end
subgraph "Configuration"
C1["tailwind.config.js<br/>colors.* -> hsl(var(--*))"]
C2["borderRadius<br/>lg/md/sm -> var(--radius)"]
end
subgraph "Primitives"
P1["Button"]
P2["Card"]
P3["Input"]
P4["Textarea"]
P5["Label"]
P6["Badge"]
P7["Switch"]
end
subgraph "Composition"
S1["EmptyState"]
S2["QuoteBreakdown"]
end
T1 --> C1
T2 --> C1
C1 --> P1
C1 --> P2
C1 --> P3
C1 --> P4
C1 --> P5
C1 --> P6
C1 --> P7
P1 --> S1
P2 --> S1
P3 --> S2
P4 --> S2
```

**Diagram sources**
- [index.css:5-40](file://frontend/src/index.css#L5-L40)
- [tailwind.config.js:1-68](file://frontend/tailwind.config.js#L1-L68)
- [button.tsx:1-47](file://frontend/src/components/ui/button.tsx#L1-L47)
- [card.tsx:1-51](file://frontend/src/components/ui/card.tsx#L1-L51)
- [input.tsx:1-22](file://frontend/src/components/ui/input.tsx#L1-L22)
- [textarea.tsx:1-21](file://frontend/src/components/ui/textarea.tsx#L1-L21)
- [label.tsx:1-17](file://frontend/src/components/ui/label.tsx#L1-L17)
- [badge.tsx:1-29](file://frontend/src/components/ui/badge.tsx#L1-L29)
- [switch.tsx:1-27](file://frontend/src/components/ui/switch.tsx#L1-L27)
- [EmptyState.tsx:1-41](file://frontend/src/components/EmptyState.tsx#L1-L41)
- [QuoteBreakdown.tsx:1-40](file://frontend/src/components/QuoteBreakdown.tsx#L1-L40)

## Detailed Component Analysis

### Button
- Purpose: Primary interactive element with consistent sizing, variants, and focus states.
- Variants: default, destructive, outline, secondary, ghost, link.
- Sizes: default, sm, lg, icon.
- Props: standard button attributes plus variant, size, and asChild for composition with other elements.
- Styling: class-variance-authority defines variants; Tailwind utilities provide transitions and focus rings.

```mermaid
classDiagram
class Button {
+variant : "default" | "destructive" | "outline" | "secondary" | "ghost" | "link"
+size : "default" | "sm" | "lg" | "icon"
+asChild : boolean
+className : string
+forwardRef()
}
```

**Diagram sources**
- [button.tsx:1-47](file://frontend/src/components/ui/button.tsx#L1-L47)

**Section sources**
- [button.tsx:1-47](file://frontend/src/components/ui/button.tsx#L1-L47)

### Card
- Purpose: Container for grouped content with clear sections.
- Parts: Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter.
- Styling: border, background, text token mapping, rounded corners, subtle shadow.

```mermaid
classDiagram
class Card {
+className : string
+forwardRef()
}
class CardHeader {
+className : string
+forwardRef()
}
class CardTitle {
+className : string
+forwardRef()
}
class CardDescription {
+className : string
+forwardRef()
}
class CardContent {
+className : string
+forwardRef()
}
class CardFooter {
+className : string
+forwardRef()
}
Card --> CardHeader : "contains"
Card --> CardTitle : "contains"
Card --> CardDescription : "contains"
Card --> CardContent : "contains"
Card --> CardFooter : "contains"
```

**Diagram sources**
- [card.tsx:1-51](file://frontend/src/components/ui/card.tsx#L1-L51)

**Section sources**
- [card.tsx:1-51](file://frontend/src/components/ui/card.tsx#L1-L51)

### Input and Textarea
- Purpose: Form inputs with consistent borders, padding, focus rings, and disabled states.
- Styling: uses border-input, placeholder:text-muted-foreground, focus-visible:ring-ring.
- Accessibility: supports all native input attributes; ref forwarding for integration.

```mermaid
flowchart TD
Start(["Render Input/Textarea"]) --> ApplyClasses["Apply base classes via cn()"]
ApplyClasses --> FocusRing{"Focus state?"}
FocusRing --> |Yes| Ring["Add focus-visible:ring-ring"]
FocusRing --> |No| Idle["Idle state"]
Idle --> Disabled{"Disabled?"}
Disabled --> |Yes| Opacity["Set opacity-50 and cursor-not-allowed"]
Disabled --> |No| Ready["Ready for user input"]
Ring --> Ready
Opacity --> Ready
Ready --> End(["User Interaction"])
```

**Diagram sources**
- [input.tsx:1-22](file://frontend/src/components/ui/input.tsx#L1-L22)
- [textarea.tsx:1-21](file://frontend/src/components/ui/textarea.tsx#L1-L21)

**Section sources**
- [input.tsx:1-22](file://frontend/src/components/ui/input.tsx#L1-L22)
- [textarea.tsx:1-21](file://frontend/src/components/ui/textarea.tsx#L1-L21)

### Label
- Purpose: Accessible label for form controls.
- Styling: small, medium weight, no line-height issues; peer-disabled styles for forms.

```mermaid
classDiagram
class Label {
+className : string
+forwardRef()
}
```

**Diagram sources**
- [label.tsx:1-17](file://frontend/src/components/ui/label.tsx#L1-L17)

**Section sources**
- [label.tsx:1-17](file://frontend/src/components/ui/label.tsx#L1-L17)

### Badge
- Purpose: Compact status indicators with multiple variants.
- Variants: default, secondary, destructive, outline.
- Styling: inline-flex, rounded-md, small padding, font-semibold, transition-colors.

```mermaid
classDiagram
class Badge {
+variant : "default" | "secondary" | "destructive" | "outline"
+className : string
}
```

**Diagram sources**
- [badge.tsx:1-29](file://frontend/src/components/ui/badge.tsx#L1-L29)

**Section sources**
- [badge.tsx:1-29](file://frontend/src/components/ui/badge.tsx#L1-L29)

### Switch
- Purpose: Toggle control using Radix primitives.
- States: checked/unchecked with primary vs input backgrounds; thumb translation.
- Accessibility: keyboard support via Radix; focus-visible ring.

```mermaid
stateDiagram-v2
[*] --> Unchecked
Unchecked --> Checked : "toggle"
Checked --> Unchecked : "toggle"
```

**Diagram sources**
- [switch.tsx:1-27](file://frontend/src/components/ui/switch.tsx#L1-L27)

**Section sources**
- [switch.tsx:1-27](file://frontend/src/components/ui/switch.tsx#L1-L27)

### Composition Examples

#### EmptyState
- Purpose: Instructional empty panel with optional icon, title, description, and action.
- Usage: Combine with Button or Link to guide users when there is no data.

```mermaid
sequenceDiagram
participant Page as "Page"
participant ES as "EmptyState"
participant Btn as "Button"
Page->>ES : Render with icon, title, description, action
ES->>Btn : Compose action if provided
Note over ES,Btn : Consistent muted tones and dashed border
```

**Diagram sources**
- [EmptyState.tsx:1-41](file://frontend/src/components/EmptyState.tsx#L1-L41)
- [button.tsx:1-47](file://frontend/src/components/ui/button.tsx#L1-L47)

**Section sources**
- [EmptyState.tsx:1-41](file://frontend/src/components/EmptyState.tsx#L1-L41)

#### QuoteBreakdown
- Purpose: Itemized price breakdown used across estimates, orders, and receipts.
- Composition: Uses formatting utilities and semantic tokens for consistent presentation.

```mermaid
sequenceDiagram
participant Parent as "Parent Component"
participant QB as "QuoteBreakdown"
participant Utils as "formatPeso/formatQuantityUnit"
Parent->>QB : Provide lines array
QB->>Utils : Format currency and units
QB-->>Parent : Render list with tone-specific styles
```

**Diagram sources**
- [QuoteBreakdown.tsx:1-40](file://frontend/src/components/QuoteBreakdown.tsx#L1-L40)
- [utils.ts:8-29](file://frontend/src/lib/utils.ts#L8-L29)

**Section sources**
- [QuoteBreakdown.tsx:1-40](file://frontend/src/components/QuoteBreakdown.tsx#L1-L40)
- [utils.ts:1-30](file://frontend/src/lib/utils.ts#L1-L30)

## Dependency Analysis
The design system depends on:
- Tailwind CSS for utility-first styling
- Radix Primitives for accessible, unstyled base components
- class-variance-authority for variant management
- clsx and tailwind-merge for robust className composition

```mermaid
graph LR
P["package.json dependencies"] --> T["tailwindcss"]
P --> R["@radix-ui/*"]
P --> CVA["class-variance-authority"]
P --> CLS["clsx"]
P --> TM["tailwind-merge"]
U["utils.ts"] --> CLS
U --> TM
BTN["button.tsx"] --> CVA
BTN --> CLS
BADGE["badge.tsx"] --> CVA
BADGE --> CLS
```

**Diagram sources**
- [package.json:14-37](file://frontend/package.json#L14-L37)
- [utils.ts:1-6](file://frontend/src/lib/utils.ts#L1-L6)
- [button.tsx:1-47](file://frontend/src/components/ui/button.tsx#L1-L47)
- [badge.tsx:1-29](file://frontend/src/components/ui/badge.tsx#L1-L29)

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [utils.ts:1-30](file://frontend/src/lib/utils.ts#L1-L30)

## Performance Considerations
- Keep component files small and focused to reduce bundle impact.
- Use Tailwind’s JIT compilation and avoid excessive custom CSS.
- Prefer semantic tokens and utility classes over heavy inline styles.
- Leverage Radix primitives for efficient, accessible interactions without extra overhead.
- Avoid unnecessary re-renders by memoizing composed components where appropriate.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Colors not applying: Ensure CSS variables are present in :root and Tailwind maps them correctly. Verify index.css and tailwind.config.js mappings.
- Focus ring missing: Confirm focus-visible:ring-ring is applied and that the component uses the cn utility for class merging.
- Disabled states not working: Check disabled:cursor-not-allowed and disabled:opacity-50 classes on inputs and buttons.
- Inconsistent radii: Ensure --radius is set and borderRadius utilities map to it.

**Section sources**
- [index.css:5-40](file://frontend/src/index.css#L5-L40)
- [tailwind.config.js:1-68](file://frontend/tailwind.config.js#L1-L68)
- [input.tsx:1-22](file://frontend/src/components/ui/input.tsx#L1-L22)
- [button.tsx:1-47](file://frontend/src/components/ui/button.tsx#L1-L47)

## Conclusion
This design system provides a cohesive, accessible, and customizable foundation using Tailwind CSS, Radix primitives, and a token-based theme. By following the established patterns—semantic tokens, variant-driven components, and consistent composition—you can maintain visual consistency, extend the system safely, and build complex UIs efficiently.

[No sources needed since this section summarizes without analyzing specific files]