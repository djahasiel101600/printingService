# Home Page Component

<cite>
**Referenced Files in This Document**
- [HomePage.tsx](file://frontend/src/pages/HomePage.tsx)
- [catalogue.ts](file://frontend/src/lib/catalogue.ts)
- [promotions.ts](file://frontend/src/lib/promotions.ts)
- [utils.ts](file://frontend/src/lib/utils.ts)
- [tailwind.config.js](file://frontend/tailwind.config.js)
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
This document explains the HomePage component, the main landing page for the printing service. It covers the hero section with shop information and call-to-action buttons, the “How it works” four-step guide, promotional banner integration, catalogue services showcase, data fetching patterns using React Query, responsive design with Tailwind CSS, embedded walkthrough video, shop location display with Google Maps embed, sample order slip visualization, and accessibility features including ARIA labels and semantic HTML structure.

## Project Structure
The HomePage is a single-page React component that composes several sections:
- Promotional banner (conditional)
- Hero section with shop info and CTAs
- “How it works” steps with an embedded walkthrough video
- Catalogue services showcase
- Visit the shop section with image, details, and Google Maps embed
- Closing CTA section

```mermaid
graph TB
A["HomePage.tsx"] --> B["Promotions fetch<br/>fetchActivePromotions()"]
A --> C["Catalogue fetch<br/>fetchAllCatalogueProducts()"]
A --> D["UI primitives<br/>Button, Link"]
A --> E["Utilities<br/>cn(), formatPeso()"]
A --> F["Static assets<br/>SHOP, SHOP_PHOTO, WALKTHROUGH_EMBED_URL"]
B --> G["/promotions/active/"]
C --> H["/catalogue/products/"]
```

**Diagram sources**
- [HomePage.tsx:149-160](file://frontend/src/pages/HomePage.tsx#L149-L160)
- [promotions.ts:45-48](file://frontend/src/lib/promotions.ts#L45-L48)
- [catalogue.ts:79-89](file://frontend/src/lib/catalogue.ts#L79-L89)

**Section sources**
- [HomePage.tsx:1-557](file://frontend/src/pages/HomePage.tsx#L1-L557)

## Core Components
- Promotional banner: Displays the first active promotion if available, linking to its offer page.
- Hero section: Headline, description, primary and secondary CTAs, assurance list, and shop location text. Includes a decorative sample order slip.
- How it works: Four ordered steps with icons and descriptions; includes a sticky walkthrough video panel.
- Catalogue services: Grid of product cards fetched via React Query, with featured highlighting, pricing, and quick-order links.
- Visit the shop: Storefront image, owner/address details, “Open in Maps” link, and an embedded Google Map iframe.
- Closing CTA: Final call to action to start an order.

Key implementation highlights:
- Data fetching uses React Query with explicit query keys and retry disabled for these endpoints.
- Responsive layout relies on Tailwind utility classes and theme tokens defined in CSS variables.
- Accessibility is addressed through ARIA attributes, semantic elements, and descriptive titles.

**Section sources**
- [HomePage.tsx:149-557](file://frontend/src/pages/HomePage.tsx#L149-L557)

## Architecture Overview
The HomePage orchestrates UI composition and data fetching. It consumes two external services:
- Promotions API for active promotions
- Catalogue API for all products

It renders conditional content based on loading and error states, and integrates third-party resources (walkthrough video and Google Maps).

```mermaid
sequenceDiagram
participant User as "User"
participant HP as "HomePage"
participant RQ as "React Query"
participant Promo as "Promotions API"
participant Cat as "Catalogue API"
User->>HP : Navigate to Home
HP->>RQ : useQuery("active-promotions")
RQ->>Promo : GET /promotions/active/
Promo-->>RQ : Promotion[]
RQ-->>HP : promotionsQuery.data
HP->>RQ : useQuery(["catalogue-products","all"])
RQ->>Cat : GET /catalogue/products/?page=...
Cat-->>RQ : Paginated<CatalogueProduct>[]
RQ-->>HP : catalogueProducts
HP-->>User : Render banner, hero, steps, catalogue, map, CTA
```

**Diagram sources**
- [HomePage.tsx:149-160](file://frontend/src/pages/HomePage.tsx#L149-L160)
- [promotions.ts:45-48](file://frontend/src/lib/promotions.ts#L45-L48)
- [catalogue.ts:79-89](file://frontend/src/lib/catalogue.ts#L79-L89)

## Detailed Component Analysis

### Hero Section
- Purpose: Introduce the service, provide immediate actions, and establish trust with assurances and shop location context.
- Key elements:
  - Title and description
  - Primary CTA: Start a print order
  - Secondary CTA: Track an order
  - Assurance list with check icons
  - Shop location text referencing the store name and town
  - Decorative sample order slip showing file, detail, and progress steps

Accessibility and semantics:
- Uses aria-labelledby to associate heading with section
- Icons use aria-hidden where decorative
- Links are semantic <a> via Button asChild

Responsive behavior:
- Stacks vertically on small screens and aligns horizontally on larger screens
- Typography scales with sm:text-* utilities

**Section sources**
- [HomePage.tsx:181-257](file://frontend/src/pages/HomePage.tsx#L181-L257)

### Sample Order Slip Visualization
- Renders a stylized paper stack with a tear line and a checklist of progress milestones.
- Uses aria-hidden for purely decorative layers.
- Highlights the final step with a pulsing indicator.

**Section sources**
- [HomePage.tsx:92-147](file://frontend/src/pages/HomePage.tsx#L92-L147)

### How It Works Steps
- Four steps: Upload files, Pay with QR Ph, Review by team, Printed and ready.
- Each step has an icon, title, and description.
- A vertical timeline connects steps visually.

Walkthrough video:
- Embedded via iframe with lazy loading and fullscreen support.
- Positioned next to the steps and sticky on desktop.

Accessibility:
- Ordered list provides semantic sequence
- Video iframe has a descriptive title

**Section sources**
- [HomePage.tsx:259-315](file://frontend/src/pages/HomePage.tsx#L259-L315)

### Promotional Banner Integration
- Fetches active promotions via React Query.
- If at least one exists, shows a prominent banner linking to the offer page.
- Displays banner text or fallback title and end date formatted for locale.

Data fetching pattern:
- Single query key ["active-promotions"]
- retry: false to avoid repeated failed attempts

**Section sources**
- [HomePage.tsx:149-180](file://frontend/src/pages/HomePage.tsx#L149-L180)
- [promotions.ts:45-48](file://frontend/src/lib/promotions.ts#L45-L48)

### Catalogue Services Showcase
- Fetches all catalogue products using pagination helper.
- Shows a grid of cards with cover images, category, featured badge, description, price, and actions.
- Handles loading skeletons and hides the section on error.

Data fetching pattern:
- Query key ["catalogue-products", "all"]
- Uses fetchAllCatalogueProducts which paginates up to 20 pages until count is reached

Pricing formatting:
- Uses formatPeso from utils to render Philippine Peso values

Accessibility:
- Cards use article elements
- Images have alt text
- Featured badges and categories are labeled appropriately

**Section sources**
- [HomePage.tsx:317-423](file://frontend/src/pages/HomePage.tsx#L317-L423)
- [catalogue.ts:79-89](file://frontend/src/lib/catalogue.ts#L79-L89)
- [utils.ts:8-13](file://frontend/src/lib/utils.ts#L8-L13)

### Visit the Shop Section
- Displays storefront image with caption guidance.
- Lists shop name, owner, and address using definition lists.
- Provides “Open in Maps” link to Google Maps.
- Embeds a Google Maps iframe centered on shop coordinates.

Map integration:
- Coordinates and embed URL are constants derived from the shop’s location.
- The iframe includes a descriptive title and safe browsing attributes.

Accessibility:
- Semantic figure/figcaption for the image
- Address wrapped in <address>
- External link includes sr-only text indicating new tab

**Section sources**
- [HomePage.tsx:425-527](file://frontend/src/pages/HomePage.tsx#L425-L527)

### Closing Call-to-Action
- Simple section encouraging users to start an order.
- Uses a contrasting background and clear button.

**Section sources**
- [HomePage.tsx:529-554](file://frontend/src/pages/HomePage.tsx#L529-L554)

## Dependency Analysis
- React Query: Manages caching and lifecycle for promotions and catalogue queries.
- API clients:
  - fetchActivePromotions calls /promotions/active/
  - fetchAllCatalogueProducts paginates /catalogue/products/
- Utilities:
  - cn merges class names safely
  - formatPeso formats currency for display
- Theme:
  - Tailwind config maps semantic color tokens to CSS variables
  - index.css defines base tokens and typography

```mermaid
graph LR
HP["HomePage.tsx"] --> PQ["promotions.ts"]
HP --> PC["catalogue.ts"]
HP --> UT["utils.ts"]
HP --> TW["tailwind.config.js"]
HP --> CSS["index.css"]
PQ --> API["/promotions/active/"]
PC --> API2["/catalogue/products/"]
```

**Diagram sources**
- [HomePage.tsx:1-22](file://frontend/src/pages/HomePage.tsx#L1-L22)
- [promotions.ts:45-48](file://frontend/src/lib/promotions.ts#L45-L48)
- [catalogue.ts:79-89](file://frontend/src/lib/catalogue.ts#L79-L89)
- [utils.ts:1-13](file://frontend/src/lib/utils.ts#L1-L13)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)
- [index.css:1-78](file://frontend/src/index.css#L1-L78)

**Section sources**
- [HomePage.tsx:1-22](file://frontend/src/pages/HomePage.tsx#L1-L22)
- [promotions.ts:1-124](file://frontend/src/lib/promotions.ts#L1-L124)
- [catalogue.ts:1-162](file://frontend/src/lib/catalogue.ts#L1-L162)
- [utils.ts:1-30](file://frontend/src/lib/utils.ts#L1-L30)
- [tailwind.config.js:1-69](file://frontend/tailwind.config.js#L1-L69)
- [index.css:1-78](file://frontend/src/index.css#L1-L78)

## Performance Considerations
- Lazy loading:
  - Walkthrough iframe and map iframe use loading="lazy"
  - Product images use loading="lazy" and decoding="async"
- Pagination:
  - Catalogue fetch loops up to 20 pages but stops early when count is reached
- Error handling:
  - Promotions and catalogue queries set retry: false to prevent unnecessary retries
  - Catalogue section hides itself on error state
- Rendering efficiency:
  - Skeleton loaders shown during catalogue loading
  - Conditional rendering avoids unnecessary DOM for empty promotions

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Promotions not showing:
  - Verify /promotions/active/ returns data
  - Check query key ["active-promotions"] and network tab for errors
- Catalogue section missing:
  - Confirm /catalogue/products/ responds with results
  - Ensure pagination logic does not break due to unexpected response shape
- Map not displaying:
  - Validate lat/lng constants and generated embed URL
  - Check browser console for blocked mixed content or CORS issues
- Walkthrough video not playing:
  - Ensure external embed URL is accessible
  - Verify allowfullscreen and picture-in-picture permissions

**Section sources**
- [HomePage.tsx:149-160](file://frontend/src/pages/HomePage.tsx#L149-L160)
- [HomePage.tsx:301-313](file://frontend/src/pages/HomePage.tsx#L301-L313)
- [HomePage.tsx:515-525](file://frontend/src/pages/HomePage.tsx#L515-L525)

## Conclusion
The HomePage component delivers a cohesive, accessible, and responsive landing experience. It integrates live promotions and catalogue data through React Query, showcases the ordering process with clear steps and a walkthrough video, and provides practical shop location information with both an image and an embedded map. The codebase leverages Tailwind CSS and semantic tokens for consistent theming and maintains strong accessibility practices throughout.

[No sources needed since this section summarizes without analyzing specific files]