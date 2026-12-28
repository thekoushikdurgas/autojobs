# Core Career Desk Screens

Covers all authenticated monitoring, job matching, company management, resume profile, notification, user, and settings screens rendered inside `AppShell`.

---

## 1. Authenticated Overview & Signal Desk (`/dashboard`)
- **Source:** [`frontend/src/app/dashboard/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/dashboard/page.tsx)
- **AppShell:** `title: "Overview"`, 3-tab `tablist`:
  1. `Overview & Jobs` (`jobs`)
  2. `Outreach & Referrals` (`outreach` -> renders `<OutreachOverviewSection />`)
  3. `Monitoring & Policy` (`monitoring`)
- **Caching:** Uses `sessionStorage` SWR snapshot (`infrahirejobs_overview_swr_v1`).
- **Key Panels & Visuals:**
  - **Signal Summary Strip:** Monitored companies, open/eligible jobs, high-match count, worker status pills.
  - **Top Matched Jobs:** List of top-scored roles (`ScoreBadge`, `EligibilityBadge`, links to `/jobs/[id]`).
  - **Recent Tailoring Runs & Profiles:** Quick status of Resume Forge runs and active profile.
  - **Resume Forge Grounding Policy Card:** Highlights zero-fabrication guarantee, bounded Loop A passes, and quick links to `/tailor/new` and `/tailor/history?tab=ready`.
- **APIs:** `GET /api/v1/monitoring/overview`, `GET /api/v1/jobs?limit=8&sort_by=score`, `GET /api/v1/monitoring/runs`, `forgeApi.listRuns()`, `forgeApi.listProfiles()`, `forgeApi.health()`.

---

## 2. Discovered Jobs Feed (`/jobs`)
- **Source:** [`frontend/src/app/jobs/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/jobs/page.tsx)
- **AppShell:** `title: "Discovered jobs"`, dynamic subtitle (`Showing X of Y stored roles...`), `Reset filters (N)` action button.
- **Layout & Panels:**
  - **Filters Card:** 2-row 4-column grid on `lg` — debounced search (`q`, 300ms), `Company`, `Eligibility`, `Work Mode`, `Status`, `Min Score` (`80`, `65`, `50`, `unscored`), `Sort`, `Reposts only` checkbox, and removable active filter chips.
  - **TanStack Table Card (`PAGE_SIZE = 50`):**
    - Columns: `Select`, `Role` (title link `/jobs/[id]`, company, `Repost` pill), `Location` (locations + `work_mode`), `Eligibility` (`EligibilityBadge`), `Score` (`ScoreBadge`), `Status` (`StatusPill`), `Seen (IST)`, `Apply` external link.
    - **Bulk Selection Bar (`SelectionActionBar`):** Quick-select (`Select page`, `Select all matching`, `Select >= 65%`, `Select unscored`), actions: `Re-score`, `Tailor resume`, `Send Telegram`, `Export CSV` (`infrahirejobs-selected-jobs.csv`).
- **APIs:** `GET /api/v1/companies`, `GET /api/v1/jobs`, `POST /api/v1/jobs/bulk-rescore`, `POST /api/v1/jobs/bulk-tailor`, `POST /api/v1/jobs/bulk-notify`.

---

## 3. Authenticated Job Detail & Match Breakdown (`/jobs/[id]`)
- **Source:** [`frontend/src/app/jobs/[id]/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/jobs/[id]/page.tsx)
- **AppShell:** `title: job.title`, actions: `Back to jobs`, `Tailor resume` (`/tailor/new?jobId=...`), `Start referral outreach`, `Apply now`.
- **Layout (`lg:grid-cols-3`):**
  - **Left (`col-span-2`):** Main job card (status/eligibility/experience/repost pills, timestamps, location reason banner, description) + `Lifecycle events` card + collapsible `<details>` `Saved snapshots`.
  - **Right (`sticky top-24`):** `Explainable match breakdown` card (`total_score`, 4 `<ScoreBar />` bars: Technical skills, Responsibilities, Experience level, Title similarity, `Potential blockers` danger box, `Matched skills` green pills, `Missing or weak skills` amber pills) + `Tailored resumes` card.
- **Popups / Dialogs:**
  - Native `<dialog>` (**"Start Referral Outreach"**): Radio group `Sending mode` (`manual_approval` vs `authorized_automatic`), link to full campaign setup, `Launch & Discover` button (`createCampaign` -> `activateCampaign` -> `runDiscovery` -> `/outreach/campaigns/[id]`).

---

## 4. Tracked Companies (`/companies`) & Company Detail (`/companies/[id]`)
- **Companies List (`companies/page.tsx`):**
  - **Admin Actions:** `Sample CSV`, `Import CSV/JSON`, `Add company` (opens `<Drawer>`).
  - **Filters:** `SegmentedTabs` (`Active`, `Paused`, `Errors`, `All`), search input, adapter `Select`.
  - **Table (`PAGE_SIZE = 50`):** Checkbox, `Company`, `Sources` (adapter chips with health dot), `60+ High-Match %`, `Eligible / Open`, `Missing Scores`, `Status`, `Last success`, `Last error` (`<ErrorDetailButton />` modal), `Actions` (`Check now`, `Pause/Resume` for admins; `View jobs` for members).
  - **Drawers & Popups:** `<Drawer title="Add company source">` (name, careers URL, adapter type, notes, config JSON) + `<ErrorDetailButton />` modal.
- **Company Detail (`companies/[id]/page.tsx`):**
  - **Panels:** Inline `Edit company details` card, 4-column Quality Metrics summary card, `Career sources` card (with `Discover sources` and inline add/edit source forms), `<CompanyContactsPanel />`, and server-sorted `Monitoring run history` table (`Export CSV`: `infrahirejobs-<company>-runs.csv`).
  - **ConfirmDialogs:** Delete company (`tone="danger"`) and Delete source (`tone="danger"`).

---

## 5. Resume Profile (`/resume`)
- **Source:** [`frontend/src/app/resume/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/resume/page.tsx)
- **Tabs (`?tab=basics|work|skills|education`):** `Basics & Targets`, `Work Experience`, `Skills`, `Education & Credentials`.
- **Actions:** Profile switcher `Select`, `Unsaved edits` amber pill, `Import resume`, `Re-score open jobs`, `Set active for matching`, `Save profile` (`Ctrl/Cmd+S`).
- **Dialogs:**
  - `<Dialog title="Import resume">`: Candidate name, file upload (`.pdf,.docx,.txt,.md,.json`) or paste text/JSON, `Mark imported bullets as verified`, `Extract structure with configured LLM`, LLM model selector.
  - `<ConfirmDialog>` for deleting a profile (`tone="danger"`).

---

## 6. Monitoring (`/monitoring`), Notifications (`/notifications`), Users (`/users`), & Settings (`/settings`)
- **Monitoring (`/monitoring`):** Worker heartbeat KPI grid (`Monitor worker`, `Process & notify worker`, `Active companies`, `Failing sources`, optional `Worker scaling`), status filter (`All`, `Success`, `Failed`, `Running`), server-sorted runs table with `Export CSV` and `<ErrorDetailButton />`.
- **Notifications (`/notifications`):** Telegram config `StatusBanner`, `Send test alert` action, 4 stacked tables: `Notification outbox` (with `Retry`), `Delivery audit log`, `Telegram bot commands`, `Telegram command history`.
- **Users (`/users`, Admin-only):** Role-gated user table (`Make admin`/`Make user`, `Enable`/`Disable` with self-disable guard).
- **Settings (`/settings`, `?tab=monitoring|telegram|llm|gmail`):**
  - `Monitoring & Scoring`: Intervals, thresholds, 4-weight formula (`Sum: 1.00` pill), admin-only `Location filter policy`.
  - `Telegram`: Alert toggles, bot token/chat ID, `Send test alert`, `<ConfirmDialog>` for `Clear saved credentials`.
  - `Resume Forge LLM`: `<ForgeLLMSettingsCard />`.
  - `Gmail Accounts`: `<GmailAccountsCard />`.
