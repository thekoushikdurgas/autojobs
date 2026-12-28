# AutoJobs Company Database Audit Report

- **Audit Timestamp (UTC):** `2026-12-27T07:30:39.353287+00:00`
- **DB Source:** `backend\data\backups\20261219_223425\autojobs_backup.sqlite` *(live EC2 PostgreSQL `184.196.137.240:5432` unreachable/firewalled from this host; live API `/api/v1/health` returned `200 {"status":"ok"}`)*
- **Reconciliation:** `SELECT COUNT(*) FROM companies` = **1228**, Audited = **1228** (`PASS`)

## 1. Baseline Totals

| Metric | Count |
| --- | ---: |
| Total Companies | 1,228 |
| Companies with >= 1 Job | 579 |
| Zero-Job Companies | 649 |
| Total Career Sources | 1,227 |
| Total Job Postings | 31,349 |
| Open Jobs | 12,650 |
| Closed / Expired Jobs | 18,699 |
| Location-Eligible Jobs | 2,559 |
| Resume Profiles (Active) | 7 (2 active) |
| Total `job_matches` Rows | 38,132 |
| Jobs with Match Score | 2,518 |
| Jobs Missing Score (`NULL` / unmatched) | 28,831 |
| Jobs with `0` Score | 0 |
| Jobs with Score `>= 60` | 866 |

## 2. Company Status & Adapter Breakdown

### Company Status
| Status | Count |
| --- | ---: |
| `healthy` | 699 |
| `disabled` | 446 |
| `failing` | 82 |
| `no_sources` | 1 |

### Source Types (`company_sources`)
| `source_type` | Count |
| --- | ---: |
| `generic_html` | 1,114 |
| `workday` | 41 |
| `greenhouse` | 32 |
| `smartrecruiters` | 18 |
| `ashby` | 13 |
| `lever` | 6 |
| `nvidia` | 1 |
| `google` | 1 |
| `eightfold` | 1 |

## 3. Top 25 Companies by Total Jobs

| ID | Company | ATS / Type | Total | Open | Closed | Eligible | Matched | Missing Score | >= 60 | Status |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 65 | Wells Fargo | `workday` | 1736 | 40 | 1696 | 153 | 99 | 1637 | 23 | `disabled` |
| 35 | Bosch | `smartrecruiters` | 1312 | 108 | 1204 | 157 | 136 | 1176 | 16 | `disabled` |
| 10 | Databricks | `greenhouse` | 957 | 820 | 137 | 94 | 94 | 863 | 52 | `disabled` |
| 9 | Stripe | `greenhouse` | 876 | 727 | 149 | 209 | 210 | 666 | 97 | `disabled` |
| 88 | Caterpillar | `workday` | 853 | 40 | 813 | 99 | 91 | 762 | 4 | `healthy` |
| 11 | Anthropic | `greenhouse` | 767 | 681 | 86 | 20 | 19 | 748 | 8 | `disabled` |
| 72 | Johnson & Johnson | `workday` | 753 | 62 | 691 | 51 | 40 | 713 | 9 | `failing` |
| 3 | Salesforce | `workday` | 741 | 40 | 701 | 43 | 76 | 665 | 13 | `healthy` |
| 71 | Target | `workday` | 628 | 43 | 585 | 35 | 28 | 600 | 3 | `disabled` |
| 1 | NVIDIA | `nvidia` | 615 | 50 | 565 | 39 | 40 | 575 | 8 | `failing` |
| 12 | Cloudflare | `greenhouse` | 611 | 540 | 71 | 80 | 80 | 531 | 31 | `disabled` |
| 13 | MongoDB | `greenhouse` | 582 | 455 | 127 | 153 | 154 | 428 | 79 | `healthy` |
| 426 | Dick's Sporting Goods | `generic_html` | 581 | 34 | 547 | 2 | 2 | 579 | 0 | `healthy` |
| 51 | AmerisourceBergen | `workday` | 528 | 40 | 488 | 44 | 41 | 487 | 0 | `healthy` |
| 43 | General Electric | `workday` | 517 | 60 | 457 | 37 | 37 | 480 | 5 | `healthy` |
| 27 | OpenAI | `ashby` | 492 | 395 | 97 | 95 | 94 | 398 | 55 | `healthy` |
| 7 | PayPal | `eightfold` | 464 | 23 | 441 | 76 | 75 | 389 | 22 | `healthy` |
| 975 | Public Storage | `smartrecruiters` | 447 | 100 | 347 | 0 | 0 | 447 | 0 | `healthy` |
| 70 | Walgreens | `generic_html` | 440 | 21 | 419 | 0 | 0 | 440 | 0 | `healthy` |
| 92 | Humana | `workday` | 428 | 40 | 388 | 2 | 2 | 426 | 0 | `healthy` |
| 41 | General Motors | `workday` | 426 | 40 | 386 | 5 | 9 | 417 | 4 | `disabled` |
| 86 | Intel | `workday` | 391 | 27 | 364 | 29 | 19 | 372 | 0 | `healthy` |
| 46 | McKesson | `workday` | 390 | 40 | 350 | 1 | 3 | 387 | 0 | `healthy` |
| 322 | Cognizant Technology Solutions | `generic_html` | 385 | 12 | 373 | 23 | 20 | 365 | 0 | `healthy` |
| 5 | MasterCard | `workday` | 374 | 40 | 334 | 86 | 74 | 300 | 5 | `healthy` |

## 4. Top 15 Recurring Source Errors

| Count | Error Prefix |
| ---: | --- |
| 83 | `ConnectTimeout: ` |
| 29 | `ConnectError: [Errno -5] No address associated with hostname` |
| 29 | `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c` |
| 21 | `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: Hostname mismatch, certificate is not valid fo` |
| 20 | `ConnectError: All connection attempts failed` |
| 17 | `ReadTimeout: ` |
| 12 | `SoftTimeLimitExceeded: SoftTimeLimitExceeded()` |
| 5 | `ConnectError: [Errno -3] Temporary failure in name resolution` |
| 4 | `TimeoutError: Adapter fetch timed out after 95s (workday)` |
| 4 | `ConnectError: [Errno -2] Name or service not known` |
| 4 | `ConnectError: [SSL: SSLV3_ALERT_HANDSHAKE_FAILURE] ssl/tls alert handshake failure (_ssl.c:1011)` |
| 4 | `ConnectError: [SSL: TLSV1_UNRECOGNIZED_NAME] tlsv1 unrecognized name (_ssl.c:1011)` |
| 4 | `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired (_ssl.c:1011)` |
| 4 | `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate (_ssl.c:1011)` |
| 3 | `ConnectError: ` |

## 5. Full Company Inventory

Complete per-company records for all **1,228** companies (including all **649** zero-job companies, domains, source URLs, job counts, match counts, and errors) are stored in `company_audit_baseline.json`.
