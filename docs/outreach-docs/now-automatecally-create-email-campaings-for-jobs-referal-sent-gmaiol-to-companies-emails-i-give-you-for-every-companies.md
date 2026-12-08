For **thekoushikdurgas.in**, we should build an **AI-Powered Job Referral Campaign Engine** integrated with Durgesh Mail Intelligence, Company Intelligence and your Job Tracker.

The system will let you provide a company and its employee email addresses, select relevant vacancies, and automatically prepare personalized referral outreach campaigns through your connected Gmail accounts.

The objective is to manage the complete referral process: identify suitable employees, prepare personalized emails, send approved campaigns, monitor replies, and track referral outcomes.

# 1. Complete referral campaign workflow

```
flowchart TD
A[User Adds Companies] --> B[Add Employee Email Addresses]
B --> C[Verify Email and Company Domain]
C --> D[Import Company Jobs]
D --> E[Match Jobs With User Resume]
E --> F[Identify Suitable Employees]
F --> G[Generate Personalized Emails]
G --> H[Campaign Review and Approval]
H --> I[Send Through Connected Gmail]
I --> J[Track Delivery and Replies]
J --> K[AI Classifies Responses]
K --> L[Update Referral Status]
L --> M[Create Follow-up Tasks]
```

# 2. Campaign creation

Users should be able to create campaigns using three sources:

- **Company-based:** Select companies and their employee contacts.
- **Job-based:** Select specific vacancies and find relevant employee contacts.
- **Contact-based:** Select manually imported employee email addresses.

Example:

**Create job referral campaign**

Campaign name
<input defaultValue="December 2026 — Software Engineer Referrals"/>

Campaign type

Target job title
<input defaultValue="Software Engineer II"/>

Location
<input defaultValue="Bengaluru, India"/>

Target companies
<input placeholder="Search or select companies"/>

Connected sending account
<select block options={[{label:"Select Gmail account",value:"none"},{label:"Primary Gmail account",value:"primary"}]} defaultValue="none"/>

Illustrative campaign form; it does not send emails.

# 3. Employee selection and job matching

Before sending, the AI should rank employee contacts by relevance.

For example:

| Employee | Department | Referral relevance |
|---|---|---|
| Software Engineer | Engineering | High |
| Engineering Manager | Engineering | High |
| Technical Recruiter | HR | High |
| Finance Associate | Finance | Low |
| Marketing Executive | Marketing | Low |

Ranking should consider:

- Employee's department and job function.
- Connection to the target vacancy.
- Seniority and potential referral capability.
- Existing email conversation.
- Previously contacted status.
- Whether the contact has offered referrals previously.

Do not send to every employee at a company. Prioritize a small number of relevant contacts and avoid repeatedly contacting the same people.

# 4. AI-generated personalized emails

Generate a different message for each employee.

**Campaign email preview**

**Referral request**
**Draft generated**

To: employee@company.com
**Subject:** Seeking your guidance on the Software Engineer II opportunity

Hi Rahul,

I came across the Software Engineer II opportunity at your company and noticed your experience in the engineering team.

I am interested in applying for this position and would appreciate your guidance on the role and hiring process.

If you feel my experience is relevant, would you be comfortable referring me?

I would be happy to share my updated resume and the job details.

Thank you for your time.

Best regards,

Koushik

---

Personalized using contact and job information
**Requires approval**

The AI should personalize based on verified information only. It must not invent a personal connection, employee experience, mutual contacts or prior conversations.

### Email template families

| Template | Purpose |
|---|---|
| Referral request | Ask for a job referral |
| Employee networking | Establish professional contact |
| Recruiter outreach | Contact hiring teams |
| Job inquiry | Ask about a specific vacancy |
| Follow-up 1 | Politely follow up |
| Follow-up 2 | Final follow-up |
| Thank you | Acknowledge a response |
| Referral confirmation | Record a referral received |

# 5. Automated campaign sequence

I recommend a controlled sequence rather than repeatedly sending emails.

**Referral campaign sequence**

- **Day 0 — Initial referral email**
Personalized referral request.
**Send after approval**

- **Day 3 — First follow-up**
Only if no reply, bounce or unsubscribe is detected.
**Conditional**

- **Day 7 — Final follow-up**
A short, respectful reminder.
**Conditional**

- **After reply**
Stop all pending follow-ups and let the AI classify the response.
**Automatic stop**

Additional stop conditions:

- Employee asks not to be contacted.
- Email bounces.
- Recipient unsubscribes.
- Job vacancy closes.
- Application is rejected or withdrawn.
- Contact is manually suppressed.
- Campaign is paused by the user.

# 6. Gmail sending infrastructure

Use the connected Gmail account as the sending identity.

Recommended sending process:

1. Validate the sender account.
2. Check the recipient's address and company association.
3. Check suppression and duplicate-contact records.
4. Generate the personalized message.
5. Apply campaign approval rules.
6. Send through Gmail API or SMTP.
7. Store the Message-ID and Gmail Thread ID.
8. Synchronize the sent message through IMAP.
9. Watch for replies and update campaign state.

For production, prefer Gmail OAuth 2.0 and the Gmail API where possible. App Password SMTP can remain a supported connection method.

**Important:** Gmail SMTP acceptance is not proof of inbox delivery. Track sending acceptance, bounces when available, and actual replies separately. Do not treat email opens as reliable evidence of engagement.

# 7. Campaign dashboard

**Referral Campaign Manager**
**Proposed UI**

### —

Emails sent

### —

Replies received

### —

Referrals received

### —

Pending follow-ups

**Campaign status**

Draft
Draft messages

Approved
Ready to send

Sending
Currently processing

Sent
Accepted by sending provider

Replied
Responses received

Referral received
Referral confirmed

Closed
Completed campaigns

*Live metrics will be populated from campaign records.*

# 8. Database architecture

Add these tables to your existing PostgreSQL database.

| Table | Purpose |
|---|---|
| `referral_campaigns` | Campaign configuration |
| `campaign_companies` | Selected companies |
| `campaign_jobs` | Selected vacancies |
| `campaign_contacts` | Target employees |
| `campaign_templates` | Email templates |
| `campaign_messages` | Personalized email drafts |
| `campaign_sequences` | Follow-up sequences |
| `campaign_events` | Sent, bounced, replied events |
| `campaign_suppressions` | Unsubscribe and do-not-contact |
| `campaign_approvals` | User approval history |
| `referral_records` | Confirmed referral details |
| `campaign_analytics` | Campaign performance |

Each campaign message must retain its company ID, job ID, contact ID, Gmail account ID and email thread ID.

# 9. AI agents required

Integrate these capabilities into your existing AI agent pack.

| Agent | Responsibility |
|---|---|
| Campaign Planner | Create campaign plans |
| Company Research Agent | Understand company and domain |
| Job Matching Agent | Match vacancies |
| Employee Ranking Agent | Select relevant employees |
| Email Personalization Agent | Write individualized emails |
| Resume Matching Agent | Compare resume against job |
| Email Validation Agent | Check addresses and duplicates |
| Campaign Safety Agent | Check suppression, frequency and permissions |
| Email Sending Agent | Send approved emails |
| Reply Intelligence Agent | Classify responses |
| Referral Tracking Agent | Track referral outcomes |
| Follow-up Agent | Schedule and cancel reminders |
| Analytics Agent | Report campaign performance |

# 10. Technical implementation

Recommended backend structure:

```text
backend/
└── modules/
└── referral_campaigns/
├── api/
│ ├── campaigns.py
│ ├── contacts.py
│ ├── templates.py
│ ├── approvals.py
│ ├── sending.py
│ ├── replies.py
│ └── analytics.py
├── services/
│ ├── campaign_planner.py
│ ├── employee_ranker.py
│ ├── job_matcher.py
│ ├── email_personalizer.py
│ ├── gmail_sender.py
│ ├── thread_matcher.py
│ └── followup_scheduler.py
├── workers/
│ ├── campaign_worker.py
│ ├── email_worker.py
│ └── reply_worker.py
├── models/
├── schemas/
├── repositories/
└── tests/
```

Use your existing FastAPI backend, PostgreSQL, Redis/Celery workers and Gmail integration. Avoid creating a separate database for campaigns.

# 11. Security and campaign safeguards

Since this system sends emails on your behalf, implement:

- Explicit authorization before sending.
- Reviewable drafts and campaign previews.
- Per-account sending limits respecting Gmail quotas.
- Duplicate recipient prevention.
- Contact frequency limits.
- Unsubscribe and suppression management.
- No unsolicited deceptive or misleading messages.
- Audit logs for every send and approval.
- Immediate campaign pause and cancellation.
- No automatic sending to newly discovered contacts without authorization.

For initial rollout, I recommend approval-required sending. Once the workflow is reliable, allow the user to explicitly authorize automatic sending for selected campaigns and predefined rules. Also comply with applicable email and privacy requirements.

# 12. Final integrated architecture

**TheKoushikDurgas.in — Job Referral Intelligence**

**Company Database + Employee Contacts + Job Database**

**AI Campaign Planner**
Company selection · Job matching · Employee ranking

**Personalized Email Generation**
Templates · Resume · Job details · Contact context

**Approval & Campaign Execution**
Gmail OAuth / SMTP · Queue · Sending logs

**Reply & Referral Intelligence**
IMAP · Thread matching · AI classification

**CRM**

**Job Tracker**

**Planner**

## 13. Three decisions to finalize before implementation

**1. How should emails be sent?**

---

**2. How many employees should be contacted per company?**

---

**3. Follow-up schedule**

---

**Additional implementation instructions**
<textarea rows={2}/>

My recommendation is to make this a core module of your existing platform, sharing the same company, employee, job, resume, Gmail, CRM and Planner records. This prevents duplicate data and makes every referral campaign traceable from the original vacancy to the final referral outcome.
