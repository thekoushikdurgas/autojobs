# Career Source Discovery & Ownership Verification Report — AutoJobs

**Audit Baseline:** `backend\data\backups\20261219_223425\autojobs_backup.sqlite` (`2026-12-27T19:43:38.477088+00:00`)  
**Live Discovery Batch:** `36` representative companies probed in `87.11s` (`2026-12-27T19:46:20.371237+00:00`)

## 1. All-Company & Career-Source Audit (`1,228` Companies, `1,227` Sources)

| Metric | Count |
| --- | ---: |
| Total Companies | 1228 |
| Total `CompanySource` Rows | 1227 |
| Companies Missing Sources | 1 |
| Duplicate Normalized Names / Slugs | 0 / 0 |
| Duplicate Canonical `careers_url` / `source_url` | 0 / 0 |
| Shared `company_domains` (>1 company) | 304 |
| Source Health (`healthy` / `disabled` / `failing`) | 699 / 446 / 82 |

### Source Error Breakdown (`last_error` across failing/disabled sources)

| Error Class | Count |
| --- | ---: |
| `http_403_waf` | 136 |
| `http_404` | 89 |
| `connect_timeout` | 83 |
| `ssl_tls` | 68 |
| `other_error` | 55 |
| `dns_error` | 38 |
| `read_timeout` | 24 |
| `http_429` | 18 |
| `http_5xx` | 9 |
| `redirect_error` | 2 |

## 2. Live 36-Company Discovery, Ownership Verification & Rejections

- **Companies Probed:** `36`
- **Newly Discovered Verified Sources:** **97**
- **Rejected Sources (Ownership/Relevance Guard):** **102**
- **HTTP Redirects Detected:** `18`
- **Unsupported ATS Detected:** `1`

### Top Rejection Reasons

| Rejection Reason | Count |
| --- | ---: |
| `ats_tenant_ownership_mismatch:cdn` | 61 |
| `unrelated_job_board:linkedin.com` | 14 |
| `ats_tenant_ownership_mismatch:pp-cdn` | 10 |
| `unrelated_job_board:glassdoor.com` | 4 |
| `ats_tenant_ownership_mismatch:bayer` | 2 |
| `unrelated_job_board:indeed.com` | 2 |
| `ats_tenant_ownership_mismatch:assets` | 2 |
| `ats_tenant_ownership_mismatch:content-us` | 2 |
| `ats_tenant_ownership_mismatch:app` | 1 |
| `ats_tenant_ownership_mismatch:bayer6` | 1 |
| `ats_tenant_ownership_mismatch:cdn-prod-static` | 1 |
| `ats_tenant_ownership_mismatch:career4.successfactors.com` | 1 |
| `ats_tenant_ownership_mismatch:eightfold` | 1 |

### Per-Company Discovery Sample (Companies with Newly Discovered or Rejected Sources)

| ID | Company | Discovered | Rejected | Redirect | Final URL |
| ---: | --- | ---: | ---: | --- | --- |
| 1 | NVIDIA | 1 | 0 | False |  |
| 3 | Salesforce | 1 | 0 | False |  |
| 5 | MasterCard | 1 | 0 | False |  |
| 7 | PayPal | 3 | 1 | False |  |
| 9 | Stripe | 1 | 0 | True | https://stripe.com/careers/search |
| 10 | Databricks | 1 | 2 | True | https://www.databricks.com/company/careers/open-positions |
| 11 | Anthropic | 53 | 0 | True | https://job-boards.greenhouse.io/anthropic |
| 12 | Cloudflare | 1 | 0 | True | https://www.cloudflare.com/careers/#open-roles |
| 13 | MongoDB | 1 | 0 | True | https://www.mongodb.com/company/careers/teams |
| 27 | OpenAI | 1 | 0 | False |  |
| 128 | Massachusetts Mutual Life Insurance | 0 | 1 | True | https://www.massmutual.com/careers |
| 149 | Occidental Petroleum | 2 | 1 | True | https://www.oxy.com |
| 203 | Altria Group | 0 | 1 | False |  |
| 214 | Global Partners | 1 | 1 | False |  |
| 228 | Office Depot | 12 | 0 | False |  |
| 231 | Monsanto | 0 | 3 | False |  |
| 233 | Genuine Parts | 0 | 1 | False |  |
| 258 | Nordstrom | 1 | 3 | True | https://www.nordstrom.com/careers |
| 264 | Parker-Hannifin | 1 | 0 | False |  |
| 266 | CarMax | 2 | 1 | False |  |
| 271 | Oneok | 1 | 1 | True | https://www.oneok.com/careers |
| 379 | Dover | 1 | 0 | False |  |
| 422 | Agilent Technologies | 2 | 2 | True | https://www.agilent.com/careers |
| 455 | Fidelity National Information Services | 2 | 77 | False |  |
| 461 | NetApp | 2 | 3 | True | https://www.netapp.com/careers |
| 560 | Constellation Brands | 1 | 0 | True | https://cbrands.wd5.myworkdayjobs.com/CBI_External_Careers |
| 644 | Patterson | 2 | 3 | False |  |
| 1007 | Primoris Services | 3 | 1 | False |  |

## 3. API Verification Results (`#92` on `127.0.0.1:8011`)

- `POST /api/v1/companies/{1,3,5}/discover-sources`: **`200 OK`** — returns `discovered`, `rejected_sources`, `detected_unsupported_ats`, `redirect_detected`, `redirected_from`, `final_url`.
- `POST /api/v1/companies/149/sources` (canonical duplicate `https://oxy.wd5.myworkdayjobs.com/Corporate/`): **`400 Bad Request`** (`Source URL already registered for Occidental Petroleum`).
- `POST /api/v1/companies/discover-batch` (`company_ids=[1, 3, 5], batch_size=3, revalidate_days=14, auto_add=False`): **`200 OK`** (`processed_companies: 3`).

## 4. Controlled Rescraping & Remaining Blockers

- **Controlled Rescraping (`48` recoverable companies):** **7** companies recovered (**`+154`** open jobs: `0 -> 154`).
- **Remaining Blockers:** External WAF/403/429 gates (`69` companies + Eightfold 403 on NetApp/Activision), unsupported ATS platforms (`icims`, `oraclecloud`, `successfactors`, `phenom`, `taleo`), broken/unreachable domains (`415` companies), and 30-day `retention_cutoff` filtering stale ATS postings.

Full consolidated JSON evidence is in [career_discovery_evidence.json](file:///e:/durgas/durgas_ai/Autojobs/career_discovery_evidence.json).
