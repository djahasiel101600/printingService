---
kind: frontend_style
name: Tailwind + Radix + CVA Design System with CSS-Variable Tokens
category: frontend_style
scope:
    - '**'
source_files:
    - frontend/tailwind.config.js
    - frontend/postcss.config.js
    - frontend/src/index.css
    - frontend/src/components/ui/button.tsx
    - frontend/src/components/ui/badge.tsx
    - frontend/src/components/ui/card.tsx
    - frontend/src/components/ui/dialog.tsx
    - frontend/src/components/ui/select.tsx
    - frontend/src/components/ui/tabs.tsx
    - frontend/src/components/ui/progress.tsx
    - frontend/src/components/ui/alert.tsx
    - frontend/src/components/ui/input.tsx
    - frontend/src/components/ui/label.tsx
    - frontend/src/components/ui/switch.tsx
    - frontend/src/components/ui/radio-group.tsx
    - frontend/src/components/ui/separator.tsx
    - frontend/src/components/ui/sheet.tsx
    - frontend/src/components/ui/skeleton.tsx
    - frontend/src/components/ui/table.tsx
    - frontend/src/components/ui/textarea.tsx
    - frontend/src/components/ui/checkbox.tsx
    - frontend/src/components/ui/dropdown-menu.tsx
    - frontend/package.json
---

## Approach

The frontend is a React 18 / Vite application styled entirely with **Tailwind CSS v3** (configured via `tailwind.config.js` and `postcss.config.js`). The visual system is built on three cooperating layers:

1. **CSS custom properties as design tokens** — all colours, radii, and semantic tones are declared as `--token` variables in `src/index.css` under `:root`, then consumed through Tailwind's `hsl(var(--token))` syntax.
2. **Tailwind theme extension** — `tailwind.config.js` maps semantic colour names (`primary`, `secondary`, `destructive`, `muted`, `accent`, `card`, plus status tokens `info`, `progress`, `attention`, `success`, `danger`, and decorative `gold`, `brand-deep`, `brand-bright`) onto those CSS variables, along with brand-specific `boxShadow` values and a `borderRadius.pill` token.
3. **Radix UI primitives + class-variance-authority (CVA)** — unstyled accessible components live in `src/components/ui/*` (button, badge, card, dialog, select, tabs, progress, etc.) and are composed with CVA variant maps; `clsx` + `tailwind-merge` (`cn`) merge user-supplied classes over defaults.

There is no component library beyond this local `ui/` folder, no SCSS/Sass pipeline, and no CSS-in-JS runtime — styles are compiled by PostCSS → Tailwind → Autoprefixer.

## Key files

- `frontend/tailwind.config.js` — theme extensions, semantic colour map, brand shadows, border-radius tokens.
- `frontend/postcss.config.js` — Tailwind + Autoprefixer pipeline.
- `frontend/src/index.css` — `@tailwind base/components/utilities` directives, `:root` token definitions, `@layer components` reusable shapes (`.brand-gradient`, `.brand-wash`, `.brand-shadow`, `.card-shadow`, `.pill-gold`, `.pill-brand`, `.pill-soft`, `.brand-arc`, `.brand-base-line`, `.feature-strip*`, `.feature-check`), and a `@media print` block that hides app chrome and reveals only `.print-poster` / `.print-receipt` regions.
- `frontend/src/components/ui/*.tsx` — CVA-driven primitive components (`button.tsx`, `badge.tsx`, `card.tsx`, `dialog.tsx`, `select.tsx`, `tabs.tsx`, `progress.tsx`, `alert.tsx`, `input.tsx`, `label.tsx`, `switch.tsx`, `radio-group.tsx`, `separator.tsx`, `sheet.tsx`, `skeleton.tsx`, `table.tsx`, `textarea.tsx`, `checkbox.tsx`, `dropdown-menu.tsx`).
- `frontend/package.json` — dependencies: `tailwindcss`, `autoprefixer`, `postcss`, `@radix-ui/*`, `class-variance-authority`, `clsx`, `tailwind-merge`, `lucide-react`, `sonner`, `react-router-dom`, `@tanstack/react-query`, `axios`, `qrcode.react`.

## Architecture & conventions

- **Token-first theming.** Every colour is referenced as `hsl(var(--name))` rather than a literal hex. Changing the shop palette means editing only the `:root` block in `index.css`; comments explicitly state that re-theming happens in exactly one place and that status colours must never reuse the royal-blue `primary` hue so they cannot be mistaken for brand actions.
- **Semantic vs decorative separation.** Tokens are split into three groups documented in comments: core surface tokens (`background`, `foreground`, `card`, `border`, `input`, `ring`), semantic status tokens (`info`, `progress`, `attention`, `success`, `danger`), and decorative brand extensions (`gold`, `brand-deep`, `brand-bright`). The comment in `tailwind.config.js` states the rule: *"Gold is a highlight ink, not a status: never use it for success, warning or error."*
- **Reusable brand shapes in `@layer components`.** Recurring artwork-derived shapes (gradient band, gold pill, curved arc, feature strip) are exposed as single-class utilities (`.brand-gradient`, `.brand-wash`, `.brand-shadow`, `.card-shadow`, `.pill-gold`, `.pill-brand`, `.pill-soft`, `.brand-arc`, `.brand-base-line`, `.feature-strip`, `.feature-strip-item`, `.feature-check`) so pages adopt them with one class instead of stacking arbitrary Tailwind values.
- **CVA variant maps per primitive.** Each `ui/` component declares a `cva(...)` map of `variant` and `size` options with sensible defaults (e.g. `Button` variants: `default`, `destructive`, `outline`, `secondary`, `gold`, `ghost`, `link`; sizes: `default`, `sm`, `lg`, `icon`). The `default` button uses the `.brand-gradient` class from `index.css` and achieves hover lift via `filter: brightness()` rather than swapping `background-image`, because a background image would win over the gradient.
- **Dark mode via Tailwind `class` strategy.** `darkMode: ["class"]` is set in `tailwind.config.js`, meaning dark mode is toggled by adding a `dark` class on an ancestor element (not by OS preference).
- **Print output.** A dedicated `@media print` block hides `body *` visibility except for elements marked `.print-poster` or `.print-receipt`, which are positioned fixed and centered — used by the kiosk QR poster and order receipt flows.
- **Typography.** Body uses `ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` (no webfont request). Headings `h1–h3` get `letter-spacing: -0.015em` to match the flyer's weight without layout shift.
- **Responsive breakpoints.** Utility classes rely on Tailwind's default breakpoints; the feature strip switches from stacked to horizontal at `sm:` (640px), with vertical rules applied only above that width.

## Conventions & constraints

- All colours must be referenced through the `hsl(var(--token))` mechanism defined in `index.css`; hard-coded hex colours for theming purposes are avoided.
- Status semantics (`info`, `progress`, `attention`, `success`, `danger`) must not reuse the `primary` blue hue, so order statuses are visually distinct from brand actions.
- The `gold` token is reserved for decorative highlights and the single money action on a screen (place order / pay); it must not be used for success, warning, or error states.
- Brand surfaces should be adopted via the pre-defined component-layer classes (`.brand-gradient`, `.brand-wash`, `.brand-shadow`, `.card-shadow`, `.pill-gold`, `.pill-brand`, `.pill-soft`, `.brand-arc`, `.brand-base-line`, `.feature-strip*`, `.feature-check`) rather than composing ad-hoc Tailwind stacks.
- Primitive components in `src/components/ui/` are the single source of truth for shared styling; new interactive elements should extend these CVA-based components and pass `className` through `cn(...)`.
- Dark mode is opt-in via the `dark` class (Tailwind `class` strategy); there is no automatic OS-dark detection.
- Print-only content must be wrapped in `.print-poster` or `.print-receipt` so the `@media print` block can isolate it from the app chrome.