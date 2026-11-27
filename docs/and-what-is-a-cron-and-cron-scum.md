Hmm. Your idea is correct. AutoJobs will run 24/7, but we don't compare the entire HTML every second. HTML hashing can detect noisy page changes, but it's not reliable for detecting new jobs because small things on the page change constantly. The better approach is to extract structured job data, like job IDs, titles, locations, and descriptions, then compare those against what's already in PostgreSQL. If a job ID is not found in the database, that's a new job. Save it first, then run the location filter, then the resume match, and finally, notify via Telegram if it qualifies. That way the system runs continuously without heavy load, and it's scalable from 2 companies to 200.

Your idea is correct. AutoJobs will run 24/7, continuously monitor NVIDIA and Google career pages, detect new jobs, save them to PostgreSQL, and trigger resume matching and Telegram notifications.

But **we do not need to continuously compare the entire HTML page every second.** That would be inefficient and unnecessary.

The important thing is to detect changes in job listings, not every change in the website's HTML.

## 1. How AutoJobs will monitor career pages

There are three possible approaches.

### Method 1: Compare the entire HTML

The worker downloads the career page and calculates a hash of the HTML.

For example:

```python
import hashlib

html_hash = hashlib.sha256(
html_content.encode()
).hexdigest()
```

On the next check, it calculates the hash again.

If the hash changes, the page has changed.

However, this method has a problem: HTML can change because of advertisements, timestamps, tracking scripts, or other unrelated content.

**So we should not use the entire HTML hash as our primary new-job detector.**

### Method 2: Extract job listings and compare job IDs

This is the recommended approach.

Instead of comparing the entire website, AutoJobs extracts the actual job listings.

Example:

NVIDIA career page — first check
Extracted job IDs

**NV-1001**
**NV-1002**
**NV-1003**

---

NVIDIA career page — next check
Extracted job IDs

**NV-1001**
**NV-1002**
**NV-1003**
**NV-1004 NEW**

AutoJobs detects NV-1004 and processes it.

The algorithm compares the newly extracted job IDs against the existing database.

If a job ID does not exist, it is a newly discovered job.

This is much more reliable than checking whether the entire HTML changed.

## 2. The complete AutoJobs monitoring flow

**AutoJobs Supervisor**
Runs continuously, 24 hours a day

**NVIDIA Worker**
Fetch career listings

**Google Worker**
Fetch career listings

**Extract and normalize jobs**
Job ID · Title · Location · URL · Description

**Compare with PostgreSQL**
New job? Existing job? Updated job?

**Save new job immediately**
Database transaction + processing event

**Location filter → Resume matching**
India + worldwide remote · Match ≥ 65%

**Telegram + Dashboard**
Notify qualifying jobs and record delivery

## 3. Does this require a huge system for two companies?

No. For NVIDIA and Google, this is a relatively small monitoring service.

The worker does not need to consume much CPU continuously. Most of the time, it waits for the next check or for a network response.

For example, if we check both companies every 2 minutes:

- 2 companies
- 30 checks per company per hour
- 60 total checks per hour
- 1,440 total checks per day

That is a manageable workload for a typical VPS, assuming the career pages permit that frequency.

The bigger engineering challenge is not the amount of processing. It is handling changes in career-page structure, network failures, duplicate listings, and reliable notifications.

## 4. How to make it genuinely continuous

I recommend this design for AutoJobs v1:

| Component | Behavior |
|---|---|
| Monitoring service | Runs 24/7 |
| NVIDIA worker | Checks continuously |
| Google worker | Checks continuously |
| Initial check interval | Configurable, for example 2 minutes |
| Job detection | Compare normalized job IDs |
| Database insertion | Immediately after discovery |
| Matching | Process newly saved jobs |
| Telegram | Send qualifying alerts |
| Failure handling | Retry with backoff |
| Worker recovery | Automatically restart |

A career page generally does not push a notification to your server when a new job appears. Unless the company provides a webhook or event stream, AutoJobs must periodically request the page.

So we can make the system continuously active, but we cannot guarantee that a job will be detected at the exact second it is published.

## 5. What happens when the website changes?

AutoJobs should have a fallback mechanism.

If the job extraction suddenly returns zero jobs, or the page structure changes unexpectedly:

1. Do not delete existing jobs.
2. Do not mark all jobs as closed.
3. Record the monitoring error.
4. Retry the request.
5. Notify the dashboard that the company adapter may need attention.

This prevents a website redesign from corrupting your database.

## My recommendation for AutoJobs v1

Use **API or structured JSON extraction wherever available**, then fall back to HTML parsing. Use Playwright only when the career page requires browser rendering.

The main algorithm should compare job IDs and normalized job data, not raw HTML.

This gives you a lightweight 24/7 system that can start with NVIDIA and Google and later expand to 200 companies without fundamentally changing the architecture.
