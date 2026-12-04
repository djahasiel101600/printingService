# Quick Print Poster Generation

<cite>
**Referenced Files in This Document**
- [AdminSettingsPage.tsx](file://frontend/src/pages/AdminSettingsPage.tsx)
- [QuickPrintPage.tsx](file://frontend/src/pages/QuickPrintPage.tsx)
- [index.css](file://frontend/src/index.css)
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
This document explains the quick print poster generation feature that enables shop counters to place a scannable QR code poster for customers. The poster links to the quick-print wizard at `/q`, where customers can upload files, choose print settings, pay via QR Ph or pay upon pickup, and review their order. The implementation includes:
- QR code generation pointing to the quick-print wizard URL
- A printable poster layout optimized for physical display
- Copy-to-clipboard functionality for sharing the quick-print link
- Responsive design for mobile-first scanning
- Print-specific styling using `window.print()` and scoped CSS
- Best practices for counter placement and customer onboarding

## Project Structure
The quick print poster feature spans two primary frontend components and one global stylesheet:
- Admin Settings page renders the poster preview, QR code, copy link button, and print trigger
- Quick Print Wizard handles the end-to-end scan-to-print flow from upload through payment confirmation
- Global print styles hide app chrome and reveal only the printable region

```mermaid
graph TB
subgraph "Admin UI"
A["AdminSettingsPage.tsx"]
end
subgraph "Customer Flow"
B["QuickPrintPage.tsx"]
end
C["index.css<br/>print media rules"]
D["Browser window.print()"]
E["QR Code SVG"]
F["Clipboard API"]
A --> E
A --> F
A --> D
A --> B
D --> C
```

**Diagram sources**
- [AdminSettingsPage.tsx:349-392](file://frontend/src/pages/AdminSettingsPage.tsx#L349-L392)
- [QuickPrintPage.tsx:53-59](file://frontend/src/pages/QuickPrintPage.tsx#L53-L59)
- [index.css:52-77](file://frontend/src/index.css#L52-L77)

**Section sources**
- [AdminSettingsPage.tsx:349-392](file://frontend/src/pages/AdminSettingsPage.tsx#L349-L392)
- [QuickPrintPage.tsx:53-59](file://frontend/src/pages/QuickPrintPage.tsx#L53-L59)
- [index.css:52-77](file://frontend/src/index.css#L52-L77)

## Core Components
- Poster generator (Admin Settings): Renders a bordered card with a QR code linking to `/q`, displays the direct link text, provides a “Copy link” action, and triggers printing via `window.print()`.
- Quick print wizard (Customer flow): A five-step mobile-first wizard (Upload → Settings → Details → Payment → Review) that creates an order, starts checkout, polls status, and shows either a QR Ph payment screen or a “pay when you collect” confirmation.

Key responsibilities:
- Generate a scannable QR code for the quick-print wizard URL
- Provide a one-tap copy-to-clipboard action for the quick-print link
- Trigger the browser print dialog to output the poster cleanly
- Ensure responsive UX for phone scanning and compact screens
- Apply print-only styles so only the poster is printed

**Section sources**
- [AdminSettingsPage.tsx:349-392](file://frontend/src/pages/AdminSettingsPage.tsx#L349-L392)
- [QuickPrintPage.tsx:53-59](file://frontend/src/pages/QuickPrintPage.tsx#L53-L59)
- [index.css:52-77](file://frontend/src/index.css#L52-L77)

## Architecture Overview
The poster generation and quick-print flow connect the admin UI to the customer-facing wizard and rely on global print styles for clean output.

```mermaid
sequenceDiagram
participant Admin as "AdminSettingsPage"
participant Browser as "Browser"
participant Customer as "QuickPrintPage"
participant Backend as "Backend APIs"
Admin->>Browser : Render QRCodeSVG("/q")
Admin->>Browser : window.print()
Browser-->>Admin : Print dialog (scoped by .print-poster)
Note over Admin,Browser : Only .print-poster content prints
Customer->>Backend : GET /printing/capabilities/
Customer->>Backend : POST /orders/estimate/ (files)
Customer->>Backend : POST /orders/quote/ (spec + files)
Customer->>Backend : POST /orders/ (files + spec + guest info)
Customer->>Backend : POST /payments/checkout/ (order_id, method)
Customer->>Backend : GET /orders/{id}/ (polling)
Backend-->>Customer : Order status, QR Ph result or pickup confirmation
```

**Diagram sources**
- [AdminSettingsPage.tsx:363-388](file://frontend/src/pages/AdminSettingsPage.tsx#L363-L388)
- [QuickPrintPage.tsx:83-97](file://frontend/src/pages/QuickPrintPage.tsx#L83-L97)
- [QuickPrintPage.tsx:115-127](file://frontend/src/pages/QuickPrintPage.tsx#L115-L127)
- [QuickPrintPage.tsx:154-164](file://frontend/src/pages/QuickPrintPage.tsx#L154-L164)
- [QuickPrintPage.tsx:168-197](file://frontend/src/pages/QuickPrintPage.tsx#L168-L197)
- [QuickPrintPage.tsx:232-249](file://frontend/src/pages/QuickPrintPage.tsx#L232-L249)

## Detailed Component Analysis

### Poster Generator (Admin Settings)
The poster section in the admin settings page:
- Renders a bordered card with class `.print-poster` containing a QR code whose value is the site origin plus `/q`
- Displays the full quick-print URL text below the QR code
- Provides a “Copy link” button that writes the URL to the clipboard and shows a success toast
- Provides a “Print poster” button that calls `window.print()`

Responsive and print behavior:
- The card uses Tailwind utility classes for spacing, borders, and typography
- The global print media block hides all body content except elements with `.print-poster` or `.print-receipt`, centers them, and forces high-contrast black-on-white output

```mermaid
flowchart TD
Start(["Open Admin Settings"]) --> ShowPoster["Render .print-poster card"]
ShowPoster --> QR["QRCodeSVG value = origin + '/q'"]
ShowPoster --> LinkText["Display origin + '/q'"]
ShowPoster --> Actions["Buttons: Copy link | Print poster"]
Actions --> |Copy| Clipboard["navigator.clipboard.writeText(...)"]
Actions --> |Print| PrintDialog["window.print()"]
PrintDialog --> ScopedPrint[".print-poster visible; rest hidden"]
```

**Diagram sources**
- [AdminSettingsPage.tsx:363-388](file://frontend/src/pages/AdminSettingsPage.tsx#L363-L388)
- [index.css:52-77](file://frontend/src/index.css#L52-L77)

**Section sources**
- [AdminSettingsPage.tsx:349-392](file://frontend/src/pages/AdminSettingsPage.tsx#L349-L392)
- [index.css:52-77](file://frontend/src/index.css#L52-L77)

### Quick Print Wizard (Customer Flow)
The quick print wizard implements a streamlined, mobile-first experience for scanning and printing:
- Step 1 Upload: Accepts multiple files, computes page estimate, and advances to settings
- Step 2 Settings: Chooses color mode, paper size, quality, copies, sides, and advanced options; live quote updates price
- Step 3 Details: Captures guest details if not authenticated; allows notes for the shop
- Step 4 Payment: Offers full payment, partial down payment, or pay upon pickup (if enabled)
- Step 5 Review: Summarizes files, settings, contact, notes, payment choice, and total; places the order
- Confirmation: Polls order status; if ready, initiates checkout and shows either QR Ph payment or “pay when you collect”

```mermaid
flowchart TD
S1["Step 1: Upload files"] --> E1{"Estimate OK?"}
E1 --> |Yes| S2["Step 2: Print settings"]
E1 --> |No| E1Err["Show error"]
S2 --> Q["Live quote update"]
Q --> S3["Step 3: Contact + Notes"]
S3 --> S4["Step 4: Choose payment"]
S4 --> S5["Step 5: Review & Place order"]
S5 --> Create["POST /orders/"]
Create --> Ready{"Processing 'ready'?"}
Ready --> |Yes| Checkout["POST /payments/checkout/"]
Ready --> |No| Poll["Poll /orders/{id}/"]
Checkout --> Result{"Method"}
Result --> |QR Ph| QRPh["Show QR Ph code"]
Result --> |Pickup| Pickup["Pay when you collect"]
Poll --> Ready
```

**Diagram sources**
- [QuickPrintPage.tsx:115-127](file://frontend/src/pages/QuickPrintPage.tsx#L115-L127)
- [QuickPrintPage.tsx:154-164](file://frontend/src/pages/QuickPrintPage.tsx#L154-L164)
- [QuickPrintPage.tsx:168-197](file://frontend/src/pages/QuickPrintPage.tsx#L168-L197)
- [QuickPrintPage.tsx:232-249](file://frontend/src/pages/QuickPrintPage.tsx#L232-L249)
- [QuickPrintPage.tsx:251-272](file://frontend/src/pages/QuickPrintPage.tsx#L251-L272)

**Section sources**
- [QuickPrintPage.tsx:53-59](file://frontend/src/pages/QuickPrintPage.tsx#L53-L59)
- [QuickPrintPage.tsx:115-127](file://frontend/src/pages/QuickPrintPage.tsx#L115-L127)
- [QuickPrintPage.tsx:154-164](file://frontend/src/pages/QuickPrintPage.tsx#L154-L164)
- [QuickPrintPage.tsx:168-197](file://frontend/src/pages/QuickPrintPage.tsx#L168-L197)
- [QuickPrintPage.tsx:232-249](file://frontend/src/pages/QuickPrintPage.tsx#L232-L249)
- [QuickPrintPage.tsx:251-272](file://frontend/src/pages/QuickPrintPage.tsx#L251-L272)

## Dependency Analysis
- AdminSettingsPage depends on:
  - QR code rendering library for generating the QR image
  - Clipboard API for copying the quick-print link
  - Browser print API for triggering the print dialog
  - Global print styles to scope what prints
- QuickPrintPage depends on:
  - Capabilities endpoint to determine supported paper sizes/types/qualities
  - Estimate and quote endpoints to compute pricing
  - Orders and payments endpoints to create orders and start checkout
  - Polling logic to detect readiness and payment completion

```mermaid
graph LR
Admin["AdminSettingsPage.tsx"] --> QR["QRCodeSVG"]
Admin --> Clip["Clipboard API"]
Admin --> PrintAPI["window.print()"]
Admin --> Styles["index.css print rules"]
Wizard["QuickPrintPage.tsx"] --> Caps["GET /printing/capabilities/"]
Wizard --> Est["POST /orders/estimate/"]
Wizard --> Quote["POST /orders/quote/"]
Wizard --> Order["POST /orders/"]
Wizard --> Pay["POST /payments/checkout/"]
Wizard --> Poll["GET /orders/{id}/"]
```

**Diagram sources**
- [AdminSettingsPage.tsx:363-388](file://frontend/src/pages/AdminSettingsPage.tsx#L363-L388)
- [index.css:52-77](file://frontend/src/index.css#L52-L77)
- [QuickPrintPage.tsx:83-97](file://frontend/src/pages/QuickPrintPage.tsx#L83-L97)
- [QuickPrintPage.tsx:115-127](file://frontend/src/pages/QuickPrintPage.tsx#L115-L127)
- [QuickPrintPage.tsx:154-164](file://frontend/src/pages/QuickPrintPage.tsx#L154-L164)
- [QuickPrintPage.tsx:168-197](file://frontend/src/pages/QuickPrintPage.tsx#L168-L197)
- [QuickPrintPage.tsx:232-249](file://frontend/src/pages/QuickPrintPage.tsx#L232-L249)

**Section sources**
- [AdminSettingsPage.tsx:363-388](file://frontend/src/pages/AdminSettingsPage.tsx#L363-L388)
- [index.css:52-77](file://frontend/src/index.css#L52-L77)
- [QuickPrintPage.tsx:83-97](file://frontend/src/pages/QuickPrintPage.tsx#L83-L97)
- [QuickPrintPage.tsx:115-127](file://frontend/src/pages/QuickPrintPage.tsx#L115-L127)
- [QuickPrintPage.tsx:154-164](file://frontend/src/pages/QuickPrintPage.tsx#L154-L164)
- [QuickPrintPage.tsx:168-197](file://frontend/src/pages/QuickPrintPage.tsx#L168-L197)
- [QuickPrintPage.tsx:232-249](file://frontend/src/pages/QuickPrintPage.tsx#L232-L249)

## Performance Considerations
- Debounced quote requests avoid excessive network calls while users adjust settings
- Polling interval adapts based on processing state and active QR session to reduce unnecessary requests
- Live quote updates are throttled to prevent UI jank during rapid input changes
- Print styles minimize layout thrash by hiding non-printed content entirely

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- QR code does not print:
  - Ensure the poster card has the `.print-poster` class so it is included in the print scope
  - Verify the print media rules are present and not overridden
- “Copy link” fails:
  - Confirm the browser supports the Clipboard API and that the page is served over HTTPS
- Print dialog shows extra UI:
  - The global print rules hide everything except `.print-poster`; ensure no custom overrides re-enable hidden elements
- Quick print wizard stalls after placing order:
  - Check polling endpoint availability and network connectivity
  - If checkout fails, the user is guided to the order page to complete payment

**Section sources**
- [index.css:52-77](file://frontend/src/index.css#L52-L77)
- [QuickPrintPage.tsx:232-249](file://frontend/src/pages/QuickPrintPage.tsx#L232-L249)
- [QuickPrintPage.tsx:251-272](file://frontend/src/pages/QuickPrintPage.tsx#L251-L272)

## Conclusion
The quick print poster feature provides a simple, reliable path for customers to scan a QR code at the counter and complete a streamlined upload → settings → pay workflow on their phones. The admin UI generates a scannable QR code, offers a one-click copy link, and triggers a clean print of the poster using scoped print styles. The wizard ensures responsive UX, accurate quoting, robust checkout handling, and clear next steps for both QR Ph and pay-upon-pickup flows.

[No sources needed since this section summarizes without analyzing specific files]