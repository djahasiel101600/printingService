---
kind: frontend_style
name: Tailwind + Radix UI Design System with CSS Custom Properties Tokens
category: frontend_style
scope:
    - '**'
source_files:
    - frontend/tailwind.config.js
    - frontend/src/index.css
    - frontend/src/components/ui/button.tsx
    - frontend/src/components/ui/badge.tsx
    - frontend/src/components/ui/card.tsx
    - frontend/src/components/ui/input.tsx
    - frontend/src/components/ui/select.tsx
    - frontend/src/components/ui/dialog.tsx
    - frontend/src/components/ui/tabs.tsx
    - frontend/src/components/ui/progress.tsx
    - frontend/src/components/ui/switch.tsx
    - frontend/src/components/ui/checkbox.tsx
    - frontend/src/components/ui/radio-group.tsx
    - frontend/src/components/ui/label.tsx
    - frontend/src/components/ui/separator.tsx
    - frontend/src/components/ui/sheet.tsx
    - frontend/src/components/ui/skeleton.tsx
    - frontend/src/components/ui/table.tsx
    - frontend/src/components/ui/textarea.tsx
    - frontend/src/components/ui/dropdown-menu.tsx
    - frontend/src/components/ui/alert.tsx
---

## What system/approach is used

The frontend (`frontend/`) is a React 18 + TypeScript application built with Vite. Styling is driven by **Tailwind CSS v3** (configured via `tailwind.config.js`), layered on top of **CSS custom properties (CSS variables)** that act as design tokens, and composed through **Radix UI** primitive components (`@radix-ui/*`) wrapped in hand-authored component primitives under `src/components/ui/`. Variant-driven styling uses **class-variance-authority (cva)** combined with **clsx** and **tailwind-merge** for conditional class composition.

## Key files and packages

- `frontend/tailwind.config.js` — Tailwind configuration; extends theme colors, shadows, border-radius from CSS variables; enables `darkMode: "class"`.
- `frontend/src/index.css` — Root token definitions (`--background`, `--primary`, `--gold`, `--brand-deep`, `--brand-bright`, `--info`, `--progress`, `--attention`, `--success`, `--danger`, etc.), base layer styles, reusable brand surface classes (`.brand-gradient`, `.brand-wash`, `.brand-shadow`, `.card-shadow`, `.pill-gold`, `.pill-brand`, `.pill-soft`, `.brand-arc`, `.brand-base-line`, `.feature-strip*`, `.feature-check`), and print-scoped rules (`.print-poster`, `.print-receipt`).
- `frontend/src/components/ui/*.tsx` — Primitive components (`button.tsx`, `badge.tsx`, `card.tsx`, `alert.tsx`, `input.tsx`, `select.tsx`, `tabs.tsx`, `dialog.tsx`, `progress.tsx`, `switch.tsx`, `checkbox.tsx`, `radio-group.tsx`, `label.tsx`, `separator.tsx`, `sheet.tsx`, `skeleton.tsx`, `table.tsx`, `textarea.tsx`, `dropdown-menu.tsx`) all built with `cva` variants.
- `frontend/src/lib/utils.ts` — Exports the shared `cn(...)` helper used to merge variant classes.
- `frontend/package.json` — Declares dependencies: `tailwindcss`, `autoprefixer`, `postcss`, `@radix-ui/*`, `class-variance-authority`, `clsx`, `tailwind-merge`, `lucide-react`, `sonner`, `react-router-dom`, `@tanstack/react-query`, `axios`, `qrcode.react`.
- `frontend/postcss.config.js` — PostCSS pipeline (Tailwind → Autoprefixer).

## Architecture and conventions

### Token layer (CSS custom properties)
All visual values live as HSL triplets in `:root` inside `index.css` and are consumed via `hsl(var(--token))`. The token set is documented in comments as three groups:

1. **Base palette** — `--background`, `--foreground`, `--card`, `--border`, `--input`, `--ring`, `--radius`.
2. **Brand extensions** — `--gold`, `--gold-foreground`, `--brand-deep`, `--brand-bright`. These are decorative only; comments explicitly state they must never be used for status.
3. **Semantic status tones** — `--info`, `--progress`, `--attention`, `--success`, `--danger` (each paired with a `-foreground` counterpart). Comments document that these deliberately avoid the royal-blue hue of `--primary` so status can never be confused with a brand action.

### Theme mapping
`tailwind.config.js` maps semantic color names (`primary`, `secondary`, `destructive`, `muted`, `accent`, `card`, `info`, `progress`, `attention`, `success`, `danger`, `gold`, `brand.deep`, `brand.bright`) to the corresponding CSS variables. It also defines two brand-tinted box-shadows (`card`, `brand`) and border-radius tokens (`lg`, `md`, `sm`, `pill`).

### Component primitives
Each file under `src/components/ui/` follows the same shape:
- A `cva` definition declares a base string plus `variants` (e.g. `variant`, `size`).
- Variants reference Tailwind utility classes that in turn resolve to the token layer.
- The exported component accepts `className` and merges it via `cn(...)`.
- Example: `button.tsx` defines variants `default`, `destructive`, `outline`, `secondary`, `gold`, `ghost`, `link` and sizes `default`, `sm`, `lg`, `icon`; the `default` variant uses the `.brand-gradient` class from `index.css` and applies `shadow-brand` / `hover:brightness-110`.
- Example: `badge.tsx` defines `default`, `secondary`, `destructive`, `outline`, `gold`, `brand`, `soft` variants.

### Brand surfaces
Reusable aesthetic shapes are exposed as single-purpose classes in `index.css` under `@layer components`: `.brand-gradient` (royal blue → gold gradient band), `.brand-wash` (pale blue wash), `.brand-shadow` / `.card-shadow` (blue-tinted elevation), `.pill-gold`, `.pill-brand`, `.pill-soft`, `.brand-arc`, `.brand-base-line`, `.feature-strip` / `.feature-strip-item` / `.feature-check`, and a responsive `@media (min-width: 640px)` rule that adds vertical dividers between strip items only on non-mobile layouts.

### Print output
A `@media print` block hides everything except elements carrying `.print-poster` or `.print-receipt`, positioning them fixed and centering them on the page. This supports the kiosk QR poster and order receipt use cases.

### Dark mode
`darkMode: ["class"]` in `tailwind.config.js` means dark-mode toggling is driven by adding a `dark` class on an ancestor element; token values would be overridden in a `@layer base { .dark { ... } }` block (the current `index.css` only defines light-mode tokens).

### Typography
Body text uses a system font stack (`ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`) with no webfont request. Headings `h1`–`h3` get a small negative letter-spacing (`-0.015em`) to match the flyer's weight without layout shift.

## Conventions and constraints observed

- **Colors are never hardcoded hex literals in component code.** All colors flow through `hsl(var(--token))` and are surfaced as Tailwind semantic color names; new hues should be added as CSS variables first, then mapped in `tailwind.config.js`.
- **Status vs. brand separation is enforced by documentation.** Comments in `index.css` and `button.tsx` state that status tokens (`info`, `progress`, `attention`, `success`, `danger`) must not share the royal-blue hue of `--primary`, and that `gold` is a highlight ink used only for decorative purposes and the single money action (place order / pay) — never for status.
- **Pill-shaped controls are the default.** Button and badge base strings include `rounded-pill` (999px radius); square corners are reserved for specific contexts.
- **Variant-driven styling is mandatory for new UI primitives.** New components under `src/components/ui/` should follow the `cva` + `cn` pattern already established by every existing primitive.
- **Brand surface classes are the single source of truth for recurring shapes.** Pages adopt `.brand-gradient`, `.brand-wash`, `.brand-shadow`, `.card-shadow`, `.pill-*`, `.brand-arc`, `.brand-base-line`, `.feature-strip*` rather than re-implementing gradients or spacing inline.
- **Responsive behavior lives in Tailwind utilities or scoped `@media` blocks.** The feature strip divider is gated behind `@media (min-width: 640px)`; mobile-first stacking is the baseline.
- **Print regions are opt-in via explicit classes.** Only elements marked `.print-poster` or `.print-receipt` survive `@media print`.
- **Dark mode is opt-in via the `class` strategy.** Because `darkMode: ["class"]` is configured, any dark-theme overrides must be placed in a `.dark` selector within `@layer base`.
