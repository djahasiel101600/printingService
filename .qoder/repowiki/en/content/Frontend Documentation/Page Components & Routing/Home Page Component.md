# Home Page Component

<cite>
**Referenced Files in This Document**
- [HomePage.tsx](file://frontend/src/pages/HomePage.tsx)
- [PromotionCountdown.tsx](file://frontend/src/components/PromotionCountdown.tsx)
- [button.tsx](file://frontend/src/components/ui/button.tsx)
- [catalogue.ts](file://frontend/src/lib/catalogue.ts)
- [promotions.ts](file://frontend/src/lib/promotions.ts)
- [types.ts](file://frontend/src/lib/types.ts)
- [utils.ts](file://frontend/src/lib/utils.ts)
- [tailwind.config.js](file://frontend/tailwind.config.js)
- [index.css](file://frontend/src/index.css)
</cite>

## Update Summary
**Changes Made**
- Updated product cover photo aspect ratio documentation to reflect correction from 16:9 to 4:3 for consistent display across homepage product listings
- Enhanced coverage of image aspect ratio standards aligned with 1600x1200 upload dimensions
- Added clarification on how the 4:3 aspect ratio ensures proper display of product cover images without cropping

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Brand System Integration](#brand-system-integration)
7. [Dependency Analysis](#dependency-analysis)
8. [Performance Considerations](#performance-considerations)
9. [Troubleshooting Guide](#troubleshooting-guide)
10. [Conclusion](#conclusion)

## Introduction
This document explains the HomePage component, the main landing page for the printing service. It covers the hero section with shop information and call-to-action buttons, the "How it works" four-step guide, promotional banner integration with live countdown timers, catalogue services showcase, data fetching patterns using React Query, responsive design with Tailwind CSS, embedded walkthrough video, shop location display with Google Maps embed, sample order slip visualization, and accessibility features including ARIA labels and semantic HTML structure. The component now incorporates a comprehensive brand system featuring royal blue gradients, gold accents, and consistent design tokens throughout the interface, along with dynamic promotion countdown functionality.

## Project Structure
The HomePage is a single-page React component that composes several sections:
- Promotional banner with live countdown (conditional)
- Hero section with shop info and CTAs
- "How it works" steps with an embedded walkthrough video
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
D --> I["Brand system<br/>gradients, gold accents"]
E --> J["CSS variables<br/>brand tokens"]
B --> K["PromotionCountdown<br/>live urgency indicator"]
K --> L["starts_at, ends_at, is_live"]
```

**Diagram sources**
- [HomePage.tsx:149-160](file://frontend/src/pages/HomePage.tsx#L149-L160)
- [promotions.ts:45-48](file://frontend/src/lib/promotions.ts#L45-L48)
- [catalogue.ts:79-89](file://frontend/src/lib/catalogue.ts#L79-L89)
- [button.tsx:16-22](file://frontend/src/components/ui/button.tsx#L16-L22)
- [PromotionCountdown.tsx:108-148](file://frontend/src/components/PromotionCountdown.tsx#L108-L148)

**Section sources**
- [HomePage.tsx:1-580](file://frontend/src/pages/HomePage.tsx#L1-L580)

## Core Components
- Promotional banner: Displays the first active promotion if available, linking to its offer page with brand gradient styling and a live countdown timer showing urgency based on promotion deadlines.
- Hero section: Headline, description, primary and secondary CTAs, assurance list, and shop location text. Includes a decorative sample order slip with brand styling.
- How it works: Four ordered steps with icons and descriptions; includes a sticky walkthrough video panel with brand gradient step indicators.
- Catalogue services: Grid of product cards fetched via React Query, with featured highlighting, pricing, and quick-order links using brand shadows and borders. **Updated** Product cover images now use 4:3 aspect ratio to match recommended 1600x1200 upload dimensions.
- Visit the shop: Storefront image, owner/address details, "Open in Maps" link, and an embedded Google Map iframe.
- Closing CTA: Final call to action to start an order with brand gradient background.

Key implementation highlights:
- Data fetching uses React Query with explicit query keys and retry disabled for these endpoints.
- Responsive layout relies on Tailwind utility classes and theme tokens defined in CSS variables.
- Accessibility is addressed through ARIA attributes, semantic elements, and descriptive titles.
- Brand system integration provides consistent visual language across all components.
- Live promotion countdowns provide real-time urgency indicators with automatic expiration handling.
- **Updated** Consistent 4:3 aspect ratio for product cover images ensures proper display without cropping.

**Section sources**
- [HomePage.tsx:149-580](file://frontend/src/pages/HomePage.tsx#L149-L580)

## Architecture Overview
The HomePage orchestrates UI composition and data fetching. It consumes two external services:
- Promotions API for active promotions
- Catalogue API for all products

It renders conditional content based on loading and error states, integrates third-party resources (walkthrough video and Google Maps), and displays live countdown timers for active promotions. The component leverages a comprehensive brand system for consistent visual styling.

```mermaid
sequenceDiagram
participant User as "User"
participant HP as "HomePage"
participant RQ as "React Query"
participant Promo as "Promotions API"
participant Cat as "Catalogue API"
participant Brand as "Brand System"
participant Countdown as "PromotionCountdown"
User->>HP : Navigate to Home
HP->>RQ : useQuery("active-promotions")
RQ->>Promo : GET /promotions/active/
Promo-->>RQ : Promotion[]
RQ-->>HP : promotionsQuery.data
HP->>Countdown : Render with starts_at, ends_at, is_live
Countdown-->>HP : Live countdown display
HP->>RQ : useQuery(["catalogue-products","all"])
RQ->>Cat : GET /catalogue/products/?page=...
Cat-->>RQ : Paginated<CatalogueProduct>[]
RQ-->>HP : catalogueProducts
HP->>Brand : Apply brand gradients, gold accents
Brand-->>HP : Consistent styling tokens
HP-->>User : Render branded banner with countdown, hero, steps, catalogue, map, CTA
```

**Diagram sources**
- [HomePage.tsx:149-160](file://frontend/src/pages/HomePage.tsx#L149-L160)
- [promotions.ts:45-48](file://frontend/src/lib/promotions.ts#L45-L48)
- [catalogue.ts:79-89](file://frontend/src/lib/catalogue.ts#L79-L89)
- [PromotionCountdown.tsx:108-148](file://frontend/src/components/PromotionCountdown.tsx#L108-L148)
- [index.css:79-179](file://frontend/src/index.css#L79-L179)

## Detailed Component Analysis

### Hero Section
- Purpose: Introduce the service, provide immediate actions, and establish trust with assurances and shop location context.
- Key elements:
  - Title and description with gold accent text
  - Primary CTA: Start a print order (gold variant)
  - Secondary CTA: Track an order (transparent with ring)
  - Assurance list with check icons in feature strips
  - Shop location text referencing the store name and town
  - Decorative sample order slip showing file, detail, and progress steps

Accessibility and semantics:
- Uses aria-labelledby to associate heading with section
- Icons use aria-hidden where decorative
- Links are semantic <a> via Button asChild

Responsive behavior:
- Stacks vertically on small screens and aligns horizontally on larger screens
- Typography scales with sm:text-* utilities
- Brand gradient background with white arc effect

**Updated** The hero section now uses the brand gradient system with `brand-gradient` class and includes gold accent typography for key messaging.

**Section sources**
- [HomePage.tsx:181-276](file://frontend/src/pages/HomePage.tsx#L181-L276)

### Sample Order Slip Visualization
- Renders a stylized paper stack with a tear line and a checklist of progress milestones.
- Uses aria-hidden for purely decorative layers.
- Highlights the final step with a pulsing indicator.
- Applies brand card styling with shadow effects.

**Section sources**
- [HomePage.tsx:92-148](file://frontend/src/pages/HomePage.tsx#L92-L148)

### How It Works Steps
- Four steps: Upload files, Pay with QR Ph, Review by team, Printed and ready.
- Each step has an icon, title, and description.
- A vertical timeline connects steps visually.
- Step indicators use brand gradient backgrounds.

Walkthrough video:
- Embedded via iframe with lazy loading and fullscreen support.
- Positioned next to the steps and sticky on desktop.
- Container uses brand border and shadow styling.

Accessibility:
- Ordered list provides semantic sequence
- Video iframe has a descriptive title

**Updated** Step indicators now use the brand gradient system for consistent visual hierarchy.

**Section sources**
- [HomePage.tsx:278-334](file://frontend/src/pages/HomePage.tsx#L278-L334)

### Promotional Banner Integration with Live Countdown
- Fetches active promotions via React Query.
- If at least one exists, shows a prominent banner linking to the offer page.
- **Updated** Now uses the PromotionCountdown component to display a live urgency indicator instead of a static 'Ends {date}' string.
- The countdown displays real-time remaining time based on activePromotion.starts_at, ends_at, and is_live fields.
- Renders nothing when no deadline exists or when the promotion has no expiry.
- Uses brand gradient background with gold accent text.

Data fetching pattern:
- Single query key ["active-promotions"]
- retry: false to avoid repeated failed attempts

Countdown functionality:
- Supports both countdown to end date (for live offers) and countdown to start date (for pre-launch teasers)
- Automatically handles urgency states with gold accents and pulse animations
- Provides accessible screen reader announcements for time changes
- Handles expiration gracefully with appropriate status messages

**Updated** The promotional banner now incorporates the PromotionCountdown component for live urgency indicators, brand gradient styling, and gold accent colors for enhanced visual appeal.

**Section sources**
- [HomePage.tsx:149-196](file://frontend/src/pages/HomePage.tsx#L149-L196)
- [PromotionCountdown.tsx:108-148](file://frontend/src/components/PromotionCountdown.tsx#L108-L148)
- [promotions.ts:45-48](file://frontend/src/lib/promotions.ts#L45-L48)

### Catalogue Services Showcase
- Fetches all catalogue products using pagination helper.
- Shows a grid of cards with cover images, category, featured badge, description, price, and actions.
- Handles loading skeletons and hides the section on error.
- Featured products have enhanced borders and rings using brand colors.

Data fetching pattern:
- Query key ["catalogue-products", "all"]
- Uses fetchAllCatalogueProducts which paginates up to 20 pages until count is reached

Pricing formatting:
- Uses formatPeso from utils to render Philippine Peso values

Accessibility:
- Cards use article elements
- Images have alt text
- Featured badges and categories are labeled appropriately

**Updated** Product cards now use brand shadows, borders, and hover effects for consistent visual treatment. **Updated** Product cover images now use 4:3 aspect ratio (`aspect-[4/3]`) to match the recommended 1600x1200 upload dimensions, ensuring consistent display across homepage product listings without cropping. The aspect ratio is applied consistently with other pages in the application, providing uniform presentation of product imagery.

**Section sources**
- [HomePage.tsx:336-446](file://frontend/src/pages/HomePage.tsx#L336-L446)
- [catalogue.ts:79-89](file://frontend/src/lib/catalogue.ts#L79-L89)
- [utils.ts:8-13](file://frontend/src/lib/utils.ts#L8-L13)

### Visit the Shop Section
- Displays storefront image with caption guidance.
- Lists shop name, owner, and address using definition lists.
- Provides "Open in Maps" link to Google Maps.
- Embeds a Google Maps iframe centered on shop coordinates.

Map integration:
- Coordinates and embed URL are constants derived from the shop's location.
- The iframe includes a descriptive title and safe browsing attributes.

Accessibility:
- Semantic figure/figcaption for the image
- Address wrapped in <address>
- External link includes sr-only text indicating new tab

**Section sources**
- [HomePage.tsx:448-550](file://frontend/src/pages/HomePage.tsx#L448-L550)

### Closing Call-to-Action
- Simple section encouraging users to start an order.
- Uses contrasting brand gradient background and clear button.
- Features gold accent button variant.

**Updated** The closing CTA now uses the brand gradient system with gold accent button styling.

**Section sources**
- [HomePage.tsx:552-577](file://frontend/src/pages/HomePage.tsx#L552-L577)

## Brand System Integration

### Design Tokens and Colors
The brand system is built around a comprehensive set of CSS custom properties that define the visual identity:

- **Primary**: Royal blue (#2563EB equivalent) used for main actions and interactive elements
- **Gold**: Warm gold (#F59E0B equivalent) used as highlight color for premium elements
- **Brand Deep**: Darker blue (#1E40AF equivalent) for gradient starts
- **Brand Bright**: Lighter blue (#3B82F6 equivalent) for gradient ends
- **Background**: Pale blue (#F8FAFC equivalent) for page background
- **Card**: White (#FFFFFF) for elevated surfaces

### Brand CSS Classes
The brand system provides reusable CSS classes for consistent styling:

- `.brand-gradient`: Creates the signature blue gradient background
- `.brand-wash`: Subtle blue wash for panels
- `.brand-shadow`: Blue-tinted elevation shadows
- `.pill-gold`: Gold highlight pills for premium elements
- `.pill-brand`: Blue pills for standard badges
- `.pill-soft`: Soft blue pills for subtle emphasis
- `.brand-arc`: Decorative white arc for section transitions
- `.brand-base-line`: Thin gold base line for solid blue sections

### Button Variants
The Button component integrates seamlessly with the brand system:

- **default**: Uses brand gradient with brightness hover effect
- **gold**: Premium gold variant for money-related actions
- **outline**: Standard outline with brand hover states
- **secondary**: Muted variant for less prominent actions
- **ghost**: Transparent with hover background
- **link**: Underlined text links

### Visual Design Principles
- **Royal Blue as Action Color**: All primary interactive elements use the royal blue brand color
- **Gold as Highlight Only**: Gold is reserved for premium elements and never used for status indicators
- **Consistent Shadows**: Blue-tinted shadows create depth while maintaining brand consistency
- **Gradient Usage**: Gradients are applied strategically to create visual hierarchy and brand recognition

**Section sources**
- [index.css:6-54](file://frontend/src/index.css#L6-L54)
- [index.css:79-179](file://frontend/src/index.css#L79-L179)
- [button.tsx:16-22](file://frontend/src/components/ui/button.tsx#L16-L22)
- [tailwind.config.js:59-68](file://frontend/tailwind.config.js#L59-L68)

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
  - index.css defines base tokens and brand component classes
- Brand System:
  - CSS custom properties define color palette
  - Reusable component classes ensure visual consistency
- **Updated** PromotionCountdown: Provides live countdown functionality with urgency indicators and accessibility features.

```mermaid
graph LR
HP["HomePage.tsx"] --> PQ["promotions.ts"]
HP --> PC["catalogue.ts"]
HP --> UT["utils.ts"]
HP --> BTN["button.tsx"]
HP --> TW["tailwind.config.js"]
HP --> CSS["index.css"]
HP --> PD["PromotionCountdown.tsx"]
PQ --> API["/promotions/active/"]
PC --> API2["/catalogue/products/"]
BTN --> BRAND["Brand System"]
CSS --> BRAND
TW --> BRAND
PD --> BRAND
```

**Diagram sources**
- [HomePage.tsx:1-24](file://frontend/src/pages/HomePage.tsx#L1-L24)
- [promotions.ts:45-48](file://frontend/src/lib/promotions.ts#L45-L48)
- [catalogue.ts:79-89](file://frontend/src/lib/catalogue.ts#L79-L89)
- [utils.ts:1-13](file://frontend/src/lib/utils.ts#L1-L13)
- [button.tsx:16-22](file://frontend/src/components/ui/button.tsx#L16-L22)
- [PromotionCountdown.tsx:1-283](file://frontend/src/components/PromotionCountdown.tsx#L1-L283)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)

**Section sources**
- [HomePage.tsx:1-24](file://frontend/src/pages/HomePage.tsx#L1-L24)
- [promotions.ts:1-124](file://frontend/src/lib/promotions.ts#L1-L124)
- [catalogue.ts:1-162](file://frontend/src/lib/catalogue.ts#L1-L162)
- [utils.ts:1-30](file://frontend/src/lib/utils.ts#L1-L30)
- [button.tsx:1-55](file://frontend/src/components/ui/button.tsx#L1-L55)
- [PromotionCountdown.tsx:1-283](file://frontend/src/components/PromotionCountdown.tsx#L1-L283)
- [tailwind.config.js:1-86](file://frontend/tailwind.config.js#L1-L86)
- [index.css:1-207](file://frontend/src/index.css#L1-L207)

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
- **Updated** Countdown optimization:
  - PromotionCountdown uses memoized target resolution to prevent unnecessary re-renders
  - Timer intervals are properly cleaned up to prevent memory leaks
  - Urgency calculations are optimized with threshold-based updates
- **Updated** Image optimization:
  - Product cover images use 4:3 aspect ratio to prevent layout shifts and ensure consistent sizing
  - Aspect ratio consistency reduces reflow during image loading
- Brand system optimization:
  - CSS custom properties enable efficient theme switching
  - Reusable brand classes reduce CSS bloat
  - Gradient backgrounds use optimized CSS gradients

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Promotions not showing:
  - Verify /promotions/active/ returns data
  - Check query key ["active-promotions"] and network tab for errors
- **Updated** Countdown not displaying:
  - Ensure activePromotion has valid starts_at or ends_at timestamps
  - Verify is_live flag is correctly set by backend
  - Check that PromotionCountdown receives proper props (variant="compact", className="mt-2")
  - Confirm that the component renders nothing when no deadline exists (expected behavior)
- Catalogue section missing:
  - Confirm /catalogue/products/ responds with results
  - Ensure pagination logic does not break due to unexpected response shape
- **Updated** Product images displaying incorrectly:
  - Verify product cover images are uploaded in 1600x1200 dimensions to match 4:3 aspect ratio
  - Check that images are not being stretched or distorted due to incorrect aspect ratio
  - Ensure object-cover CSS property is applied to maintain proper image scaling
- Map not displaying:
  - Validate lat/lng constants and generated embed URL
  - Check browser console for blocked mixed content or CORS issues
- Walkthrough video not playing:
  - Ensure external embed URL is accessible
  - Verify allowfullscreen and picture-in-picture permissions
- Brand styling issues:
  - Verify CSS custom properties are properly loaded
  - Check that brand gradient classes are compiled correctly
  - Ensure gold accent colors are not being overridden by other styles

**Section sources**
- [HomePage.tsx:149-160](file://frontend/src/pages/HomePage.tsx#L149-L160)
- [HomePage.tsx:175-183](file://frontend/src/pages/HomePage.tsx#L175-L183)
- [PromotionCountdown.tsx:108-148](file://frontend/src/components/PromotionCountdown.tsx#L108-L148)
- [HomePage.tsx:301-313](file://frontend/src/pages/HomePage.tsx#L301-L313)
- [HomePage.tsx:515-525](file://frontend/src/pages/HomePage.tsx#L515-L525)
- [HomePage.tsx:377-394](file://frontend/src/pages/HomePage.tsx#L377-L394)
- [index.css:6-54](file://frontend/src/index.css#L6-L54)

## Conclusion
The HomePage component delivers a cohesive, accessible, and responsive landing experience with a comprehensive brand system integration. It integrates live promotions and catalogue data through React Query, showcases the ordering process with clear steps and a walkthrough video, and provides practical shop location information with both an image and an embedded map. The component now features a sophisticated brand system with royal blue gradients, gold accents, and consistent design tokens that create a professional and recognizable visual identity. The codebase leverages Tailwind CSS, CSS custom properties, and semantic tokens for consistent theming while maintaining strong accessibility practices throughout. The addition of the PromotionCountdown component provides dynamic, real-time urgency indicators for active promotions, enhancing user engagement through live countdown functionality that automatically handles expiration states and provides accessible announcements. **Updated** The consistent 4:3 aspect ratio for product cover images ensures proper display without cropping, aligning with recommended 1600x1200 upload dimensions and providing uniform presentation across all product listings. The brand system ensures visual consistency across all components while providing flexibility for future design updates.

[No sources needed since this section summarizes without analyzing specific files]