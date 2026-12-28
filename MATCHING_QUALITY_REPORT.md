# Matching Quality & Company 60+ High-Match Report

**Dataset:** `backend/data/backups/20261219_223425/autojobs_backup.sqlite` (read-only evaluation)  
**Scope:** `12,650` open jobs across `578` companies; `1,037` location-eligible open jobs across `66` companies (`1,228` total companies).

## 1. Before vs After Coverage & Score Distribution

| Metric | User 1 (`ResumeProfile` #5, v5) Before | User 1 After | User 2 (`ResumeProfile` #7, v2) Before | User 2 After |
| --- | --- | --- | --- | --- |
| Eligible Open Jobs | 1,037 | 1,037 | 1,037 | 1,037 |
| Scored Eligible Jobs | 986 | **1,037** | 1,037 | **1,037** |
| Missing Eligible Scores | 51 | **0** | 0 | **0** |
| Matching Coverage % | 95.08% | **100.00%** | 100.00% | **100.00%** |
| Null / Zero Scores | 0 / 0 | **0 / 0** | 0 / 0 | **0 / 0** |
| `>= 60` High-Match Count | 380 | **475** (+95) | 438 | **573** (+135) |
| `>= 60` High-Match % | 36.64% | **45.81%** (+9.17 pp) | 42.24% | **55.26%** (+13.02 pp) |
| `>= 65` Alert-Eligible Count | 274 | **382** (+108) | 311 | **447** (+136) |
| `>= 80` Excellent Count | 52 | **97** (+45) | 62 | **104** (+42) |
| Mean Score | 54.51 | **57.85** | 54.29 | **59.80** |
| Companies `>= 50%` (60+ rate) | — | **19 / 66** | — | **24 / 66** |
| Companies `< 50%` (60+ rate) | — | **47 / 66** | — | **42 / 66** |

## 2. Companies Below 50% High-Match (60+) & Verified Reasons

Scores are intentionally **never inflated** — companies below 50% fail due to genuine domain/role, seniority, or JD-extraction gaps:

### Top Companies `< 50%` (by Eligible Open Job Volume)

| Company | Eligible Jobs | User 1 `60+ %` (Before -> After) | User 2 `60+ %` (Before -> After) | Verified Reasons |
| --- | --- | --- | --- | --- |
| **Stripe** | 179 | 30.73% -> 35.75% | 36.31% -> 46.93% | High share of non-SWE roles (Account Executive, Finance/Strategy Analyst) + Staff/Principal seniority blockers (7–10+ YoE vs 3–4 YoE). |
| **MongoDB** | 124 | 25.00% -> 25.81% | *(79.03% for User 2)* | User 1 lacks database/cloud breadth; non-SWE sales/SDR roles + 8–12+ YoE blockers. |
| **Databricks** | 83 | 33.73% -> 34.94% | 42.17% -> 46.99% | Heavy Staff/Sr. Staff/Field Engineering & Deployment Strategist roles (7–12+ YoE blockers). |
| **Cloudflare** | 76 | 34.21% -> 34.21% | 26.32% -> 39.47% | Large proportion of Field Marketing, Account Executive, and 8–15+ YoE leadership roles. |
| **GitLab** | 23 | — | 34.78% -> 34.78% | Non-SWE/PMO/Recruiting roles + specialized skill/seniority blockers. |
| **3M** | 17 | 23.53% -> 29.41% | 17.65% -> 17.65% | Non-software manufacturing/FP&A/sales roles (`Process Excellence Specialist`, `Area Sales Manager`). |
| **Anthropic** | 16 | 31.25% -> 43.75% | 37.50% -> 43.75% | High seniority (7–10+ YoE) + specialized research/data-center/partner roles. |
| **Notion** | 11 | — | 18.18% -> 36.36% | Marketing, Global Mobility, Risk Analyst, and 10–12+ YoE roles. |
| **Protective Life** | 10 | — | 0.00% -> 0.00% | Insurance/VP/Compliance roles; also contains an anomaly where `experience_min_years` parsed as `60+` in 2 postings. |
| **MasterCard** | 7 | — | 0.00% -> 0.00% | **Scraping/JD gap**: 7/7 eligible postings have `< 50` char descriptions (`short_jd=7`), capping `responsibilities_score=20.0` and `skills_score=25.0` (max ~46.8). |
| **Adobe** | 7 | — | 14.29% -> 14.29% | **Scraping/JD gap** (`short_jd=6` out of 7) + Sales/Risk/Manager roles. |

### Top Companies `>= 50%` (60+ High-Match, User 2)
- **MongoDB**: 79.03% (98/124)
- **Twilio**: 69.61% (71/102)
- **Figma**: 79.75% (63/79)
- **OpenAI**: 63.01% (46/73)
- **Coinbase**: 72.50% (29/40)
- **Razorpay**: 60.00% (12/20)
- **Airbnb**: 61.11% (11/18)
- **Dropbox**: 70.59% (12/17)
- **Reddit**: 60.00% (9/15)
- **Warner Music Group**: 92.86% (13/14)
