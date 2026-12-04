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

## Update Summary
**Changes Made**
- Updated brand color scheme documentation to reflect royal blue primary and gold accent colors
- Added comprehensive CSS custom properties redesign with HSL tokens documentation
- Documented new component layer with brand gradients, shadows, and pill styles
- Updated Tailwind configuration documentation for brand colors and new utilities
- Enhanced button component documentation with new gold variant and rounded-pill shapes
- Updated badge component documentation with new variants including gold, brand, and soft
- Added card component styling updates with rounded-2xl and shadow-card
- Added new section on brand design tokens and visual identity system

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Brand Design Tokens](#brand-design-tokens)
4. [Core Components](#core-components)
5. [Architecture Overview](#architecture-overview)
6. [Detailed Component Analysis](#detailed-component-analysis)
7. [Dependency Analysis](#dependency-analysis)
8. [Performance Considerations](#performance-considerations)
9. [Troubleshooting Guide](#troubleshooting-guide)
10. [Conclusion](#conclusion)

## Introduction
This document describes the UI design system built with Shadcn-style components, Tailwind CSS, and Radix primitives. The system features a comprehensive visual identity overhaul with a royal blue primary color scheme, gold accents, and HSL-based CSS custom properties. It explains the component architecture, styling conventions, theme configuration, and how to use base UI components such as Button, Card, Input, and others. The design system now includes brand-specific gradients, shadows, pill shapes, and semantic color tokens that ensure consistent visual language across all components.

## Project Structure
The frontend is a Vite + React application using TypeScript. The design system lives under src/components/ui and is styled via Tailwind CSS with CSS custom properties for theming. Utility functions live under src/lib. The system now includes a sophisticated brand token system with HSL values for consistent color management.

```mermaid
graph TB
A["frontend/package.json"] --> B["Tailwind CSS<br/>v3"]
A --> C["Radix Primitives"]
A --> D["class-variance-authority"]
A --> E["clsx / tailwind-merge"]
F["src/index.css"] --> G["HSL CSS Variables<br/>Brand Tokens & Semantic Colors"]
H["tailwind.config.js"] --> I["Semantic Color Mapping<br/>Brand Extensions"]
J["src/components/ui/*"] --> K["Enhanced Components<br/>with Brand Styling"]
L["src/lib/utils.ts"] --> M["cn() utility"]
J --> L
N["Brand Layer"] --> O["Gradients, Shadows, Pills"]
G --> N
```

**Diagram sources**
- [package.json:14-37](file://frontend/package.json#L14-L37)
- [index.css:5-54](file://frontend/src/index.css#L5-L54)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [utils.ts:1-6](file://frontend/src/lib/utils.ts#L1-L6)

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)

## Brand Design Tokens
The design system now uses a comprehensive HSL-based token system that defines the complete visual identity through CSS custom properties. The brand palette follows the shop's ID-picture artwork with royal blue as the action color, gold as the highlight, and navy ink on a pale blue ground.

### Core Brand Colors
- **Primary**: Royal blue (221 78% 45%) - main action color
- **Gold**: Highlight color (48 95% 52%) - decorative accent only
- **Background**: Pale blue (206 62% 97%) - page background
- **Foreground**: Navy ink (218 62% 14%) - text color

### Brand Extensions
- **Brand Deep**: Dark blue gradient end (225 82% 32%)
- **Brand Bright**: Light blue gradient end (216 92% 56%)
- **Gold Foreground**: Dark gold text (45 92% 13%)

### Semantic Status Tones
Status colors are deliberately kept separate from brand colors to avoid confusion:
- **Info**: Blue (191 82% 33%) - informational messages
- **Progress**: Purple (258 60% 52%) - progress indicators  
- **Attention**: Orange (28 92% 42%) - warnings and attention
- **Success**: Green (152 58% 32%) - success states
- **Danger**: Red (350 74% 48%) - error states

### Component Layer Styles
The brand layer provides reusable visual elements:
- **Brand Gradient**: Three-stop gradient from deep blue through primary to bright blue
- **Brand Wash**: Subtle blue wash for panels
- **Brand Shadow**: Blue-tinted elevation shadows
- **Pill Styles**: Gold, brand, and soft pill variants for compact status indicators

```mermaid
graph TB
subgraph "Brand Identity"
B1["Royal Blue Primary<br/>221 78% 45%"]
B2["Gold Accent<br/>48 95% 52%"]
B3["Navy Ink<br/>218 62% 14%"]
end
subgraph "Brand Extensions"
E1["Brand Deep<br/>225 82% 32%"]
E2["Brand Bright<br/>216 92% 56%"]
E3["Gold Foreground<br/>45 92% 13%"]
end
subgraph "Component Layer"
C1["Brand Gradient"]
C2["Brand Shadow"]
C3["Pill Styles"]
C4["Brand Wash"]
end
B1 --> C1
B2 --> C3
E1 --> C1
E2 --> C1
E3 --> C3
```

**Diagram sources**
- [index.css:7-35](file://frontend/src/index.css#L7-L35)
- [index.css:79-123](file://frontend/src/index.css#L79-L123)

**Section sources**
- [index.css:5-54](file://frontend/src/index.css#L5-L54)
- [index.css:74-179](file://frontend/src/index.css#L74-L179)
- [tailwind.config.js:7-68](file://frontend/tailwind.config.js#L7-L68)

## Core Components
Base components are implemented as small, focused React components that compose Tailwind classes through a shared cn utility. They follow consistent patterns with enhanced brand styling:
- ForwardRef for accessibility and DOM refs
- className merging via cn
- Variant-driven styling where applicable (e.g., Button, Badge)
- Semantic color tokens from CSS variables
- Brand-specific shapes and effects

Key primitives include:
- **Button**: Enhanced with gold variant, brand gradient default, and rounded-pill shapes
- **Card**: Updated with rounded-2xl corners and shadow-card elevation
- **Input and Textarea**: Form fields with focus ring and disabled states
- **Label**: Accessible label primitive
- **Badge**: Expanded with gold, brand, and soft variants for pill-style indicators
- **Switch**: Toggle control using Radix

These components rely on semantic tokens defined in index.css and mapped into Tailwind colors in tailwind.config.js.

**Section sources**
- [button.tsx:1-55](file://frontend/src/components/ui/button.tsx#L1-L55)
- [card.tsx:1-57](file://frontend/src/components/ui/card.tsx#L1-L57)
- [input.tsx:1-22](file://frontend/src/components/ui/input.tsx#L1-L22)
- [textarea.tsx:1-21](file://frontend/src/components/ui/textarea.tsx#L1-L21)
- [label.tsx:1-17](file://frontend/src/components/ui/label.tsx#L1-L17)
- [badge.tsx:1-34](file://frontend/src/components/ui/badge.tsx#L1-L34)
- [switch.tsx:1-27](file://frontend/src/components/ui/switch.tsx#L1-L27)

## Architecture Overview
The design system follows a layered approach with enhanced brand integration:
- **Theme layer**: HSL CSS custom properties define brand and semantic tokens
- **Configuration layer**: Tailwind maps those tokens to named utilities with brand extensions
- **Primitive layer**: Small components encapsulate visual and interaction behavior with brand styling
- **Composition layer**: Higher-level features combine primitives with brand-aware styling

```mermaid
graph TB
subgraph "Theme Layer"
T1["HSL CSS Variables<br/>--primary, --gold, --brand-deep"]
T2["Semantic Tokens<br/>--info, --success, --danger"]
T3["Brand Extensions<br/>--brand-bright, --gold-foreground"]
end
subgraph "Configuration Layer"
C1["tailwind.config.js<br/>colors.* -> hsl(var(--*))"]
C2["Brand Utilities<br/>boxShadow, borderRadius.pill"]
C3["Color Extensions<br/>gold, brand.deep, brand.bright"]
end
subgraph "Primitive Layer"
P1["Enhanced Button<br/>gold variant, brand gradient"]
P2["Updated Card<br/>rounded-2xl, shadow-card"]
P3["Input"]
P4["Textarea"]
P5["Label"]
P6["Expanded Badge<br/>gold, brand, soft variants"]
P7["Switch"]
end
subgraph "Composition Layer"
S1["EmptyState"]
S2["QuoteBreakdown"]
end
T1 --> C1
T2 --> C1
T3 --> C1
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
- [index.css:5-54](file://frontend/src/index.css#L5-L54)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [button.tsx:1-55](file://frontend/src/components/ui/button.tsx#L1-L55)
- [card.tsx:1-57](file://frontend/src/components/ui/card.tsx#L1-L57)
- [badge.tsx:1-34](file://frontend/src/components/ui/badge.tsx#L1-L34)

## Detailed Component Analysis

### Button
- **Purpose**: Primary interactive element with consistent sizing, variants, and focus states
- **Enhanced Variants**: default (brand gradient), destructive, outline, secondary, gold (new), ghost, link
- **Sizes**: default, sm, lg, icon
- **Props**: standard button attributes plus variant, size, and asChild for composition
- **Styling**: Uses brand-gradient for default variant, rounded-pill shape, and brand shadow effects
- **New Features**: Gold variant for monetary actions, enhanced hover effects with brightness filters

```mermaid
classDiagram
class Button {
+variant : "default" | "destructive" | "outline" | "secondary" | "gold" | "ghost" | "link"
+size : "default" | "sm" | "lg" | "icon"
+asChild : boolean
+className : string
+forwardRef()
}
```

**Diagram sources**
- [button.tsx:1-55](file://frontend/src/components/ui/button.tsx#L1-L55)

**Section sources**
- [button.tsx:1-55](file://frontend/src/components/ui/button.tsx#L1-L55)

### Card
- **Purpose**: Container for grouped content with clear sections
- **Enhanced Styling**: Updated with rounded-2xl corners, shadow-card elevation, and white cut-out appearance
- **Parts**: Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter
- **Visual Design**: White cards with blue-tinted lift instead of visible grey borders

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
- [card.tsx:1-57](file://frontend/src/components/ui/card.tsx#L1-L57)

**Section sources**
- [card.tsx:1-57](file://frontend/src/components/ui/card.tsx#L1-L57)

### Input and Textarea
- **Purpose**: Form inputs with consistent borders, padding, focus rings, and disabled states
- **Styling**: Uses border-input, placeholder:text-muted-foreground, focus-visible:ring-ring
- **Accessibility**: Supports all native input attributes; ref forwarding for integration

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
- **Purpose**: Accessible label for form controls
- **Styling**: small, medium weight, no line-height issues; peer-disabled styles for forms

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
- **Purpose**: Compact status indicators with multiple variants
- **Enhanced Variants**: default, secondary, destructive, outline, gold (new), brand (new), soft (new)
- **Styling**: inline-flex, rounded-pill shape, small padding, font-semibold, transition-colors
- **New Features**: Gold variant for artwork-style badges, brand gradient variant, soft variant for subtle indicators

```mermaid
classDiagram
class Badge {
+variant : "default" | "secondary" | "destructive" | "outline" | "gold" | "brand" | "soft"
+className : string
}
```

**Diagram sources**
- [badge.tsx:1-34](file://frontend/src/components/ui/badge.tsx#L1-L34)

**Section sources**
- [badge.tsx:1-34](file://frontend/src/components/ui/badge.tsx#L1-L34)

### Switch
- **Purpose**: Toggle control using Radix primitives
- **States**: checked/unchecked with primary vs input backgrounds; thumb translation
- **Accessibility**: Keyboard support via Radix; focus-visible ring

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
- **Purpose**: Instructional empty panel with optional icon, title, description, and action
- **Usage**: Combine with Button or Link to guide users when there is no data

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
- [button.tsx:1-55](file://frontend/src/components/ui/button.tsx#L1-L55)

**Section sources**
- [EmptyState.tsx:1-41](file://frontend/src/components/EmptyState.tsx#L1-L41)

#### QuoteBreakdown
- **Purpose**: Itemized price breakdown used across estimates, orders, and receipts
- **Composition**: Uses formatting utilities and semantic tokens for consistent presentation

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
- [button.tsx:1-55](file://frontend/src/components/ui/button.tsx#L1-L55)
- [badge.tsx:1-34](file://frontend/src/components/ui/badge.tsx#L1-L34)

**Section sources**
- [package.json:1-55](file://frontend/package.json#L1-L55)
- [utils.ts:1-30](file://frontend/src/lib/utils.ts#L1-L30)

## Performance Considerations
- Keep component files small and focused to reduce bundle impact
- Use Tailwind's JIT compilation and avoid excessive custom CSS
- Prefer semantic tokens and utility classes over heavy inline styles
- Leverage Radix primitives for efficient, accessible interactions without extra overhead
- Avoid unnecessary re-renders by memoizing composed components where appropriate
- Utilize CSS custom properties for efficient theme switching without JavaScript overhead

## Troubleshooting Guide
Common issues and resolutions:
- **Colors not applying**: Ensure HSL CSS variables are present in :root and Tailwind maps them correctly. Verify index.css and tailwind.config.js mappings
- **Focus ring missing**: Confirm focus-visible:ring-ring is applied and that the component uses the cn utility for class merging
- **Disabled states not working**: Check disabled:cursor-not-allowed and disabled:opacity-50 classes on inputs and buttons
- **Inconsistent radii**: Ensure --radius is set and borderRadius utilities map to it, including the new pill radius
- **Brand gradient not showing**: Verify brand-gradient class is available and CSS custom properties are properly defined
- **Gold color conflicts**: Remember gold is decorative only - never use for status indicators

**Section sources**
- [index.css:5-54](file://frontend/src/index.css#L5-L54)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [input.tsx:1-22](file://frontend/src/components/ui/input.tsx#L1-L22)
- [button.tsx:1-55](file://frontend/src/components/ui/button.tsx#L1-L55)

## Conclusion
This design system provides a cohesive, accessible, and customizable foundation using Tailwind CSS, Radix primitives, and a sophisticated HSL-based token system. The recent visual identity overhaul introduces royal blue as the primary brand color, gold as a decorative accent, and comprehensive brand extensions including gradients, shadows, and pill shapes. By following the established patterns—semantic tokens, variant-driven components, and consistent composition—you can maintain visual consistency, extend the system safely, and build complex UIs efficiently while leveraging the enhanced brand styling capabilities.