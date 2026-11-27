Nice. So, you want a codebase that keeps checking career pages like NVIDIA and Google and notifies you when new jobs appear, outside of ChatGPT, got it. Let’s shape that into something clean.

Let's start building your AutoJobs project today. The goal: a standalone codebase, running on your server, not inside ChatGPT, here in your auto server environment. We'll monitor NVIDIA and Google first. Store jobs in PostgreSQL, prevent duplicates, and send instant notifications— Telegram, email, or both. Which one do you prefer to start with?

Let's start building your **AutoJobs project** today.

Based on our previous discussion, the goal is to build an automated job discovery system that continuously monitors company career pages and sends notifications whenever new job opportunities appear.

This will be a standalone codebase running on your own server, not a ChatGPT scheduler.

## 1. Project objective

Project: AutoJobs — Automated Career Intelligence Platform

The system should:

- Monitor company career pages automatically, 24/7.
- Detect newly published jobs.
- Track changes to existing job postings.
- Store all discovered jobs in a database.
- Avoid duplicate job notifications.
- Send notifications immediately when a new job is detected.
- Eventually support 200+ companies.

For the first version, we will monitor:

![NVIDIA company logo green black]()

**NVIDIA**
Company career page monitoring

![Google company logo official]()

**Google**
Company career page monitoring

## 2. System architecture

**Company Career Pages**
NVIDIA · Google · Later 200+ companies

**Company Source Adapters**
API / JSON / HTML / Playwright

**Job Normalization & Validation**
Standardize title, location, ID, URL and dates

**New Job Detection**
Compare job IDs against PostgreSQL

**Database**
Jobs and history

**Notifications**
Telegram / Email

## 3. Recommended technology stack

| Component | Technology |
|---|---|
| Main language | Python |
| Career page extraction | HTTPX, BeautifulSoup, Playwright |
| Backend API | FastAPI |
| Database | PostgreSQL |
| Database migrations | Alembic |
| Background worker | Python worker |
| Scheduling | APScheduler or dedicated polling loop |
| Deployment | Docker Compose |
| Server | Your Ubuntu VPS |
| Notifications | Telegram Bot API + Email |

The worker will run independently from the API. If the API restarts, job monitoring can continue.

## 4. Initial project structure

```text
autojobs/
├── apps/
│ ├── api/
│ │ ├── main.py
│ │ └── routes/
│ └── worker/
│ ├── main.py
│ └── scheduler.py
├── sources/
│ ├── base.py
│ ├── nvidia.py
│ └── google.py
├── core/
│ ├── config.py
│ ├── logging.py
│ └── job_normalizer.py
├── services/
│ ├── job_discovery.py
│ ├── job_deduplication.py
│ └── notification_service.py
├── database/
│ ├── models.py
│ ├── session.py
│ └── migrations/
├── notifications/
│ ├── telegram.py
│ └── email.py
├── tests/
├── docker-compose.yml
├── Dockerfile
├── .env.example
└── README.md
```

## 5. How the new-job trigger works

1. The worker checks NVIDIA's career page.
2. It extracts the available job postings.
3. Each job is normalized into a common format.
4. The worker checks whether the job already exists in PostgreSQL.
5. If the job is new, it stores the job and creates a notification event.
6. The notification service sends the job details to you.
7. The same process runs for Google and every future company.

We will use a unique key such as `company + job_id` to prevent duplicate notifications.

For the first MVP, we can poll every 5–15 minutes, depending on the source's permitted access frequency. Later, sources that support webhooks or reliable feeds can use event-driven detection.

**The first milestone:** NVIDIA and Google monitoring, persistent job storage, duplicate prevention, and instant notification after a successful detection.

One important decision before I generate the complete initial codebase: **Should AutoJobs send new-job notifications to Telegram, Email, or both?**
