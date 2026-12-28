# InfraHireJobs UI/UX Playbook & Stitch Reference

Permanent design-to-code reference, Stitch screen inventory, pixel-to-pixel audit matrix, and changelog for **InfraHireJobs** (`Autojobs`).

> **Mandatory Workflow:** All future UI/UX, layout, or visual changes MUST follow the 4-step Stitch-first workflow enforced in [AGENTS.md](../AGENTS.md) and [.agents/rules/stitch-ui-workflow.md](../.agents/rules/stitch-ui-workflow.md):
> 1. **Design in Google Stitch first** (`projects/11537405180253812279`, Design System `assets/5898054291323817986`).
> 2. **Inspect & port pixel-accurately** into `frontend/src/` using `frontend/src/app/globals.css` tokens.
> 3. **Analyze & align `backend/`** (FastAPI schemas, routers, queries) for any new or reshaped data.
> 4. **Record in `docs/UI_UX_PLAYBOOK.md`** and verify live in `/browser`.

---

## 1. Google Stitch Project & Design System Reference

- **Stitch Project:** `projects/11537405180253812279`
- **Stitch Design System Asset:** `assets/5898054291323817986` (**Warm Paper & Forest Teal**)
- **Source of Truth in Repo:** [frontend/src/app/globals.css](../frontend/src/app/globals.css) & [frontend/src/app/layout.tsx](../frontend/src/app/layout.tsx)

### Color Tokens (`:root`)

| Category | Token | Value | Usage |
| --- | --- | --- | --- |
| **Surfaces** | `--canvas` | `#f7f6f3` | Warm Paper page background |
| | `--surface` | `#ffffff` | Pure White elevated cards, dialogs, drawers |
| | `--surface-subtle` | `#f2f0eb` | Muted panels, table headers, skill pills |
| | `--surface-hover` | `#eae7e0` | Subtle surface hover |
| | `--control-bg` | `#faf9f6` | Recessed inputs & form controls |
| | `--surface-rail` | `#f1efe9` | Warm Stone navigation rail |
| | `--surface-rail-hover` | `rgba(20, 22, 25, 0.05)` | Nav item hover |
| | `--surface-rail-active` | `#ffffff` | Active nav item |
| **Ink** | `--ink` | `#141619` | Primary headings & body text |
| | `--ink-secondary` | `#3f464e` | Secondary copy & labels |
| | `--ink-tertiary` | `#5c646e` | Tertiary metadata |
| | `--ink-muted` | `#6b7280` | Captions, timestamps, placeholders |
| **Borders** | `--border` | `rgba(20, 22, 25, 0.09)` | Hairline card & divider borders |
| | `--border-strong` | `rgba(20, 22, 25, 0.16)` | Interactive input & button borders |
| | `--border-subtle` | `rgba(20, 22, 25, 0.05)` | Subtle row dividers |
| **Signal** | `--signal` | `#0f766e` | Deep Forest Teal primary accent & CTAs |
| | `--signal-hover` | `#115e59` | Hover state for `--signal` |
| | `--signal-soft` | `#ecfdf8` | Soft teal badge/banner background |
| | `--signal-border` | `rgba(15, 118, 110, 0.28)` | Teal border accent |
| **Status** | `--status-ok` / `-bg` / `-border` | `#047857` / `#ecfdf5` / `rgba(4, 120, 87, 0.24)` | Positive / Eligible / Connected |
| | `--status-warn` / `-bg` / `-border` | `#b45309` / `#fffbeb` / `rgba(180, 83, 9, 0.26)` | Below threshold / Warning |
| | `--status-danger` / `-bg` / `-border` | `#b91c1c` / `#fef2f2` / `rgba(185, 28, 28, 0.24)` | Error / Ineligible / Failed |
| | `--status-info` / `-bg` / `-border` | `#1d4ed8` / `#eff6ff` / `rgba(29, 78, 216, 0.24)` | Informational badges |
| **Diff** | `--diff-remove-bg` / `--diff-add-bg` / `--diff-ink` | `#fcf55f` / `#93c572` / `#111315` | Resume Forge diff highlights |

### Typography, Radii, Shadows & Motion

- **Sans (`--font-sans`):** `"Plus Jakarta Sans", ui-sans-serif, system-ui, -apple-system, sans-serif` (weights `400, 500, 600, 700`; headings use `letter-spacing: -0.02em`, `text-wrap: balance`).
- **Mono (`--font-mono`):** `"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace` (weights `400, 500, 600`; `.tabular-nums` mandatory for metrics, counts, scores, and timestamps).
- **Radii:** `--radius-sm: 6px` | `--radius-md: 10px` | `--radius-lg: 14px`
- **Shadows:**
  - `--shadow-xs`: `0 1px 2px rgba(20, 22, 25, 0.05)`
  - `--shadow-card`: `0 0 0 1px var(--border), 0 1px 2px -1px rgba(20, 22, 25, 0.05), 0 2px 4px rgba(20, 22, 25, 0.025)`
  - `--shadow-elevated`: `0 0 0 1px var(--border), 0 12px 32px -12px rgba(20, 22, 25, 0.14), 0 4px 10px -4px rgba(20, 22, 25, 0.06)`
- **Motion:** `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)`, `--ease-in-out: cubic-bezier(0.77, 0, 0.175, 1)`, `--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1)`.

---

## 2. Stitch Screen Inventory

### Primary Audited Stitch Screens (13 Screens)

| # | Screen Title | Route | Stitch Screen ID | Dimensions | Area |
| --- | --- | --- | --- | --- | --- |
| 1 | Companies | `/companies` | `af4d7e02306f47fb8c9bb81db509b4c4` | `2560x2048` | Core & Ops |
| 2 | Company Detail | `/companies/[id]` | `3242cf84e78f49b089e4c9d779ece74d` | `2560x2072` | Core & Ops |
| 3 | Resume Profile | `/resume` | `7d69e4bdf67146e0adc3362edafe150a` | `2560x2048` | Core & Ops |
| 4 | Monitoring | `/monitoring` | `b1a26eb62a784731bbc069b9acc28a3b` | `2560x2048` | Core & Ops |
| 5 | Notifications | `/notifications` | `9111b131f6674204b0c8f6ebcb1b509b` | `2560x3146` | Core & Ops |
| 6 | Users | `/users` | `c7fcf5e373034f1888cb00c7da5ccb31` | `2560x2048` | Core & Ops |
| 7 | Settings | `/settings` | `94021c2a05014406bada42c3146172a0` | `2560x2048` | Core & Ops |
| 8 | Tailor History | `/tailor/history` | `375b05001eb7424d89aab9449a85c57c` | `2560x2048` | Tailor & Outreach |
| 9 | New Tailoring | `/tailor/new` | `dc84b090cecb4f169b352d8458224a05` | `2560x2446` | Tailor & Outreach |
| 10 | New Campaign | `/outreach/campaigns/new` | `98197b58d3824b0aa47fe9f4bb2e01b6` | `2560x3480` | Tailor & Outreach |
| 11 | Campaign Detail | `/outreach/campaigns/[id]` | `dde7712f87c64dafaeac6c27a4d2052f` | `2560x2048` | Tailor & Outreach |
| 12 | Outreach Inbox | `/outreach/inbox` | `bfe666f84f874b84a0df9e7e5332dfae` | `2560x2048` | Tailor & Outreach |
| 13 | Follow-ups Analytics | `/outreach/followups` | `437edb387c6e40a3901110c28a65e772` | `2560x2048` | Tailor & Outreach |
| 14 | Public Browse Hub | `/browse` | `1ec3565d0bf04b1592997de921d6ddca` | `2560x3482` | Public Catalog |

### Additional Referenced Stitch Screens & Un-Stitched / Audit-Pending Routes

- **Earlier Stitch Reference Screens (from initial UI alignment pass):**
  - Public & Auth: `/search` (`a6ed8f8e26c2413fa7f5c0bda72adaf0`, `2560x3428`), `/browse/jobs` (`b8368650399a42378079cb662f163040`, `2560x2264`), `/browse/jobs/[id]` (`4c301dc96d8943e4984e038eeef4acd5`, `2560x4602`), `/browse/companies` (`30ed9f2b3d014cd68f120ff8006997b4`, `2560x2434`), `/browse/companies/[slug]` (`a8f7bd64574e466f84970e28b4a64317`, `2560x3296`), `/browse/titles` (`d37c9356d0b64a3ca88980e4ce8b9004`, `2560x2958`), `/browse/titles/[slug]` (`a682e44c75914ef38c6ea1f6bddf0c4b`, `2560x3256`), `/login` (`0198592098ff4ce189a932cd486d72aa`, `2560x2048`), `/register` (`b749fce3ac714e3b88f00629154ecc78`, `2560x2048`), `/` (`stitch_home.png`, `2560x3364`).
  - Desk, Forge & Outreach: `/dashboard` (`8eaa8dcb3e7545b59674b6d125cd1ee4`, `2560x2048`), `/jobs` (`82fcd6f74c1e41e0aa7d1e24f0135cf8`, `2560x2288`), `/jobs/[id]` (`b9460da67e2f44438791a142fbf98607`, `2560x2830`), `/tailor/runs/[id]` (`58d5d679c94143878e3c65d425c5b0a7`, `2560x2202`), `/tailor/runs/[id]/thinking` (`c6bd5b514ba24ea5989be1bc1faff668`, `2560x2210`), `/outreach/campaigns` (`f3e7bc91a9a347cebd5bc2c371d92900`, `2560x2818`), `/outreach/people` (`bb0c7c6567684eed975afe5c3746b230`, `2560x2048`).
- **Shared Shells & Un-Stitched / Redirect Routes (under `@audit-public` review):**
  - `AppShell` (`frontend/src/components/shell/AppShell.tsx`) & `PublicShell` (`frontend/src/components/public/PublicShell.tsx`)
  - Redirect / entry routes: `/tailor` (`frontend/src/app/tailor/page.tsx`), `/outreach` (`frontend/src/app/outreach/page.tsx`)
  - Public routes audited for design-system & backend parity: `/`, `/search`, `/browse/jobs`, `/browse/jobs/[id]`, `/browse/companies`, `/browse/companies/[slug]`, `/browse/titles`, `/browse/titles/[slug]`, `/login`, `/dashboard`, `/jobs`, `/outreach`

---

## 3. Pixel-to-Pixel Audit Matrix

Merged from `@audit-core` (`#63`), `@audit-forge` (`#64`), and `@audit-public` (`#61`).

### Core & Ops (`@audit-core`)

| Route | Stitch Screen ID | Parity % | Priority | Key Gaps (Layout / Typography / Components / Backend) | Status |
| --- | --- | --- | --- | --- | --- |
| `/companies` | `af4d7e02306f47fb8c9bb81db509b4c4` | **88%** | **P2** | Missing `{companies.length} tracked` header pill; `Sources` shows redundant `1 source` line and lowercase adapter; `60+ High-Match %` is plain mono text instead of colored pill; drawer `Notes` & `Config JSON` use `<Input>` instead of `<Textarea>`. Backend: full parity. | Audited |
| `/companies/[id]` | `3242cf84e78f49b089e4c9d779ece74d` | **72%** | **P1** | `Back` in top-right instead of `← Back to Companies` breadcrumb; missing monogram avatar, `• Active` pill, and `• N total tracked` subtitle; `Career sources` & `CompanyContactsPanel` stacked instead of 2-col; sources not in 2-col card sub-grid; `60+ High-Match %` lacks `+4% vs avg` delta + progress bar; `duration_ms` shown instead of `s`. Backend gaps: avg delta, per-source `open_roles`, `total_tracked`. | Audited |
| `/resume` | `7d69e4bdf67146e0adc3362edafe150a` | **93%** | **P2** | Import modal adds extra `Candidate name (optional)` input, omits centered `Or paste resume text` divider, and differs on dropzone copy/CTA icon. Backend: full parity. | Audited |
| `/monitoring` | `b1a26eb62a784731bbc069b9acc28a3b` | **90%** | **P2** | Heartbeat cards show absolute `formatIST` instead of relative `Heartbeat 4s ago`; table missing `Sorted by Started (IST) ↓` header, domain subtitle under `Company`, capitalized `Adapter`, `s` duration, and `repost R` count format. Backend gap: `MonitoringRun` lacks `source_url`. | Audited |
| `/notifications` | `9111b131f6674204b0c8f6ebcb1b509b` | **76%** | **P1** | Status banner missing `Bot / Webhook / Chat ID` metadata; Outbox lacks 2-line job metadata, `Channel` column, `attempt / max_attempts`, and always-visible `Retry`/`Export CSV` buttons; Telegram Bot Commands rendered as table instead of 2-col card grid; Command History columns differ. Backend gaps: config metadata, `max_attempts`, `username`, `latency_ms`. | Audited |
| `/users` | `c7fcf5e373034f1888cb00c7da5ccb31` | **95%** | **P2** | `Enable` button uses neutral `secondary` instead of soft teal/positive; table headers use `uppercase` instead of Title Case. (Self-disable guard is intentionally safer than Stitch.) Backend: full parity. | Audited |
| `/settings` | `94021c2a05014406bada42c3146172a0` | **92%** | **P2** | `Global interval` edited in `seconds` instead of `minutes`; `Display timezone` is `<Input>` instead of `<Select>`; card headers include extra `description` subtitles. Backend: full parity. | Audited |

### Tailor & Outreach (`@audit-forge`)

| Route | Stitch Screen ID | Parity % | Priority | Key Gaps (Layout / Typography / Components / Backend) | Status |
| --- | --- | --- | --- | --- | --- |
| `/tailor/history` | `375b05001eb7424d89aab9449a85c57c` | **84%** | **P1** | Wrapped in single `<Card>` with `divide-y` instead of floating cards (`space-y-3`); row 1/2 metadata split differs (`Stage X/4` hidden when complete, `Qual` raw number vs `PASS` pill, missing `run_id` & relative time); `PDF` + icon-only link vs `Clean PDF` + `Apply ↗` + stage select; filter bar lacks inline `>= 65%` pill. | Audited |
| `/tailor/new` | `dc84b090cecb4f169b352d8458224a05` | **86%** | **P1** | Missing `/tailor/new` mono pill; extra `Use offline deterministic mock` checkbox; Scraped Jobs Picker lacks `>= 65% Matched` / `All Open Jobs` tabs and right-aligned location; right rail (`Baseline & Loop B`) hidden behind `!preview` click and labels `Baseline coverage`/`quality` instead of `Baseline match`/`Mandatory skills`. Backend gap: `latest_match` lacks `mandatory_skills` % pre-eval. | Audited |
| `/outreach/campaigns/new` | `98197b58d3824b0aa47fe9f4bb2e01b6` | **82%** | **P1** | Missing breadcrumb & leading teal icons on `Step 01`–`04`; Step 01 has 3 delivery cards vs 2; Step 02 uses radios & hides pool list instead of segmented toggle + `sent/daily` usage; Step 03 uses 4-col grid without `open_jobs_count`; Step 04 uses `sm:grid-cols-6` instead of `grid-cols-3` + Day 7/14/21 pill cards. Backend gaps: `EmailAccount` lacks `sent_24h` & `account_label`. | Audited |
| `/outreach/campaigns/[id]` | `dde7712f87c64dafaeac6c27a4d2052f` | **83%** | **P1** | Missing breadcrumb & `CMP-...` mono badge; Governance card omits `Approved`, `Discovered`, `reply rate`, and actual PDF filename; tabs use segmented style instead of underline (`border-b-2`); queue rows omit policy pills (`Cooldown check passed`, etc.) and `Subject:` line. Backend gaps: `campaign_code`, `attached_resume_filename`, `discovered_count`, `approved_count`. | Audited |
| `/outreach/inbox` | `bfe666f84f874b84a0df9e7e5332dfae` | **90%** | **P2** | Left list adds `Threads (N)` header, uses segmented tabs instead of underline tabs, and omits `Sender Name` + relative time; right reader puts `Linked:` pills on each message instead of thread header and omits `✓ Corporate domain verified`. Backend gaps: `latest_sender_name`, `match_score` on association, `corporate_domain_verified`. | Audited |
| `/outreach/followups` | `437edb387c6e40a3901110c28a65e772` | **88%** | **P1** | Missing `Outreach & Referrals / Follow-ups` breadcrumb; Account Performance table shows `Drafted/Queued` & `Failed` instead of `Reply Rate` + `Healthy`/`Near Limit` status pills; Follow-ups filter uses `<Select>` instead of segmented pills and shows `Step 1` instead of `Day 7`. Backend gaps: `reply_rate_pct`, `quota_status`, `delay_days`. | Audited |

### App Shell, Desk & Public/Un-Stitched Routes (`@audit-public`)

| Route / Component | Stitch Screen ID | Parity % | Priority | Key Gaps (Layout / Typography / Components / Backend) | Status |
| --- | --- | --- | --- | --- | --- |
| `AppShell.tsx` | — | **92%** | **P1** | Mobile bottom bar buries `Tailor` & `Outreach` inside `More`; collapsed sidebar (`68px`) hides pin toggle until hover; active nav item mixes `signal-soft` + `signal-border` + `3px` bar instead of using `--surface-rail-active` (`#ffffff`). | Audited |
| `PublicShell.tsx` | — | **88%** | **P1** | Consistent Warm Paper tokens; some nav/footer alignment polish pending dedicated Stitch spec. | Audited |
| `/login` | `0198592098ff4ce189a932cd486d72aa` | **90%** | **P2** | Double-border effect (`border-[var(--border)]` + `shadow-[var(--shadow-elevated)]`); no forgot-password/status cue or authenticated redirect. | Audited |
| `/dashboard` | `8eaa8dcb3e7545b59674b6d125cd1ee4` | **86%** | **P0** | **P0:** `Monitoring & Policy` tab fires admin-only `GET /api/v1/monitoring/runs` for all users (403 for non-admins); `Top matched jobs` omits `status=open` & `location_eligibility=eligible`. Client-computes `avgCoverage`/`verifiedBullets` from full lists. | Audited |
| `/jobs` | `82fcd6f74c1e41e0aa7d1e24f0135cf8` | **84%** | **P1** | No mobile card view (`<table>` cramped `<768px`); missing `tailored` filter UI & column (supported by backend); bulk export caps at `limit=200`. | Audited |
| `/outreach` | — | — | — | Server `redirect("/outreach/campaigns")`. | Audited |
| `/` (Landing) | `stitch_home.png` | **88%** | **P1** | Static hero/trust badges (`24/7 Polling`, `Active`, `Grounded`) lack live public catalog stats (`GET /api/v1/public/stats`). | Audited |
| `/search` | `a6ed8f8e26c2413fa7f5c0bda72adaf0` | **85%** | **P1** | Double `1px` border (`border-[var(--border)]` + `shadow-[var(--shadow-card)]`); `PublicJobCard` lacks `extractTechSkills` fallback. | Audited |
| `/browse/jobs` & `/browse/jobs/[id]` | `b8368650...` / `4c301dc9...` | **88%** | **P1** | `/browse/jobs/[id]` aligned (`c0e6d55`); `/browse/jobs` lacks `company_slug` filter UI and `PublicJobCard` lacks skill-pill fallback; double `1px` card borders. | Audited |
| `/browse/companies` & `/browse/companies/[slug]` | `30ed9f2b...` / `a8f7bd64...` | **84%** | **P1** | Double `1px` card borders; `/browse/companies/[slug]` caps `jobs` at 200 in backend `public_get_company` with no pagination UI. | Audited |
| `/browse/titles` & `/browse/titles/[slug]` | `d37c9356...` / `a682e44c...` | **84%** | **P1** | Double `1px` card borders; `/browse/titles/[slug]` ignores `work_modes` breakdown returned by backend. | Audited |
| `/browse` & `/browse/search` | — | **0%** | **P0** | **P0 (404):** `app/browse/page.tsx` and `app/browse/search/page.tsx` do not exist (search lives at `/search`). Add `/browse` hub + `/browse/search` redirect or standardize links. | Audited |

---

## 4. Backend Data Parity Gaps

Consolidated from `@audit-core`, `@audit-forge`, and `@audit-public`:

1. **Role-Gated & Filtering Mismatches (P0):**
   - `GET /api/v1/monitoring/runs` requires `require_admin`, but `/dashboard` renders the `Monitoring & Policy` tab and fires the request for all users (403 for non-admins).
   - `/dashboard` `Top matched jobs` calls `/api/v1/jobs?limit=8&sort_by=score&include_total=false` without `status=open` or `location_eligibility=eligible`.
2. **Public Catalog & Card Parity (P1):**
   - Missing `GET /api/v1/public/stats` endpoint for live `/` landing catalog counts (open roles, active companies, ATS sources).
   - `GET /api/v1/public/companies/{slug}` hard-limits `jobs` to `200` without `limit`/`offset` pagination.
   - `GET /api/v1/public/titles/{slug}` returns `work_modes` breakdown unused by `TitleDetailClient.tsx`.
   - `PublicJobCard` relies on `required_skills_json` without backend or shared fallback when JDs are unparsed (`extractTechSkills` only runs on `/browse/jobs/[id]`).
3. **Core & Ops Gaps (P1/P2):**
   - `/companies/[id]`: `CompanyQualityMetric` lacks platform avg `high_match_60_pct` delta; `CompanySource` lacks per-source `open_roles`; `Company` lacks `total_tracked`.
   - `/monitoring`: `MonitoringRun` lacks `source_url` for the domain subtitle under `Company`.
   - `/notifications`: `/api/v1/notifications/config-status` lacks `bot_username`, `webhook_status`, `chat_id`; `NotificationOutbox` lacks `max_attempts` and structured match/location summary; `TelegramCommandLog` lacks `username` and `latency_ms`.
   - `/dashboard`: Computes `avgCoverage` and `verifiedBullets` client-side from full `forgeApi.listRuns()` + `listProfiles()` instead of a summary endpoint.
4. **Tailor & Outreach Gaps (P1/P2):**
   - `/tailor/new`: `JobDetail.latest_match` lacks `mandatory_skills` % pre-eval (`POST /api/v1/forge/preview-eval`).
   - `/outreach/campaigns/new`: `EmailAccount` (`mailApi.listAccounts()`) lacks `sent_24h` and `account_label`.
   - `/outreach/campaigns/[id]`: `OutreachCampaign` lacks `campaign_code`, `attached_resume_filename`, `discovered_count`, `approved_count`.
   - `/outreach/inbox`: `EmailThreadSummary` lacks `latest_sender_name`; `EmailJobAssociation` lacks `match_score`; `EmailMessageItem` lacks `corporate_domain_verified`.
   - `/outreach/followups`: `OutreachAccountAnalytics` lacks `reply_rate_pct` and `quota_status`; `OutreachFollowup` lacks `delay_days`.

---

## 5. Recommended Next Stitch Screens to Generate

Prioritized from `@audit-public` (`#61`):

1. **P0 — `/dashboard` (Overview Desk) + `AppShell.tsx`:** Establish canonical Warm Stone (`#f1efe9` / `--surface-rail-active: #ffffff`) sidebar, 5-card KPI strip, Top Matched Jobs + Recent Tailoring Runs split, and role-aware tabs.
2. **P0 — `/jobs` (Discovered Jobs Table & Filters):** Unified filter bar (including `Tailored` status), selection action bar, tailoring status column, and responsive mobile card layout.
3. **P1 — `/` (Public Landing) & `/search` (Unified Public Search):** Live catalog stats strip, pill search bar, and clean `--shadow-card` (no double border) result cards.
4. **P1 — `/browse/jobs`, `/browse/companies`, `/browse/titles` (Public Directory Grids):** Consistent filter bar (`work_mode` + `company` + `status`), `PublicJobCard` skill-pill parity, and pagination.
5. **P2 — `/login` (Auth Desk):** Clean single-border elevated card matching Warm Paper & Forest Teal.

---

## 6. Playbook Changelog

### `2026-12-29` — Backend & Frontend Parity Batch (`MonitoringRun.source_url`, `Outbox.max_attempts`, `Account.reply_rate_pct` / `quota_status`)
- **`backend/app/schemas/__init__.py` & `backend/app/api/monitoring.py`:** Added `source_url` to `MonitoringRunResponse` and `max_attempts` to `NotificationOutboxResponse`.
- **`backend/app/outreach/api.py`:** Added per-account `reply_rate_pct` and `quota_status` (`Healthy` / `Near Limit`) to `GET /api/v1/outreach/analytics`.
- **`frontend/`:** Wired `source_url` domain subtitle in `/monitoring`, `attempt_count / max_attempts` in `/notifications`, and `Reply Rate` + `quota_status` pill in `/outreach/followups`.

### `2026-12-29` — Backend & Public API Parity (`GET /api/v1/public/stats` + Company Pagination)
- **`backend/app/api/public.py`:** Added cached `GET /api/v1/public/stats` (`open_jobs_count`, `active_companies_count`, `active_sources_count`) and `limit`/`offset`/`jobs_total` pagination on `GET /api/v1/public/companies/{slug_or_id}`.
- **`frontend/src/lib/public-api.ts` & `frontend/src/app/page.tsx`:** Wired `publicApi.stats()` into the `/` landing hero CTAs.

### `2026-12-29` — P2 Stitch Alignment Batch 4 (`/companies`, `/monitoring`, `/settings`)
- **`/companies` (`frontend/src/app/companies/page.tsx`):** Capitalized adapter badges and converted `Notes` & `Adapter config JSON` in the Add Company drawer from `<Input>` to `<Textarea>`.
- **`/monitoring` (`frontend/src/app/monitoring/page.tsx`):** Capitalized adapter badges and formatted run durations in seconds (`(r.duration_ms / 1000).toFixed(1)s`).
- **`/settings` (`frontend/src/app/settings/page.tsx`):** Converted `Display timezone (IANA)` from free-text `<Input>` to a `<Select>` dropdown of common IANA timezones (preserving custom values).

### `2026-12-29` — P1 Stitch Alignment Batch 3 (`AppShell`, `/jobs`, `/browse/companies`, `/browse/titles`)
- **`AppShell.tsx` (`frontend/src/components/shell/AppShell.tsx`):** Made the sidebar expand/collapse toggle accessible even when collapsed (`md:w-[68px]`).
- **`/jobs` (`frontend/src/app/jobs/page.tsx`):** Added the `tailored` filter (`All tailoring`, `Tailored only`, `Untailored only`) synced to URL params and `GET /api/v1/jobs`, plus a responsive mobile card view (`md:hidden`) alongside the desktop table (`hidden md:block`).
- **`/browse/companies` & `/browse/titles`:** Removed redundant double `1px` borders alongside `--shadow-card` on directory cards.

### `2026-12-29` — P1 Stitch Alignment Batch 2 (`/search`, `/tailor/new`, `/outreach/campaigns/new`, `/outreach/campaigns/[id]`)
- **`/search` (`frontend/src/app/search/page.tsx`):** Removed redundant double `1px` borders alongside `--shadow-card` on search form, company cards, and job title cards.
- **`/tailor/new` (`frontend/src/app/tailor/new/page.tsx`):** Added `/tailor/new` mono badge alongside `Grounded Mode` in Step 1 header.
- **`/outreach/campaigns/new` (`frontend/src/app/outreach/campaigns/new/page.tsx`):** Added `Outreach & Referrals / Campaigns / New Campaign` breadcrumb and updated Step 04 numeric grid from `sm:grid-cols-6` to Stitch's `sm:grid-cols-3`.
- **`/outreach/campaigns/[id]` (`frontend/src/app/outreach/campaigns/[id]/page.tsx`):** Added `CMP-{id}` mono badge in header actions.

### `2026-12-29` — P1 Stitch Alignment Batch 1 (`/companies/[id]`, `/notifications`, `/tailor/history`, `/outreach/followups`)
- **`/companies/[id]` (`frontend/src/app/companies/[id]/page.tsx`):** Added `← Back to Companies` breadcrumb, `Sorted by Started IST ↓` header indicator, and formatted run durations in seconds (`(duration_ms / 1000).toFixed(1)s`).
- **`/notifications` (`frontend/src/app/notifications/page.tsx`):** Surfaced always-visible `Export CSV` button in the Outbox `CardHeader` and replaced the `Telegram bot commands` table with Stitch's 2-column card grid.
- **`/tailor/history` (`frontend/src/app/tailor/history/page.tsx`):** Converted the single wrapper `<Card>` (`divide-y`) into individual floating `<Card>` items (`space-y-3`) with `Clean PDF` and `Apply` text-icon actions.
- **`/outreach/followups` (`frontend/src/app/outreach/followups/page.tsx`):** Replaced the `<Select>` status filter with Stitch's segmented pill filter (`All`, `Planned`, `Needs approval`, `Queued`, `Sent`, `Cancelled`) and added `Day 7` / `Day 14` / `Day 21` labels alongside `Step N`.

### `2026-12-29` — P0 & Public Catalog Alignment (`/browse`, `/dashboard`, `PublicJobCard`, `/login`, `/browse/titles/[slug]`)
- **Stitch Screen Added:** `1ec3565d0bf04b1592997de921d6ddca` (`InfraHireJobs Public Browse Hub (/browse)`, `2560x3482`) in project `projects/11537405180253812279`.
- **Frontend Changes:**
  - `frontend/src/app/browse/page.tsx` & `frontend/src/app/browse/BrowseHubClient.tsx` — Ported `/browse` hub from Stitch with live backend totals (`publicApi.listJobs`, `listCompanies`, `listTitles`), unified `/search` bar, 3 directory cards, and Featured Open Roles grid.
  - `frontend/src/app/browse/search/page.tsx` — Added server redirect to `/search` (preserving `q`, `work_mode`, `type` params) to eliminate 404s.
  - `frontend/src/app/dashboard/page.tsx` — Restricted `Monitoring & Policy` tab and `/api/v1/monitoring/runs` fetch to `isAdmin` users; updated `Top matched jobs` query to `status=open&location_eligibility=eligible`.
  - `frontend/src/components/public/PublicJobCard.tsx`, `frontend/src/app/login/page.tsx`, & `frontend/src/app/browse/titles/[slug]/TitleDetailClient.tsx` — Removed redundant double `1px` borders alongside `--shadow-card` / `--shadow-elevated`; wired `work_modes` filter pills on `/browse/titles/[slug]`.

### `2026-12-29` — Pixel-to-Pixel Audit & Playbook Initialization
- **Swarm Audit (`#61`, `#63`, `#64`):** Populated the Pixel-to-Pixel Audit Matrix across all 13 primary Stitch screens + `AppShell`/Desk/Public routes, consolidated Backend Data Parity Gaps, and added Recommended Next Stitch Screens.
- **Workflow Enforcement:** Created [AGENTS.md](../AGENTS.md) and [.agents/rules/stitch-ui-workflow.md](../.agents/rules/stitch-ui-workflow.md) mandating the 4-step Stitch-first workflow.

### `2026-12-28` — `c0e6d55`: Job Description Parser + Stitch UI Alignment
- **Commit:** `c0e6d55` (`feat(ui): parse flat job descriptions into structured sections, bullets, and tech skills`)
- **Stitch Alignment:** Aligned `/browse/jobs/[id]` (`4c301dc96d8943e4984e038eeef4acd5`) and `/jobs/[id]` (`b9460da67e2f44438791a142fbf98607`) with the Warm Paper & Forest Teal layout (`max-w-3xl` reading measure, `--signal` teal bullet markers, monospace requisition badge, and 4-column metadata strip).
- **Files Changed:**
  - `frontend/src/lib/jd-parser.ts` — Deterministic `parseJobDescription` (flat inline headings, ` - ` bullet chains, newline/markdown JDs, `overview`/`section`/`about`/`legal` classification, EEO splitting, `requisitionId` extraction) and `extractTechSkills` fallback.
  - `frontend/src/components/public/FormattedJobDescription.tsx` — Structured Warm Paper & Forest Teal JD renderer.
  - `frontend/src/lib/jd-parser.test.ts` — 8 unit tests covering flat MongoDB-style JDs, markdown JDs, numeric ranges, and skill extraction.
  - `frontend/src/app/browse/jobs/[id]/JobDetailClient.tsx` — Replaced raw `whitespace-pre-line` block with `<FormattedJobDescription />`, added `extractTechSkills` fallback pills, and added 4-column metadata strip (`Experience`, `Work Mode`, `Employment Type`, `First Seen`).
  - `frontend/src/app/jobs/[id]/page.tsx` — Replaced raw `whitespace-pre-wrap` block with `<FormattedJobDescription />` while preserving match breakdown, lifecycle events, snapshots, and actions.
- **Verification:** `npm.cmd run typecheck` (exit 0), `npm.cmd run lint` (exit 0), `npx.cmd vitest run --testTimeout=15000` (9 files, 60/60 tests passed), `npm.cmd run build` (32/32 static pages generated).
