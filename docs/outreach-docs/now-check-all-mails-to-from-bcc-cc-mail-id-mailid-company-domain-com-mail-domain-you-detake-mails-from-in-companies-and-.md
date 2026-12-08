We should extend **Durgesh Mail Intelligence** with a dedicated **Company & Job Intelligence Extraction Engine**.

The system should inspect every synchronized email and extract all available email addresses from:

- **FROM** — sender email address.
- **TO** — primary recipients.
- **CC** — carbon-copy recipients.
- **BCC** — blind-carbon-copy recipients, when available.
- **REPLY-TO** — actual reply destination.
- **Return-Path** — delivery and bounce information.
- **Message headers** — sender, recipient and threading metadata.

The objective is to discover companies from email domains, identify recruiters and employees, and connect conversations to the correct companies and job vacancies in your existing database.

# 1. Complete email intelligence extraction

For every email, store structured information rather than only the sender and recipient.

**Example incoming email**
Illustrative data
**From:** Rahul Sharma — `rahul@google.com`

**To:** `koushik@gmail.com`

**CC:** `hiring@google.com`, `manager@google.com`

**BCC:** Not visible

**Reply-To:** `recruitment@google.com`

**Subject:** Software Engineer II — Interview Invitation

---

**Extracted intelligence**
| Field | Extracted value |
|---|---|
| Company | Google |
| Company domain | google.com |
| Sender | Rahul Sharma |
| Sender designation | Recruiter (if verified) |
| Company contacts | 3 |
| Job title | Software Engineer II |
| Email purpose | Interview invitation |
| Application status | Interview |

**Important BCC limitation:** BCC recipients are not necessarily available in received email headers. For outgoing emails, capture BCC recipients from your application's sending request and SMTP envelope before sending. Never assume that missing BCC data means there were no BCC recipients.

# 2. Company domain discovery engine

The system must discover company domains from every email address and associate them with your existing company records.

Example:

| Email address | Extracted domain | Company |
|---|---|---|
| `hr@google.com` | google.com | Google |
| `recruiter@microsoft.com` | microsoft.com | Microsoft |
| `jobs@amazon.jobs` | amazon.jobs | Amazon |
| `talent@flipkart.com` | flipkart.com | Flipkart |
| `careers@tcs.com` | tcs.com | TCS |
| `person@gmail.com` | gmail.com | Personal email; no automatic company mapping |

### Domain discovery rules

1. Extract domains from every available address.
2. Normalize lowercase domains and internationalized domain names.
3. Separate corporate domains from public email providers.
4. Resolve domains against your existing companies database.
5. Identify company aliases and subsidiary domains.
6. Detect unknown corporate domains.
7. Create candidate company records for review.
8. Maintain domain-to-company mapping history.

Do not assume that every domain represents a unique company. A company can own multiple domains, and a subsidiary may have its own domain.

# 3. Company domain verification and matching

Build a dedicated `company_domains` registry.

| Field | Description |
|---|---|
| `company_id` | Existing company ID |
| `domain` | google.com |
| `domain_type` | Primary, subsidiary, regional, brand |
| `verification_status` | Verified, inferred, pending |
| `source` | Email, company website, manual |
| `first_seen_at` | First discovery |
| `last_seen_at` | Latest email activity |
| `confidence_score` | Matching confidence |
| `is_active` | Domain currently active |

### Domain matching hierarchy

```
flowchart TD
A[Extract Email Address] --> B[Normalize Address and Domain]
B --> C{Public Email Provider?}
C -->|Yes| D[Personal or Generic Mailbox]
C -->|No| E[Search Company Domain Registry]
E --> F{Exact Domain Match?}
F -->|Yes| G[Link Existing Company]
F -->|No| H[Check Domain Aliases]
H --> I{Known Alias?}
I -->|Yes| G
I -->|No| J[Discover Company Candidate]
J --> K[Verify Company Identity]
K --> L[Save Pending Domain Mapping]
G --> M[Link Contacts and Jobs]
L --> N[Manual or AI Review]
N --> M
```

Use a combination of exact domain matching, known aliases, company website verification and controlled AI-assisted entity resolution.

**Never automatically merge two companies simply because their email domains look similar.**

# 4. Discover people and company employees

Every email address should become a potential contact record.

For example, if you receive emails from:

- `rahul@google.com`
- `priya@google.com`
- `hiring@google.com`
- `engineering@google.com`

The system should identify four email identities and associate them with Google where the domain is verified.

Contact intelligence should include:

| Field | Description |
|---|---|
| Name | Extracted from sender display name |
| Email | Complete email address |
| Company | Matched company |
| Domain | Corporate domain |
| Designation | AI-extracted, if supported |
| Department | HR, Engineering, Recruitment, etc. |
| LinkedIn URL | Only when reliably matched |
| First interaction | First email date |
| Last interaction | Most recent email date |
| Relationship | Recruiter, employee, hiring manager, referral |
| Source | Email and message references |

Do not classify someone as an employee or recruiter solely from their email domain. Keep the relationship as unverified until there is supporting evidence.

# 5. Connect emails to company jobs

This is particularly important for your Job Scraper and Job Application Tracker.

The engine should identify job-related emails and match them to jobs already present in your database.

**Example: Company and job association**

**Google**
**Company matched**

google.com · Company ID: existing database record

---

**Detected job**

### Software Engineer II

**Engineering**
**Bengaluru**
**Full-time**

Source: Incoming interview invitation

---

**Associated records**
| Entity | Association |
|---|---|
| Company | Google |
| Job | Software Engineer II |
| Contact | Rahul Sharma |
| Email thread | Interview invitation |
| Application | Existing application, if matched |
| Planner | Interview preparation task |

### Job matching algorithm

Use these matching signals:

1. Company ID and verified corporate domain.
2. Job title and normalized job title.
3. Job ID or requisition ID in email content.
4. Job URL and application URL.
5. Location and employment type.
6. Recruiter and hiring team identity.
7. Existing application records.
8. Email thread history.
9. Application date and email chronology.

Example:

`Subject: Interview scheduled for Software Engineer II (REQ-12345)`

Extract:

```json
{
"company_domain": "google.com",
"job_title": "Software Engineer II",
"job_reference": "REQ-12345",
"event_type": "interview_invitation",
"location": "Bengaluru",
"thread_association": "existing_or_new"
}
```

Match the requisition ID first, then company, title and location.

If there are multiple matching vacancies, do not attach the email to an arbitrary job. Save it as an unresolved association for review.

# 6. Detect different types of job-related emails

The AI engine should classify all incoming and outgoing messages.

| Email category | System action |
|---|---|
| Job alert | Find matching vacancy |
| Application confirmation | Update application |
| Recruiter outreach | Create recruiter contact |
| Referral offer | Create referral relationship |
| Interview invitation | Update interview stage |
| Interview reschedule | Update Planner |
| Assessment invitation | Create assessment task |
| Rejection | Update application outcome |
| Offer letter | Update offer stage |
| Background verification | Create verification task |
| Joining instructions | Update onboarding |
| Generic company communication | Save under company |
| Unrelated email | Keep in general mailbox |

Also extract new job vacancies from emails containing job descriptions, application links and requisition IDs.

These should enter your job database as email-sourced job discoveries, with duplicate detection against scraped career-page vacancies.

# 7. Database changes

Add these tables to your existing PostgreSQL architecture.

| Table | Purpose |
|---|---|
| `company_domains` | Verified and discovered company domains |
| `email_addresses` | Normalized email identities |
| `company_contacts` | Company-related people |
| `contact_emails` | Contact-to-email relationships |
| `email_company_associations` | Email-to-company mappings |
| `email_job_associations` | Email-to-job mappings |
| `email_contact_associations` | Email-to-contact mappings |
| `email_extracted_entities` | Extracted names, titles, dates and IDs |
| `email_job_discoveries` | Newly discovered job vacancies |
| `company_domain_verifications` | Domain verification history |
| `email_association_reviews` | Uncertain mappings requiring review |

Relationships:

```
erDiagram
COMPANIES ||--o{ COMPANY_DOMAINS : owns
COMPANIES ||--o{ COMPANY_CONTACTS : has
COMPANY_CONTACTS ||--o{ CONTACT_EMAILS : uses
EMAIL_ACCOUNTS ||--o{ EMAIL_MESSAGES : synchronizes
EMAIL_MESSAGES ||--o{ EMAIL_COMPANY_ASSOCIATIONS : maps
COMPANIES ||--o{ EMAIL_COMPANY_ASSOCIATIONS : identified
EMAIL_MESSAGES ||--o{ EMAIL_JOB_ASSOCIATIONS : maps
JOBS ||--o{ EMAIL_JOB_ASSOCIATIONS : referenced
EMAIL_MESSAGES ||--o{ EMAIL_CONTACT_ASSOCIATIONS : involves
COMPANY_CONTACTS ||--o{ EMAIL_CONTACT_ASSOCIATIONS : participates
JOBS ||--o{ EMAIL_JOB_DISCOVERIES : discovered
```

Use many-to-many associations because one email may involve multiple companies, contacts and jobs.

# 8. Complete processing pipeline

```
flowchart TD
A[IMAP Email Synchronization] --> B[Raw Email Storage]
B --> C[Header and Address Extraction]
C --> D[Extract FROM TO CC BCC REPLY-TO]
D --> E[Normalize Email Addresses]
E --> F[Extract Corporate Domains]
F --> G[Company Domain Resolution]
G --> H[Contact Discovery]
H --> I[AI Content Extraction]
I --> J[Job and Application Detection]
J --> K[Job Database Matching]
K --> L{Match Confidence}
L -->|High| M[Associate Automatically]
L -->|Medium| N[Review Queue]
L -->|Low| O[Keep Unassociated]
M --> P[Update Company CRM]
M --> Q[Update Job Tracker]
M --> R[Update Planner]
N --> S[Human Verification]
S --> P
S --> Q
```

# 9. Important API endpoints

Implement these FastAPI modules:

```text
/api/v1/email/
accounts/
sync/
messages/
threads/
contacts/
domains/
companies/
jobs/
discoveries/
associations/
reviews/
analytics/
```

Suggested endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/domains/discovered` | Discover company domains |
| GET | `/companies/discovered` | Find new companies |
| GET | `/contacts/discovered` | Find new contacts |
| GET | `/jobs/discovered` | Find jobs from emails |
| GET | `/associations/pending` | Review uncertain mappings |
| POST | `/associations/verify` | Verify a mapping |
| GET | `/companies/{id}/emails` | Company's email history |
| GET | `/jobs/{id}/emails` | Emails related to a job |
| GET | `/contacts/{id}/emails` | Contact conversation history |
| POST | `/sync/reconcile` | Trigger mailbox reconciliation |

# 10. Company intelligence dashboard

Add a Company Intelligence page to your existing project.

**Company Intelligence**

### —

Companies discovered

### —

Domains discovered

### —

Contacts discovered

### —

Jobs discovered

---

**Company record preview**
- Company: Detected company
- Corporate domains: Primary and aliases
- Employees and recruiters: Discovered contacts
- Job vacancies: Matched and newly discovered
- Conversations: Incoming and outgoing
- Referrals: Identified referral relationships
- Applications: Associated job applications
- Last email activity: Latest synchronized email

*Proposed interface; actual counts will come from your database.*

# 11. Important data quality and privacy rules

- Preserve original raw email headers for audit and reprocessing.
- Store BCC only when legitimately available.
- Do not infer missing recipients.
- Exclude public email providers from corporate-domain discovery.
- Do not create duplicate companies for different aliases.
- Never overwrite verified company data with unverified AI extraction.
- Maintain provenance for every company, contact and job association.
- Allow manual correction and reassignment.
- Respect mailbox authorization, workspace permissions and data retention policies.

---

# 12. Final recommendation for your project

Build this as a shared service named **Company & Job Intelligence Engine**, integrated with Durgesh Mail Intelligence.

The complete data flow should be:

**All connected email accounts**
Gmail · Outlook · Custom IMAP/SMTP

**Email address + domain extraction**
FROM · TO · CC · BCC · REPLY-TO

**Companies**
Domains

**Contacts**
People

**Jobs**
Vacancies

**Unified relationship database**
Company ↔ Contact ↔ Job ↔ Application ↔ Email

**Planner + Referral Intelligence + Job Tracker**
Follow-ups, referrals, interview tasks and application updates

**One additional feature I strongly recommend:** Every discovered company should have a unified timeline showing all its jobs, recruiters, employees, referrals, incoming emails, outgoing emails and application history. This will make the platform a genuine company relationship intelligence system rather than just an email reader.
