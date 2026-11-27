Right, I'll align the 24/7 part with database polling and the notification logic.

Your requirement is clear: **AutoJobs must run continuously, 24 hours a day, 7 days a week, and process new jobs as soon as they are discovered.**

We will not design it as a simple script that runs once every five or fifteen minutes and then stops.

Instead, AutoJobs will have a persistent monitoring service running on your server.

One technical distinction matters: a career page does not automatically notify our server when a job is published unless the source provides a webhook, event stream, or similar mechanism. For career pages without that capability, AutoJobs must repeatedly check for changes. We can make those checks continuous and frequent, but cannot guarantee zero delay between publication and discovery.

## 1. Continuous monitoring architecture

**24/7 Monitoring Supervisor**
Keeps workers alive · Restarts failed workers

**NVIDIA Worker**
Continuously monitors career page

**Google Worker**
Continuously monitors career page

**Job Discovery Event**
New job detected → immediately save to PostgreSQL

**Job Processing Pipeline**
Location filter → Resume matching → Score → Notification

**Telegram Notification**
Send qualifying job alerts

## 2. How we will make it reliable

The system should include:

- **Persistent workers:** run continuously as Docker services.
- **Automatic recovery:** restart workers if they crash.
- **Immediate database insertion:** save discovered jobs before matching.
- **Reliable processing queue:** ensure jobs are not lost if matching temporarily fails.
- **Retry mechanism:** retry failed career-page requests with exponential backoff.
- **Duplicate prevention:** unique company and job identifiers.
- **Health monitoring:** track worker status, last successful check, and errors.
- **Graceful shutdown:** finish or safely requeue pending work during server restarts.

For 200 companies, we will use independent workers or a controlled worker pool, so one slow career page does not block the others.

## 3. Final processing order

The confirmed processing sequence is:

1. Detect a new job.
2. Save the complete job record in PostgreSQL.
3. Create a processing event.
4. Apply location filtering.
5. Calculate the resume match score.
6. Save the matching result.
7. Send a Telegram alert if the score is at least 65%.
8. Record notification delivery status.

If the job fails the location filter or score threshold, it remains stored in the database.

## 4. Additional features I recommend

For a production-ready AutoJobs system, I recommend adding:

- Job repost detection.
- Job description change tracking.
- Closed-job detection.
- Telegram alerts for important job changes.
- Monitoring dashboard showing all companies and worker health.
- Configurable company-specific monitoring intervals.
- A notification retry system to handle Telegram API failures.

These features will make AutoJobs more reliable than a basic career-page scraper.

### Question 4 — What should happen when a company reposts a job?

Suppose NVIDIA publishes a Backend Engineer job today, then closes it, and publishes the same position again next month.

Should AutoJobs:

**A.** Treat it as an existing job and never notify you again.

**B.** Treat it as a new opportunity and notify you again if it is reposted.

**C.** Store the complete job history and notify you only when the repost is detected as a genuinely new posting.

I recommend **C**, because the system should preserve the history while avoiding unnecessary duplicate notifications.

Clear. AutoJobs will run continuously 24/7 as a persistent service on your server, not as a one-off script. We'll poll career pages reliably, save each new job into PostgreSQL immediately, then run location filtering, match scoring, and Telegram alerts in sequence. Recommended reliability features: persistent workers, automatic recovery, duplicate prevention, and a simple health dashboard. One more question: if NVIDIA reposts the same role next month, should AutoJobs notify you again, or treat it as a repost history and not notify?
