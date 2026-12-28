# InfraHireJobs Screen Documentation (`docs/screens`)

Complete screen-by-screen reference for **InfraHireJobs** (`https://infrahirejobs.co/`), covering visual tokens, layout shells, components, content, panels, drawers, dialogs/popups, and API endpoints across all **32 Next.js App Router pages**.

## Guides
- **[00-design-system-and-shells.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/00-design-system-and-shells.md)** — Palette, typography, radii, shadows, `PublicShell`, `AppShell`, and shared UI primitives/overlays.
- **[01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md)** — Public Home (`/`), Search (`/search`), Open Jobs (`/browse/jobs`, `/browse/jobs/[id]`), Companies (`/browse/companies`, `/browse/companies/[slug]`), Job Titles (`/browse/titles`, `/browse/titles/[slug]`), `/login`, and `/register`.
- **[02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md)** — Overview (`/dashboard`), Jobs (`/jobs`, `/jobs/[id]`), Companies (`/companies`, `/companies/[id]`), Resume Profile (`/resume`), Monitoring (`/monitoring`), Notifications (`/notifications`), Users (`/users`), and Settings (`/settings`).
- **[03-resume-forge-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/03-resume-forge-screens.md)** — Tailor Entry (`/tailor`), New Tailoring (`/tailor/new`), Tailored Runs History (`/tailor/history`), Tailoring Workbench (`/tailor/runs/[id]`), Thinking Trace (`/tailor/runs/[id]/thinking`), `GitHistoryDrawer`, and `ResumeSheetPreview`.
- **[04-outreach-and-mail-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/04-outreach-and-mail-screens.md)** — Outreach Entry (`/outreach`), Campaigns (`/outreach/campaigns`, `/outreach/campaigns/new`, `/outreach/campaigns/[id]`), Contacts & OpenSearch Directory (`/outreach/people`), Inbox & Email Intelligence (`/outreach/inbox`), Follow-ups Analytics (`/outreach/followups`), `GmailAccountsCard`, and `OutreachOverviewSection`.

## Complete Route Index (32 Pages)
| Route | Access | Doc |
| --- | --- | --- |
| `/` | Public | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/search` | Public | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/browse/jobs` | Public | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/browse/jobs/[id]` | Public | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/browse/companies` | Public | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/browse/companies/[slug]` | Public | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/browse/titles` | Public | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/browse/titles/[slug]` | Public | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/login` | Public (`noindex`) | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/register` | Public (`noindex`) | [01-public-and-auth-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/01-public-and-auth-screens.md) |
| `/dashboard` | Authenticated | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/jobs` | Authenticated | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/jobs/[id]` | Authenticated | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/companies` | Authenticated | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/companies/[id]` | Authenticated | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/resume` | Authenticated | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/monitoring` | Authenticated (Admin nav) | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/notifications` | Authenticated | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/users` | Admin only | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/settings` | Authenticated (partial Admin) | [02-core-career-desk-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/02-core-career-desk-screens.md) |
| `/tailor` | Redirect | [03-resume-forge-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/03-resume-forge-screens.md) |
| `/tailor/new` | Authenticated | [03-resume-forge-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/03-resume-forge-screens.md) |
| `/tailor/history` | Authenticated | [03-resume-forge-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/03-resume-forge-screens.md) |
| `/tailor/runs/[id]` | Authenticated | [03-resume-forge-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/03-resume-forge-screens.md) |
| `/tailor/runs/[id]/thinking` | Authenticated | [03-resume-forge-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/03-resume-forge-screens.md) |
| `/outreach` | Redirect | [04-outreach-and-mail-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/04-outreach-and-mail-screens.md) |
| `/outreach/campaigns` | Authenticated | [04-outreach-and-mail-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/04-outreach-and-mail-screens.md) |
| `/outreach/campaigns/new` | Authenticated | [04-outreach-and-mail-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/04-outreach-and-mail-screens.md) |
| `/outreach/campaigns/[id]` | Authenticated | [04-outreach-and-mail-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/04-outreach-and-mail-screens.md) |
| `/outreach/people` | Authenticated | [04-outreach-and-mail-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/04-outreach-and-mail-screens.md) |
| `/outreach/inbox` | Authenticated | [04-outreach-and-mail-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/04-outreach-and-mail-screens.md) |
| `/outreach/followups` | Authenticated | [04-outreach-and-mail-screens.md](file:///e:/durgas/durgas_ai/Autojobs/docs/screens/04-outreach-and-mail-screens.md) |
