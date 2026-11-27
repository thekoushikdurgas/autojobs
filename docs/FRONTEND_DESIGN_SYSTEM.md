# AutoJobs Frontend Design System & UI/UX Specification

This document synthesizes the principles from the project's installed design skills (`interface-design`, `emil-design-eng`, `interaction-design`, `web-design-guidelines`, `frontend-design`, `hallmark`, `impeccable`, `ui-ux-pro-max`, `modern-web-guidance`, `shadcn`) and reference products (`granola.ai`, `framer.com`, `mobbin.com`, `base44.com`, `anything.com`, `emilkowal.ski`).

## 1. Product Intent & Domain Direction

- **Who**: A single job-seeking software engineer checking their 24/7 self-hosted career monitor between coding sessions or after receiving a Telegram alert.
- **Primary Verb**: Triage newly discovered jobs, inspect explainable resume match scores, verify worker/source health, and tune matching/location rules.
- **Feel**: **Calm Signal Desk** — warm paper-and-ink precision inspired by Granola's calm editorial workspace and Linear/Vercel's operational clarity. High legibility, low visual noise, unmistakable signal hierarchy.
- **Signature Element**: The **Match Signal Gauge & Live Telemetry Strip** — every job's match score is rendered with tabular numerals, semantic tier coloring, and an instant 4-factor visual breakdown (Skills, Responsibilities, Experience, Title) without visual clutter.
- **Rejected Defaults**:
  1. Generic `slate-50` + `indigo-600` SaaS template with dark navy sidebar.
  2. Default system font stack with flat size/weight hierarchy and tracked ALL-CAPS labels everywhere.
  3. Raw unstyled native inputs/selects, missing loading skeletons, and `transition-all` / missing press feedback.

## 2. Design Tokens (`:root` + Tailwind v4 `@theme inline`)

### Palette (Warm Paper & Signal Teal)

- `--canvas`: `#F7F6F3` (warm parchment workspace background)
- `--surface`: `#FFFFFF` (primary elevated card/panel surface)
- `--surface-subtle`: `#F2F0EB` (recessed table headers, secondary strips, hover surfaces)
- `--surface-sidebar`: `#16181A` (deep graphite navigation rail for spatial anchoring)
- `--ink`: `#141619` (primary text — >14:1 contrast on `#FFFFFF`)
- `--ink-secondary`: `#4A5058` (secondary body & labels — >7:1 contrast)
- `--ink-muted`: `#6E7681` (timestamps, hints — >=4.5:1 WCAG AA contrast)
- `--border`: `#E5E2DC` (warm hairline border)
- `--border-strong`: `#D1CCC3` (interactive input/control borders)
- `--signal`: `#0F766E` (primary accent — deep signal teal, >5.4:1 contrast with white)
- `--signal-hover`: `#115E59`
- `--signal-soft`: `#CCFBF1` / `#F0FDFA` (active tint)
- Semantic status tokens:
  - `--status-ok`: `#047857` / surface `#ECFDF5` / border `#A7F3D0`
  - `--status-warn`: `#B45309` / surface `#FFFBEB` / border `#FDE68A`
  - `--status-danger`: `#B91C1C` / surface `#FEF2F2` / border `#FECACA`
  - `--status-info`: `#1D4ED8` / surface `#EFF6FF` / border `#BFDBFE`

### Typography (`next/font/google`)

- **UI & Display**: `Plus Jakarta Sans` (`--font-sans`) — geometric clarity with human warmth for headings, labels, and body copy.
- **Technical / Data**: `JetBrains Mono` (`--font-mono`) — adapters, IDs, JSON configs, hashes, and timestamps.
- **Numerals**: `tabular-nums` (`font-variant-numeric: tabular-nums`) on every KPI figure, score percentage, count, duration, and timestamp.
- **Headings**: `text-wrap: balance`, tight negative tracking (`-0.02em`), sentence case (no tracked ALL-CAPS eyebrow clutter).

## 3. Motion & Interaction Contract (Emil Kowalski Principles)

- **Custom Easing**:
  - `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)` for UI transitions and entrances.
  - `--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1)` for mobile drawer.
- **Never `transition: all`**: Specify exact properties (`transition-colors`, `transition-transform`, `transition-opacity`).
- **Tactile Press Feedback**: Primary and secondary buttons apply `active:scale-[0.98]` with `duration-150`.
- **Frequency Discipline**: Zero animation on high-frequency table row hover or keyboard tabbing; crisp `150ms` state transitions on controls.
- **Reduced Motion**: Global `@media (prefers-reduced-motion: reduce)` safeguard disables animations and transitions cleanly.

## 4. Accessibility & Web Design Guidelines Floor

- `overflow-x: clip` on `html` and `body` (no horizontal scroll leaks on 375px mobile).
- Instant, high-contrast `:focus-visible` outline (`2px solid var(--signal)`, `2px` offset) on every interactive element.
- Semantic landmarks (`<aside>`, `<header>`, `<main>`, `<nav aria-label="...">`) and `aria-current="page"` on active navigation links.
- Mobile drawer supports `Escape` key dismissal and `aria-expanded` / `aria-label` attributes.
- Async feedback banners use `role="status"` (`aria-live="polite"`) or `role="alert"`.
- Loading states use layout-preserving skeletons instead of blank flashes or raw text.

## 5. Route-by-Route Audit & Redesign Plan

1. **Shell (`AppShell.tsx`)**: Replace generic slate/indigo sidebar with graphite `#16181A` rail, signal-teal active indicator, `aria-current`, Escape-to-close mobile drawer, and crisp sticky page header.
2. **Login (`/login`)**: Grounded split/centered card on warm canvas with subtle grid accent, clear inline error alert, and tactile submit state.
3. **Overview (`/`)**: Live worker telemetry strip, 6 KPI cards with tabular numerals & semantic tones, skeleton loading states, scannable Top Matched Jobs & Recent Monitoring Runs lists.
4. **Jobs (`/jobs`) & Job Detail (`/jobs/[id]`)**: Ergonomic filter bar with active-filter indicator & one-click reset, clean TanStack table with sticky header feel, and a high-clarity Explainable Match Breakdown panel with animated-on-load (reduced-motion safe) progress bars.
5. **Companies (`/companies`) & Company Detail (`/companies/[id]`)**: Segmented status filter bar, collapsible Add Company drawer/card, clean CSV/JSON import summary, and structured source configuration editor.
6. **Resume (`/resume`)**: Clear 2-column profile editor & version timeline with active badge and one-click version activation.
7. **Monitoring (`/monitoring`)**: Live worker status cards + filterable run history table with tabular durations and delta counts.
8. **Notifications (`/notifications`)**: Clear Telegram configuration health card, Outbox queue with inline Retry action, and Delivery Audit Log.
9. **Settings (`/settings`)**: Structured sections with live scoring-weight sum validation (`1.00`) and clear action bar.
