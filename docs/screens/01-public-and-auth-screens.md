# Public & Authentication Screens

Covers all publicly accessible marketing, discovery, search, individual entity pages, and authentication screens.

---

## 1. Public Home / Landing Page (`/`)
- **Source:** [`frontend/src/app/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/page.tsx)
- **Shell:** `PublicShell` (`showHeaderSearch={false}`)
- **SEO / AEO:** Canonical `/`; global `Organization`, `WebSite` (`SearchAction`), and `FAQPage` JSON-LD injected in `layout.tsx`.
- **Layout & Sections:**
  1. **Hero Section:**
     - Pill badge: `"24/7 Career Monitoring & Resume Matching Desk"`
     - H1: `"Catch the right roles early. Tailor with verified precision."`
     - **Live Search Bar:** Input (`Search jobs, companies, or job titles...`) + `Search` button routing to `/search?q=...`.
     - **CTAs & Browse Shortcuts:** Auth-aware (`Open Dashboard` when signed in; `Sign in to Dashboard` + `Create free account` when signed out) plus quick links to `Browse all jobs` (`/browse/jobs`), `Companies` (`/browse/companies`), and `Job titles` (`/browse/titles`).
     - **3-Column Highlights Strip:** `Multi-ATS discovery`, `Verified grounding`, `Instant signal alerts`.
  2. **End-to-End Pipeline (`#workflow`):** 4-card grid (`01 Monitor career pages 24/7`, `02 Explainable 65%+ matching`, `03 Grounded Resume Forge`, `04 Alerts & referral outreach`).
  3. **Bottom CTA Card (`#capabilities`):** `"Sign in to access your InfraHireJobs desk"` with checklist and `Sign in` / `Create account` (or `Go to Dashboard`) buttons.

---

## 2. Public Search Page (`/search`)
- **Source:** [`frontend/src/app/search/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/search/page.tsx), [`search/layout.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/search/layout.tsx)
- **Shell:** `PublicShell` (`showHeaderSearch={false}`)
- **API:** `GET /api/v1/public/search?q=&type=all|jobs|companies|titles&work_mode=&limit=24`
- **Components & Controls:**
  - Search input + `Work mode` dropdown (`All work modes`, `Remote`, `Hybrid`, `Onsite`) + `Search` button.
  - Category filter pills: `All results`, `Jobs (N)`, `Companies (N)`, `Job Titles (N)`.
  - **3 Result Sections:**
    1. **Companies Grid:** Company name link (`/browse/companies/[slug]`), open role count, external careers portal icon link.
    2. **Job Titles Grid:** Normalized title card (`/browse/titles/[slug]`) with open role count and company count.
    3. **Jobs Grid:** `PublicJobCard` items linking to `/browse/jobs/[slug]`.

---

## 3. Public Open Jobs Directory (`/browse/jobs`)
- **Source:** [`frontend/src/app/browse/jobs/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/jobs/page.tsx), [`browse/jobs/layout.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/jobs/layout.tsx)
- **API:** `GET /api/v1/public/jobs?q=&work_mode=&limit=48&offset=`
- **Components:** Header (`All Open Jobs (total)`), keyword + work mode filter bar, 2-column `PublicJobCard` grid, and `PaginationControls` (`48` per page, `<a href="?page=...">` links).

---

## 4. Public Individual Job Page (`/browse/jobs/[id]`)
- **Source:** [`frontend/src/app/browse/jobs/[id]/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/jobs/[id]/page.tsx) (SSR `generateMetadata`), [`JobDetailClient.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/jobs/[id]/JobDetailClient.tsx)
- **URL Slug:** Supports both descriptive `<title-slug>-at-<company-slug>-<id>` and numeric `<id>`; canonical points to `<slug>`.
- **API:** `GET /api/v1/public/jobs/{job_ref}`
- **SEO / AEO:** Dynamic `<title>`, description, canonical, OpenGraph `article`, plus `JobPosting` and `BreadcrumbList` JSON-LD.
- **Layout & Panels:**
  - Back link to `/browse/jobs`.
  - **Main Job Card:** Status pill (`open`/`closed`), work mode, employment type, H1 job title, Company link (`/browse/companies/[slug]`), Job Title link (`/browse/titles/[slug]`), locations, `Apply directly` external button, and `Sign in to match & tailor` (`/login`) or `Check match & tailor` (`/jobs/[id]`) button.
  - **Skills Grid:** `Required skills` (teal `--signal-soft` pills) and `Preferred skills` (`--surface-subtle` pills).
  - **Job Description:** Cleaned plain-text description (`whitespace-pre-line`).
  - **Related Open Roles:** 2-column `PublicJobCard` grid.

---

## 5. Public Companies Directory (`/browse/companies`) & Individual Company Page (`/browse/companies/[slug]`)
- **Directory:** [`browse/companies/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/companies/page.tsx) — `GET /api/v1/public/companies?q=&limit=60&offset=`, name filter, 3-column company cards, `PaginationControls`.
- **Company Detail:** [`browse/companies/[slug]/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/companies/[slug]/page.tsx) + [`CompanyDetailClient.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/companies/[slug]/CompanyDetailClient.tsx)
  - **API:** `GET /api/v1/public/companies/{slug}?status=open`
  - **SEO:** Dynamic `generateMetadata` + `Organization` & `BreadcrumbList` JSON-LD.
  - **Layout:** Company header card (name, open/total job counts, `Official Careers Portal` external CTA), clickable `Job titles at {company}` pill cloud (`/browse/titles/[slug]`), and `Open roles` `PublicJobCard` grid.

---

## 6. Public Job Titles Directory (`/browse/titles`) & Individual Title Page (`/browse/titles/[slug]`)
- **Directory:** [`browse/titles/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/titles/page.tsx) — `GET /api/v1/public/titles?q=&limit=60&offset=`, title filter, 3-column normalized title cards with open role count & sample companies, `PaginationControls`.
- **Title Detail:** [`browse/titles/[slug]/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/titles/[slug]/page.tsx) + [`TitleDetailClient.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/browse/titles/[slug]/TitleDetailClient.tsx)
  - **API:** `GET /api/v1/public/titles/{slug}?status=open`
  - **SEO:** Dynamic `generateMetadata` + `CollectionPage` & `BreadcrumbList` JSON-LD.
  - **Layout:** Title overview card (open roles & company count, `Commonly requested skills` pills, `Companies hiring for {title}` pill links) + `Open {title} positions` `PublicJobCard` grid.

---

## 7. Sign In (`/login`) & Create Account (`/register`)
- **Sign In:** [`frontend/src/app/login/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/login/page.tsx) (`noindex, nofollow` in `login/layout.tsx`)
  - Centered card (`max-w-[410px]`) on `--canvas` with `/logo.png` + **InfraHireJobs**.
  - Form: `Username or email`, `Password` (with show/hide eye toggle), inline `StatusBanner` (`tone="danger"`) on error, `Sign in` submit (`POST /api/v1/auth/login` -> toast + redirect to `/dashboard`).
  - Footer link to `/register`.
- **Create Account:** [`frontend/src/app/register/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/register/page.tsx) (`noindex, nofollow` in `register/layout.tsx`)
  - Centered card (`max-w-[430px]`) with `/logo.png` + **InfraHireJobs**.
  - Form: `Full name (optional)`, `Username` (min 3, max 32), `Email`, `Password` (min 8, show/hide toggle), `Confirm password`, client-side password validation, `Create account` (`POST /api/v1/auth/register` -> toast + redirect to `/dashboard`).
  - Footer link to `/login`.
