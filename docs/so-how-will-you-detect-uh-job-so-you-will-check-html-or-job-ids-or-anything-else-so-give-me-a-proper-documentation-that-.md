I'll write that up clearly for you.

# AutoJobs v1 — 24/7 Job Monitoring and Detection Documentation

Technical design document · Version 1.0 · November 27, 2026

AutoJobs is a continuously running career-page monitoring system. It detects newly published jobs, stores every discovered job in PostgreSQL, checks for duplicate postings and changes, compares eligible jobs against your resume, and sends qualifying notifications to Telegram.

The system will initially monitor NVIDIA and Google, with an architecture that can later support 200+ companies.

**The most important design decision:** AutoJobs will detect jobs by extracting structured job data and comparing it with PostgreSQL. HTML change detection will be used as a supporting mechanism, not the primary source of truth.

## 1. What is cron and cron job?

A cron job is a scheduled task in Linux.

For example, a cron job can execute a Python script every five minutes:

```cron
*/5 * * * * python /app/check_jobs.py
```

This means:

- `*/5` — every five minutes
- `*` — every hour
- `*` — every day of the month
- `*` — every month
- `*` — every day of the week

A cron job is useful for tasks that run periodically and then exit.

However, **AutoJobs should not depend on cron for its main monitoring process.**

Instead, it should use a persistent worker that stays alive 24/7 and continuously schedules checks.

| Cron job | Persistent worker |
|---|---|
| Starts a task at scheduled times | Stays running continuously |
| Task starts and exits | Worker repeatedly processes tasks |
| Suitable for backups and reports | Suitable for continuous monitoring |
| Can be used for maintenance | Main AutoJobs monitoring engine |

We can still use cron for daily database backups or cleanup tasks.

## 2. Overall monitoring architecture

The monitoring system will contain five main components.

**Monitoring Supervisor**
Keeps workers running · Recovers from failures

**Company Monitoring Workers**
NVIDIA · Google · Future companies

**Job Detection Engine**
API / JSON / HTML / Job ID comparison

**PostgreSQL + Processing Queue**
Save jobs · Deduplicate · Track changes

**Matching Engine**
Location → Resume score

**Notification Engine**
Telegram alerts

The monitoring workers and matching workers will be independent. A slow resume comparison or Telegram API failure must not stop career-page monitoring.

## 3. How AutoJobs detects new jobs

AutoJobs will use a layered detection strategy.

### Layer 1 — Career-page source extraction

For each company, AutoJobs will use a company-specific adapter.

The adapter will attempt to extract jobs in this order:

1. Official career-page API or structured JSON, if available and permitted.
2. Embedded JSON data in the page.
3. HTML parsing.
4. Browser automation using Playwright, only when necessary.

The exact extraction method will be determined separately for NVIDIA and Google during implementation. We should not assume that both companies use the same career-page structure.

Each extracted job will be converted into a standard format.

Example:

```json
{
"company": "NVIDIA",
"source_job_id": "123456",
"title": "Software Engineer",
"location": "Bengaluru, India",
"work_mode": "onsite",
"description": "Job description...",
"apply_url": "https://example.com/job/123456",
"source_updated_at": null
}
```

The actual job ID, title, description, and application URL must come from the career page.

### Layer 2 — Job ID comparison

If a company provides a stable job ID, that will be the primary identifier.

For example:

| Job ID | Database status |
|---|---|
| NV-1001 | Already exists |
| NV-1002 | Already exists |
| NV-1003 | Already exists |
| NV-1004 | Not found — new job |

AutoJobs will check whether the extracted job ID already exists for that company.

If it does not exist, the system creates a new job record.

The database will enforce a unique constraint on:

```sql
(company_id, source_job_id)
```

This prevents two workers from inserting the same job simultaneously.

### Layer 3 — Job fingerprinting

Some career pages do not provide a stable job ID, or their IDs can change when a job is reposted.

For those cases, AutoJobs will calculate a fingerprint using normalized job information.

For example:

```python
import hashlib
import re

def normalize_text(value: str) -> str:
value = value.lower().strip()
value = re.sub(r"\s+", " ", value)
return value

def create_job_fingerprint(
company,
title,
location,
apply_url
):
data = "|".join([
normalize_text(company),
normalize_text(title),
normalize_text(location),
normalize_text(apply_url)
])

return hashlib.sha256(
data.encode("utf-8")
).hexdigest()
```

This fingerprint helps identify duplicate listings when the source job ID is unavailable.

For production, the fingerprint logic will be company-specific and should avoid treating harmless URL changes as new jobs.

## 4. How HTML changes will be detected

HTML change detection is useful, but it should be implemented carefully.

AutoJobs will store two different hashes when appropriate.

### A. Raw HTML hash

This hash represents the downloaded page.

```python
raw_html_hash = sha256(html_content)
```

It helps identify whether the page content changed at all.

However, it may change because of:

- Tracking scripts
- Timestamps
- Dynamic content
- Cookie banners
- Navigation changes
- Advertising or analytics content

Therefore, a raw HTML hash change does not automatically mean a new job exists.

### B. Normalized job-listing hash

This hash represents the extracted job listings.

AutoJobs will normalize the job data, sort the listings consistently, and calculate a hash.

For example:

```text
NV-1001 | Software Engineer | Bengaluru
NV-1002 | Backend Engineer | Remote
NV-1003 | Platform Engineer | Bengaluru
```

If the normalized listing hash changes, AutoJobs knows that the extracted job data changed.

The system then compares individual jobs to determine what changed.

This is much more useful than comparing the entire HTML page.

## 5. Exact new-job detection algorithm

The following is the proposed core algorithm for AutoJobs v1.

```python
async def monitor_company(company):

response = await fetch_career_page(company)

if not response.success:
await record_monitoring_failure(
company,
response.error
)
return

extracted_jobs = await company.adapter.extract_jobs(
response.content
)

if not extracted_jobs:
await validate_empty_result(company)
return

normalized_jobs = [
normalize_job(job, company)
for job in extracted_jobs
]

async with database.transaction():

for job in normalized_jobs:

existing_job = await find_existing_job(
company_id=company.id,
source_job_id=job.source_job_id,
fingerprint=job.fingerprint
)

if existing_job is None:

saved_job = await insert_job(job)

await create_processing_event(
saved_job.id,
event_type="NEW_JOB"
)

else:

await compare_and_update_job(
existing_job,
job
)

await record_monitoring_success(company)
```

The important behavior is that database insertion and processing-event creation happen in a transaction.

If the transaction fails, the job is not partially inserted.

If the worker crashes after the transaction commits, the processing event remains available for another worker to process.

## 6. How duplicate jobs will be detected

There are several types of duplicates.

| Duplicate type | Detection method |
|---|---|
| Same job discovered twice | Stable job ID |
| Same job from multiple URLs | Canonical application URL |
| Job ID unavailable | Job fingerprint |
| Same job discovered by two workers | PostgreSQL unique constraint |
| Job reposted later | Job lifecycle and historical records |
| Similar title, different job | Separate job ID or fingerprint |

AutoJobs must distinguish between a duplicate listing and a genuine repost.

### Duplicate example

Google publishes a job:

```text
Job ID: G-1001
Title: Software Engineer
```

The next monitoring cycle discovers the same job.

AutoJobs updates the existing record, but does not send another Telegram notification.

### Repost example

The original job closes.

A month later, Google publishes the position again with a new job ID:

```text
Old job ID: G-1001
New job ID: G-2001
```

AutoJobs creates a new job record and links it to the previous posting using a repost relationship.

It preserves the historical record.

If the new posting passes the location filter and the resume match score is at least 65%, AutoJobs sends another Telegram notification.

## 7. How existing job changes will be detected

AutoJobs will compare normalized fields from the previous and current job records.

Important fields include:

- Job title
- Description
- Location
- Work mode
- Experience requirements
- Application URL
- Source update date

A change to the job description will create a new snapshot.

For example:

| Field | Previous | Current |
|---|---|---|
| Title | Software Engineer | Software Engineer |
| Location | Bengaluru | Bengaluru |
| Description | Version 1 | Version 2 |
| Status | Open | Open |

AutoJobs will update the current job record and preserve the previous description in `job_snapshots`.

A description update alone will not automatically trigger a new-job notification. It can trigger a separate job-update event if that feature is enabled.

## 8. How closed jobs will be detected

A job missing from one monitoring response must not immediately be marked closed.

The page may have failed to load completely, or the company may have temporarily removed the listing.

AutoJobs will use a confirmation process:

1. The job is missing from a successful, validated career-page extraction.
2. The system records a possible closure.
3. The job is missing again in subsequent successful checks.
4. After a configurable number of confirmations, the job is marked closed.

For example, three consecutive successful checks could be required.

The exact closure threshold will be configurable.

A failed request, blocked page, incomplete extraction, or unexpected empty result will not count as a successful closure check.

## 9. How the 24/7 monitoring loop works

AutoJobs will run a persistent worker process.

Example:

```python
import asyncio

async def monitoring_loop():

while True:

companies = await get_active_companies()

for company in companies:

await schedule_company_check(company)

await asyncio.sleep(
MONITORING_INTERVAL_SECONDS
)
```

This is a simplified example. The production implementation should use a controlled asynchronous worker pool rather than checking every company sequentially.

The worker will:

- Run continuously.
- Use the same configured monitoring interval for all companies.
- Distribute checks to avoid sending requests simultaneously.
- Respect source rate limits.
- Retry temporary failures.
- Record monitoring status in PostgreSQL.
- Automatically recover after process restarts.

A persistent worker is not the same as requesting a page every millisecond. Career pages generally do not support that behavior, and excessive requests can result in rate limiting or blocking.

For v1, the monitoring interval should be configurable. A reasonable initial setting is 2–5 minutes, subject to each career page's permitted request frequency.

The system will remain continuously active, even while waiting for the next permitted check.

## 10. Recommended database tables

| Table | Purpose |
|---|---|
| `companies` | Company name, career URL, adapter and monitoring settings |
| `job_postings` | Current normalized job records |
| `job_snapshots` | Historical job descriptions and field changes |
| `job_events` | New jobs, updates, closures and repost events |
| `job_matches` | Resume score, matching skills and skill gaps |
| `notification_logs` | Telegram delivery status |
| `monitoring_runs` | Check start time, completion time and errors |
| `processing_events` | Reliable queue of jobs awaiting processing |

The database should preserve every discovered job, even if it fails the location filter or the 65% resume threshold.

## 11. Failure handling and recovery

AutoJobs must not silently stop monitoring.

The production system will include:

- HTTP timeouts
- Retry with exponential backoff
- Rate-limit handling
- Worker health checks
- Automatic container restart
- Database transaction handling
- Processing-event retries
- Telegram notification retries
- Monitoring error logs

If NVIDIA's career page changes its HTML structure, the NVIDIA adapter may fail while Google continues working.

That failure should appear in the dashboard, with the last successful check and the error details.

A broken company adapter must not stop the other company workers.

## 12. Telegram notification workflow

After a job is discovered and saved:

1. Apply the location filter.
2. Compare the job description with your resume.
3. Calculate the resume match score.
4. Save the matching result.
5. If the score is at least 65%, create a Telegram notification event.
6. Send the notification.
7. Record whether Telegram accepted the message.

The notification will include:

- Company and job title
- Location and work mode
- Resume match percentage
- Matching skills
- Missing or weak skills
- Experience requirements
- Direct application URL
- First-seen or repost date

The system should use a unique notification event key so retries do not create duplicate alerts.

## 13. Monitoring dashboard

The AutoJobs dashboard will show:

- Active companies
- Last successful monitoring check
- Current worker health
- Number of discovered jobs
- New jobs detected
- Jobs matching the resume
- Jobs below the 65% threshold
- Closed and reposted jobs
- Telegram notification history
- Career-page extraction errors

For each company, the dashboard should show the last successful check and the last error, if any.

## 14. Recommended source adapter interface

Each company will have its own adapter implementing a common interface.

```python
class CareerPageAdapter:

async def fetch_jobs(self):
raise NotImplementedError

async def extract_jobs(self, content):
raise NotImplementedError

def normalize_job(self, raw_job):
raise NotImplementedError

def get_source_job_id(self, raw_job):
raise NotImplementedError
```

The NVIDIA adapter and Google adapter will implement this interface independently.

This means adding a new company will usually require:

1. Creating its adapter.
2. Registering its source type.
3. Adding its career URL to PostgreSQL.
4. Enabling monitoring.

The central monitoring engine will remain the same.

## 15. AutoJobs v1 acceptance criteria

The monitoring system will be considered ready when:

- NVIDIA and Google career pages can be monitored continuously.
- Jobs are extracted and normalized correctly.
- Every discovered job is stored in PostgreSQL.
- Duplicate jobs do not create duplicate records.
- New jobs trigger processing events.
- Job description changes are recorded.
- Reposts preserve historical job records.
- Location filtering remains separate from resume matching.
- Jobs scoring at least 65% can trigger Telegram alerts.
- Failed monitoring checks are visible in the dashboard.
- One company failure does not stop other company workers.
- Workers recover after a restart without losing pending jobs.
- The system can be extended to 200+ companies through database-managed company records and source adapters.

## Final technical decision

AutoJobs will use **structured job extraction + PostgreSQL comparison + normalized fingerprints + HTML change detection**.

The HTML hash tells us whether a page changed. The job ID and normalized job data tell us whether a job was added, updated, duplicated, or reposted.

That distinction is what makes AutoJobs reliable enough to run continuously and scale beyond NVIDIA and Google.

Here's the proper documentation for AutoJobs v1. AutoJobs runs as a persistent 24/7 worker service, not a cron job. For each career page, the worker extracts structured job data, focusing on stable identifiers such as job ID, job URL, normalized title, location, and description. HTML hashes can help notice page changes, but they are not reliable as the primary trigger. Instead, AutoJobs compares normalized job IDs against what’s already stored in PostgreSQL. That’s the reliable how AutoJobs detects new jobs, but not as reliable reliable as extracting structured job data, IDs, comparing with what's already stored in PostgreSQL.
