For **thekoushikdurgas.in**, we should add a complete **Email Account Integration & Follow-up Tracking System**.

The objective is to let users connect their Gmail accounts using an App Password, synchronize their emails automatically, send emails through SMTP, and intelligently identify incoming replies and follow-ups.

This should work as an integrated module of your existing Planner, AI Agent, Contact Management, and Job Application Management systems.

# 1. Gmail integration module

![Gmail logo official icon]()

**Gmail Account Connection**
IMAP + SMTP + App Password

**Proposed**

---

**Account connection flow**

- Enter Gmail address.

- Enter Gmail App Password.

- Validate IMAP connection.

- Validate SMTP connection.

- Discover Gmail folders and labels.

- Start initial email synchronization.

- Enable automatic daily synchronization and follow-up tracking.

Gmail App Passwords generally require 2-Step Verification. OAuth 2.0 should also be supported as the preferred alternative.

## 2. Email synchronization architecture

We need two independent services.

**A. Incoming email — IMAP**
**Receive**

- Read inbox emails.
- Read sent emails.
- Read archived emails.
- Read custom folders and labels.
- Detect new incoming messages.
- Synchronize attachments and metadata.

**B. Outgoing email — SMTP**
**Send**

- Send individual emails.
- Send replies in existing threads.
- Send scheduled follow-ups.
- Support HTML and plain-text emails.
- Support attachments.
- Track SMTP delivery errors.
- Synchronize sent messages into Gmail Sent Mail.

**C. Email Intelligence Engine**
- Match incoming replies to previously sent emails.
- Identify follow-up responses.
- Detect positive, negative and neutral replies.
- Update contact and application records.
- Notify users about important replies.

## 3. Daily email synchronization

Do not download the entire mailbox every day. Perform one initial historical synchronization, followed by incremental synchronization.

| Frequency | Operation |
|---|---|
| First connection | Initial historical sync |
| Every 5–15 minutes | Check for new messages |
| Daily | Reconciliation and folder sync |
| Weekly | Verify synchronization consistency |
| On demand | Manual full resync |

Recommended implementation:

- Use IMAP UID and UIDVALIDITY to track mailbox state.
- Store the last successfully synchronized UID for each folder.
- Handle deleted, moved and modified messages.
- Use IMAP IDLE where supported for near-real-time updates.
- Retry temporary network failures with exponential backoff.
- Prevent duplicate messages using account ID, folder and stable message identifiers.

**Important:** Daily synchronization alone is insufficient for follow-up tracking. A 5–15-minute incremental sync gives a much better experience.

# 4. Intelligent follow-up tracking

This is the most important feature.

Suppose a user sends an email to a company recruiter. Three days later, the recruiter replies. Your system should automatically identify that the message belongs to the original conversation.

**Example: Email conversation lifecycle**

- **Email sent**
December 9 · 10:30 AM
To: recruiter@company.com

Subject: Application for Software Engineer
**Sent**

- **Follow-up reminder created**
December 12
No response detected. Prepare a follow-up.
**Waiting for reply**

- **Incoming reply detected**
December 11 · 3:45 PM
Recruiter replies to the original email.
**Reply received**

- **AI analyzes the response**
- Identifies the original conversation.
- Extracts recruiter response.
- Classifies the reply.
- Updates the contact and job application.
**Matched**

- **Follow-up automatically updated**
Reminder cancelled because the recruiter replied.
**Completed**

### Reply matching algorithm

Do not rely only on email subject matching.

Use these signals in order:

| Signal | Purpose |
|---|---|
| Message-ID | Unique message identification |
| In-Reply-To | Direct parent message |
| References | Previous conversation messages |
| Gmail Thread ID | Gmail conversation grouping |
| Sender/recipient | Participant matching |
| Normalized subject | Additional matching signal |
| Contact ID | Link to existing contact |
| Application/Campaign ID | Link to business workflow |

Use a confidence-based matching engine when exact thread identifiers are unavailable. Ambiguous matches should be reviewed rather than automatically linked.

### AI reply classification

The AI engine should identify:

| Reply category | Example system action |
|---|---|
| Interested | Notify user |
| Interview invitation | Create Planner task |
| Information requested | Create response task |
| Rejection | Update application status |
| Not interested | Close follow-up |
| Out of office | Reschedule reminder |
| Referral offered | Create referral record |
| Generic acknowledgment | Keep conversation open |
| Unsubscribe | Update suppression status |
| Unknown | Request manual review |

The system should also extract:

- Person's name and designation.
- Company name.
- Phone number, if present.
- Interview date and time.
- Requested documents.
- Next action.
- Suggested response.
- Follow-up deadline.

AI suggestions should not automatically send replies without user authorization.

# 5. Email dashboard UI

I recommend a unified email workspace.

**Email Workspace**
**Connected**

### 1,248

Total emails synced

### 36

Incoming replies

### 12

Pending follow-ups

### 8

Action required

**Email navigation**

Inbox

Sent

Archived

Replies

Follow-ups

Contacts

All conversations

Email settings

---

**Conversation preview**

**Software Engineer Application**
**Replied**

Recruiter · company.com
Thank you for your application. We would like to schedule an interview.
AI: Interview invitation detected

*Illustrative dashboard layout, not live mailbox data.*

# 6. Database architecture

Use PostgreSQL for relational data and S3 for attachment storage. Keep email bodies and metadata structured so they can be searched and processed independently.

Recommended tables:

| Table | Responsibility |
|---|---|
| `email_accounts` | Connected Gmail accounts |
| `email_credentials` | Encrypted credential references |
| `email_folders` | Gmail folders and labels |
| `email_sync_states` | Last UID and sync checkpoint |
| `email_messages` | Email metadata and body |
| `email_attachments` | Attachment metadata and S3 references |
| `email_threads` | Conversation grouping |
| `email_participants` | From, To, CC and BCC |
| `email_replies` | Detected incoming responses |
| `email_followups` | Follow-up schedules |
| `email_events` | Sent, received, failed, bounced events |
| `email_ai_analysis` | Classification and extraction results |
| `email_contacts` | Contact mapping |
| `email_delivery_logs` | SMTP attempts and errors |

### Important relationships

```
erDiagram
USERS ||--o{ EMAIL_ACCOUNTS : owns
EMAIL_ACCOUNTS ||--o{ EMAIL_FOLDERS : contains
EMAIL_ACCOUNTS ||--o{ EMAIL_MESSAGES : syncs
EMAIL_FOLDERS ||--o{ EMAIL_MESSAGES : stores
EMAIL_THREADS ||--o{ EMAIL_MESSAGES : groups
EMAIL_MESSAGES ||--o{ EMAIL_ATTACHMENTS : contains
EMAIL_THREADS ||--o{ EMAIL_FOLLOWUPS : tracks
EMAIL_THREADS ||--o{ EMAIL_REPLIES : receives
EMAIL_MESSAGES ||--o{ EMAIL_AI_ANALYSIS : analyzes
EMAIL_CONTACTS ||--o{ EMAIL_PARTICIPANTS : participates
EMAIL_MESSAGES ||--o{ EMAIL_PARTICIPANTS : involves
EMAIL_ACCOUNTS ||--o{ EMAIL_SYNC_STATES : tracks
```

Also add optional foreign-key associations with your existing:

- Job applications.
- Companies.
- Recruiters.
- Referral contacts.
- Email campaigns.
- Planner tasks.
- Team workspaces.

This makes the email system useful across the entire platform instead of creating an isolated mailbox.

# 7. Technical architecture

```
flowchart TD
A[Next.js Email Workspace] --> B[Python FastAPI]
B --> C[Email Account Service]
C --> D[Credential Vault]
C --> E[IMAP Sync Workers]
C --> F[SMTP Sending Service]
E --> G[PostgreSQL]
F --> G
E --> H[Message Processing Queue]
H --> I[Thread Matching Engine]
I --> J[AI Classification Engine]
J --> G
J --> K[Follow-up Scheduler]
K --> L[Planner Notifications]
G --> M[S3 Attachment Storage]
F --> N[Gmail SMTP]
E --> O[Gmail IMAP]
```

### Recommended technology

| Component | Technology |
|---|---|
| Frontend | Next.js + TypeScript |
| Backend | Python + FastAPI |
| Email receiving | IMAP / IMAP IDLE |
| Email sending | SMTP |
| Queue | Redis + Celery |
| Scheduler | Celery Beat |
| Database | PostgreSQL |
| Attachment storage | AWS S3 |
| AI classification | Existing AI provider routing |
| Monitoring | Structured logs + metrics |
| Deployment | AWS Lambda for API, separate worker runtime where persistent IMAP connections are needed |

**Infrastructure consideration:** Do not run persistent IMAP IDLE connections inside short-lived Lambda functions. Use scheduled workers or a persistent worker service for mailbox synchronization.

# 8. Gmail configuration and security

For Gmail App Password authentication, use:

| Setting | Value |
|---|---|
| IMAP host | `imap.gmail.com` |
| IMAP port | `993` |
| IMAP security | SSL/TLS |
| SMTP host | `smtp.gmail.com` |
| SMTP port | `465` SSL or `587` STARTTLS |
| Authentication | Gmail address + App Password |

Important implementation details:

1. Require Gmail 2-Step Verification.
2. Never save App Passwords as plain text.
3. Encrypt credentials using AWS KMS or an equivalent secrets-management system.
4. Never expose credentials through frontend APIs or logs.
5. Support account disconnection and credential revocation.
6. Implement rate limits and retry policies.
7. Restrict attachment downloads and scan files before processing.
8. Apply workspace-level permissions to mailbox data.

**Important SMTP detail:** Sending through SMTP does not automatically guarantee that a message appears in Gmail's Sent folder. After successful transmission, append the message to Gmail's `[Gmail]/Sent Mail` folder through IMAP, and reconcile it during subsequent synchronization. Use Message-ID-based deduplication.

For production, implement both authentication methods:

- Gmail App Password: requested user experience.
- Gmail OAuth 2.0: preferred long-term integration, with revocable access and granular permissions.

# 9. Automation rules

These should be configurable per email account and workspace.

| Event | Automated action |
|---|---|
| New incoming email | Sync and classify |
| Reply to sent email | Match original thread |
| Reply received | Cancel pending follow-up |
| No reply after 3 days | Create reminder |
| No reply after 7 days | Suggest second follow-up |
| Interview invitation | Create Planner task |
| Rejection received | Update application |
| Out-of-office reply | Adjust reminder |
| SMTP failure | Retry and notify |
| Account authentication failure | Pause synchronization and alert |
| Attachment received | Store securely and extract metadata |

Follow-up intervals should be user-configurable. Do not automatically send repeated messages without explicit campaign or user authorization.

# 10. Implementation roadmap

I recommend implementing this in eight independently tested modules.

,{name:"IMAP synchronization",desc:"Historical sync, incremental sync, folders and labels."},{name:"SMTP sending",desc:"Compose, reply, attachments, Sent folder synchronization."},{name:"Thread matching",desc:"Message-ID, References, Gmail Thread ID and deduplication."},{name:"AI email intelligence",desc:"Classify replies, extract information and identify actions."},{name:"Follow-up engine",desc:"Reminders, cancellation, rescheduling and notifications."},{name:"Planner and CRM integration",desc:"Connect emails to companies, contacts and applications."},{name:"Security and QA",desc:"Credential protection, permissions, retries and recovery tests."}]}

**Development checklist**
/ completed

## 11. Critical testing scenarios

Before production release, test:

- Gmail with 10,000+ historical messages.
- Multiple connected Gmail accounts.
- Duplicate synchronization prevention.
- Email moved between folders.
- Deleted messages.
- Gmail App Password revoked.
- SMTP authentication failures.
- SMTP success but IMAP Sent append failure.
- Incoming reply with changed subject.
- Multiple replies in one conversation.
- Out-of-office messages.
- Attachments and large emails.
- Worker restart during synchronization.
- Database recovery and synchronization checkpoint recovery.
- Two users accessing different mailboxes in the same workspace.

# 12. Final product decision

I recommend naming this module:

**Durgesh Mail Intelligence**

It should be a shared platform service, not a feature limited to the Planner.

**Final architecture scope**

Email integration
**IMAP + SMTP + OAuth**

---

Synchronization
**Incremental + daily reconciliation**

---

Intelligence
**AI + thread matching**

---

Follow-ups
**Automated reminders**

---

Storage
**PostgreSQL + S3**

---

Integration
**Planner + CRM + Job Tracker**

**One important product decision before implementation:**

Should the system synchronize only Gmail, or should we build a universal mailbox engine that supports Gmail, Outlook, Yahoo and custom SMTP/IMAP accounts from the beginning?

My recommendation is **universal mailbox architecture with Gmail as the first fully implemented provider**. This avoids redesigning your email infrastructure when you add other providers.
