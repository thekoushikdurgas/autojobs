For the thekoushikdurgas.in Job Referral Campaign Engine: source jobs posted within the previous 30 days, only include jobs with at least 65% resume-to-job match, run referral outreach in weekly batches through the user's existing connected Gmail accounts for a maximum 30-day campaign window, and stop the campaign automatically at expiry. Follow-ups should be tracked per recipient/thread, stop on reply, bounce, unsubscribe, suppression, or job closure, and must not repeatedly send the initial email to the same recipient. The user wants both manual approval and explicitly authorized automatic sending modes.

This changes the referral engine into a **30-Day Continuous Job Discovery & Automated Referral Outreach System**.

I recommend implementing it as a recurring workflow inside thekoushikdurgas.in. It will discover relevant jobs every week, match them against your resume, identify company employees, send personalized Gmail outreach and manage follow-ups automatically.

# 1. Final automation rules

**30-Day Referral Automation**
**Configuration finalized**

### 65%+

Minimum resume-job match

### 30 days

Maximum job age

### 7 days

Weekly campaign interval

### 30 days

Automatic campaign expiry

**Automation behavior**
- Discover jobs posted within the previous 30 days.
- Match jobs against your selected resume.
- Include jobs scoring at least 65%.
- Identify employees from your company/contact database.
- Generate personalized referral emails.
- Send through existing connected Gmail accounts.
- Run weekly.
- Automatically stop at the end of 30 days.

# 2. Weekly job discovery process

Every week, execute the following pipeline:

```
flowchart TD
A[Weekly Scheduler] --> B[Fetch Jobs from Database]
B --> C[Filter Jobs Posted Within 30 Days]
C --> D[Check Active Job Status]
D --> E[Resume Matching Engine]
E --> F{Match Score >= 65%?}
F -->|No| G[Exclude Job]
F -->|Yes| H[Find Existing Company]
H --> I[Find Supplied Employee Emails]
I --> J[Validate and Deduplicate Contacts]
J --> K[Generate Personalized Referral Emails]
K --> L[Campaign Safety Validation]
L --> M{Sending Authorization}
M -->|Manual| N[Approval Dashboard]
M -->|Automatic| O[Authorized Sending Queue]
N --> O
O --> P[Send Through Gmail]
P --> Q[Monitor Replies and Follow-ups]
Q --> R{30-Day Campaign Expired?}
R -->|No| A
R -->|Yes| S[Stop and Close Campaign]
```

# 3. Weekly sending schedule

Example campaign starting December 9, 2026:

### 30-day campaign timeline

- **Week 1 — December 9**
**Initial batch**
- Discover matching jobs.
- Identify employees.
- Generate referral requests.
- Send first approved batch.

- **Week 2 — December 16**
- Discover newly qualifying jobs.
- Recheck job availability.
- Send to eligible new contacts.
- Prepare first follow-ups for eligible nonresponders.

- **Week 3 — December 23**
- Discover newly qualifying jobs.
- Update job matching.
- Send new eligible outreach.
- Prepare second follow-ups where appropriate.

- **Week 4 — December 30**
- Final weekly discovery.
- Process outstanding replies.
- Send eligible final campaign messages.
- Stop scheduling new outreach at expiry.

- **January 8, 2027 — Expiry**
**Automatically stopped**
- Stop campaign workers.
- Cancel future scheduled sends.
- Close the campaign.
- Preserve historical emails and referral records.

*Illustrative dates assuming a December 9 start and a 30-day campaign window.*

# 4. Follow-up automation

I recommend a recipient-level follow-up engine.

| Timing | Action |
|---|---|
| Day 0 | Initial referral email |
| Day 7 | First follow-up if no reply |
| Day 14 | Second follow-up if no reply |
| Day 21 | Optional final follow-up |
| Day 30 | Stop campaign |

The follow-up system must not send a new initial email to the same employee every week.

**Automatic stop conditions:**

- Employee replies.
- Email bounces.
- Employee unsubscribes or requests no further contact.
- Job closes or becomes unavailable.
- Contact is suppressed.
- Campaign expires.
- User pauses or cancels the campaign.

If a recipient replies, the AI should classify the response and cancel outstanding follow-ups for that conversation.

# 5. Job matching rules

The matching engine should use a consistent scoring methodology.

| Matching factor | Weight |
|---|---:|
| Technical skills | 35% |
| Experience | 25% |
| Job responsibilities | 20% |
| Location | 10% |
| Education and qualifications | 10% |
| **Total** | **100%** |

**Job eligibility examples**
| Job | Match | Decision |
|---|---:|---|
| Backend Engineer | 92% | **Include** |
| Software Engineer II | 85% | **Include** |
| Python Developer | 73% | **Include** |
| Frontend Developer | 64% | **Exclude** |
| Data Scientist | 52% | **Exclude** |

The score must be based on actual resume evidence and job requirements. Missing information should not be treated as a match. Store the score, evidence and model version so results can be audited.

# 6. Gmail campaign sending rules

Use your existing Gmail accounts.

Implement:

- Automatic sender-account selection from authorized accounts.
- Per-account quota management.
- Personalized messages for individual employees.
- Thread-aware follow-ups.
- Message-ID and Gmail Thread ID storage.
- Retry and duplicate-send protection.
- Bounce and reply detection.
- Campaign-level sending limits.
- Sending logs and error notifications.

For multiple Gmail accounts, use a deterministic sender assignment strategy and prevent one employee from receiving duplicate outreach from different accounts.

All automatic sending must be explicitly enabled for the campaign, with an authorized recipient scope and sending policy.

# 7. Database changes

Extend the existing campaign tables with:

| Field | Purpose |
|---|---|
| `started_at` | Campaign start |
| `expires_at` | Automatic expiry |
| `weekly_interval_days` | Default 7 |
| `max_job_age_days` | Default 30 |
| `minimum_match_score` | Default 65 |
| `last_discovery_at` | Last job discovery |
| `next_discovery_at` | Next weekly execution |
| `auto_stop_enabled` | Default true |
| `campaign_timezone` | Scheduling timezone |
| `followup_policy` | Recipient-level rules |
| `last_sending_run_at` | Last sending execution |

Add a `referral_campaign_job_matches` table containing:

- Campaign ID.
- Job ID.
- Resume ID.
- Match score.
- Match evidence.
- Job posting date.
- Match model version.
- Eligibility status.
- First discovered date.
- Last checked date.

Add a `referral_campaign_followup_instances` table to track every individual reminder, draft, approval and sending outcome.

# 8. AI agents to add

| Agent | Weekly responsibility |
|---|---|
| Job Discovery Agent | Fetch recent jobs |
| Resume Matching Agent | Apply 65% threshold |
| Company Intelligence Agent | Resolve company records |
| Employee Discovery Agent | Find supplied employee emails |
| Campaign Planner | Build weekly batches |
| Email Personalization Agent | Generate individual emails |
| Sending Controller | Send authorized messages |
| Reply Intelligence Agent | Detect responses |
| Follow-up Agent | Manage reminders |
| Campaign Lifecycle Agent | Stop campaign at expiry |

# 9. Implementation pseudocode

```
async def run_referral_campaign(campaign_id: str):
campaign = await get_campaign(campaign_id)

if campaign.status != "active":
return

now = utc_now()

if now >= campaign.expires_at:
await stop_campaign(campaign_id)
await cancel_pending_sends(campaign_id)
await cancel_future_followups(campaign_id)
return

jobs = await get_jobs(
posted_after=now - days(30),
active_only=True
)

for job in jobs:
match = await match_resume_to_job(
resume_id=campaign.resume_id,
job_id=job.id
)

if match.score < 65:
continue

if await is_job_already_processed(
campaign_id, job.id
):
continue

await save_job_match(campaign_id, job, match)

contacts = await get_supplied_company_employees(
company_id=job.company_id
)

for contact in contacts:
if await is_suppressed(contact.email):
continue

if await already_contacted_for_job(
campaign_id, job.id, contact.email
):
continue

draft = await generate_referral_email(
contact=contact,
job=job,
resume_id=campaign.resume_id
)

await validate_campaign_message(draft)

await process_campaign_send(
campaign=campaign,
contact=contact,
draft=draft
)

await process_due_followups(campaign_id)
await update_next_discovery(campaign_id)
```

The scheduler must also handle overlapping executions, worker restarts, timezone changes and delayed jobs. Use database locking or idempotent execution keys to ensure one weekly discovery run per campaign.

# 10. Final acceptance criteria

The feature is complete when:

- Only jobs from the last 30 days qualify.
- Only jobs scoring at least 65% qualify.
- New qualifying jobs are discovered weekly.
- Every supplied employee email is considered.
- Duplicate and suppressed recipients are excluded.
- Gmail sends are tracked individually.
- Follow-ups are associated with original threads.
- Replies cancel outstanding follow-ups.
- No campaign execution continues after 30-day expiry.
- Campaign history remains accessible after expiry.
- Manual and authorized automatic modes both work.

---

## Final product configuration

**Continuous Job Referral Automation**
**Specification updated**

### 65%+ matching

30-day job discovery window · 7-day execution interval · 30-day campaign expiry

---

Job discovery
**Weekly**

Job age
**Maximum 30 days**

Resume match
**Minimum 65%**

Email sending
**Gmail**

Employee selection
**All supplied employees**

Follow-ups
**Automated, conditional**

Campaign expiry
**Automatic at 30 days**

**One important distinction:** The 30-day job age is a rolling eligibility window, while the 30-day campaign expiry is a fixed deadline from campaign start. A campaign must not restart its expiry simply because new jobs are discovered.

This specification supersedes the previous manual-only follow-up setting. The campaign now has automated, conditional follow-ups, while preserving your ability to review and approve messages.
