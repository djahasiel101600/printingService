# Print Specifications & Settings

<cite>
**Referenced Files in This Document**
- [NewOrderPage.tsx](file://frontend/src/pages/NewOrderPage.tsx)
- [SpecFields.tsx](file://frontend/src/components/SpecFields.tsx)
- [types.ts](file://frontend/src/lib/types.ts)
- [constants.ts](file://frontend/src/lib/constants.ts)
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
This document explains how print specifications and settings are managed in the NewOrderPage component. It covers the PrintSpecification state structure, DEFAULT_SPEC values, advanced settings toggle behavior, spec state management, the ADVANCED_SPEC_KEYS array for tracking changes, and the resetAdvanced function. It also documents integration with the SpecFields component, relationships between print quality, paper size, sides, and copies options, and how these settings influence pricing calculations. Examples of specification changes, advancedChanged logic, and advancedSummary generation are included.

## Project Structure
The print settings UI is split across two main components:
- NewOrderPage.tsx: orchestrates page state, file handling, quoting, and renders the print settings section.
- SpecFields.tsx: provides the reusable form fields for print specifications, including basic and advanced sections.

```mermaid
graph TB
A["NewOrderPage.tsx"] --> B["SpecFields.tsx"]
A --> C["types.ts<br/>PrintSpecification"]
A --> D["constants.ts<br/>label helpers"]
B --> C
B --> D
```

**Diagram sources**
- [NewOrderPage.tsx:69-73](file://frontend/src/pages/NewOrderPage.tsx#L69-L73)
- [SpecFields.tsx:1-22](file://frontend/src/components/SpecFields.tsx#L1-L22)
- [types.ts:53-69](file://frontend/src/lib/types.ts#L53-L69)
- [constants.ts:371-389](file://frontend/src/lib/constants.ts#L371-L389)

**Section sources**
- [NewOrderPage.tsx:266-305](file://frontend/src/pages/NewOrderPage.tsx#L266-L305)
- [SpecFields.tsx:24-51](file://frontend/src/components/SpecFields.tsx#L24-L51)

## Core Components
- PrintSpecification: a typed object describing all print options (media size, media type, color mode, sides, print quality, copies, borderless, orientation, source, reverse order, collate, free text instructions).
- DEFAULT_SPEC: default values exported by SpecFields for consistent initialization and comparison.
- ADVANCED_SPEC_KEYS: an array of keys that belong to “advanced” settings; used to detect changes and reset only those fields.
- SpecFields: renders basic and advanced controls, computes available options from capabilities, and updates parent state via onChange.
- NewOrderPage: holds spec state, computes advancedChanged and advancedSummary, toggles visibility of advanced panel, and integrates with quote calculation.

Key responsibilities:
- State ownership: NewOrderPage owns spec state and passes it down to SpecFields.
- Field rendering: SpecFields renders controls and calls onChange with updated spec.
- Advanced detection: NewOrderPage compares current spec against DEFAULT_SPEC using ADVANCED_SPEC_KEYS.
- Reset behavior: resetAdvanced reverts only advanced keys to defaults.

**Section sources**
- [types.ts:53-69](file://frontend/src/lib/types.ts#L53-L69)
- [SpecFields.tsx:38-64](file://frontend/src/components/SpecFields.tsx#L38-L64)
- [NewOrderPage.tsx:710-726](file://frontend/src/pages/NewOrderPage.tsx#L710-L726)

## Architecture Overview
The flow connects user interactions in SpecFields to state updates in NewOrderPage, which then influences quotes and summary display.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "NewOrderPage"
participant Fields as "SpecFields"
participant API as "Backend Quote API"
User->>Fields : Change print option (e.g., copies)
Fields->>Page : onChange(updated spec)
Page->>Page : setSpec(updated spec)
Page->>Page : compute advancedChanged / advancedSummary
Page->>API : POST /orders/quote/ (spec + files)
API-->>Page : Quote response
Page->>Page : update quote state
Page-->>User : Updated estimated total and summary
```

**Diagram sources**
- [SpecFields.tsx:120-127](file://frontend/src/components/SpecFields.tsx#L120-L127)
- [NewOrderPage.tsx:387-420](file://frontend/src/pages/NewOrderPage.tsx#L387-L420)
- [NewOrderPage.tsx:710-726](file://frontend/src/pages/NewOrderPage.tsx#L710-L726)

## Detailed Component Analysis

### PrintSpecification State Structure
- Fields include media_size, media_type, color_mode, sides, print_quality, copies, borderless, orientation, source, reverse_order, collate, and optional free_text_instructions.
- The type ensures valid enums for color_mode, sides, and print_quality.

Practical implications:
- Color mode affects per-page or global color usage.
- Sides control single-sided vs duplex printing.
- Copies multiply pages and affect totals.
- Orientation applies to picture files.

**Section sources**
- [types.ts:53-69](file://frontend/src/lib/types.ts#L53-L69)

### DEFAULT_SPEC Values
- Defaults define sensible starting points: A4 plain paper, mono color, no duplex, normal quality, one copy, portrait orientation, auto source, reverse order off, collate on, empty instructions.
- Used for initial state and for detecting “changed” advanced settings.

Behavior:
- When advanced settings are unchanged, the UI shows a neutral message.
- When any advanced key differs from DEFAULT_SPEC, a “Changed” badge appears.

**Section sources**
- [SpecFields.tsx:38-51](file://frontend/src/components/SpecFields.tsx#L38-L51)

### Advanced Settings Toggle and Section Rendering
- SpecFields supports three modes: basic, advanced, all.
- Basic includes color mode, paper type, and special instructions.
- Advanced includes paper size, sides, print quality, copies, orientation, borderless, and extra options like paper source, collate, and reverse order.
- The nested “Advanced options” toggle inside SpecFields reveals extra options when section is “all”.

Integration:
- NewOrderPage renders basic fields always visible.
- Advanced panel is hidden by default for customers and shown for admin mode.
- The Show/Hide button toggles the advanced panel.

**Section sources**
- [SpecFields.tsx:30-36](file://frontend/src/components/SpecFields.tsx#L30-L36)
- [SpecFields.tsx:368-393](file://frontend/src/components/SpecFields.tsx#L368-L393)
- [SpecFields.tsx:395-422](file://frontend/src/components/SpecFields.tsx#L395-L422)
- [NewOrderPage.tsx:1034-1189](file://frontend/src/pages/NewOrderPage.tsx#L1034-L1189)

### ADVANCED_SPEC_KEYS and advancedChanged Logic
- ADVANCED_SPEC_KEYS enumerates keys considered “advanced”: media_size, sides, print_quality, copies, borderless, orientation, source, reverse_order, collate.
- advancedChanged checks if any of these keys differ from DEFAULT_SPEC.
- If changed, a “Changed” badge appears next to “Advanced settings”.

Purpose:
- Separates price-affecting choices (color, paper type) from advanced operational choices.
- Provides a clear signal that advanced settings have been customized.

**Section sources**
- [SpecFields.tsx:53-64](file://frontend/src/components/SpecFields.tsx#L53-L64)
- [NewOrderPage.tsx:710-717](file://frontend/src/pages/NewOrderPage.tsx#L710-L717)

### resetAdvanced Function
- resetAdvanced creates a new spec object copying current values, then overwrites only the keys in ADVANCED_SPEC_KEYS with their DEFAULT_SPEC counterparts.
- Preserves non-advanced fields (like color_mode and media_type) while resetting advanced ones.

Use case:
- Allows users to quickly revert advanced customizations without losing core choices.

**Section sources**
- [NewOrderPage.tsx:718-726](file://frontend/src/pages/NewOrderPage.tsx#L718-L726)

### Integration with SpecFields for UI Controls
- NewOrderPage passes capabilities, value (spec), and onChange (setSpec) to SpecFields.
- SpecFields computes available sizes, types, qualities, sources, and duplex support based on capabilities and current selections.
- Controls call update(key, value) which invokes onChange with a new spec object.

Dynamic behavior:
- Paper type options depend on selected paper size.
- Quality options depend on selected paper type.
- Duplex options disable long/short sides if the paper type does not support double-sided printing.

**Section sources**
- [SpecFields.tsx:120-136](file://frontend/src/components/SpecFields.tsx#L120-L136)
- [SpecFields.tsx:234-365](file://frontend/src/components/SpecFields.tsx#L234-L365)
- [NewOrderPage.tsx:1073-1079](file://frontend/src/pages/NewOrderPage.tsx#L1073-L1079)
- [NewOrderPage.tsx:1173-1185](file://frontend/src/pages/NewOrderPage.tsx#L1173-L1185)

### Relationships Between Print Options and Pricing
- Color mode and paper type are primary drivers of price changes and are always visible.
- Copies multiply page counts and directly impact totals.
- Sides affect whether both sides are printed, influencing page count calculations.
- Print quality can change unit costs depending on backend rules.
- Orientation affects picture layout but typically not price unless it changes effective page usage.

Quote pipeline:
- NewOrderPage debounces spec changes and combines them with real page counts from the estimate endpoint.
- It posts a quote request with the current spec and files.
- The response updates subtotal_peso and line items displayed in the summary.

Examples:
- Changing copies from 1 to 2 doubles the page multiplier in the summary.
- Switching from mono to color increases the estimated total.
- Selecting high quality may increase per-page cost.

**Section sources**
- [NewOrderPage.tsx:387-420](file://frontend/src/pages/NewOrderPage.tsx#L387-L420)
- [NewOrderPage.tsx:1081-1113](file://frontend/src/pages/NewOrderPage.tsx#L1081-L1113)
- [NewOrderPage.tsx:1367-1432](file://frontend/src/pages/NewOrderPage.tsx#L1367-L1432)

### advancedSummary Generation
- advancedSummary builds a concise string showing paper size, sides, copies, and print quality.
- Uses label helpers from constants to render human-readable values.
- Displayed under “Advanced settings” to inform users what is currently configured.

Behavior:
- If advancedChanged is false, the message indicates the default configuration.
- If advancedChanged is true, the message shows the current advanced configuration.

**Section sources**
- [NewOrderPage.tsx:712-717](file://frontend/src/pages/NewOrderPage.tsx#L712-L717)
- [constants.ts:371-389](file://frontend/src/lib/constants.ts#L371-L389)

### Example Specification Changes
- User selects “Color” instead of “Black & white”: color_mode changes; price updates immediately.
- User sets copies to 3: copies changes; summary reflects 3 copies multiplier.
- User enables duplex (“long”): sides changes; summary notes “both sides”.
- User switches print quality to “high”: print_quality changes; price may increase.
- User toggles “Borderless printing”: borderless changes; availability depends on paper type capability.

These changes propagate through onChange to NewOrderPage, trigger quote recalculation, and update the summary.

**Section sources**
- [SpecFields.tsx:138-365](file://frontend/src/components/SpecFields.tsx#L138-L365)
- [NewOrderPage.tsx:387-420](file://frontend/src/pages/NewOrderPage.tsx#L387-L420)

## Dependency Analysis
- NewOrderPage depends on:
  - SpecFields for rendering controls.
  - types.ts for PrintSpecification shape.
  - constants.ts for label formatting.
  - API endpoints for capabilities, estimate, and quote.
- SpecFields depends on:
  - capabilities data to derive available options.
  - label helpers for readable UI text.
  - onChange callback to update parent state.

Coupling:
- Tight coupling between NewOrderPage and SpecFields via props (capabilities, value, onChange).
- Loose coupling via shared types and constants.

Potential circular dependencies:
- None observed; imports are unidirectional from page to component and shared modules.

External integrations:
- Backend endpoints: /printing/capabilities/, /orders/estimate/, /orders/quote/.

```mermaid
graph LR
NP["NewOrderPage.tsx"] --> SF["SpecFields.tsx"]
NP --> TY["types.ts"]
NP --> CT["constants.ts"]
SF --> TY
SF --> CT
NP --> BE["Backend APIs"]
```

**Diagram sources**
- [NewOrderPage.tsx:69-73](file://frontend/src/pages/NewOrderPage.tsx#L69-L73)
- [SpecFields.tsx:1-22](file://frontend/src/components/SpecFields.tsx#L1-L22)
- [types.ts:53-69](file://frontend/src/lib/types.ts#L53-L69)
- [constants.ts:371-389](file://frontend/src/lib/constants.ts#L371-L389)

**Section sources**
- [NewOrderPage.tsx:313-320](file://frontend/src/pages/NewOrderPage.tsx#L313-L320)
- [NewOrderPage.tsx:367-420](file://frontend/src/pages/NewOrderPage.tsx#L367-L420)

## Performance Considerations
- Debounced quote requests avoid excessive API calls while typing or changing options.
- Estimate endpoint runs once per file list change; quote requests combine spec and real page counts.
- SpecFields computes derived options locally (sizes, types, qualities) to minimize re-renders.
- Avoid unnecessary state updates by using functional setState in resetAdvanced.

Recommendations:
- Keep spec updates minimal and focused on changed keys.
- Use memoization for derived lists if capabilities change frequently.
- Ensure large file uploads show progress to improve perceived performance.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Capabilities load error:
  - Symptom: Error banner indicating inability to load print options.
  - Action: Click “Try again” to refetch capabilities.
- Quote unavailable:
  - Symptom: Summary shows “Not available right now” or loading spinner.
  - Action: Ensure files are uploaded and estimate has completed; wait for quote to settle.
- Advanced settings not resetting:
  - Symptom: “Reset” button does nothing.
  - Action: Verify advancedChanged is true; ensure resetAdvanced is called and ADVANCED_SPEC_KEYS are correct.
- Duplex options disabled:
  - Symptom: Long/short sides are disabled.
  - Action: Check paper type capability; some types do not support double-sided printing.

Validation and feedback:
- Form validation prevents submission until required fields are complete.
- Toast messages provide immediate feedback for errors and info.

**Section sources**
- [NewOrderPage.tsx:1045-1063](file://frontend/src/pages/NewOrderPage.tsx#L1045-L1063)
- [NewOrderPage.tsx:621-668](file://frontend/src/pages/NewOrderPage.tsx#L621-L668)
- [SpecFields.tsx:253-275](file://frontend/src/components/SpecFields.tsx#L253-L275)

## Conclusion
The NewOrderPage and SpecFields components work together to provide a robust, user-friendly print specification interface. The PrintSpecification type defines the full set of options, DEFAULT_SPEC establishes sensible defaults, and ADVANCED_SPEC_KEYS enables precise change detection and targeted resets. The advanced settings toggle keeps the UI clean while offering deep customization. These settings integrate seamlessly with the quoting pipeline, ensuring accurate pricing based on color mode, paper type, sides, copies, and quality. Clear summaries and labels enhance understanding, while debouncing and local computations keep the experience responsive.