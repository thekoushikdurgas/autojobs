# Design System, Shells & Shared UI Primitives

This document describes the shared visual language, layout shells, and reusable UI primitives used across every screen in **InfraHireJobs** (`infrahirejobs.co`).

---

## 1. Visual Tokens (`frontend/src/app/globals.css`)

### Typography
- **Sans (`--font-sans`):** `"Plus Jakarta Sans", ui-sans-serif, system-ui, -apple-system, sans-serif`
- **Mono (`--font-mono`):** `"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace` (`.tabular-nums` for numeric alignment)
- **Headings:** `letter-spacing: -0.02em`, `text-wrap: balance`
- **Body copy:** `text-wrap: pretty`, antialiased

### Color Palette ("Warm Paper & Ink" + Forest Teal)
| Token | Value | Purpose |
| --- | --- | --- |
| `--canvas` | `#f7f6f3` | Page background canvas |
| `--surface` | `#ffffff` | Primary cards, dialogs, drawers |
| `--surface-subtle` | `#f2f0eb` | Muted panels, table headers, skill pills |
| `--surface-hover` | `#eae7e0` | Hover state for subtle surfaces |
| `--control-bg` | `#faf9f6` | Form inputs & controls |
| `--surface-rail` | `#f1efe9` | Desktop navigation sidebar & mobile sheet |
| `--surface-rail-active` | `#ffffff` | Active nav item background |
| `--ink` | `#141619` | Primary headings & text |
| `--ink-secondary` | `#3f464e` | Secondary copy & labels |
| `--ink-tertiary` | `#5c646e` | Tertiary metadata |
| `--ink-muted` | `#6b7280` | Captions, timestamps, placeholders |
| `--border` | `rgba(20, 22, 25, 0.09)` | Hairline card & divider borders |
| `--border-strong` | `rgba(20, 22, 25, 0.16)` | Interactive input & button borders |
| `--signal` | `#0f766e` | Primary brand teal & primary CTAs |
| `--signal-hover` | `#115e59` | Hover state for `--signal` |
| `--signal-soft` | `#ecfdf8` | Soft teal badge/banner background |
| `--signal-border` | `rgba(15, 118, 110, 0.28)` | Teal border accent |

### Semantic Status & Diff Tokens
- **OK (`--status-ok`):** `#047857` on `#ecfdf5` (`--status-ok-bg`)
- **Warning (`--status-warn`):** `#b45309` on `#fffbeb` (`--status-warn-bg`)
- **Danger (`--status-danger`):** `#b91c1c` on `#fef2f2` (`--status-danger-bg`)
- **Info (`--status-info`):** `#1d4ed8` on `#eff6ff` (`--status-info-bg`)
- **Resume Forge Diff:** `--diff-remove-bg: #fcf55f`, `--diff-add-bg: #93c572`, `--diff-ink: #111315`

### Radii, Elevation & Motion
- **Radii:** `--radius-sm: 6px`, `--radius-md: 10px`, `--radius-lg: 14px`
- **Shadows:** `--shadow-xs`, `--shadow-card` (1px hairline + soft elevation), `--shadow-elevated` (dialogs/drawers)
- **Motion:** `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)`, `--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1)`, `@starting-style` transitions for `.overlay-backdrop`, `.dialog-panel`, `.drawer-panel-right`, `.drawer-panel-left`, `.drawer-panel-bottom`.

---

## 2. Layout Shells

### `PublicShell` (`frontend/src/components/public/PublicShell.tsx`)
Used by public, unauthenticated-friendly pages (`/`, `/search`, `/browse/jobs`, `/browse/jobs/[id]`, `/browse/companies`, `/browse/companies/[slug]`, `/browse/titles`, `/browse/titles/[slug]`).
- **Sticky Header (`h-16`):**
  - Left: `/logo.png` (`36x36`) + **InfraHireJobs** (`infrahirejobs.co`) linking to `/`.
  - Center Nav (`hidden md:flex`): `Search` (`/search`), `Jobs` (`/browse/jobs`), `Companies` (`/browse/companies`), `Job Titles` (`/browse/titles`).
  - Optional Quick Search (`hidden lg:flex`, controlled by `showHeaderSearch`): submits to `/search?q=...`.
  - Right Auth CTAs: `Go to Dashboard` (`/dashboard`) if signed in, or `Sign in` (`/login`) + `Get started` (`/register`) if signed out.
- **Footer:** Brand mark + quick links (`Search`, `Jobs`, `Companies`, `Job Titles`, `Sign in`, `Dashboard`).

### `AppShell` (`frontend/src/components/shell/AppShell.tsx`)
Used by all authenticated desk, Resume Forge, and Outreach screens.
- **Desktop Collapsible Sidebar (`--surface-rail`, `244px` expanded / `68px` collapsed, hover-to-peek):**
  - Brand Header: `/logo.png` (`32x32`) + **InfraHireJobs** (`Career signal monitor`) linking to `/dashboard`, plus collapse/pin toggle (`infrahirejobs_sidebar_collapsed_v1` in `localStorage`).
  - **Career Desk Group:** `Overview` (`/dashboard`), `Jobs` (`/jobs`), `Companies` (`/companies`), `Resume Profile` (`/resume`), `Monitoring` (`/monitoring`, admin-only), `Notifications` (`/notifications`), `Users` (`/users`, admin-only), `Settings` (`/settings`).
  - **Resume Forge Group:** `New Tailoring` (`/tailor/new`), `Tailored Runs` (`/tailor/history`).
  - **Outreach Group:** `Campaigns` (`/outreach/campaigns`), `Contacts` (`/outreach/people`), `Inbox & Links` (`/outreach/inbox`), `Follow-ups` (`/outreach/followups`).
  - Footer: User avatar initial, display name, role badge (`Admin` / `Member`), and `Sign out` button (`POST /api/v1/auth/logout` -> `/login`).
- **Mobile Navigation:**
  - Sticky bottom navigation bar (`Overview`, `Jobs`, `Companies`, `Resume`, `More`).
  - Bottom Sheet Drawer (`drawer-panel-bottom`, `role="dialog"`) with full grouped navigation and sign-out action.
- **Main Header:** Page `title`, optional `subtitle`, `actions` slot, and `tabs` slot.

---

## 3. Shared UI Primitives & Overlays
- **`ui/primitives.tsx`:** `Button` (`primary`, `secondary`, `ghost`, `danger`), `Card`, `CardHeader`, `FieldLabel`, `Input`, `Select`, `Textarea`, `StatusPill`, `StatusBanner` (`info`, `warn`, `danger`, `ok`), `EmptyState`, `Skeleton`.
- **`ui/overlays.tsx`:**
  - `Dialog` (centered modal with backdrop blur, Escape key & outside-click close).
  - `ConfirmDialog` (destructive/confirmation modal with custom confirm label & loading state).
  - `Drawer` (slide-over right panel `drawer-panel-right` with configurable `maxWidth`).
- **`ui/DataTable.tsx`:** `@tanstack/react-table` wrapper with sticky headers, sorting, row selection checkboxes, and empty/loading states.
- **`ui/ScoreBadge.tsx` & `ui/ScoreBar.tsx`:** Match percentage pills and eligibility badges (`Eligible`, `Below threshold`, `Ineligible`).
- **`public/PublicJobCard.tsx` & `public/PaginationControls.tsx`:** Public job card with skills, company/title links, and `<a href="?page=...">` SEO pagination bar.
