# Autojobs (InfraHireJobs) — Repository Agent Rules

## Mandatory Stitch-First UI/UX Workflow

In **ALL** future sessions, any UI/UX design, layout, component, or visual change MUST strictly follow this 4-step workflow:

1. **Step 1 — Design in Google Stitch First:**
   - Design or update the target screen/component in Google Stitch project `projects/11537405180253812279`.
   - Apply Design System `assets/5898054291323817986` (**Warm Paper & Forest Teal**):
     - Canvas: Warm Paper `#f7f6f3` (`--canvas`)
     - Card Surface: Pure White `#ffffff` (`--surface`)
     - Navigation Rail: Warm Stone `#f1efe9` (`--surface-rail`)
     - Primary Signal Accent: Deep Forest Teal `#0f766e` (`--signal`)
     - Typography: `Plus Jakarta Sans` (`--font-sans`) + `JetBrains Mono` (`--font-mono`) with `.tabular-nums` for metrics, counts, scores, and timestamps.
2. **Step 2 — Inspect & Port Pixel-Accurately to `frontend/src/`:**
   - Inspect/download the Stitch screen HTML and screenshot (`get_screen` / `download_file`).
   - Port the layout, spacing, typography, hierarchy, and states pixel-accurately into `frontend/src/`, reusing shared primitives (`src/components/ui/*`, `src/components/shell/*`, `src/components/public/*`) and CSS variables in `frontend/src/app/globals.css`.
3. **Step 3 — Analyze & Align `backend/`:**
   - Inspect `backend/` (FastAPI schemas, routers, and SQLAlchemy queries) to verify every UI field, filter, and metric is backed by real API data.
   - Update backend endpoints, schemas, or queries whenever the UI requires new or reshaped data—never leave silent client-side placeholders.
4. **Step 4 — Document & Verify Live:**
   - Record every screen or design change in `docs/UI_UX_PLAYBOOK.md` (Playbook Changelog & Audit Matrix).
   - Run `frontend/` checks (`npm.cmd run typecheck`, `npm.cmd run lint`, `npx.cmd vitest run`, `npm.cmd run build`) and verify the rendered UI live in `/browser`.

## Key References
- **UI/UX Playbook:** [docs/UI_UX_PLAYBOOK.md](docs/UI_UX_PLAYBOOK.md)
- **Design Tokens:** [frontend/src/app/globals.css](frontend/src/app/globals.css)
- **Interface Design Spec:** [.interface-design/system.md](.interface-design/system.md)
- **Screen Reference Docs:** [docs/screens/README.md](docs/screens/README.md)
