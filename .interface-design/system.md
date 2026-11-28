# AutoJobs Interface Design System

## Direction & Feel
- **Calm, paper-and-ink career monitoring & resume tailoring desk** inspired by Granola and Linear.
- Warm paper canvas (`#f7f6f3`), pure white elevated cards (`#ffffff`), warm stone navigation rail (`#f1efe9`), and a single disciplined forest-teal signal (`#0f766e`).
- Navigation and workspace share one quiet tonal world separated by whisper-quiet translucent `rgba` hairlines rather than harsh dark/light fragmentation.

## Depth Strategy
- **Subtle layered elevation**: `var(--shadow-card)` (`1px rgba hairline + soft 2px lift`) for cards, `var(--control-bg)` (`#faf9f6`) for recessed inputs, and `var(--shadow-elevated)` for dialogs, drawers, and toasts.
- Never mix heavy drop shadows with thick solid hex borders.

## Typography & Hierarchy
- **Sans**: `Plus Jakarta Sans` (`--font-sans`), negative tracking (`-0.02em`) on headings, `text-wrap: balance` on headings, `text-wrap: pretty` on paragraphs.
- **Mono**: `JetBrains Mono` (`--font-mono`) for timestamps, run IDs, scores, URLs, and LaTeX.
- **4-tier ink scale**: `--ink` (`#141619`), `--ink-secondary` (`#3f464e`), `--ink-tertiary` (`#5c646e`), `--ink-muted` (`#6b7280`).
- **Tabular numbers**: Mandatory `.tabular-nums` on every metric, score, duration, count, and IST timestamp.

## Spacing & Concentric Radii
- **Base unit**: `4px` (`gap-2/3/4/6`, `p-4/5/6`).
- **Radii**: `--radius-sm: 6px` (pills, inner tabs, compact buttons), `--radius-md: 10px` (inputs, standard buttons, inner cards), `--radius-lg: 14px` (outer cards, dialogs).

## Motion Contract
- GPU-composited `transform` and `opacity` only (`ScoreBar` uses `scaleX`, never `width`).
- Curves: `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)`, `--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1)`.
- Tactile press: `active:scale-[0.97]` on buttons (`150ms`).
- Overlays enter from `scale(0.96) + opacity: 0` (never `scale(0)`).
- `prefers-reduced-motion` removes movement while keeping opacity/color cues.

## Reusable Components
- `Button`, `Card`, `CardHeader`, `Input`, `Select`, `Textarea`, `StatusBanner`, `StatusPill`, `EmptyState`, `Skeleton`, `TableSkeleton` (`src/components/ui/primitives.tsx`)
- `Dialog`, `ConfirmDialog`, `Drawer`, `SegmentedTabs`, `ErrorDetailButton` (`src/components/ui/overlays.tsx`)
- `ScoreBar` (`src/components/ui/ScoreBar.tsx`) — unified GPU-composited progress bar
- `ScoreBadge`, `EligibilityBadge` (`src/components/ui/ScoreBadge.tsx`)
- `DataTable` helpers (`src/components/ui/DataTable.tsx`)
- `Toaster` via `sonner` in `src/app/layout.tsx`
