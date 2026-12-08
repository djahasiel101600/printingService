# Brand Logo Component

<cite>
**Referenced Files in This Document**
- [BrandLogo.tsx](file://frontend/src/components/BrandLogo.tsx)
- [brand-logo.test.tsx](file://frontend/src/test/brand-logo.test.tsx)
- [AppShell.tsx](file://frontend/src/components/AppShell.tsx)
- [OrderReceiptDialog.tsx](file://frontend/src/components/OrderReceiptDialog.tsx)
- [AdminSettingsPage.tsx](file://frontend/src/pages/AdminSettingsPage.tsx)
- [HomePage.tsx](file://frontend/src/pages/HomePage.tsx)
- [LoginPage.tsx](file://frontend/src/pages/LoginPage.tsx)
- [RegisterPage.tsx](file://frontend/src/pages/RegisterPage.tsx)
- [utils.ts](file://frontend/src/lib/utils.ts)
- [gen-brand-assets.py](file://frontend/tools/gen-brand-assets.py)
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
The Brand Logo component is a small, focused React component that renders the shop’s logo artwork with correct accessibility and visual contrast behavior across different backgrounds. It centralizes brand asset selection, sizing, and tone handling so every page can display the logo consistently without duplicating rules.

Key goals:
- Provide two artwork variants: full lockup and compact mark.
- Choose an opaque white plate when placed on brand-colored surfaces to prevent navy ink from camouflaging.
- Keep intrinsic aspect ratio and reserve layout space to avoid header jumps during image load.
- Expose accessible labels for screen readers while allowing decorative usage next to written wordmarks.

## Project Structure
The component lives under the frontend source tree and is consumed by multiple pages and shell components. Related assets are generated into the public folder by a Python script.

```mermaid
graph TB
subgraph "Frontend Source"
A["components/BrandLogo.tsx"]
B["lib/utils.ts (cn)"]
C["test/brand-logo.test.tsx"]
end
subgraph "Public Assets"
D["public/brand/logo.png"]
E["public/brand/logo-mark.png"]
F["public/brand/icon-{16,32,48}.png"]
G["public/favicon.ico"]
H["public/apple-touch-icon.png"]
end
subgraph "Consumers"
I["components/AppShell.tsx"]
J["components/OrderReceiptDialog.tsx"]
K["pages/AdminSettingsPage.tsx"]
L["pages/HomePage.tsx"]
M["pages/LoginPage.tsx"]
N["pages/RegisterPage.tsx"]
end
O["tools/gen-brand-assets.py"]
A --> B
A --> D
A --> E
C --> A
I --> A
J --> A
K --> A
L --> A
M --> A
N --> A
O --> D
O --> E
O --> F
O --> G
O --> H
```

**Diagram sources**
- [BrandLogo.tsx:1-80](file://frontend/src/components/BrandLogo.tsx#L1-L80)
- [utils.ts:1-30](file://frontend/src/lib/utils.ts#L1-L30)
- [brand-logo.test.tsx:1-72](file://frontend/src/test/brand-logo.test.tsx#L1-L72)
- [AppShell.tsx:26](file://frontend/src/components/AppShell.tsx#L26)
- [OrderReceiptDialog.tsx:3](file://frontend/src/components/OrderReceiptDialog.tsx#L3)
- [AdminSettingsPage.tsx:19](file://frontend/src/pages/AdminSettingsPage.tsx#L19)
- [HomePage.tsx:18](file://frontend/src/pages/HomePage.tsx#L18)
- [LoginPage.tsx:7](file://frontend/src/pages/LoginPage.tsx#L7)
- [RegisterPage.tsx:6](file://frontend/src/pages/RegisterPage.tsx#L6)
- [gen-brand-assets.py:1-184](file://frontend/tools/gen-brand-assets.py#L1-L184)

**Section sources**
- [BrandLogo.tsx:1-80](file://frontend/src/components/BrandLogo.tsx#L1-L80)
- [gen-brand-assets.py:1-184](file://frontend/tools/gen-brand-assets.py#L1-L184)

## Core Components
- BrandLogo: Renders either the full lockup or the compact mark, applies tone-based plating, and manages accessible labeling and sizing.
- cn utility: Merges Tailwind classes deterministically for consistent styling.
- Asset generator: Produces optimized PNGs and favicons from the master artwork, ensuring sizes match what the component expects.

Key behaviors:
- Default variant is the full lockup; use mark for tight slots.
- Default tone is auto; use on-brand when placing on blue brand surfaces.
- Height prop controls rendered height; width follows intrinsic ratio.
- Label defaults to the brand name; pass empty string to make it decorative when a wordmark is present.

**Section sources**
- [BrandLogo.tsx:1-80](file://frontend/src/components/BrandLogo.tsx#L1-L80)
- [utils.ts:1-30](file://frontend/src/lib/utils.ts#L1-L30)
- [gen-brand-assets.py:1-184](file://frontend/tools/gen-brand-assets.py#L1-L184)

## Architecture Overview
The component is a leaf UI element with no state. It reads props, selects artwork metadata, and returns styled markup. Consumers import it directly where branding appears.

```mermaid
sequenceDiagram
participant Consumer as "Consumer Page/Component"
participant BrandLogo as "BrandLogo.tsx"
participant Utils as "utils.ts (cn)"
participant Browser as "Browser Image Loader"
Consumer->>BrandLogo : Render with variant/tone/height/label
BrandLogo->>BrandLogo : Resolve ARTWORK[variant]
BrandLogo->>Utils : Merge className via cn()
BrandLogo-->>Consumer : <span> + <img> markup
Consumer->>Browser : Load src="/brand/logo*.png"
Browser-->>Consumer : Image decoded at intrinsic ratio
```

**Diagram sources**
- [BrandLogo.tsx:1-80](file://frontend/src/components/BrandLogo.tsx#L1-L80)
- [utils.ts:1-30](file://frontend/src/lib/utils.ts#L1-L30)

## Detailed Component Analysis

### BrandLogo Component
Responsibilities:
- Select artwork based on variant.
- Apply tone-based wrapper styling.
- Enforce accessible alt text and decorative mode.
- Preserve intrinsic aspect ratio and reserve layout space.

Props:
- variant: "lockup" | "mark"
- tone: "auto" | "on-brand"
- height: number (CSS pixels)
- label: string (alt text; "" makes it decorative)
- className: string (merged via cn)

Rendering logic:
- When tone is "auto", render the image inside a minimal inline-flex span.
- When tone is "on-brand", wrap the image in a white plate with rounded corners and shadow.
- The img uses intrinsic width/height attributes to keep the browser-reserved space stable.

Accessibility:
- Defaults to the brand name as alt text.
- Pass label="" when a textual wordmark is adjacent to avoid double announcements.

```mermaid
flowchart TD
Start(["Render BrandLogo"]) --> PickVariant["Pick ARTWORK[variant]"]
PickVariant --> BuildImg["Build <img> with src/width/height/style"]
BuildImg --> CheckTone{"tone === 'on-brand'?"}
CheckTone --> |Yes| Plate["Wrap in white plate span"]
CheckTone --> |No| Auto["Render plain inline-flex span"]
Plate --> Done(["Return JSX"])
Auto --> Done
```

**Diagram sources**
- [BrandLogo.tsx:44-78](file://frontend/src/components/BrandLogo.tsx#L44-L78)

**Section sources**
- [BrandLogo.tsx:1-80](file://frontend/src/components/BrandLogo.tsx#L1-L80)

### Usage in AppShell
The application shell uses the compact mark in both the top bar and mobile drawer, with appropriate tone and label settings depending on context.

- Top bar: Uses mark variant with on-brand tone and empty label because the visible wordmark carries the brand name.
- Drawer: Uses mark variant with auto tone and empty label since the drawer background is light.

```mermaid
sequenceDiagram
participant Shell as "AppShell.tsx"
participant Logo as "BrandLogo.tsx"
Shell->>Logo : <BrandLogo variant="mark" tone="on-brand" height={24} label="" />
Logo-->>Shell : Plated compact mark
Shell->>Logo : <BrandLogo variant="mark" height={26} label="" />
Logo-->>Shell : Unplated compact mark
```

**Diagram sources**
- [AppShell.tsx:26](file://frontend/src/components/AppShell.tsx#L26)
- [AppShell.tsx:558](file://frontend/src/components/AppShell.tsx#L558)
- [AppShell.tsx:660](file://frontend/src/components/AppShell.tsx#L660)
- [BrandLogo.tsx:1-80](file://frontend/src/components/BrandLogo.tsx#L1-L80)

**Section sources**
- [AppShell.tsx:26](file://frontend/src/components/AppShell.tsx#L26)
- [AppShell.tsx:558](file://frontend/src/components/AppShell.tsx#L558)
- [AppShell.tsx:660](file://frontend/src/components/AppShell.tsx#L660)

### Other Consumers
- OrderReceiptDialog: Displays the logo within receipt output.
- AdminSettingsPage: Shows branding in admin settings.
- HomePage, LoginPage, RegisterPage: Show branding in key entry points.

These consumers rely on the same props contract and do not alter rendering logic.

**Section sources**
- [OrderReceiptDialog.tsx:3](file://frontend/src/components/OrderReceiptDialog.tsx#L3)
- [AdminSettingsPage.tsx:19](file://frontend/src/pages/AdminSettingsPage.tsx#L19)
- [HomePage.tsx:18](file://frontend/src/pages/HomePage.tsx#L18)
- [LoginPage.tsx:7](file://frontend/src/pages/LoginPage.tsx#L7)
- [RegisterPage.tsx:6](file://frontend/src/pages/RegisterPage.tsx#L6)

### Asset Generation Pipeline
The Python script generates all brand assets from the master artwork:
- Trims and scales the full lockup and extracts the glyph-only mark.
- Produces icon plates at 16/32/48px and multi-size favicon.
- Creates Apple touch icon at 180px.
- Ensures intrinsic dimensions match what the component declares, keeping layout stable.

```mermaid
flowchart TD
Master["Master Artwork<br/>public/logo.png"] --> Trim["Trim transparent bounds"]
Trim --> Split["Split mark vs wordmark"]
Split --> Full["Scale full lockup -> logo.png"]
Split --> Mark["Scale mark -> logo-mark.png"]
Mark --> Icons["Plate glyph -> icon-16/32/48.png"]
Mark --> ICO["Multi-size favicon.ico"]
Mark --> Apple["Apple touch icon 180px"]
Full --> Serve["Served by frontend"]
Mark --> Serve
Icons --> Serve
ICO --> Serve
Apple --> Serve
```

**Diagram sources**
- [gen-brand-assets.py:1-184](file://frontend/tools/gen-brand-assets.py#L1-L184)

**Section sources**
- [gen-brand-assets.py:1-184](file://frontend/tools/gen-brand-assets.py#L1-L184)

## Dependency Analysis
- BrandLogo depends on:
  - utils.ts for class merging.
  - Public assets under /brand/* served by the frontend.
- Consumers depend on BrandLogo’s props contract and default behaviors.
- Tests assert:
  - Correct default variant and src.
  - Accessible label behavior.
  - Tone-based plating.
  - Sizing and intrinsic ratio preservation.

```mermaid
graph LR
BrandLogo["BrandLogo.tsx"] --> Utils["utils.ts (cn)"]
BrandLogo --> Assets["public/brand/*"]
AppShell["AppShell.tsx"] --> BrandLogo
OrderReceipt["OrderReceiptDialog.tsx"] --> BrandLogo
AdminSettings["AdminSettingsPage.tsx"] --> BrandLogo
Home["HomePage.tsx"] --> BrandLogo
Login["LoginPage.tsx"] --> BrandLogo
Register["RegisterPage.tsx"] --> BrandLogo
Tests["brand-logo.test.tsx"] --> BrandLogo
```

**Diagram sources**
- [BrandLogo.tsx:1-80](file://frontend/src/components/BrandLogo.tsx#L1-L80)
- [utils.ts:1-30](file://frontend/src/lib/utils.ts#L1-L30)
- [brand-logo.test.tsx:1-72](file://frontend/src/test/brand-logo.test.tsx#L1-L72)
- [AppShell.tsx:26](file://frontend/src/components/AppShell.tsx#L26)
- [OrderReceiptDialog.tsx:3](file://frontend/src/components/OrderReceiptDialog.tsx#L3)
- [AdminSettingsPage.tsx:19](file://frontend/src/pages/AdminSettingsPage.tsx#L19)
- [HomePage.tsx:18](file://frontend/src/pages/HomePage.tsx#L18)
- [LoginPage.tsx:7](file://frontend/src/pages/LoginPage.tsx#L7)
- [RegisterPage.tsx:6](file://frontend/src/pages/RegisterPage.tsx#L6)

**Section sources**
- [brand-logo.test.tsx:1-72](file://frontend/src/test/brand-logo.test.tsx#L1-L72)

## Performance Considerations
- Intrinsic width/height attributes let the browser reserve space before decoding, preventing layout shifts in headers and drawers.
- Using the compact mark in constrained spaces reduces payload and improves perceived performance.
- On-brand plating adds minimal DOM depth and relies on Tailwind utilities; cost is negligible.
- Ensure regenerated assets remain optimized (the generator already enables PNG optimization).

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Logo disappears on blue brand surfaces:
  - Use tone="on-brand" to apply the white plate.
  - Verify tests confirm bg-white presence in plated mode.
- Accessibility announces brand twice:
  - Pass label="" when a textual wordmark is adjacent so the image becomes decorative.
- Header jumps on load:
  - Confirm intrinsic width/height attributes are set and match generated assets.
- Wrong artwork shown:
  - Ensure variant matches intended placement ("lockup" for large, "mark" for tight slots).

Relevant checks:
- Tests verify default src, alt behavior, tone plating, and ratio preservation.
- Asset generator must be run after updating master artwork to keep sizes aligned.

**Section sources**
- [brand-logo.test.tsx:1-72](file://frontend/src/test/brand-logo.test.tsx#L1-L72)
- [gen-brand-assets.py:1-184](file://frontend/tools/gen-brand-assets.py#L1-L184)

## Conclusion
BrandLogo encapsulates brand asset selection, contrast-safe rendering, and accessibility conventions in one reusable component. By centralizing these rules, the application maintains consistent branding across all pages and contexts while keeping implementation simple and testable.

[No sources needed since this section summarizes without analyzing specific files]