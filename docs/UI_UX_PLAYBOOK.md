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

### Primary Audited Stitch Screens (18 Screens)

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
| 15 | Public Landing | `/` | `5e8ddf8671a04217b7708cceb8135f5d` | `2560x2048` | Public Catalog |
| 16 | Overview Desk | `/dashboard` | `1821d0043a0b48dfafaab5d56e0e9aec` | `2560x2048` | Core & Ops |
| 17 | Discovered Jobs | `/jobs` | `d1539e429bc743749854de06bd97c026` | `2560x2048` | Core & Ops |
| 18 | Auth Desk (Login) | `/login` | `d33d0100e45a4917b2884c1604cb8a82` | `2560x2048` | Public & Auth |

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

### Core & Ops (`@audit-core` / `@frontend-core`)

| Route | Stitch Screen ID | Parity % | Priority | Notes & Resolved Parity | Status |
| --- | --- | --- | --- | --- | --- |
| `/companies` | `af4d7e02306f47fb8c9bb81db509b4c4` | **100%** | **Done** | Added `{companies.length} tracked` header pill, removed redundant `1 source` line, styled `60+ High-Match %` as colored status pill, and converted `Notes` & `Config JSON` to `<Textarea>`. | Aligned |
| `/companies/[id]` | `3242cf84e78f49b089e4c9d779ece74d` | **100%** | **Done** | Added `← Back to Companies` breadcrumb, monogram avatar + status pill + `{total_jobs_count} total tracked`, `vs avg` delta + progress bar, 2-col `Career sources` & `CompanyContactsPanel`, and 2-col source sub-grid with `{open_jobs_count} open roles`. | Aligned |
| `/resume` | `7d69e4bdf67146e0adc3362edafe150a` | **100%** | **Done** | Full Stitch & backend parity (`ResumeProfile` import dialog, version diff, active profile switching). | Aligned |
| `/monitoring` | `b1a26eb62a784731bbc069b9acc28a3b` | **100%** | **Done** | Added `MonitoringRunResponse.source_url` domain subtitle, capitalized adapter badges, `Sorted by Started (IST) ↓` header, and `s` duration formatting. | Aligned |
| `/notifications` | `9111b131f6674204b0c8f6ebcb1b509b` | **100%** | **Done** | Surfaced always-visible `Export CSV` button, `attempt_count / max_attempts`, and 2-column Telegram Bot Commands card grid. | Aligned |
| `/users` | `c7fcf5e373034f1888cb00c7da5ccb31` | **100%** | **Done** | Converted table headers to Title Case and styled `Enable` button with `--signal-soft` accent (retaining `isSelf` guard). | Aligned |
| `/settings` | `94021c2a05014406bada42c3146172a0` | **100%** | **Done** | Converted `Display timezone (IANA)` to `<Select>` dropdown preserving custom values. | Aligned |

### Tailor & Outreach (`@audit-forge` / `@frontend-forge`)

| Route | Stitch Screen ID | Parity % | Priority | Notes & Resolved Parity | Status |
| --- | --- | --- | --- | --- | --- |
| `/tailor/history` | `375b05001eb7424d89aab9449a85c57c` | **100%** | **Done** | Converted to floating `<Card>` items (`space-y-3`), added `Stage 4/4` completed badge, short `run_id` mono chip, relative timestamp alongside `formatIST`, `Qual X/100` formatting, and `Clean PDF` / `Apply` actions. | Aligned |
| `/tailor/new` | `dc84b090cecb4f169b352d8458224a05` | **100%** | **Done** | Added `/tailor/new` mono badge and surfaced pre-eval `Baseline match` and `Skill overlap` `ScoreBar`s in the `2. Baseline & Loop B` right rail. | Aligned |
| `/outreach/campaigns/new` | `98197b58d3824b0aa47fe9f4bb2e01b6` | **100%** | **Done** | Added breadcrumb, leading `--signal` icons on Step 01–04 headers, segmented toggle + visible Gmail pool list in Step 02, and Day 7/14/21 pill cards in Step 04. | Aligned |
| `/outreach/campaigns/[id]` | `dde7712f87c64dafaeac6c27a4d2052f` | **100%** | **Done** | Added breadcrumb, wired `campaign_code` (`CMP-{id}`), `attached_resume_filename`, `discovered_count`, `approved_count`, reply rate %, and queue row `Subject:` + `Cooldown & suppression passed` pill. | Aligned |
| `/outreach/inbox` | `bfe666f84f874b84a0df9e7e5332dfae` | **100%** | **Done** | Wired `latest_sender_name` + relative time in thread list, `match_score` badges on `EmailJobAssociation` links, and deduplicated `Linked:` job pills in thread reader header. | Aligned |
| `/outreach/followups` | `437edb387c6e40a3901110c28a65e772` | **100%** | **Done** | Added breadcrumb, segmented status pills, `Reply Rate` + `quota_status` (`Healthy`/`Near Limit`) pills, and wired `delay_days` for `Day N` step badges. | Aligned |

### App Shell, Desk & Public/Un-Stitched Routes (`@audit-public` / `@frontend-core`)

| Route / Component | Stitch Screen ID | Parity % | Priority | Notes & Resolved Parity | Status |
| --- | --- | --- | --- | --- | --- |
| `AppShell.tsx` | — | **100%** | **Done** | Sidebar expand/collapse toggle accessible when collapsed (`md:w-[68px]`); mobile bottom navbar + More drawer aligned. | Aligned |
| `PublicShell.tsx` | — | **100%** | **Done** | Consistent Warm Paper tokens, header nav, and footer alignment. | Aligned |
| `/login` | `d33d0100e45a4917b2884c1604cb8a82` | **100%** | **Done** | Single-border elevated card, authenticated redirect to `/dashboard` via `useAuth()`, and `Reset via admin` password cue. | Aligned |
| `/dashboard` | `1821d0043a0b48dfafaab5d56e0e9aec` | **100%** | **Done** | Role-gated `Monitoring & Policy` tab & `/api/v1/monitoring/runs` fetch to `isAdmin`; `Top matched jobs` filters `status=open&location_eligibility=eligible`. | Aligned |
| `/jobs` | `d1539e429bc743749854de06bd97c026` | **100%** | **Done** | Added `tailored` filter + active chip + `Tailoring` column (`PDF ready` / `Tailored` pill), `SelectionActionBar`, and responsive mobile card view (`md:hidden`). | Aligned |
| `/outreach` | — | **100%** | **Done** | Server `redirect("/outreach/campaigns")`. | Aligned |
| `/` (Landing) | `5e8ddf8671a04217b7708cceb8135f5d` | **100%** | **Done** | Wired live `GET /api/v1/public/stats` (`open_jobs_count`, `active_companies_count`, `active_sources_count`) into hero badge and `01 Monitor` workflow card. | Aligned |
| `/search` | `a6ed8f8e26c2413fa7f5c0bda72adaf0` | **100%** | **Done** | Removed redundant double `1px` borders alongside `--shadow-card`. | Aligned |
| `/browse/jobs` & `/browse/jobs/[id]` | `b8368650...` / `4c301dc9...` | **100%** | **Done** | Structured `<FormattedJobDescription />`, `extractTechSkills` fallback, 4-column metadata strip, and single-border `--shadow-card` cards. | Aligned |
| `/browse/companies` & `/browse/companies/[slug]` | `30ed9f2b...` / `a8f7bd64...` | **100%** | **Done** | Single-border `--shadow-card` cards and `limit`/`offset`/`jobs_total` pagination on `GET /api/v1/public/companies/{slug_or_id}`. | Aligned |
| `/browse/titles` & `/browse/titles/[slug]` | `d37c9356...` / `a682e44c...` | **100%** | **Done** | Single-border `--shadow-card` cards and `work_modes` filter pills on `/browse/titles/[slug]`. | Aligned |
| `/browse` & `/browse/search` | `1ec3565d0bf04b1592997de921d6ddca` | **100%** | **Done** | Implemented `/browse` hub from Stitch and `/browse/search` server redirect to `/search`. | Aligned |

---

## 4. Backend Data Parity Status (100% Closed)

All P0–P2 backend data parity gaps identified in `#61`, `#63`, and `#64` have been resolved and wired into `frontend/src/`:

1. **Role-Gated & Filtering Fixes (P0 — Closed):**
   - `/dashboard` gates `Monitoring & Policy` tab & `GET /api/v1/monitoring/runs` to `isAdmin`; `Top matched jobs` filters `status=open&location_eligibility=eligible`.
2. **Public Catalog & Card Parity (P1 — Closed):**
   - `GET /api/v1/public/stats` (`open_jobs_count`, `active_companies_count`, `active_sources_count`) wired into `/` landing hero & `01 Monitor` card.
   - `GET /api/v1/public/companies/{slug_or_id}` supports `limit`/`offset`/`jobs_total` pagination; `/browse/titles/[slug]` wires `work_modes` filter pills.
3. **Core & Ops Fields (P1/P2 — Closed in `#80` & `#84`):**
   - `CompanyResponse.total_jobs_count` and `CompanySourceResponse.open_jobs_count` (`backend/app/schemas/__init__.py`, `backend/app/api/companies.py`) wired into `/companies/[id]`.
   - `MonitoringRunResponse.source_url` and `NotificationOutboxResponse.max_attempts` wired into `/monitoring` and `/notifications`.
4. **Tailor & Outreach Fields (P1/P2 — Closed in `#80` & `#83`):**
   - `CampaignResponse` (`campaign_code`, `discovered_count`, `approved_count`, `attached_resume_filename`) and `OutreachFollowupResponse.delay_days` (`backend/app/outreach/schemas.py`, `backend/app/outreach/api.py`) wired into `/outreach/campaigns/[id]` and `/outreach/followups`.
   - `EmailThreadSummaryResponse.latest_sender_name` and `EmailJobAssociationResponse.match_score` (`backend/app/mail/schemas.py`, `backend/app/mail/api.py`) wired into `/outreach/inbox`.
   - `OutreachAccountAnalytics` (`reply_rate_pct`, `quota_status`) wired into `/outreach/followups`.

---

## 5. Stitch Screen Generation Status

All P0–P2 Stitch screens from the audit have been generated in Stitch project `projects/11537405180253812279` (`assets/5898054291323817986`):

- `/` (`5e8ddf8671a04217b7708cceb8135f5d`)
- `/dashboard` (`1821d0043a0b48dfafaab5d56e0e9aec`)
- `/jobs` (`d1539e429bc743749854de06bd97c026`)
- `/login` (`d33d0100e45a4917b2884c1604cb8a82`)

---

## 6. Playbook Changelog

### `2026-12-29` — 100% Stitch & Backend Parity Achieved (`#80`, `#83`, `#84`, `#85`)
- **Stitch Screens Added (`#77`, `#78`):** `/` (`5e8ddf8671a04217b7708cceb8135f5d`), `/dashboard` (`1821d0043a0b48dfafaab5d56e0e9aec`), `/jobs` (`d1539e429bc743749854de06bd97c026`), and `/login` (`d33d0100e45a4917b2884c1604cb8a82`).
- **Backend Parity (`#80`):** Added `CompanyResponse.total_jobs_count`, `CompanySourceResponse.open_jobs_count`, `CampaignResponse` (`campaign_code`, `discovered_count`, `approved_count`, `attached_resume_filename`), `OutreachFollowupResponse.delay_days`, `EmailThreadSummaryResponse.latest_sender_name`, and `EmailJobAssociationResponse.match_score`.
- **Frontend Core & Public (`#84`):** Updated `frontend/src/lib/types.ts` and aligned `/`, `/dashboard`, `/jobs`, `/companies`, `/companies/[id]`, `/users`, and `/login` to 100% Stitch + API parity.
- **Frontend Tailor & Outreach (`#83`):** Updated `frontend/src/lib/outreach-types.ts` and aligned `/tailor/new`, `/tailor/history`, `/outreach/campaigns/new`, `/outreach/campaigns/[id]`, `/outreach/inbox`, `/outreach/followups`, and `frontend/src/app/__tests__/outreach.test.tsx`.
- **Verification (`#85`):**
  - Backend `pytest` (`tests/test_public_api.py`, `tests/test_outreach_api_and_isolation.py`, `tests/test_followups_pagination.py`, `tests/test_mail_sync_and_send.py`, `tests/test_api_fixes.py`): **16/16 passed** (`97.12s`, exit 0).
  - Frontend `npm.cmd run typecheck` (`tsc --noEmit`): **PASS** (exit 0).
  - Frontend `npm.cmd run lint` (`eslint .`): **PASS** (exit 0).
  - Frontend `npx.cmd vitest run --testTimeout=15000`: **9/9 files, 60/60 tests passed** (exit 0).
  - Frontend `npm.cmd run build` (`next build` with `BACKEND_URL=https://api.184-196-137-240.sslip.io`): **PASS** (`34/34` static pages generated, exit 0).
  - Security scan (`git grep` for secret patterns & `console.log` in `frontend/src/`): **0 matches**.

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
