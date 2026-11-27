Got it, I’m mapping that out cleanly. We'll make PostgreSQL the source of truth. Every company and every discovered job gets stored before filtering, even if it fails the location filter or match score. Next question: how frequently should AutoJobs check career pages? Every 15 minutes, or faster, like every 5 minutes?

## AutoJobs — Database-first architecture

**Decision confirmed**

AutoJobs will use **PostgreSQL as its central database and source of truth**.

You will manage the companies and jobs through the database. The monitoring algorithm will read company records, check their career pages, save all discovered jobs, and then perform filtering and resume matching.

The database will not store only matching jobs. **Every discovered job will be saved**, including jobs that fail your location filter or have a match score below 65%.

This is important because you may change your preferences later and want to reconsider previously discovered jobs.

## 1. Database structure

**companies**
Company name · Career URL · Source type · Monitoring status

**job_postings**
Job ID · Title · Description · Location · URL · First seen

**job_matches**
Resume score · Skills · Match explanation

**notification_logs**
Telegram status · Sent time · Errors

Additional tables will include:

| Table | Purpose |
|---|---|
| `job_snapshots` | Track changes in job descriptions |
| `resume_profiles` | Store resume information and versions |
| `user_preferences` | Location and matching settings |
| `monitoring_runs` | Track each career-page check |
| `job_status_history` | Track open, closed, or reposted jobs |

## 2. Database processing flow

1. Read active companies from PostgreSQL.
2. Monitor each company's career page.
3. Save every discovered job in `job_postings`.
4. Detect whether the job is new, existing, changed, or reposted.
5. Apply the location filter.
6. Calculate the resume match score.
7. Save the filtering and matching results.
8. Send qualifying jobs to Telegram.
9. Record the notification outcome.

This design supports 200+ companies without creating a separate codebase for every company.

## Question 3 — How frequently should AutoJobs check career pages?

For the first version, I recommend checking each company every 15 minutes, with configurable intervals per company.

For example, NVIDIA could be checked every 15 minutes and Google every 15 minutes. The system would distribute checks across the interval rather than sending all requests simultaneously.

Would you prefer **15-minute monitoring**, or should AutoJobs check more frequently, such as every 5 minutes?
