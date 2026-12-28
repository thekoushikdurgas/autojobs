# Company Matching Evidence Report — AutoJobs

**Dataset:** `.tmp/local_audit_work.sqlite` (reprocessed copy of `backend/data/backups/20261219_223425/autojobs_backup.sqlite`)  
**Scope:** `12,650` `status = 'open'` jobs; `1,037` `location_eligibility = 'eligible'` open jobs across **66** companies.

## 1. Before vs. After Coverage & Score Distribution (100% Eligible Coverage Verified)

| Metric | User 1 (`ResumeProfile #5`, v5) Before -> After | User 2 (`ResumeProfile #7`, v2) Before -> After |
| --- | --- | --- |
| Eligible Open Jobs | `1037` -> **`1037`** | `1037` -> **`1037`** |
| Valid Scored Eligible Jobs | `986` -> **`1037`** | `1037` -> **`1037`** |
| Missing / Outdated Eligible | `51` -> **`0`** | `0` -> **`0`** |
| Matching Coverage % | `95.08%` -> **`100.0%`** | `100.0%` -> **`100.0%`** |
| `>= 60` High-Match Count (%) | `377` (`36.35%`) -> **`524` (`50.53%`)** | `440` (`42.43%`) -> **`574` (`55.35%`)** |
| `>= 80` Excellent Count | `51` -> **`112`** | `64` -> **`105`** |
| Average Score | `54.49` -> **`59.79`** | `54.38` -> **`60.08`** |
| Companies `>= 50%` at `>= 60` | `12 / 66` -> **`20 / 66`** | `17 / 66` -> **`24 / 66`** |
| Companies `< 50%` at `>= 60` | `54 / 66` -> **`46 / 66`** | `49 / 66` -> **`42 / 66`** |

## 2. Anti-Inflation & Labelled Test Verification

- `backend/tests/test_matching_labelled_cases.py` verifies **4 labelled positive SWE cases** (`>= 60`) and **4 labelled negative cases** (`< 60`: Senior Account Executive, FP&A Finance Specialist, Principal CUDA Architect 10+ YoE, Staff Embedded Rust Firmware 8+ YoE) plus the bogus `60+` YoE scraping guard.
- Root causes fixed without score inflation: SQL RDBMS -> `sql` inference (`skill_taxonomy.py`), title synonym normalization (`developer`/`sde`/`swe` -> `engineer`), and absurd scraped YoE clamping (`> 20` min / `> 25` max).

## 3. Top Companies by Eligible Volume (Before -> After `60+ %`)

| Company | Eligible | User 1 Before -> After `60+ %` | User 2 Before -> After `60+ %` | Missing After |
| --- | ---: | --- | --- | ---: |
| Stripe | 179 | `31.28%` -> **`49.72%`** | `36.31%` -> **`46.93%`** | 0 |
| MongoDB | 124 | `25.0%` -> **`27.42%`** | `54.84%` -> **`79.03%`** | 0 |
| Twilio | 102 | `52.94%` -> **`57.84%`** | `54.9%` -> **`69.61%`** | 0 |
| Databricks | 83 | `33.73%` -> **`37.35%`** | `42.17%` -> **`46.99%`** | 0 |
| Figma | 79 | `84.81%` -> **`97.47%`** | `60.76%` -> **`81.01%`** | 0 |
| Cloudflare | 76 | `34.21%` -> **`35.53%`** | `26.32%` -> **`39.47%`** | 0 |
| OpenAI | 73 | `30.14%` -> **`91.78%`** | `43.84%` -> **`63.01%`** | 0 |
| Coinbase | 40 | `47.5%` -> **`77.5%`** | `65.0%` -> **`72.5%`** | 0 |
| GitLab | 23 | `60.87%` -> **`91.3%`** | `34.78%` -> **`34.78%`** | 0 |
| Razorpay | 20 | `35.0%` -> **`55.0%`** | `40.0%` -> **`60.0%`** | 0 |
| Airbnb | 18 | `27.78%` -> **`38.89%`** | `27.78%` -> **`61.11%`** | 0 |
| Dropbox | 17 | `11.76%` -> **`17.65%`** | `58.82%` -> **`70.59%`** | 0 |
| 3M | 17 | `23.53%` -> **`35.29%`** | `17.65%` -> **`17.65%`** | 0 |
| Anthropic | 16 | `31.25%` -> **`50.0%`** | `37.5%` -> **`43.75%`** | 0 |
| Reddit | 15 | `26.67%` -> **`33.33%`** | `46.67%` -> **`60.0%`** | 0 |
| Warner Music Group | 14 | `57.14%` -> **`71.43%`** | `71.43%` -> **`92.86%`** | 0 |
| Notion | 11 | `27.27%` -> **`36.36%`** | `18.18%` -> **`36.36%`** | 0 |
| Protective Life | 10 | `10.0%` -> **`30.0%`** | `0.0%` -> **`0.0%`** | 0 |
| Chevron | 9 | `22.22%` -> **`22.22%`** | `22.22%` -> **`22.22%`** | 0 |
| Total System Services | 9 | `55.56%` -> **`77.78%`** | `55.56%` -> **`55.56%`** | 0 |
| Adobe | 7 | `14.29%` -> **`14.29%`** | `14.29%` -> **`14.29%`** | 0 |
| MasterCard | 7 | `0.0%` -> **`0.0%`** | `0.0%` -> **`0.0%`** | 0 |
| Vercel | 7 | `42.86%` -> **`57.14%`** | `85.71%` -> **`85.71%`** | 0 |
| Arrow Electronics | 6 | `0.0%` -> **`16.67%`** | `16.67%` -> **`16.67%`** | 0 |
| PayPal | 5 | `0.0%` -> **`0.0%`** | `0.0%` -> **`20.0%`** | 0 |

## 4. Companies Remaining `< 50%` at `>= 60` (Genuine Role/Seniority/JD Gaps)

- **User 1 (`46 / 66` companies)** and **User 2 (`42 / 66` companies)** remain `< 50%` due to legitimate non-SWE roles (Sales/AE, Marketing, Finance/FP&A, Manufacturing, Compliance), Staff/Principal 7–15+ YoE seniority blockers, or `< 50`-char short JDs from upstream scraping (e.g., MasterCard, Adobe).

Full 66-company before/after metrics are in [company_matching_metrics.json](file:///e:/durgas/durgas_ai/Autojobs/company_matching_metrics.json) and [company_matching_metrics.csv](file:///e:/durgas/durgas_ai/Autojobs/company_matching_metrics.csv).
