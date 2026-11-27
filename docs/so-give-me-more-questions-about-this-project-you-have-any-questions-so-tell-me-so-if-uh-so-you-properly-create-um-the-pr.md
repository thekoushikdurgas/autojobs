Sure thing, just lining it up clearly. AutoJobs is a standalone rule-based career page monitoring system that filters for India jobs and worldwide remote roles, compares eligible jobs against your resume with a 65% threshold and sends alerts to Telegram, with location filtering separate from the score. Next design question: how do you want to add and manage companies, by config file, by database or API, or both?

# AutoJobs — Project Description

Living project specification · Version 0.1 · November 27, 2026

AutoJobs is a standalone, rule-based career-page monitoring and job-matching system designed to continuously monitor company career pages, discover newly published job opportunities, evaluate their relevance against a user's resume, and deliver qualifying job alerts through Telegram.

The system is not an AI agent. Its core functionality is implemented through deterministic algorithms, company-specific career-page adapters, configurable filters, resume matching, and automated notification workflows.

## 1. Confirmed requirements

**Confirmed**

| Requirement | Decision |
|---|---|
| Project type | Standalone automated monitoring system |
| Initial companies | NVIDIA and Google |
| Future coverage | Approximately 200 companies |
| Monitoring | Continuous automated polling |
| Job selection | Resume-based filtering and matching |
| Location filter | India + worldwide remote |
| Resume match threshold | 65% |
| Match score | Excludes location |
| Notifications | Telegram |
| Database | PostgreSQL |
| Deployment | User's own 24/7 server |

## 2. Job discovery and filtering

AutoJobs will follow this workflow:

1. Monitor configured company career pages.
2. Extract job postings using the appropriate source adapter.
3. Normalize job titles, descriptions, locations, job IDs, and URLs.
4. Apply location filters.
5. Compare eligible jobs against the user's resume.
6. Calculate a resume match percentage.
7. Store new jobs and prevent duplicate notifications.
8. Send qualifying jobs to Telegram.

### Location filtering

The initial location rules are:

- Jobs located in India.
- Worldwide remote jobs.
- Exclude worldwide onsite jobs outside India unless the user changes the settings.

Location filtering is independent of resume matching.

### Resume matching

The initial matching algorithm uses:

| Category | Weight |
|---|---:|
| Technical skills | 35% |
| Job responsibilities | 30% |
| Experience level | 20% |
| Job title similarity | 15% |
| Total | 100% |

Jobs with a score of 65% or higher qualify for Telegram notifications.

## 3. Initial technology architecture

**Company career pages**
NVIDIA · Google · Future companies

**Career-page source adapters**
API · JSON · HTML · Browser automation

**Location filtering**
India + worldwide remote

**Resume matching engine**
Weighted score · 65% threshold

**PostgreSQL**
Jobs · History

**Telegram**
Job alerts

## 4. Questions to finalize the project

We'll answer these one at a time and incorporate each decision into the project specification.

The remaining important areas are:

- Company management
- Monitoring frequency
- Resume storage and updates
- Job deduplication and repost detection
- Telegram notification format
- Job history and application tracking
- Server deployment and recovery
- Dashboard or API requirements

## Question 2 — How will you add companies?

Since AutoJobs may eventually monitor 200 companies, we should design company management properly from the beginning.

Would you prefer:

**A. Configuration file:** You add company names and career-page URLs in a JSON or YAML file.

**B. Database/API:** You add, update, or remove companies through an API, without changing the codebase.

**C. Both:** Start with a configuration file, but support adding companies dynamically through an API later.

My recommendation is **C — both**, because it keeps the first version simple while supporting your future 200-company monitoring system.
