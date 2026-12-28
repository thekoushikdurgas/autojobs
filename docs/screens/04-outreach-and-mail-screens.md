# Outreach & Mail Intelligence Screens

Covers all referral campaign, Gmail pool, contact directory, inbox thread intelligence, and follow-up analytics screens rendered inside `AppShell`.

---

## 1. Outreach Entry (`/outreach`)
- **Source:** [`frontend/src/app/outreach/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/outreach/page.tsx)
- **Behavior:** Redirects to `/outreach/campaigns`.

---

## 2. Outreach Campaigns List (`/outreach/campaigns`)
- **Source:** [`frontend/src/app/outreach/campaigns/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/outreach/campaigns/page.tsx)
- **AppShell:** `title: "Outreach Campaigns"`, `actions`: `"Run discovery all"`, `"Approve all"`, `"Send all"` (primary), `"Refresh"`, `"New campaign"` (`/outreach/campaigns/new`).
- **Layout & Table:**
  - Search input + `Status` `<Select>` (`draft`, `active`, `paused`, `expired`, `cancelled`) + `Workflow` `<Select>` (`job_referral`, `networking`, `warm_outreach`, `cold_outreach`, `business_partnership`).
  - Sortable table (`25`/page): `Campaign`, `Workflow`, `Sender Pool`, `Status`, `Funnel`, `Expires`, `Actions` (`Activate`, `Run`, `Open`, `Delete`).
- **Popups:** Native `window.confirm(...)` for `"Send all"` and `"Delete"` campaign actions.

---

## 3. New Outreach Campaign (`/outreach/campaigns/new`)
- **Source:** [`frontend/src/app/outreach/campaigns/new/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/outreach/campaigns/new/page.tsx)
- **Layout (`lg:grid-cols-[minmax(0,1fr)_320px]`):**
  - **Left Form Cards:**
    1. `Campaign Identity & Authorization`: Name, workflow `<Select>`, objective `<Textarea>`, Delivery & Approval Mode radios (`manual_approval`, `both`, `authorized_automatic` with daily cap), Target Resume Profile `<Select>`, `"Attach ResumeForge tailored resume.clean.pdf"` checkbox.
    2. `Sender Gmail Pool`: `"All active Gmails"` vs `"Choose specific Gmail accounts"` multi-select.
    3. `Target Companies`: `"Include ALL companies..."` toggle or searchable grid of up to 200 companies.
    4. `Matching Window & Follow-ups`: `Min/Max match %`, `Max job age`, `Discovery (d)`, `Fixed expiry (d)`, `Cooldown (d)`, Day 7/14/21 follow-up checkboxes, and OpenSearch Template (`templates-v1`) / Sequence (`sequences-v1`) pickers.
  - **Right Sticky Rail (`Campaign Brief`):** Live configuration summary, `"Activate campaign and run Week 1 discovery immediately"` checkbox, and `"Create Campaign"` submit button.

---

## 4. Campaign Detail (`/outreach/campaigns/[id]`)
- **Source:** [`frontend/src/app/outreach/campaigns/[id]/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/outreach/campaigns/[id]/page.tsx)
- **AppShell:** `title: campaign.name`, `actions`: `Campaigns`, `Refresh`, `Activate`/`Pause`/`Resume`, `Run Discovery Now`, `Generate Drafts`.
- **Top Governance & 30d Window Card:** `StatusPill`, `"Auto Approve (N)"`, `"Authorize Auto-Send"` / `"Revoke Auto-Send"`, `"Cancel campaign"`, plus 4-column strip with `QuotaMeter`, Sender Gmails, PDF Attachment, and Funnel Progress.
- **`OutreachTabs` (5 Tabs):**
  1. `Messages & Approvals` (`queue`): Status filter, `"Approve all (N)"`, `"Send all (N)"`, message rows with inline subject/body editor, `Preview` (opens Drawer), `Approve`, `Send now`, `Reject`.
  2. `Replies` (`replies`): Intent filter + inbound reply rows with `Preview` (opens Drawer).
  3. `Qualifying Jobs` (`jobs`): Sortable/paginated table (`Company`, `Role`, `Match Score`, `Status`, `Reason`, `Exclude`).
  4. `Recipients & Outcomes` (`recipients`): Sortable/paginated recipients table + `Record outcome` form & log.
  5. `Runs & Audit` (`audit`): 2-column `Weekly Discovery Runs` + `Campaign Audit Trail`.
- **Drawers & Dialogs:**
  - `<Drawer title="Email template preview">` (`max-w-lg`): Sender, recipient, role, subject, body, `fact_refs_json` tags.
  - `<Drawer title="Inbound reply preview">` (`max-w-lg`): Sender, contact, role, intent pill, subject, body.
  - `<ConfirmDialog>` for `"Cancel this campaign?"` (`tone="danger"`) and `"Send N approved message(s) now?"` (`tone="danger"`).

---

## 5. Contacts & Eligibility (`/outreach/people`)
- **Source:** [`frontend/src/app/outreach/people/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/outreach/people/page.tsx)
- **`OutreachTabs` (5 Tabs):**
  1. `Verified` (`verified`) & 2. `Pending Review` (`pending_review`): Search, bulk `Select all` / `Promote selected` / `Reject selected`, sortable/paginated table with initials avatar, `Promote`/`Reject`/`Timeline` actions.
  3. `Add / Import CSV` (`import`): 2-column `Add Single Verified Contact` form + `Bulk Import CSV / Paste` (`.csv,.json`).
  4. `OpenSearch Directory` (`opensearch`): 47.8M contact directory search (`contacts` | `priority` | `companies`), `Auto-Pull Verified Contacts`, `InfraHireJobs Companies — OpenSearch Contact Counts` sortable/paginated table with multi-select `Pull Selected`, and company search results.
  5. `Suppressed / DNC` (`suppressed`): Add suppression form (`email`, `reason`) + suppressed emails table with `Revoke`.
- **Popup / Dialog:** Native `<dialog>` (`closedby="any"`) showing Contact Provenance Evidence (`timeline.evidence`) and Unified Activity & Emails (`timeline.timeline`).

---

## 6. Inbox & Email Intelligence (`/outreach/inbox`)
- **Source:** [`frontend/src/app/outreach/inbox/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/outreach/inbox/page.tsx)
- **AppShell:** `title: "Inbox & Email Intelligence"`, `actions`: `"Refresh"`, `"Sync Gmail Now"`.
- **`OutreachTabs` (2 Tabs) + Account & Folder Filters:**
  1. `Inbox Threads` (`threads`): Master-detail 2-column layout (`370px` thread list with search, category, sort + right thread detail pane with message `<pre>` bodies, attachment downloads, and linked job pills).
  2. `Ambiguous Job Links` (`links`): `"Dismiss generic noise"` & `"Dismiss all shown"` bulk buttons + sortable/paginated table (`Confirm link`, `Dismiss`).

---

## 7. Follow-ups & Outcomes Analytics (`/outreach/followups`)
- **Source:** [`frontend/src/app/outreach/followups/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/outreach/followups/page.tsx)
- **AppShell:** `title: "Follow-ups & Outcomes Analytics"`, `actions`: `"Refresh"`, `"Evaluate Due Follow-ups"`.
- **Layout:**
  - `OutreachSignalStrip` (5 KPIs: `Sent total`, `Replies`, `Reply rate`, `Referrals`, `Suppressed emails`).
  - `Per-Gmail Account Performance` sortable/paginated table (with `QuotaMeter`).
  - `Scheduled & Historical Follow-ups` sortable/paginated table with status filter (`planned`, `needs_approval`, `queued`, `sent`, `cancelled`, `expired`) and `Cancel` action.

---

## 8. Shared Outreach Components
- **`GmailAccountsCard.tsx`:** Connected Gmail App Password manager (connect form, `Test All`, `Sync All`, per-account `Edit` `<Drawer>`, `Pause`/`Resume`, and `<ConfirmDialog>` for disconnecting).
- **`OutreachOverviewSection.tsx`:** Dashboard overview tab (`OutreachSignalStrip`, Campaigns table, Gmail Sending Pool `QuotaMeter`s, Review Queues links, Security & Campaign Audit log).
