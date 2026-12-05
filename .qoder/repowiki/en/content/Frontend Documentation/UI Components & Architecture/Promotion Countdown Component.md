# Promotion Countdown Component

<cite>
**Referenced Files in This Document**
- [PromotionCountdown.tsx](file://frontend/src/components/PromotionCountdown.tsx)
- [promotion-countdown.test.tsx](file://frontend/src/test/promotion-countdown.test.tsx)
- [OfferPage.tsx](file://frontend/src/pages/OfferPage.tsx)
- [HomePage.tsx](file://frontend/src/pages/HomePage.tsx)
- [promotions.ts](file://frontend/src/lib/promotions.ts)
- [types.ts](file://frontend/src/lib/types.ts)
- [models.py](file://backend/apps/promotions/models.py)
- [views.py](file://backend/apps/promotions/views.py)
- [urls.py](file://backend/apps/promotions/urls.py)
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
The Promotion Countdown component is a React UI element that displays a live, ticking countdown for promotions. It supports two modes:
- Live offers counting down to an expiry time
- Pre-launch offers counting up to a start time

It renders nothing when there is no meaningful deadline (for example, when the offer has no end time or when it is not live and already started). The component is designed with accessibility in mind, using ARIA roles and labels so screen readers are not interrupted by every tick.

## Project Structure
The component lives under frontend components and is consumed by customer-facing pages. The backend provides promotion data including scheduling fields and a computed live flag.

```mermaid
graph TB
subgraph "Frontend"
PC["PromotionCountdown.tsx"]
OP["OfferPage.tsx"]
HP["HomePage.tsx"]
PT["promotions.ts"]
TT["types.ts"]
end
subgraph "Backend"
MV["views.py"]
MU["urls.py"]
MM["models.py"]
end
OP --> PC
HP --> PC
OP --> PT
PT --> MV
MV --> MM
OP --> TT
HP --> TT
```

**Diagram sources**
- [PromotionCountdown.tsx:108-282](file://frontend/src/components/PromotionCountdown.tsx#L108-L282)
- [OfferPage.tsx:56-62](file://frontend/src/pages/OfferPage.tsx#L56-L62)
- [HomePage.tsx:177-183](file://frontend/src/pages/HomePage.tsx#L177-L183)
- [promotions.ts:45-53](file://frontend/src/lib/promotions.ts#L45-L53)
- [views.py:72-91](file://backend/apps/promotions/views.py#L72-L91)
- [urls.py:15-25](file://backend/apps/promotions/urls.py#L15-L25)
- [models.py:11-107](file://backend/apps/promotions/models.py#L11-L107)

**Section sources**
- [PromotionCountdown.tsx:1-283](file://frontend/src/components/PromotionCountdown.tsx#L1-L283)
- [OfferPage.tsx:1-98](file://frontend/src/pages/OfferPage.tsx#L1-L98)
- [HomePage.tsx:170-188](file://frontend/src/pages/HomePage.tsx#L170-L188)
- [promotions.ts:1-87](file://frontend/src/lib/promotions.ts#L1-L87)
- [types.ts:434-483](file://frontend/src/lib/types.ts#L434-L483)
- [models.py:11-107](file://backend/apps/promotions/models.py#L11-L107)
- [views.py:72-91](file://backend/apps/promotions/views.py#L72-L91)
- [urls.py:15-25](file://backend/apps/promotions/urls.py#L15-L25)

## Core Components
- PromotionCountdown: A self-contained React component that computes a target timestamp based on promotion state and ticks once per second to display remaining time. It exposes props for styling variants, tone, and lifecycle callbacks for expiration or launch events.
- OfferPage and HomePage: Consumer pages that pass promotion scheduling data into the component.
- Backend Promotion models and views: Provide starts_at, ends_at, and is_live used by the component.

Key responsibilities:
- Decide whether to show a timer and what to count toward (ends_at or starts_at)
- Render days/hours/minutes/seconds blocks with urgency cues
- Announce absolute deadlines to assistive technologies
- Fire one-time callbacks when a countdown reaches zero

**Section sources**
- [PromotionCountdown.tsx:108-282](file://frontend/src/components/PromotionCountdown.tsx#L108-L282)
- [OfferPage.tsx:56-62](file://frontend/src/pages/OfferPage.tsx#L56-L62)
- [HomePage.tsx:177-183](file://frontend/src/pages/HomePage.tsx#L177-L183)
- [models.py:100-107](file://backend/apps/promotions/models.py#L100-L107)

## Architecture Overview
The component integrates with the promotion API to receive scheduling metadata and renders a localized, accessible countdown.

```mermaid
sequenceDiagram
participant User as "User"
participant Page as "OfferPage / HomePage"
participant API as "Promotions API"
participant Model as "Promotion Model"
participant Comp as "PromotionCountdown"
User->>Page : Open promotion page
Page->>API : GET /promotions/{slug}/ or /promotions/active/
API->>Model : Filter active + schedule window
Model-->>API : Promotion with starts_at, ends_at, is_live
API-->>Page : Promotion payload
Page->>Comp : Render with starts_at, ends_at, is_live
Comp->>Comp : Resolve target (ends_at or starts_at)
Comp->>Comp : Tick every second
Comp-->>User : Display countdown or status message
```

**Diagram sources**
- [OfferPage.tsx:19-38](file://frontend/src/pages/OfferPage.tsx#L19-L38)
- [promotions.ts:45-53](file://frontend/src/lib/promotions.ts#L45-L53)
- [views.py:72-91](file://backend/apps/promotions/views.py#L72-L91)
- [models.py:100-107](file://backend/apps/promotions/models.py#L100-L107)
- [PromotionCountdown.tsx:52-78](file://frontend/src/components/PromotionCountdown.tsx#L52-L78)

## Detailed Component Analysis

### Component Props and Modes
- Inputs: ISO timestamps for start and end, a boolean live flag, variant and tone for styling, optional callbacks for expiration and start events.
- Modes:
  - Live with an expiry: counts down to ends_at
  - Not live but upcoming: counts down to starts_at
  - Otherwise: renders nothing

```mermaid
flowchart TD
Start(["Mount"]) --> CheckLive{"is_live?"}
CheckLive --> |Yes| HasEnd{"ends_at present?"}
HasEnd --> |No| NoTimer["Render nothing"]
HasEnd --> |Yes| TargetEnd["Target = ends_at"]
CheckLive --> |No| HasStart{"starts_at > now?"}
HasStart --> |No| NoTimer
HasStart --> |Yes| TargetStart["Target = starts_at"]
TargetEnd --> Tick["Tick every second"]
TargetStart --> Tick
Tick --> Elapsed{"Total <= 0?"}
Elapsed --> |Yes| Status["Show 'Offer expired' or 'Starts now!'"]
Elapsed --> |No| Units["Show Days/Hours/Minutes/Seconds"]
Units --> Urgency{"Urgent (< 1 hour left)?"}
Urgency --> |Yes| Gold["Gold accent + pulse"]
Urgency --> |No| Normal["Normal colors"]
```

**Diagram sources**
- [PromotionCountdown.tsx:52-78](file://frontend/src/components/PromotionCountdown.tsx#L52-L78)
- [PromotionCountdown.tsx:127-146](file://frontend/src/components/PromotionCountdown.tsx#L127-L146)
- [PromotionCountdown.tsx:158-179](file://frontend/src/components/PromotionCountdown.tsx#L158-L179)
- [PromotionCountdown.tsx:191-218](file://frontend/src/components/PromotionCountdown.tsx#L191-L218)

### Accessibility Design
- Ticking digits are wrapped in role="timer", which implies aria-live="off", preventing constant announcements.
- An absolute deadline sentence is provided via sr-only text for screen readers.
- When the countdown reaches zero, the component switches to role="status" to announce the change once.

**Section sources**
- [PromotionCountdown.tsx:100-107](file://frontend/src/components/PromotionCountdown.tsx#L100-L107)
- [PromotionCountdown.tsx:158-179](file://frontend/src/components/PromotionCountdown.tsx#L158-L179)
- [PromotionCountdown.tsx:220-277](file://frontend/src/components/PromotionCountdown.tsx#L220-L277)

### Styling Variants and Urgency
- Variant "panel" for hero-sized blocks; "compact" for banner rows.
- Tone "onBrand" for dark backgrounds; "onLight" for light surfaces.
- Urgency mode triggers gold accents and a subtle pulse when less than one hour remains for live offers.

**Section sources**
- [PromotionCountdown.tsx:82-98](file://frontend/src/components/PromotionCountdown.tsx#L82-L98)
- [PromotionCountdown.tsx:150-157](file://frontend/src/components/PromotionCountdown.tsx#L150-L157)
- [PromotionCountdown.tsx:191-218](file://frontend/src/components/PromotionCountdown.tsx#L191-L218)

### Integration Points
- OfferPage passes promotion details from the API into the component.
- HomePage uses the compact variant within a promotional banner.

```mermaid
sequenceDiagram
participant OP as "OfferPage"
participant API as "GET /promotions/{slug}/"
participant PC as "PromotionCountdown"
OP->>API : Fetch promotion
API-->>OP : {starts_at, ends_at, is_live, ...}
OP->>PC : Render with variant="panel"
PC-->>OP : Countdown UI or status
```

**Diagram sources**
- [OfferPage.tsx:19-38](file://frontend/src/pages/OfferPage.tsx#L19-L38)
- [OfferPage.tsx:56-62](file://frontend/src/pages/OfferPage.tsx#L56-L62)
- [promotions.ts:50-53](file://frontend/src/lib/promotions.ts#L50-L53)

**Section sources**
- [OfferPage.tsx:56-62](file://frontend/src/pages/OfferPage.tsx#L56-L62)
- [HomePage.tsx:177-183](file://frontend/src/pages/HomePage.tsx#L177-L183)

## Dependency Analysis
- Frontend dependencies:
  - React hooks: useState, useEffect, useMemo
  - Utility: cn class merger
  - Icons: Clock, Flame, PartyPopper
- Data dependencies:
  - Promotion types include starts_at, ends_at, is_live
  - API endpoints return these fields
- Backend dependencies:
  - Promotion model defines scheduling fields and is_live property
  - Views filter active promotions by schedule window

```mermaid
classDiagram
class PromotionCountdownProps {
+starts_at? : string | null
+ends_at? : string | null
+is_live? : boolean
+variant? : "panel" | "compact"
+tone? : "onBrand" | "onLight"
+className? : string
+onExpire?()
+onStart?()
}
class Promotion {
+id : number
+name : string
+slug : string
+starts_at : string | null
+ends_at : string | null
+is_live : boolean
}
class PromotionView {
+get_active_promotions()
+get_promotion_detail(slug)
}
PromotionCountdownProps --> Promotion : "consumes fields"
PromotionView --> Promotion : "returns model data"
```

**Diagram sources**
- [PromotionCountdown.tsx:82-98](file://frontend/src/components/PromotionCountdown.tsx#L82-L98)
- [types.ts:434-483](file://frontend/src/lib/types.ts#L434-L483)
- [views.py:72-91](file://backend/apps/promotions/views.py#L72-L91)
- [models.py:11-107](file://backend/apps/promotions/models.py#L11-L107)

**Section sources**
- [types.ts:434-483](file://frontend/src/lib/types.ts#L434-L483)
- [views.py:72-91](file://backend/apps/promotions/views.py#L72-L91)
- [models.py:11-107](file://backend/apps/promotions/models.py#L11-L107)

## Performance Considerations
- One interval per instance at 1-second resolution minimizes re-renders while keeping the UI responsive.
- Memoization of the target prevents unnecessary interval restarts when props do not change.
- The component returns null when there is no meaningful deadline, avoiding unnecessary DOM work.
- Urgency visual effects are limited to the last hour, reducing animation overhead.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Timer does not appear:
  - Ensure is_live is true and ends_at is set for live offers, or is_live is false and starts_at is in the future for pre-launch.
  - Invalid or missing timestamps cause the component to render nothing.
- Expiration callback not firing:
  - Verify that the countdown reaches zero and that the component remains mounted until then.
- Accessibility concerns:
  - Confirm that sr-only absolute deadline text is present and that role="timer" is used for ticking digits.

**Section sources**
- [PromotionCountdown.tsx:52-78](file://frontend/src/components/PromotionCountdown.tsx#L52-L78)
- [PromotionCountdown.tsx:127-146](file://frontend/src/components/PromotionCountdown.tsx#L127-L146)
- [PromotionCountdown.tsx:158-179](file://frontend/src/components/PromotionCountdown.tsx#L158-L179)
- [PromotionCountdown.tsx:220-277](file://frontend/src/components/PromotionCountdown.tsx#L220-L277)

## Conclusion
The Promotion Countdown component provides a robust, accessible, and performant way to communicate promotion deadlines to users. It aligns with backend scheduling logic, supports both live and pre-launch scenarios, and integrates cleanly into customer-facing pages. Its design emphasizes clarity, urgency cues, and assistive technology support.

[No sources needed since this section summarizes without analyzing specific files]