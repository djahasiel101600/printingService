---
kind: frontend_style
name: Tailwind + Radix UI Design System with CSS Custom Properties Tokens
category: frontend_style
scope:
    - '**'
source_files:
    - frontend/tailwind.config.js
    - frontend/src/index.css
    - frontend/package.json
    - frontend/src/lib/utils.ts
    - frontend/src/components/ui/button.tsx
---

## What system/approach is used

The frontend (`frontend/`) is a Vite + React + TypeScript application styled with **Tailwind CSS v3** (configured via `tailwind.config.js`), built on top of **Radix UI primitives** (`@radix-ui/*`) for unstyled, accessible base components. Styling follows a token-driven approach: all colors, radii, and shadows are declared as CSS custom properties in `src/index.css` under `:root`, then mapped into Tailwind theme extensions so every component references semantic tokens rather than raw values.

Key packages involved (from `package.json`):
- `tailwindcss` ^3.4.13, `autoprefixer`, `postcss` — build-time CSS pipeline
- `class-variance-authority` (cva) + `clsx` + `tailwind-merge` — variant-based component styling with safe class merging
- `@radix-ui/react-*` (checkbox, dialog, dropdown-menu, label, progress, radio-group, select, separator, slot, switch, tabs) — headless UI primitives
- `lucide-react` — icon set
- `sonner` — toast notifications
- `react-router-dom` — routing

## Key files and packages

- `frontend/tailwind.config.js` — declares `darkMode: "class"`, scans `./index.html` and `./src/**/*.{ts,tsx}`, and extends the theme with semantic color tokens (`primary`, `secondary`, `muted`, `accent`, `destructive`, `card`, `border`, `input`, `ring`, plus status tokens `info`, `progress`, `attention`, `success`, `danger`, decorative `gold`, and brand gradient tokens `brand-deep` / `brand-bright`). Also defines `boxShadow.card`, `boxShadow.brand`, and `borderRadius.lg/md/sm/pill`.
- `frontend/src/index.css` — root CSS custom properties (`--background`, `--foreground`, `--primary`, `--radius`, etc.), global `body` styles, a `@layer components` block with reusable brand surfaces (`.brand-gradient`, `.brand-wash`, `.brand-shadow`, `.card-shadow`, `.pill-gold`, `.pill-brand`, `.pill-soft`, `.brand-arc`, `.brand-base-line`, `.feature-strip`, `.feature-check`), and a `@media print` block that hides app chrome and only renders elements marked `.print-poster` or `.print-receipt`.
- `frontend/src/lib/utils.ts` — shared `cn(...)` helper combining `clsx` + `tailwind-merge` for conditional class composition.
- `frontend/src/components/ui/*.tsx` — low-level primitive wrappers (button, card, badge, input, dialog, table, tabs, select, checkbox, radio-group, switch, alert, skeleton, sheet, textarea, label, progress, separator, dropdown-menu).
- `frontend/src/components/*.tsx` — domain components (e.g., `OrderStatusBanner.tsx`, `StatusBadge.tsx`, `PromotionBenefitBadge.tsx`, `QuoteBreakdown.tsx`, `FileReviewCard.tsx`, `PageColorReview.tsx`).

## Architecture and conventions

### Token layering
All visual values live in `:root` CSS variables as HSL triplets consumed via `hsl(var(--token))`. The comment in `index.css` documents the design intent: royal blue is the action colour, gold is the highlight, navy ink sits on a pale blue ground. Tokens are grouped into three categories:
1. **Base tokens** — `background`, `foreground`, `card`, `card-foreground`, `border`, `input`, `ring`, `radius`.
2. **Semantic tokens** — `primary`, `secondary`, `muted`, `accent`, `destructive` (each paired with a `-foreground` counterpart).
3. **Status & brand tokens** — `info`, `progress`, `attention`, `success`, `danger` (semantic status tones) and `gold`, `brand-deep`, `brand-bright` (decorative brand extensions).

The config comment explicitly states the rule: *status colours must never be confused with a brand action*, and *gold is a highlight ink, not a status* — never use it for success, warning, or error.

### Component styling pattern
Components in `src/components/ui/` use `class-variance-authority` (`cva`) to declare variants. Example from `button.tsx`: variants include `default`, `destructive`, `outline`, `secondary`, `gold`, `ghost`, `link`, and sizes `default`, `sm`, `lg`, `icon`. The default variant uses the `.brand-gradient` class from `index.css` and a `shadow-brand` utility; the `gold` variant is reserved for the single money action per screen (place order / pay). All variants merge through the shared `cn()` helper.

### Brand surface classes
Recurring shapes from the artwork (gradient band, gold pill, curved edge, check strip) are exposed as component-layer classes in `index.css` so pages adopt them with one class name instead of stacking arbitrary Tailwind values. These include `.brand-gradient`, `.brand-wash`, `.brand-shadow`, `.card-shadow`, `.pill-gold`, `.pill-brand`, `.pill-soft`, `.brand-arc`, `.brand-base-line`, `.feature-strip`, `.feature-strip-item`, and `.feature-check`.

### Print stylesheet
A dedicated `@media print` block hides everything under `body` except elements carrying `.print-poster` or `.print-receipt`, positioning them fixed and centering them. This supports the kiosk QR poster and order receipt flows.

### Responsive strategy
Responsive behavior is expressed with Tailwind's responsive prefixes (`sm:`) inside component-layer classes (e.g., `.feature-strip` switches from stacked to horizontal at `sm:flex-row`, and vertical rules between items are applied only at `min-width: 640px`). Dark mode is enabled via the `class` strategy (`darkMode: ["class"]`), meaning dark mode is toggled by adding a `dark` class on an ancestor element.

### Typography
Body font is a system stack: `ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`. Headings (`h1`–`h3`) get tight letter-spacing (`-0.015em`) to match the flyer's weight without loading a webfont.

## Conventions and constraints

- **Colors are tokens, never hex literals.** Every color in the codebase is referenced as `hsl(var(--token))` or via Tailwind utilities derived from those tokens. Re-theming happens in exactly one place (`:root` in `index.css`).
- **Status vs. brand separation is enforced by comments in the source.** Status tokens (`info`, `progress`, `attention`, `success`, `danger`) are deliberately kept off the royal-blue hue of `primary`; `attention` stays orange so it is not mistaken for decorative gold. Gold is documented as decoration, never a status.
- **Brand surfaces go in `@layer components`.** Recurring artwork-derived shapes (gradients, pills, arcs, strips) are defined as named classes in `index.css` rather than inline arbitrary values.
- **Component variants use cva + cn.** All `src/components/ui/*.tsx` primitives follow the same pattern: define a `cva` object with `variants` and `defaultVariants`, then compose with `cn(buttonVariants({ variant, size, className }))`.
- **Print regions are opt-in via class names.** Only elements marked `.print-poster` or `.print-receipt` render when printing; the on-screen Print button sits outside these regions.
- **Dark mode is class-based.** Consumers must add/remove a `dark` class on an ancestor to toggle; there is no automatic media-query detection.
- **Border radius is centralized.** `borderRadius.lg/md/sm` are computed from `var(--radius)` (set to `0.75rem`), with an additional `pill` value of `999px`.