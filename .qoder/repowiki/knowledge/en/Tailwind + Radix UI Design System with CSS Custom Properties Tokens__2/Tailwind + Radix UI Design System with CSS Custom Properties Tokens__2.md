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
    - frontend/src/components/ui/button.tsx
    - frontend/src/lib/utils.ts
    - frontend/postcss.config.js
---

## What system/approach is used

The frontend (`frontend/`) is a React 18 / TypeScript application built with Vite and styled entirely with **Tailwind CSS v3** (see `tailwind.config.js`, `postcss.config.js`). The visual layer is composed of three cooperating layers:

1. **Design tokens as CSS custom properties** — all colors, radii, and shadows are declared in `src/index.css` under `:root` as HSL triplets (e.g. `--primary: 221 78% 45%`, `--gold: 48 95% 52%`, `--brand-deep`, `--brand-bright`).
2. **Tailwind theme mapping** — `tailwind.config.js` maps semantic Tailwind color names (`primary`, `secondary`, `destructive`, `muted`, `accent`, `card`, `border`, `input`, `ring`) plus domain-specific tokens (`info`, `progress`, `attention`, `success`, `danger`, `gold`, `brand.deep`, `brand.bright`) to those CSS variables via `hsl(var(--token))`. This means changing a token in one place re-themes every component.
3. **Radix UI primitives + class-variance-authority (CVA)** — unstyled accessible primitives from `@radix-ui/*` are wrapped in local components under `src/components/ui/` (button, badge, dialog, select, tabs, table, etc.) that use CVA to declare variant/size APIs. Styling utilities come from `clsx` + `tailwind-merge` via the shared `cn()` helper in `src/lib/utils.ts`.

A small set of hand-written utility classes lives in `@layer components` in `index.css` for recurring artwork shapes (`.brand-gradient`, `.brand-wash`, `.brand-shadow`, `.pill-gold`, `.pill-brand`, `.pill-soft`, `.brand-arc`, `.brand-base-line`, `.feature-strip*`, `.feature-check`). These are documented as "recurring shapes from the artwork" so pages adopt them with a single class instead of stacking arbitrary Tailwind values.

Responsive strategy is mobile-first Tailwind breakpoints (`sm:` at 640px) combined with a `@media print` block that hides the app chrome and only renders elements marked `.print-poster` or `.print-receipt`.

Dark mode is enabled via `darkMode: ["class"]` in `tailwind.config.js`, relying on the same CSS variable tokens being overridden under a `[data-theme="dark"]` scope elsewhere in the app.

## Key files and packages

- `frontend/tailwind.config.js` — theme extension: semantic color map, `boxShadow.card` / `boxShadow.brand`, `borderRadius.lg/md/sm/pill`.
- `frontend/src/index.css` — CSS custom property tokens, base styles, `@layer components` brand shapes, `@media print` rules.
- `frontend/package.json` — dependencies: `@radix-ui/*` (checkbox, dialog, dropdown-menu, label, progress, radio-group, select, separator, slot, switch, tabs), `class-variance-authority`, `clsx`, `lucide-react`, `sonner`, `tailwind-merge`, `react-router-dom`, `@tanstack/react-query`, `axios`, `qrcode.react`.
- `frontend/src/components/ui/*.tsx` — primitive wrappers (button, badge, card, dialog, input, select, tabs, table, skeleton, sheet, alert, checkbox, progress, radio-group, separator, switch, textarea).
- `frontend/src/lib/utils.ts` — `cn()` merging helper plus formatting helpers (`formatPeso`, `formatQuantityUnit`, `formatDateTime`).
- `frontend/postcss.config.js` — PostCSS pipeline (autoprefixer + tailwindcss).
- `frontend/tsconfig.app.json` — path alias `@/*` → `src/*` used by imports like `@/lib/utils`.

## Architecture and conventions

- **Token-driven palette.** Every color in the app flows through CSS variables defined in `index.css`. Comments in `index.css` explicitly state the design intent: royal blue is the action color, gold is the highlight ink, navy ink sits on a pale blue ground; status tones (`info`, `progress`, `attention`, `success`, `danger`) are deliberately kept off the royal-blue hue of `primary` so status never looks like a brand action, and `attention` stays orange so it is not mistaken for decorative gold.
- **Semantic vs decorative separation.** `tailwind.config.js` comments distinguish two groups: *semantic status tones* (badge, order banner, stepper, admin queue read these) and *decorative brand extensions* (`gold`, `brand-deep`, `brand-bright`) which are decoration only and never status. The button variants document this rule inline: gold is reserved for the single money action per screen (place order, pay), never for status.
- **Component API via CVA.** Each `ui/` component exposes a typed `variant` + `size` prop surface (see `button.tsx`), defaulting to `default`/`default`. Variants compose Tailwind classes; hover states use `filter: brightness(...)` when the base uses a gradient class (because `background-image` would win over `bg-*`).
- **Class merging convention.** All className composition goes through `cn(...)` from `@/lib/utils`, which chains `clsx` and `tailwind-merge` so callers can safely override defaults.
- **Brand shape layer.** Recurring artwork motifs (gradient band, gold pill, curved edge, check strip) are exposed as named classes in `@layer components` rather than duplicated inline.
- **Print regions.** A dedicated `@media print` block hides `body *` and only reveals `.print-poster` / `.print-receipt` subtrees, positioning them fixed and centering them. On-screen Print buttons sit outside these regions so they never appear on paper.
- **Typography.** No webfont is loaded; headings use the system stack (`ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`) with a tight letter-spacing (`-0.015em`) to match the flyer's weight without layout shift.

## Conventions and constraints observed

- Colors are consumed as `hsl(var(--token))` throughout Tailwind config and component classes; hard-coded hex colors for palette values are avoided in favor of the CSS variables.
- Status semantics (`info`, `progress`, `attention`, `success`, `danger`) must never be expressed with the `primary` hue; this is enforced by the explicit comment in `index.css` and the separate token groupings in `tailwind.config.js`.
- Gold (`--gold`) is treated as a decorative highlight, not a status color — the button variant comment reserves it for the single monetary action per screen.
- Buttons use `rounded-pill` (999px radius) consistently, reflecting the shop artwork's rounded-badge aesthetic.
- Brand surfaces use the `brand-gradient` / `brand-wash` / `brand-shadow` classes from `index.css` rather than ad-hoc gradients.
- Responsive behavior uses Tailwind's `sm:` breakpoint (640px); for example, `.feature-strip-item + .feature-strip-item` applies its left border only above 640px.
- Dark mode is opt-in via the `class` strategy (`darkMode: ["class"]`), meaning a parent element must carry the dark-mode class for tokens to switch.
- Print output is scoped exclusively to elements carrying `.print-poster` or `.print-receipt`; everything else is hidden.