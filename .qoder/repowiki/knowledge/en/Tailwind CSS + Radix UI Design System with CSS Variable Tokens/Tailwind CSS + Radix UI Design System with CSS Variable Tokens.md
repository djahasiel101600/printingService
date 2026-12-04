---
kind: frontend_style
name: Tailwind CSS + Radix UI Design System with CSS Variable Tokens
category: frontend_style
scope:
    - '**'
source_files:
    - frontend/tailwind.config.js
    - frontend/src/index.css
    - frontend/postcss.config.js
    - frontend/package.json
    - frontend/src/lib/utils.ts
    - frontend/src/components/ui/alert.tsx
    - frontend/src/components/ui/badge.tsx
    - frontend/src/components/ui/card.tsx
    - frontend/src/components/ui/dialog.tsx
    - frontend/src/components/ui/input.tsx
    - frontend/src/components/ui/label.tsx
    - frontend/src/components/ui/progress.tsx
    - frontend/src/components/OrderStatusBanner.tsx
    - frontend/src/components/StatusBadge.tsx
---

## Approach

The frontend (`frontend/`) is a Vite + React application styled with **Tailwind CSS v3** (via PostCSS) and **Radix UI** unstyled primitives. There is no CSS-in-JS library, SCSS, or design-system framework beyond Tailwind; styling is composed from utility classes plus a small set of semantic CSS variables that act as the single source of truth for colors, spacing, and radii.

## Key files and packages

- `frontend/tailwind.config.js` — declares the theme extension: semantic color tokens (`primary`, `secondary`, `destructive`, `muted`, `accent`, `card`, `border`, `input`, `ring`) mapped to HSL CSS variables, plus status tones (`info`, `progress`, `attention`, `success`, `danger`) and `borderRadius` derived from `--radius`. Dark mode is enabled via `darkMode: ["class"]`.
- `frontend/src/index.css` — defines the `:root` CSS custom properties (e.g. `--background: 40 33% 98%`, `--primary: 24 70% 45%`, `--radius: 0.625rem`), applies `@tailwind base/components/utilities`, sets global `body` typography, and ships a `@media print` block that hides app chrome and only renders elements carrying `.print-poster` / `.print-receipt`.
- `frontend/postcss.config.js` — runs `tailwindcss` then `autoprefixer`.
- `frontend/package.json` — dependencies include `tailwindcss`, `autoprefixer`, `postcss`, `@radix-ui/*` (checkbox, dialog, dropdown-menu, label, progress, radio-group, select, separator, slot, switch, tabs), `class-variance-authority`, `clsx`, `tailwind-merge`, `lucide-react`, `sonner`, `react-router-dom`, `@tanstack/react-query`, `axios`, `qrcode.react`.
- `frontend/src/lib/utils.ts` — exports the shared `cn(...)` helper (combines `clsx` + `tailwind-merge`) used across every component.
- `frontend/src/components/ui/` — hand-built Radix-based primitive components (`alert`, `badge`, `card`, `checkbox`, `dialog`, `input`, `label`, `progress`, …) that wrap Radix primitives and apply Tailwind classes through `cn`.

## Architecture and conventions

1. **Design tokens live in CSS variables.** All colors are expressed as `hsl(var(--name))` in `tailwind.config.js` and defined numerically in `:root` inside `index.css`. The config comment explicitly states that order-status colors are "deliberately NOT shades of primary" so status never collides with brand actions. Re-theming happens by editing these variables in one place.
2. **Semantic token names over raw values.** Components use `bg-background`, `text-foreground`, `border-destructive`, `bg-primary`, `text-primary-foreground`, etc., rather than hard-coded hex/hsl literals.
3. **Class merging via `cn`.** Every component imports `{ cn }` from `@/lib/utils` and passes it into `className={cn(...)}` so callers can override defaults without conflicts. This is the de-facto convention across `components/` and `components/ui/`.
4. **Radix primitives + Tailwind utilities.** Interactive primitives (dialogs, selects, switches, tabs, checkboxes, radio groups, badges, alerts, cards, inputs, labels, progress bars) are built under `src/components/ui/` using `@radix-ui/*`; they receive no visual style beyond Tailwind utility classes.
5. **Status semantics are explicit.** A dedicated palette (`info`, `progress`, `attention`, `success`, `danger`) with paired `-foreground` tokens is used for badges, banners, and stepper indicators (see `OrderStatusBanner.tsx`, `StatusBadge.tsx`).
6. **Print stylesheet is scoped.** A `@media print` block in `index.css` hides everything except nodes marked `.print-poster` or `.print-receipt`, which are positioned fixed and centered for kiosk posters and order receipts.
7. **Dark mode is class-driven.** `darkMode: ["class"]` means dark variants are toggled by adding a `dark` class on an ancestor element; the same `--*` variables are expected to be redefined under a `:root.dark` selector (the current `:root` block provides light-mode defaults).
8. **Responsive strategy is Tailwind breakpoints.** Components use Tailwind's responsive prefixes (e.g. `sm:p-5`, `max-w-40`) rather than media queries in CSS.

## Conventions and constraints

- Colors must be referenced through the semantic Tailwind tokens (`bg-*`, `text-*`, `border-*`) derived from CSS variables; hard-coded color literals are avoided in favor of `var(--*)`.
- Status colors (`info`, `progress`, `attention`, `success`, `danger`) are treated as distinct tokens from `primary`/`secondary` — this is documented in the config comment and enforced by the separate token groupings.
- Component `className` props should be merged through `cn()` from `@/lib/utils` so caller overrides work correctly.
- Print-only regions must opt in via the `.print-poster` / `.print-receipt` classes consumed by the `@media print` block in `index.css`.
- Dark-mode styles follow the `["class"]` strategy: add a `dark` class on an ancestor and redefine the `--*` variables under `:root.dark`.