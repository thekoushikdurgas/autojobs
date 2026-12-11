AI Ark Logo









AI
Ark
Home
/
Settings
/
API Management
/
Dashboard API Keys

View Records


Upgrade

koushikch saha
Search for Settings...
Profile Settings

My Profile
User Management
Plan & Usage Hub

Plans & Pricing
Billing
Current Plan
Credit Usage
Records Settings

Saved Searches
List Management
Label Management
Exports
API Management

Dashboard API Keys
Logs
API Docs
Plug-In

Integration
Dashboard API Keys
No API Keys
You haven't created any API Keys yet. Create your first API Key to start integration with our services.


Create API Key
New: ark — the AI Ark CLI 🖥️
AI Ark now has an official command-line client: ark. Run people & company searches, bulk exports with verified emails, phone finding and personality analysis straight from your terminal or any script — with output as table, JSON or CSV. Preview any market for 1 credit per page; --dry-run is free Single static binary for Linux, macOS and Windows — open source on GitHub API key stored securely in your OS keychain; same billing as the API (available on Builder and Scale) ark auth login ark people preview --location Germany --seniority c_suite,vp 👉 Get started with the CLI docs or grab the binary from the releases page.
New API Key Created


Your API key is now active. Store it securely — it won’t be shown again.

Create API Key

asc

API Key




Please copy and store your API Key in a secure place.
Note: This Key will not be shown again.


Done

Jump to Content
AI Ark
AI Ark API Documentation
The AI Ark API gives you programmatic access to 400M+ people and 70M+ company profiles, real-time verified emails and mobile numbers, lookalike and signal-based company discovery, and personality analysis — via REST, a hosted MCP server, AI agents or Clay.


Search
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates
GET STARTED
Quickstart
AI Agents (API Context)
Explore & Test Our Endpoints
Search
People Search API
post
People Preview
post
Company Search API
post
View More…
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
View More…
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
View More…
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
GET STARTED
Quickstart
AI Agents (API Context)
Powered by 

GET STARTED
Quickstart
The AI Ark API provides programmatic access to a B2B database of 400M+ people and 70M+ companies, together with contact enrichment (verified emails and mobile numbers), lookalike and signal-based company discovery, and personality analysis. It is a REST API — JSON over HTTPS, authenticated with an API key — also available through a hosted MCP server and Clay templates.

400M+ people records · 70M+ company profiles (firmographics, technographics, funding, headcount by department)
98% data accuracy, validated and continuously monitored · 30-day refresh cycle
Emails are verified in real time by BounceBan (SMTP and catch-all) at the moment they are returned
1. Get your API key
Create a key in the API Management Dashboard. Use it server-side and never expose it in client-side code or public repositories.

2. Authenticate
Every request needs two headers; the base URL is the same for all endpoints:


X-TOKEN: YOUR_API_KEY
Content-Type: application/json
Base URL: https://api.ai-ark.com/api/developer-portal
3. Make your first request
Company Search for German software companies with 51–200 employees. page and size are required on all search endpoints (page is zero-based, size max 100). This call costs 0.1 credits per returned company — 1 credit for 10 results.

POST https://api.ai-ark.com/api/developer-portal/v1/companies

Request body

JSON

{
  "account": {
    "industries": { "any": { "include": { "mode": "SMART", "content": ["software development"] } } },
    "location": { "any": { "include": ["Germany"] } },
    "employeeSize": { "type": "RANGE", "range": [{ "start": 51, "end": 200 }] }
  },
  "page": 0,
  "size": 10
}
Response (abridged — the full company object is documented on the Company Search reference page)

JSON

{
  "content": [
    {
      "id": "4446fca0-f6b2-5c42-7783-92f7a1eeac7f",
      "summary": {
        "name": "Example Software GmbH",
        "industry": "software development",
        "founded_year": 2015,
        "type": "PRIVATELY_HELD",
        "staff": { "total": 120, "range": { "start": 51, "end": 200 } }
      },
      "link": { "domain": "example-software.de", "linkedin": "https://www.linkedin.com/company/example-software" },
      "location": { "headquarter": { "city": "berlin", "state": "berlin" } },
      "technologies": [ { "name": "hubspot", "category": "crm" } ],
      "last_updated": "2026-07-01"
    }
  ],
  "totalElements": 1294,
  "totalPages": 130,
  "size": 10,
  "number": 0
}

4. Responses, pagination, and filters
content holds the results; totalElements / totalPages report the total number of matches for the filters (not capped). Through pagination one search can retrieve up to 10,000 records (page × size); to retrieve more, re-run the search excluding already-fetched IDs via Lists.
No matches → an empty content array or 404 data not found; treat both as "no results".
Text filters take a mode: SMART (AI-related concepts — "creative director" also finds "art director"), WORD (phrase plus surrounding words), STRICT (exact). Job Post Search matches differently: its default is WORD, and SMART there means every word in any order. any = OR, all = AND; both accept include/exclude; max 300 values per array. Enum value lists: industries.csv · technologies.csv · departments-and-functions.csv. Every field is documented on its endpoint's reference page.
5. Endpoints and credits
Usage is billed in credits per returned result or per delivered email/phone number. Check your balance anytime with GET /v1/payments/credits (free); manage it in the dashboard.

Endpoint	Use it to…	Credits
People Preview POST /v1/people/preview	Validate filters and size a market with masked sample results	1 per page (25–100 results per page)
People Search POST /v1/people	Search people (full profiles, no contact data); returns a trackId for email finding	0.5 per result
Company Search POST /v1/companies	Search companies; lookalike search (up to 5 seeds); Job Role filter (companies by the people they employ)	0.1 per result
Job Post Search POST /v1/job-posts	Search job posts to find companies that are hiring for a role or ask for a tool right now	0.1 per result
Find Emails by Track ID POST /v1/people/email-finder	Get emails for a People Search result set (async)	1 per found valid email, 0 if none
Export People with Email POST /v1/people/export	Search + emails in one async job, up to 10,000 people, with a webhook	0.5 per person + 0.5 per found valid email
Export Single Person with Email POST /v1/people/export/single	Enrich one person by AI Ark ID or LinkedIn URL (v2 for Clay)	1 if a valid email is found, 0 if not
Mobile Phone Finder POST /v1/people/mobile-phone-finder	Mobile number(s) by LinkedIn URL or domain + name (v2 for Clay)	5 per found phone number, 0 if none
Reverse People Lookup POST /v1/people/reverse-lookup	Profile data for a given email address or mobile number	0.5 per request
Personality Analysis POST /v1/people/analysis	DISC/OCEAN profile with outreach and hiring guidance from a LinkedIn URL	4 per request
Lists POST /v1/lists	Lists to fetch only (include) or leave out (exclude) chosen records, and to retrieve more than 10,000	Free
Credits GET /v1/payments/credits; all statistics/results/submissions/notify endpoints	Balance, job status, results, webhook resend	Free
You pay for what comes back: search results, found emails, found phones. Enrichment calls that find nothing cost 0 (Export People with Email charges 0.5 per exported person plus 0.5 per found email).
All emails are verified in real time by BounceBan (SMTP and catch-all).
If a job is charged but not delivered within the time limit, it is refunded automatically within up to 10 hours; refund reasons are visible on the /submissions endpoints.
Examples: Preview 100 people → 1 credit · People Search size: 25 → 12.5 · Find Emails on 25 people with 18 found → 18 · Export size: 100 with 70 found → 85 · 10 mobile lookups with 6 found → 30.
6. Rate limits and quotas
API access is included on the Free plan (small rate limit, for testing) and on the Builder and Scale plans. The Starter plan has no API access and returns 403. Search requests return up to 100 records each. How many requests you may send depends on your plan. Every response reports your limits and what is left of them, so read them from the response instead of hard-coding a number.

Plan	What a request costs	Request limits
Credit plans	Credits from your balance	Requests per second
Unlimited plans	No credits	Requests per second, plus two longer windows (currently 4 hours and 7 days) per kind of request
Free	Credits from your balance (100 credits a month)	5 requests per minute
Starter	No access	Every request returns 403
All API keys of one workspace share the same limits.
On Unlimited plans the two longer windows are counted separately for each kind of request (people search, company search, job post search, export, ...). A full window on one of them does not block the others.
Need higher limits? Contact support@ai-ark.com or use the in-app chat.
Response headers
Header	Meaning
X-Credit	Credits this request was charged, as a negative number (-0.5). Not sent when nothing was charged: an Unlimited plan, a free endpoint, no result.
X-RateLimit-Limit-<window>	Requests allowed in that window.
X-RateLimit-Remaining-<window>	Requests left in that window.
X-RateLimit-Reset-<window>	Seconds until that window starts over. Sent on Unlimited plans.
RateLimit-Limit, RateLimit-Remaining, RateLimit-Reset	The same three values for the one window that is closest to its limit. Sent on every plan.
Retry-After	On a 429 only: seconds to wait until a request is accepted again.
<window> is second, or the length of the window in seconds: 14400 is 4 hours, 604800 is 7 days. The windows belong to the plan and can change, so read whichever ones the response carries.

A response on an Unlimited plan (the numbers are examples):

HTTP

X-RateLimit-Limit-second: 10
X-RateLimit-Remaining-second: 9
X-RateLimit-Reset-second: 1
X-RateLimit-Limit-14400: 1000
X-RateLimit-Remaining-14400: 660
X-RateLimit-Reset-14400: 4668
X-RateLimit-Limit-604800: 5000
X-RateLimit-Remaining-604800: 4090
X-RateLimit-Reset-604800: 479868
When you hit a limit
The API answers 429 with Retry-After:

HTTP

HTTP/1.1 429 Too Many Requests
Retry-After: 1

{"message": "API rate limit exceeded"}
Wait Retry-After seconds, then send the request again. A request sent earlier is rejected again.
A rejected request costs no credits and does not count against any window.
API rate limit exceeded for this endpoint means one of the longer windows of an Unlimited plan is full for that kind of request. Other kinds of request still work.
On Unlimited plans every accepted request counts against its windows, even one that then fails with 400.
Other limits
Asynchronous jobs (Find Emails by Track ID, Export People with Email): up to 500 submissions in flight per service; a further submit returns 400 too many pending requests until running jobs complete. Jobs are processed 10 at a time; limits are independent per service.
Limit	Value
Results per search request (size)	1–100 (default 25 on People Preview, 10 elsewhere)
Records retrievable per search via pagination	10,000 (totalElements itself is uncapped)
People per Export People with Email job	max 10,000
Values per filter array	max 300
Lookalike seed companies · keyword sources	max 5 · max 5
Lists	50 per day, 10,000 IDs each, expire after 24 h, up to 10 lists per request (include + exclude)
trackId (People Search → Find Emails)	single use, expires 6 hours after the search
Search endpoints return up to 100 records per request; for bulk email work use one Export People with Email job rather than many small requests.

7. Errors
Standard HTTP status codes with a JSON body { "status", "error", ... }. Errors answered by the gateway (429, a missing or invalid API key) carry { "message": ... } instead.

Code	Meaning	What to do
400	Invalid request (missing fields, size over the limit, too many pending async jobs)	Fix the request; for async jobs, wait for running jobs
401	Missing or invalid API key	Check the X-TOKEN header
402	Not enough credits	Top up; check GET /v1/payments/credits
403	The plan has no API access, or the trackId was auto-refunded and can't be retrieved	Upgrade the plan; for a trackId, submit the job again
404	No data / person not found / trackId used or expired	Treat as "no result" (Clay: v2 endpoints return 200 instead)
409	Export results not ready yet	Poll /statistics until state: DONE, then fetch results
429	Rate limit exceeded	Wait Retry-After seconds, then retry (see section 6)
500	Unexpected error	Retry; contact support if it persists
Next
API Reference — every endpoint with parameters, field-level documentation, and examples
AI Agents — one page that teaches any AI agent to use the API correctly and cost-efficiently
MCP Server · Clay Templates
Support: support@ai-ark.com or the in-app chat
Updated 7 days ago

AI Agents (API Context)
Did this page help you?

Copy Page
1. Get your API key
2. Authenticate
3. Make your first request
4. Responses, pagination, and filters
5. Endpoints and credits
6. Rate limits and quotas
Response headers
When you hit a limit
Other limits
7. Errors
Next
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
Filter
CTRL-/
Search
People Search API
post
People Preview
post
Company Search API
post
Job Post Search API
post
Create or Update a List
post
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
Export People Submissions
get
Export People Webhook Payload
Resend Export People Webhook
patch
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
Email Finder Submissions
get
Find Emails Webhook Payload
Resend Email Finder Webhook
patch
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Powered by 

Search

Copy Page
People Search API
post
https://api.ai-ark.com/api/developer-portal/v1/people

Searches 400+ million enriched, verified and active person profiles using contact and/or account (company) filters — the starting point for building outbound lead lists. Each result contains the full person profile and their company data. Results do not include emails or phone numbers — enrich them with the endpoints listed under Related Endpoints below.

💳 Credit Usage: 0.5 credits per returned result (e.g. size: 25 with 25 matches = 12.5 credits). You only pay for results actually returned.

⚠️ Track ID: The response includes a trackId. Pass it to Find Emails by Track ID to get verified emails for this exact result set. The trackId can be used once and expires 6 hours after this response — submit it promptly.

Contact Filters:
  Profile: Full Name, Social Media Link, LinkedIn, Location, Language Skills, Profile Badge, LinkedIn Follower & Connection Count
  Professional: Current & Past Company, Seniority, Department and Function, Experience (Current/Previous Title, Duration)
  Skills & Education: Skills, Certifications, Education (School, Degree, Field of Study, Date), Keywords, Social Media

Account Filters:
  Company Identification: Name or Domain, Domain, LinkedIn, URL, Name, Social Media Link, Phone Number
  Company Details: Industry, Location, Products and Services, Social Media, Company Type, Founded Year, Operation Language, Geo Location
  Financial & Size: Employee Size, Annual Revenue, Funding
  Advanced Filters: Keywords, Employee by Department, Headcount Growth, Technologies, NAICS

🔗 Related Endpoints:
  • People Preview — validate these filters first for a flat 1 credit per page
  • Find Emails by Track ID — get BounceBan-verified emails for this result set (1 credit per found email, 0 if not found)
  • Export People with Email — search + email finding in a single async call, up to 10,000 people
  • Export Single Person with Email — enrich one person from a result id
  • Company Search — build the account list first, then target its employees via contact.company
  • Lists — exclude already-contacted people (free)

📥 Filter value lists: industries.csv (919) · technologies.csv (16,000+) · departments-and-functions.csv (617). All other allowed values are listed inline in the field descriptions below.

Learn how to use this API to enrich leads inside Clay: Watch Video
Learn how to use this API inside Claude: Watch Video

Rate limits: they depend on your plan. Every response reports your limits and what is left of them in the X-RateLimit-* headers, and a 429 carries Retry-After — see Rate limits and quotas.

The header Content-Type: application/json must be included in the request.

Body Params
account
object
Match modes & combination logic
Every text filter accepts a mode that controls how your search terms are matched:

SMART (default) — Uses AI to find related concepts, not just the words you typed. Searching for creative director will also find people with titles like art director or head of creative. Use SMART to expand your reach when the exact wording varies.
WORD — Finds the exact phrase but allows extra words around it. creative director will match associate creative director or group creative director, but not art director. Use WORD when the phrase must appear literally.
STRICT — The most restrictive mode: only the exact characters you typed. creative director returns only creative director — no variations, prefixes, or suffixes. Use STRICT for precise, deduplicated targeting.
any vs all
any = OR logic — a record matches if it matches at least one of the values. Adding more values expands your results.
all = AND logic — a record matches only if it matches every value. Adding more values narrows your results.
Both accept include and exclude. A search cannot consist of exclude filters only.

Value limits

Maximum 300 values per include/exclude array.
Maximum 10,000 results per search (100 per page). To retrieve more than 10,000 — e.g. a search matching 38,000 people — use the Lists pagination pattern: pull the first 10,000, add their ids to a list via POST /v1/lists (free), re-run the same search with "lists": { "people_id": { "exclude": ["<list-id>"] } } — now only 28,000 remain — pull the next 10,000, append to the list, and repeat until you have all 38,000.

account object
contact
object
Match modes & combination logic
Every text filter accepts a mode that controls how your search terms are matched:

SMART (default) — Uses AI to find related concepts, not just the words you typed. Searching for creative director will also find people with titles like art director or head of creative. Use SMART to expand your reach when the exact wording varies.
WORD — Finds the exact phrase but allows extra words around it. creative director will match associate creative director or group creative director, but not art director. Use WORD when the phrase must appear literally.
STRICT — The most restrictive mode: only the exact characters you typed. creative director returns only creative director — no variations, prefixes, or suffixes. Use STRICT for precise, deduplicated targeting.
any vs all
any = OR logic — a record matches if it matches at least one of the values. Adding more values expands your results.
all = AND logic — a record matches only if it matches every value. Adding more values narrows your results.
Both accept include and exclude. A search cannot consist of exclude filters only.

Value limits

Maximum 300 values per include/exclude array.
Maximum 10,000 results per search (100 per page). To retrieve more than 10,000 — e.g. a search matching 38,000 people — use the Lists pagination pattern: pull the first 10,000, add their ids to a list via POST /v1/lists (free), re-run the same search with "lists": { "people_id": { "exclude": ["<list-id>"] } } — now only 28,000 remain — pull the next 10,000, append to the list, and repeat until you have all 38,000.

contact object
lists
object
Reference lists created via POST /v1/lists (free): { "people_id": { "include": ["<list-id>"], "exclude": ["<list-id>"] } } on people endpoints, { "company_id": { "include": ["<list-id>"], "exclude": ["<list-id>"] } } on Company Search. include returns only records in at least one of the lists — use it to fetch an exact set of people or companies you picked, in one request. exclude leaves out records in any of the lists. Up to 10 lists per request (include and exclude together), each holding up to 10,000 items. Standard uses: fetch a hand-picked set, suppress already-contacted prospects, and paginate beyond the 10,000-result cap.


lists object
page
integer
required
Defaults to 0
Required on People Search and Company Search (default 0). Zero-based page number. Use with size to paginate. The full result set is capped at 10,000 records per search — see the Lists pagination pattern above to go deeper.

0
size
integer
required
0 to 100
Defaults to 10
Required on People Search and Company Search. Results per page: max 100. Default 10 on People Search / Company Search, 25 on Preview. On Export People with Email, size is the total export size, up to 10,000.

10
Responses

200
People Search

Response body
object
Has additional fields

404
Data not found


501
Returned when contact.socialMediaFollower targets an unsupported platform. Only linkedin is currently supported — facebook, twitter, and instagram are rejected.

Updated 7 days ago

People Preview
Did this page help you?
Language

Shell

Node

Ruby

PHP

Python
Credentials
Header
X-TOKEN

1
curl --request POST \
2
     --url https://api.ai-ark.com/api/developer-portal/v1/people \
3
     --header 'accept: application/json' \
4
     --header 'content-type: application/json' \
5
     --data '{"page":0,"size":10}'

Try It!


1
{ "content": [ {
2
    "id": "18d20042-3d11-030a-c4c1-21c45c5cb821",
3
    "identifier": "dan-claps-cfe-ceo-of-voda-cleaning-and-restoration-0036b9a2",
4
    "profile": {
5
        "first_name": "Dan",
6
        "last_name": "Claps, CFE (CEO of VODA Cleaning and Restoration)",
7
        "full_name": "Dan Claps, CFE (CEO of VODA Cleaning and Restoration)",
8
        "headline": "CEO of Voda Cleaning and Restoration",
9
        "title": "Chief Executive Officer & Co-Founder",
10
        "picture": {
11
        "source": "https://s3.ai-ark.com/ark-person/images/18d20042-3d11-030a-c4c1-21c45c5cb821.jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Date=20251010T094403Z&X-Amz-SignedHeaders=host&X-Amz-Expires=86400&X-Amz-Credential=HC2GZVQFT79BXWGX0GP2%2F20251010%2Fai-ark%2Fs3%2Faws4_request&X-Amz-Signature=5f02a55561a32e47445628f8e420177b6f17bbaa19289a9d7a1ccfc66259dc9a"
12
        },
13
        "background": {
14
        "source": "https://media.licdn.com/dms/image/v2/D4E16AQEoExFnEd9npA/profile-displaybackgroundimage-shrink_350_1400/profile-displaybackgroundimage-shrink_350_1400/0/1680632085748?e=1755734400&v=beta&t=jDu0ckMch0FJCWbn7Kzy9lg2e1ewq9vqLpvHcF4-NjU"
15
        },
16
        "birth_date": null,
17
        "summary": "Dan Claps is an accomplished entrepreneur and visionary leader, best known as the CEO of Voda Cleaning & Restoration, a premier cleaning and restoration franchise. With a passion for empowering business owners and delivering exceptional customer service, Dan has positioned Voda as a trusted brand in its industry."
18
    },
19
    "link": {
20
        "linkedin": "https://www.linkedin.com/in/dan-claps-cfe-ceo-of-voda-cleaning-and-restoration-0036b9a2",
21
        "twitter": null,
22
        "github": null,
23
        "facebook": null
24
    },
25
    "location": {
26
        "country": "United States",
27
        "state": "New York",
28
        "city": "New York",
29
        "position": null,
30
        "default": "New York, New York, United States, North America",
31
        "short": "New York, New York"
32
    },
33
    "languages": {
34
        "primary_locale": {
35
        "country": "US",
36
        "language": "en"
37
        },
38
        "supported_locales": [
39
        {
40
            "country": "US",
41
            "language": "en"
42
        }
43
        ],
44
        "profile_languages": null
45
    },
46
    "industry": "Consumer Services",
47
    "educations": [
48
        {
49
        "school": {
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
Filter
CTRL-/
Search
People Search API
post
People Preview
post
Company Search API
post
Job Post Search API
post
Create or Update a List
post
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
Export People Submissions
get
Export People Webhook Payload
Resend Export People Webhook
patch
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
Email Finder Submissions
get
Find Emails Webhook Payload
Resend Email Finder Webhook
patch
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Powered by 

Search

Copy Page
People Preview
post
https://api.ai-ark.com/api/developer-portal/v1/people/preview

Run any People Search for a flat 1 credit per page and see who matches before spending per-result credits — the recommended first call of every list-building workflow. Validate your filters, check totalElements, inspect match quality, then send the exact same filter body to People Search or Export People with Email.

💳 Credit Usage: 1 credit per page — whether the page holds 25 or 100 results. A full page of 100 previews costs 1 credit; the same page on People Search costs 50 credits (0.5 × 100). Up to 100 results per page (default 25), max 10,000 results per search.

Each preview result contains:
  • The person's real AI Ark id — accepted directly by Export Single Person with Email, no full search needed
  • First name, masked last name (e.g. Ba**e), title, headline, location, department/functions/seniority, position history with dates
  • The full company object: id, name, description, industry, headcount, revenue, HQ + office locations, keywords, NAICS/SIC
  • has_ availability flags (has_mobile, has_skills, has_educations, …) — see what data exists before paying to enrich; has_mobile: true means a Mobile Phone Finder call (5 credits) has something to find

Not included: unmasked last names, emails, phone numbers, and no trackId (email finding chains off People Search only).

Body: identical to People Search — all account, contact and lists filters plus page and size.

🔗 Related Endpoints:
  • People Search — full unmasked profiles + trackId for email finding (0.5/result)
  • Export People with Email — same filters, full data + BounceBan-verified emails (0.5/person + 0.5/found email)
  • Export Single Person with Email — cherry-pick preview ids and enrich row by row (1 credit per found email)

Rate limits: they depend on your plan. Every response reports your limits and what is left of them in the X-RateLimit-* headers, and a 429 carries Retry-After — see Rate limits and quotas.

The header Content-Type: application/json must be included in the request.

Body Params
account
object
Match modes & combination logic
Every text filter accepts a mode that controls how your search terms are matched:

SMART (default) — Uses AI to find related concepts, not just the words you typed. Searching for creative director will also find people with titles like art director or head of creative. Use SMART to expand your reach when the exact wording varies.
WORD — Finds the exact phrase but allows extra words around it. creative director will match associate creative director or group creative director, but not art director. Use WORD when the phrase must appear literally.
STRICT — The most restrictive mode: only the exact characters you typed. creative director returns only creative director — no variations, prefixes, or suffixes. Use STRICT for precise, deduplicated targeting.
any vs all
any = OR logic — a record matches if it matches at least one of the values. Adding more values expands your results.
all = AND logic — a record matches only if it matches every value. Adding more values narrows your results.
Both accept include and exclude. A search cannot consist of exclude filters only.

Value limits

Maximum 300 values per include/exclude array.
Maximum 10,000 results per search (100 per page). To retrieve more than 10,000 — e.g. a search matching 38,000 people — use the Lists pagination pattern: pull the first 10,000, add their ids to a list via POST /v1/lists (free), re-run the same search with "lists": { "people_id": { "exclude": ["<list-id>"] } } — now only 28,000 remain — pull the next 10,000, append to the list, and repeat until you have all 38,000.

account object
contact
object
Match modes & combination logic
Every text filter accepts a mode that controls how your search terms are matched:

SMART (default) — Uses AI to find related concepts, not just the words you typed. Searching for creative director will also find people with titles like art director or head of creative. Use SMART to expand your reach when the exact wording varies.
WORD — Finds the exact phrase but allows extra words around it. creative director will match associate creative director or group creative director, but not art director. Use WORD when the phrase must appear literally.
STRICT — The most restrictive mode: only the exact characters you typed. creative director returns only creative director — no variations, prefixes, or suffixes. Use STRICT for precise, deduplicated targeting.
any vs all
any = OR logic — a record matches if it matches at least one of the values. Adding more values expands your results.
all = AND logic — a record matches only if it matches every value. Adding more values narrows your results.
Both accept include and exclude. A search cannot consist of exclude filters only.

Value limits

Maximum 300 values per include/exclude array.
Maximum 10,000 results per search (100 per page). To retrieve more than 10,000 — e.g. a search matching 38,000 people — use the Lists pagination pattern: pull the first 10,000, add their ids to a list via POST /v1/lists (free), re-run the same search with "lists": { "people_id": { "exclude": ["<list-id>"] } } — now only 28,000 remain — pull the next 10,000, append to the list, and repeat until you have all 38,000.

contact object
lists
object
Reference lists created via POST /v1/lists (free): { "people_id": { "include": ["<list-id>"], "exclude": ["<list-id>"] } } on people endpoints, { "company_id": { "include": ["<list-id>"], "exclude": ["<list-id>"] } } on Company Search. include returns only records in at least one of the lists — use it to fetch an exact set of people or companies you picked, in one request. exclude leaves out records in any of the lists. Up to 10 lists per request (include and exclude together), each holding up to 10,000 items. Standard uses: fetch a hand-picked set, suppress already-contacted prospects, and paginate beyond the 10,000-result cap.


lists object
page
integer
required
Defaults to 0
Required on People Search and Company Search (default 0). Zero-based page number. Use with size to paginate. The full result set is capped at 10,000 records per search — see the Lists pagination pattern above to go deeper.

0
size
integer
required
0 to 100
Defaults to 10
Required on People Search and Company Search. Results per page: max 100. Default 10 on People Search / Company Search, 25 on Preview. On Export People with Email, size is the total export size, up to 10,000.

10
Response

200
Preview page

Response body
object
content
array of objects
Preview records: real ids, masked last names, availability flags, full company data.

object
id
string
Real AI Ark person id — accepted directly by Export Single, no extra search needed.

profile
object

profile object
company
object

company object
location
object

location object
department
object

department object
position_groups
array of objects
object
company
object

company object
date
object

date object
profile_positions
array of objects
object
location
string
has_mobile
boolean
Availability flag: whether mobile data exists for this person — check before spending enrichment credits.

has_treasury_media
boolean
Availability flag: whether treasury_media data exists for this person — check before spending enrichment credits.

has_languages
boolean
Availability flag: whether languages data exists for this person — check before spending enrichment credits.

has_educations
boolean
Availability flag: whether educations data exists for this person — check before spending enrichment credits.

has_patents
boolean
Availability flag: whether patents data exists for this person — check before spending enrichment credits.

has_awards
boolean
Availability flag: whether awards data exists for this person — check before spending enrichment credits.

has_certifications
boolean
Availability flag: whether certifications data exists for this person — check before spending enrichment credits.

has_organizations
boolean
Availability flag: whether organizations data exists for this person — check before spending enrichment credits.

has_projects
boolean
Availability flag: whether projects data exists for this person — check before spending enrichment credits.

has_publications
boolean
Availability flag: whether publications data exists for this person — check before spending enrichment credits.

has_courses
boolean
Availability flag: whether courses data exists for this person — check before spending enrichment credits.

has_test_scores
boolean
Availability flag: whether test_scores data exists for this person — check before spending enrichment credits.

has_volunteer_experiences
boolean
Availability flag: whether volunteer_experiences data exists for this person — check before spending enrichment credits.

has_skills
boolean
Availability flag: whether skills data exists for this person — check before spending enrichment credits.

has_member_badges
boolean
Availability flag: whether member_badges data exists for this person — check before spending enrichment credits.

last_updated
string
size
integer
totalElements
integer
Total matches for these filters across the whole database — your market-size number.

totalPages
integer
numberOfElements
integer
trackId
string | null
Always null on Preview — run People Search to obtain a trackId for email finding.

Updated 7 days ago

People Search API
Company Search API
Did this page help you?
Language

Shell

Node

Ruby

PHP

Python
Credentials
Header
X-TOKEN

1
curl --request POST \
2
     --url https://api.ai-ark.com/api/developer-portal/v1/people/preview \
3
     --header 'accept: application/json' \
4
     --header 'content-type: application/json' \
5
     --data '{"page":0,"size":10}'

Try It!


1
{ "content": [ {
2
    "id": "18d20042-3d11-030a-c4c1-21c45c5cb821",
3
    "identifier": "dan-claps-cfe-ceo-of-voda-cleaning-and-restoration-0036b9a2",
4
    "profile": {
5
        "first_name": "Dan",
6
        "last_name": "Claps, CFE (CEO of VODA Cleaning and Restoration)",
7
        "full_name": "Dan Claps, CFE (CEO of VODA Cleaning and Restoration)",
8
        "headline": "CEO of Voda Cleaning and Restoration",
9
        "title": "Chief Executive Officer & Co-Founder",
10
        "picture": {
11
        "source": "https://s3.ai-ark.com/ark-person/images/18d20042-3d11-030a-c4c1-21c45c5cb821.jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Date=20251010T094403Z&X-Amz-SignedHeaders=host&X-Amz-Expires=86400&X-Amz-Credential=HC2GZVQFT79BXWGX0GP2%2F20251010%2Fai-ark%2Fs3%2Faws4_request&X-Amz-Signature=5f02a55561a32e47445628f8e420177b6f17bbaa19289a9d7a1ccfc66259dc9a"
12
        },
13
        "background": {
14
        "source": "https://media.licdn.com/dms/image/v2/D4E16AQEoExFnEd9npA/profile-displaybackgroundimage-shrink_350_1400/profile-displaybackgroundimage-shrink_350_1400/0/1680632085748?e=1755734400&v=beta&t=jDu0ckMch0FJCWbn7Kzy9lg2e1ewq9vqLpvHcF4-NjU"
15
        },
16
        "birth_date": null,
17
        "summary": "Dan Claps is an accomplished entrepreneur and visionary leader, best known as the CEO of Voda Cleaning & Restoration, a premier cleaning and restoration franchise. With a passion for empowering business owners and delivering exceptional customer service, Dan has positioned Voda as a trusted brand in its industry."
18
    },
19
    "link": {
20
        "linkedin": "https://www.linkedin.com/in/dan-claps-cfe-ceo-of-voda-cleaning-and-restoration-0036b9a2",
21
        "twitter": null,
22
        "github": null,
23
        "facebook": null
24
    },
25
    "location": {
26
        "country": "United States",
27
        "state": "New York",
28
        "city": "New York",
29
        "position": null,
30
        "default": "New York, New York, United States, North America",
31
        "short": "New York, New York"
32
    },
33
    "languages": {
34
        "primary_locale": {
35
        "country": "US",
36
        "language": "en"
37
        },
38
        "supported_locales": [
39
        {
40
            "country": "US",
41
            "language": "en"
42
        }
43
        ],
44
        "profile_languages": null
45
    },
46
    "industry": "Consumer Services",
47
    "educations": [
48
        {
49
        "school": {
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
Filter
CTRL-/
Search
People Search API
post
People Preview
post
Company Search API
post
Job Post Search API
post
Create or Update a List
post
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
Export People Submissions
get
Export People Webhook Payload
Resend Export People Webhook
patch
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
Email Finder Submissions
get
Find Emails Webhook Payload
Resend Email Finder Webhook
patch
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Powered by 

Search

Copy Page
Company Search API
post
https://api.ai-ark.com/api/developer-portal/v1/companies

Searches 70+ million enriched, verified and active company profiles using account filters — ideal for building target-account (ABM) lists. Includes Lookalike Search: pass up to 5 domains or LinkedIn company URLs in lookalikeDomains to find similar companies.

💳 Credit Usage: 0.1 credits per returned result (Lookalike Search included). E.g. size: 100 with 100 matches = 10 credits.

💡 Tip: Each result includes a company id (UUID). Use these IDs in the People Search filter contact.company to find people working at exactly these companies — more precise than matching by name.

Company Identification: Name or Domain, Domain, LinkedIn, URL, Name, Social Media Link, Phone Number
Company Details: Industry, Location, Products and Services, Social Media, Company Type, Founded Year, Operation Language, Geo Location
Financial & Size: Employee Size, Annual Revenue, Funding
Advanced Filters: Keywords, Employee by Department, Headcount Growth, Technologies, NAICS

🔗 Related Endpoints:
  • People Search — find the people at these companies (0.5/result)
  • Export People with Email — bulk-export those people with verified emails
  • Lists — exclude accounts you already work (free)

📥 Filter value lists: industries.csv (919) · technologies.csv (16,000+) · departments-and-functions.csv (617). All other allowed values are listed inline in the field descriptions below.

Learn how to use this API to enrich leads inside Clay: Watch Video
Learn how to use this API inside Claude: Watch Video

Rate limits: they depend on your plan. Every response reports your limits and what is left of them in the X-RateLimit-* headers, and a 429 carries Retry-After — see Rate limits and quotas.

The header Content-Type: application/json must be included in the request.

Body Params
lookalikeDomains
array of strings
length ≤ 5
Lookalike Search: provide up to 5 company domains or LinkedIn company URLs, and AI Ark returns companies similar to them. Combine with account filters to constrain the lookalikes (e.g. lookalikes of raisin.com, but only in Germany with 51–200 employees).

JSON
{ "lookalikeDomains": ["raisin.com", "https://www.linkedin.com/company/n26"], "account": { "location": { "any": { "include": ["Germany"] } } }, "page": 0, "size": 25 }

ADD string
account
object
Job Role filter for Company Search only. Use it to find companies that employ people matching a given job role. Not available in People Search (use the contact-level Job Role filters there instead).


account object
lists
object
Reference lists created via POST /v1/lists (free): { "people_id": { "include": ["<list-id>"], "exclude": ["<list-id>"] } } on people endpoints, { "company_id": { "include": ["<list-id>"], "exclude": ["<list-id>"] } } on Company Search. include returns only records in at least one of the lists — use it to fetch an exact set of people or companies you picked, in one request. exclude leaves out records in any of the lists. Up to 10 lists per request (include and exclude together), each holding up to 10,000 items. Standard uses: fetch a hand-picked set, suppress already-contacted prospects, and paginate beyond the 10,000-result cap.


lists object
page
integer
required
Defaults to 0
Required on People Search and Company Search (default 0). Zero-based page number. Use with size to paginate. The full result set is capped at 10,000 records per search — see the Lists pagination pattern above to go deeper.

0
size
integer
required
0 to 100
Defaults to 10
Required on People Search and Company Search. Results per page: max 100. Default 10 on People Search / Company Search, 25 on Preview. On Export People with Email, size is the total export size, up to 10,000.

10
Responses

200
Company Search API

Response body
object
Has additional fields

404
Data not found

Updated 7 days ago

People Preview
Job Post Search API
Did this page help you?
Language

Shell

Node

Ruby

PHP

Python
Credentials
Header
X-TOKEN

1
curl --request POST \
2
     --url https://api.ai-ark.com/api/developer-portal/v1/companies \
3
     --header 'accept: application/json' \
4
     --header 'content-type: application/json' \
5
     --data '{"page":0,"size":10}'

Try It!


1
{
2
  "content": [
3
    {
4
      "id": "4446fca0-f6b2-5c42-7783-92f7a1eeac7f",
5
      "summary": {
6
        "name": "Jet",
7
        "legal_name": "Jet.com, Inc",
8
        "description": "Jet\n(A Walmart Company)\n \nBold vision. Brilliant minds. Nimble environment. \n \nJet.com is changing the way the world shops with innovative technology and a people-centric approach. We move at the speed of a startup with access to unrivaled resources; our team likes to say it’s the best of both worlds.\n \nReady for rapid growth and learning? Join us—the future of shopping is yours to build and explore. \n ",
9
        "overview": "Jet operates a smart shopping platform that allows its member to shop online from various retailers. It enables users to shop products in various categories, such as household products, health and beauty, grocery, baby, pet supplies, electronics, home and furniture, appliances, patio and garden, toys and video games, books, music and movies, office products, automotive, sports and fitness, clothing, shoes and accessories, jewelry and watches, arts, and crafts and hobbies. \n\nMark Lore, Mike Hanrahan, and Nate Faust founded Jet in April 2014, with its headquarters in Hoboken in New Jersey. Jet operates as a subsidiary of Wal-Mart Stores as of September 19, 2016.",
10
        "founded_year": 2014,
11
        "type": "PUBLIC_COMPANY",
12
        "industry": "retail",
13
        "staff": {
14
          "total": 1537,
15
          "range": {
16
            "start": 5001,
17
            "end": 10000
18
          }
19
        },
20
        "logo": {
21
          "source": "https://images.ai-ark.com/Zi-52nOJDOQRIsFHm6XFBYuIkJXndcHJAA7aZuNXDWc/exp:1785628799/rs:fill:80:80/plain/s3://ark-company/images/4446fca0-f6b2-5c42-7783-92f7a1eeac7f.jpg"
22
        }
23
      },
24
      "link": {
25
        "website": "http://www.walmart.com",
26
        "domain": "http://www.jet.com",
27
        "linkedin": "https://www.linkedin.com/company/jet-com",
28
        "twitter": "https://x.com/jet",
29
        "crunchbase": "https://www.crunchbase.com/organization/jet"
30
      },
31
      "contact": {
32
        "email": "help@jet.com",
33
        "phone": {
34
          "raw": "(855)538-4323",
35
          "sanitized": "8555384323"
36
        }
37
      },
38
      "financial": {
39
        "funding": {
40
          "type": "VENTURE_ROUND",
41
          "total_amount": 570000000,
42
          "last_amount": 350000000,
43
          "num_investor": 22,
44
          "num_funding_rounds": 5,
45
          "rounds": [
46
            {
47
              "announced_at": "2015-11-24",
48
              "raised_amount": 350000000,
49
              "type": "VENTURE_ROUND",
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
Filter
CTRL-/
Search
People Search API
post
People Preview
post
Company Search API
post
Job Post Search API
post
Create or Update a List
post
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
Export People Submissions
get
Export People Webhook Payload
Resend Export People Webhook
patch
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
Email Finder Submissions
get
Find Emails Webhook Payload
Resend Email Finder Webhook
patch
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Powered by 

Export Single Person with Email

Copy Page
Export Single Person with Email
post
https://api.ai-ark.com/api/developer-portal/v1/people/export/single

Exports a single person with email finding in real time — built for row-by-row enrichment (CRM records, spreadsheets, Clay tables). Returns the full person profile plus a verified email.

You must provide either id (the person's AI-Ark ID from a previous People Search) or url (the person's LinkedIn profile URL). At least one of the two fields is required; if both are empty, the API returns 400 Bad Request. If no email is found, the API returns 404 Not Found.

💳 Credit Usage: 1 credit per call, only when a valid email is found.

✅ Email Verification: All emails (SMTP & CATCH_ALL) returned by the API are verified in real time by BounceBan — safe to send, no re-verification needed.

Using Clay? The Clay-compatible /v2/people/export/single endpoint is recommended: it returns HTTP 200 for found and not-found cases, which is what Clay expects.

🔗 Related Endpoints:
  • Export Single Person with Email (V2 – Clay Compatible)
  • Export People with Email — bulk export up to 10,000 people at once
  • Mobile Phone Finder — add a mobile number for the same person (5 credits/result)
  • Reverse People Lookup — start from an email or phone instead

The header Content-Type: application/json must be included in the request.

Body Params
id
string
The person's AI Ark id (from People Search / Preview results). Provide id or url.

url
uri
The person's full LinkedIn profile URL. Provide id or url.

Responses

200
Person found with email

Response body
object
The full person profile with email attached.


Has additional fields

400
Bad Request - both id and url are empty


404
Not Found - person or email not found

Updated 4 months ago

Create or Update a List
Export Single Person with Email (V2 - Clay Compatible)
Did this page help you?
Language

Shell

Node

Ruby

PHP

Python
Credentials
Header
X-TOKEN

1
curl --request POST \
2
     --url https://api.ai-ark.com/api/developer-portal/v1/people/export/single \
3
     --header 'accept: application/json' \
4
     --header 'content-type: application/json'

Try It!


1
{
2
  "id": "592439b8-13c7-e31c-296e-b6e2f7339aeb",
3
  "identifier": "federico-cavaliere-29816049",
4
  "profile": {
5
    "first_name": "Federico",
6
    "last_name": "Cavaliere",
7
    "full_name": "Federico Cavaliere",
8
    "headline": "Responsabile Team File Transfert Manager, Schedulazione e Automazione MVS presso A>Fast",
9
    "title": "Quadro",
10
    "picture": {
11
      "source": "https://images.ai-ark.com/_axhEtFuP4qrK-pIrkATNtx2ix97jDQwUUSSKSdhiKI/exp:1775087999/rs:fill:80:80/plain/s3://ark-person/images/592439b8-13c7-e31c-296e-b6e2f7339aeb.jpg"
12
    },
13
    "background": null,
14
    "birth_date": null,
15
    "summary": null
16
  },
17
  "link": {
18
    "linkedin": "https://www.linkedin.com/in/federico-cavaliere-29816049",
19
    "twitter": null,
20
    "github": null,
21
    "facebook": null
22
  },
23
  "location": {
24
    "default": "Padua, Veneto, Italy, Europe",
25
    "short": "Padua, Veneto",
26
    "country": "Italy",
27
    "state": "Veneto",
28
    "city": "Padua",
29
    "position": null
30
  },
31
  "languages": {
32
    "primary_locale": {
33
      "country": "IT",
34
      "language": "it"
35
    },
36
    "supported_locales": [
37
      {
38
        "country": "IT",
39
        "language": "it"
40
      }
41
    ],
42
    "profile_languages": null
43
  },
44
  "industry": "Information Technology & Services",
45
  "educations": [
46
    {
47
      "school": {
48
        "id": "146a6f40-559c-1481-25bc-dd3aecfeea31",
49
        "name": "Università degli Studi di Padova",
50
        "logo": "https://images.ai-ark.com/mOFJUKTvGKLq7N-CoeG-tW0EHSSvpjI_VipcZyMW6Ig/exp:1775087999/rs:fill:80:80/plain/s3://ark-company/images/146a6f40-559c-1481-25bc-dd3aecfeea31.jpg",
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
Filter
CTRL-/
Search
People Search API
post
People Preview
post
Company Search API
post
Job Post Search API
post
Create or Update a List
post
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
Export People Submissions
get
Export People Webhook Payload
Resend Export People Webhook
patch
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
Email Finder Submissions
get
Find Emails Webhook Payload
Resend Email Finder Webhook
patch
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Powered by 

Export Single Person with Email

Copy Page
Export Single Person with Email (V2 - Clay Compatible)
post
https://api.ai-ark.com/api/developer-portal/v2/people/export/single

V2 of Export Single Person with Email — Clay-compatible. Behaves exactly like /v1/people/export/single, except that when the person is not found or has no email it returns HTTP 200 with an envelope { status, error, data } and data: null (instead of the v1 404).

Lookup uses id first, then url. You must provide either id or url; if both are empty the API returns 400 Bad Request.

✨ Recommended for Clay: this V2 endpoint gracefully returns HTTP 200 for both the found and not-found cases, which is what Clay expects when enriching leads.

💳 Credit Usage: 1 credit per call, only when a valid email is found. The charged amount is also returned in the X-Credit response header (e.g. -1.0), present only on the charged (email found) response.

✅ Email Verification: All emails (SMTP & CATCH_ALL) returned by the API are verified in real time by BounceBan — safe to send, no re-verification needed.

Real errors (400 / 402 / 500) and gateway errors (401 / 429) are returned as-is with their real HTTP status — they are not wrapped.

🔗 Related Endpoints:
  • Export Single Person with Email (V1) — same pricing, 404 on not-found
  • Mobile Phone Finder (V2 – Clay Compatible) — add mobile numbers in the same Clay table
  • Export People with Email — bulk instead of row-by-row

The header Content-Type: application/json must be included in the request.

Body Params
id
string
The person's AI Ark id (from People Search / Preview results). Provide id or url.

url
uri
The person's full LinkedIn profile URL. Provide id or url.

Responses

200
Wrapped response — data holds the person when found, or is null when the person is not found or has no email.

Response body
json
Headers
object
X-Credit
string
Credits charged for this call. Present only on the charged (email found) response.


400
Bad Request - Neither id nor url provided


401
Unauthorized (gateway) - Missing or invalid API key


402
Payment Required - Not enough balance


429
Too Many Requests (gateway) - Rate limit exceeded


500
Internal Server Error - Unexpected error

Updated 4 months ago

Export Single Person with Email
Export People with Email
Did this page help you?
Language

Shell

Node

Ruby

PHP

Python
Credentials
Header
X-TOKEN

1
curl --request POST \
2
     --url https://api.ai-ark.com/api/developer-portal/v2/people/export/single \
3
     --header 'accept: application/json' \
4
     --header 'content-type: application/json'

Try It!

Headers


1
{
2
  "status": 200,
3
  "error": null,
4
  "data": {
5
    "id": "592439b8-13c7-e31c-296e-b6e2f7339aeb",
6
    "identifier": "federico-cavaliere-29816049",
7
    "profile": {
8
      "first_name": "Federico",
9
      "last_name": "Cavaliere",
10
      "full_name": "Federico Cavaliere",
11
      "headline": "Responsabile Team File Transfert Manager, Schedulazione e Automazione MVS presso A>Fast",
12
      "title": "Quadro",
13
      "picture": {
14
        "source": "https://images.ai-ark.com/_axhEtFuP4qrK-pIrkATNtx2ix97jDQwUUSSKSdhiKI/exp:1775087999/rs:fill:80:80/plain/s3://ark-person/images/592439b8-13c7-e31c-296e-b6e2f7339aeb.jpg"
15
      },
16
      "background": null,
17
      "birth_date": null,
18
      "summary": null
19
    },
20
    "link": {
21
      "linkedin": "https://www.linkedin.com/in/federico-cavaliere-29816049",
22
      "twitter": null,
23
      "github": null,
24
      "facebook": null
25
    },
26
    "location": {
27
      "default": "Padua, Veneto, Italy, Europe",
28
      "short": "Padua, Veneto",
29
      "country": "Italy",
30
      "state": "Veneto",
31
      "city": "Padua",
32
      "position": null
33
    },
34
    "languages": {
35
      "primary_locale": {
36
        "country": "IT",
37
        "language": "it"
38
      },
39
      "supported_locales": [
40
        {
41
          "country": "IT",
42
          "language": "it"
43
        }
44
      ],
45
      "profile_languages": null
46
    },
47
    "industry": "Information Technology & Services",
48
    "educations": [
49
      {
50
        "school": {
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
Filter
CTRL-/
Search
People Search API
post
People Preview
post
Company Search API
post
Job Post Search API
post
Create or Update a List
post
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
Export People Submissions
get
Export People Webhook Payload
Resend Export People Webhook
patch
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
Email Finder Submissions
get
Find Emails Webhook Payload
Resend Email Finder Webhook
patch
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Powered by 

Export People with Email

Copy Page
Export People with Email
post
https://api.ai-ark.com/api/developer-portal/v1/people/export

Search and email finding in a single asynchronous call: exports up to 10,000 people matching the same account and contact filters as the People Search API, with real-time verified emails included. The recommended endpoint for bulk outbound list building.

💳 Credit Usage: 0.5 credits per exported person (charged for everyone, whether or not an email is found) + 0.5 credits per found valid email. Example: 1,000 people with 700 emails found = 1,000 × 0.5 + 700 × 0.5 = 850 credits. You only pay the email portion for emails verified in real time by BounceBan. Note: this differs from Find Emails by Track ID, which charges only for found emails.

✅ Email Verification: All emails (SMTP & CATCH_ALL) returned by the API are verified in real time by BounceBan — safe to send, no re-verification needed.

Limit: size maximum is 10000. Exceeding this limit returns 400 Bad Request - pagination limit exceeded.

Results are processed asynchronously; provide a webhook URL to receive a POST when the export completes, or poll Export People Statistics.

Auto-refund window: A submission that is charged but never delivered is auto-refunded after up to 10 hours.

Rate limits (per token): If a token already has 500 requests in flight, a further submit is rejected with 400 too many pending requests — drain below the cap (or wait for completions), then retry. 10 jobs are processed at once. Limits are independent per service and per token.

The response returns a trackId and state (e.g. PENDING) with statistics (total, success, failed, found).

🔗 Related Endpoints:
  • Export People Statistics — poll job progress (free)
  • Export People Results — fetch the exported people + emails, paginated (free)
  • Export People Submissions — your submission & refund history (free)
  • Resend Export People Webhook — re-trigger delivery (free)
  • People Search + Find Emails by Track ID — the equivalent two-step flow with a preview step
  • Export Single Person with Email — row-by-row instead of bulk

📘 Webhook Payload: see Export People Webhook Payload. 🔄 Retry: We automatically retry webhook delivery up to 3 times.

The header Content-Type: application/json must be included in the request.

Body Params
account
object
Match modes & combination logic
Every text filter accepts a mode that controls how your search terms are matched:

SMART (default) — Uses AI to find related concepts, not just the words you typed. Searching for creative director will also find people with titles like art director or head of creative. Use SMART to expand your reach when the exact wording varies.
WORD — Finds the exact phrase but allows extra words around it. creative director will match associate creative director or group creative director, but not art director. Use WORD when the phrase must appear literally.
STRICT — The most restrictive mode: only the exact characters you typed. creative director returns only creative director — no variations, prefixes, or suffixes. Use STRICT for precise, deduplicated targeting.
any vs all
any = OR logic — a record matches if it matches at least one of the values. Adding more values expands your results.
all = AND logic — a record matches only if it matches every value. Adding more values narrows your results.
Both accept include and exclude. A search cannot consist of exclude filters only.

Value limits

Maximum 300 values per include/exclude array.
Maximum 10,000 results per search (100 per page). To retrieve more than 10,000 — e.g. a search matching 38,000 people — use the Lists pagination pattern: pull the first 10,000, add their ids to a list via POST /v1/lists (free), re-run the same search with "lists": { "people_id": { "exclude": ["<list-id>"] } } — now only 28,000 remain — pull the next 10,000, append to the list, and repeat until you have all 38,000.

account object
contact
object
Match modes & combination logic
Every text filter accepts a mode that controls how your search terms are matched:

SMART (default) — Uses AI to find related concepts, not just the words you typed. Searching for creative director will also find people with titles like art director or head of creative. Use SMART to expand your reach when the exact wording varies.
WORD — Finds the exact phrase but allows extra words around it. creative director will match associate creative director or group creative director, but not art director. Use WORD when the phrase must appear literally.
STRICT — The most restrictive mode: only the exact characters you typed. creative director returns only creative director — no variations, prefixes, or suffixes. Use STRICT for precise, deduplicated targeting.
any vs all
any = OR logic — a record matches if it matches at least one of the values. Adding more values expands your results.
all = AND logic — a record matches only if it matches every value. Adding more values narrows your results.
Both accept include and exclude. A search cannot consist of exclude filters only.

Value limits

Maximum 300 values per include/exclude array.
Maximum 10,000 results per search (100 per page). To retrieve more than 10,000 — e.g. a search matching 38,000 people — use the Lists pagination pattern: pull the first 10,000, add their ids to a list via POST /v1/lists (free), re-run the same search with "lists": { "people_id": { "exclude": ["<list-id>"] } } — now only 28,000 remain — pull the next 10,000, append to the list, and repeat until you have all 38,000.

contact object
lists
object
Reference lists created via POST /v1/lists (free): { "people_id": { "include": ["<list-id>"], "exclude": ["<list-id>"] } } on people endpoints, { "company_id": { "include": ["<list-id>"], "exclude": ["<list-id>"] } } on Company Search. include returns only records in at least one of the lists — use it to fetch an exact set of people or companies you picked, in one request. exclude leaves out records in any of the lists. Up to 10 lists per request (include and exclude together), each holding up to 10,000 items. Standard uses: fetch a hand-picked set, suppress already-contacted prospects, and paginate beyond the 10,000-result cap.


lists object
page
integer
required
Defaults to 0
Required on People Search and Company Search (default 0). Zero-based page number. Use with size to paginate. The full result set is capped at 10,000 records per search — see the Lists pagination pattern above to go deeper.

0
size
integer
required
1 to 10000
Defaults to 10
Required on People Search and Company Search. Results per page: max 100. Default 10 on People Search / Company Search, 25 on Preview. On Export People with Email, size is the total export size, up to 10,000.

10
webhook
uri
required
Defaults to https://237c-5-61-35-80.ngrok-free.app
HTTPS URL notified when the job completes (retried up to 3×). You can re-send later via the notify endpoint.

https://237c-5-61-35-80.ngrok-free.app
Responses

200
Export accepted; processing asynchronously

Response body
object
trackId
uuid
statistics
object
total
integer
found
integer
webhook
object
state
string
retry
string | null
state
string
description
string | null

400
Bad Request - e.g. pagination limit exceeded, or too many pending requests (token already has 500 in-flight requests)


404
Not Found

Updated 7 days ago

Export Single Person with Email (V2 - Clay Compatible)
Export People Results API
Did this page help you?
Language

Shell

Node

Ruby

PHP

Python
Credentials
Header
X-TOKEN

1
curl --request POST \
2
     --url https://api.ai-ark.com/api/developer-portal/v1/people/export \
3
     --header 'accept: application/json' \
4
     --header 'content-type: application/json' \
5
     --data '
6
{
7
  "page": 0,
8
  "size": 10,
9
  "webhook": "https://237c-5-61-35-80.ngrok-free.app"
10
}
11
'

Try It!


1
{
2
  "trackId": "87dad120-e371-44e0-b896-cf90b2f84170",
3
  "statistics": {
4
    "total": 25,
5
    "found": 0
6
  },
7
  "webhook": {
8
    "state": "PENDING",
9
    "retry": null
10
  },
11
  "state": "PENDING",
12
  "description": null
13
}
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
Filter
CTRL-/
Search
People Search API
post
People Preview
post
Company Search API
post
Job Post Search API
post
Create or Update a List
post
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
Export People Submissions
get
Export People Webhook Payload
Resend Export People Webhook
patch
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
Email Finder Submissions
get
Find Emails Webhook Payload
Resend Email Finder Webhook
patch
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Powered by 

Export People with Email

Copy Page
Export People Results API
get
https://api.ai-ark.com/api/developer-portal/v1/people/export/{trackId}/inquiries


💳 Credit Usage: Free — fetching results never costs credits (you already paid at submission). Paginate with page (zero-based) and size (1–100, default 10). Export People Results: returns 409 while the export is still in progress — poll Statistics until state: DONE. Email Finder Results: readable while running; unfinished items show state: PROCESSING. A fully refunded (STUCK_*) trackId returns 403 — resubmit it.


Returns paginated export results for a given trackId. The trackId is from the Export People with Email response. Use the page and size query parameters to paginate through results.

Returns full people data with email, company, and profile information. When email finding is still in progress, items may have email.state PROCESSING and an empty email.output array. When complete, email.state is DONE and email.output contains the found email(s).

✅ Email Verification: All emails (SMTP & CATCH_ALL) returned by the API are verified in real time by BounceBan.

Returns 409 Conflict when the track ID is still in progress.

Fully-refunded submissions: if the submission was auto-refunded for non-delivery (STUCK_HARD_REFUND / STUCK_SOFT_REFUND), this endpoint returns 403 Forbidden with an actionable message — the results are not retrievable, so submit the request again. If it was refunded because there was no deliverable result (SEARCH_NO_RESULTS / NO_EMAILS_FOUND), it returns 200 with an empty page.

Path Params
trackId
uuid
required
Defaults to b1762dc5-c86e-44e5-a525-a045ae5ba592
The track ID from an Export People with Email response.

b1762dc5-c86e-44e5-a525-a045ae5ba592
Query Params
page
integer
≥ 0
Defaults to 0
Zero-based page index. (>= 0)

0
size
integer
1 to 100
Defaults to 10
Number of items per page. (1 to 100)

10
Responses

200
Paginated people with email (or email still processing)

Response body
object
content
array of objects
List of people with profile and optional email data

object
Has additional fields
size
integer
totalElements
integer
pageable
object
pageNumber
integer
pageSize
integer
offset
integer
paged
boolean
unpaged
boolean
last
boolean
totalPages
integer
numberOfElements
integer
trackId
uuid
number
integer
first
boolean
empty
boolean

403
Submission was auto-refunded for non-delivery and is not retrievable — resubmit. STUCK_HARD_REFUND (status 4031013) or STUCK_SOFT_REFUND (status 4031014).


404
Track ID expired or not found


409
Track ID still in progress (export only)

Updated 4 months ago

Export People with Email
Export People Statistics
Did this page help you?
Language

Shell

Node

Ruby

PHP

Python
Credentials
Header
X-TOKEN

1
curl --request GET \
2
     --url 'https://api.ai-ark.com/api/developer-portal/v1/people/export/b1762dc5-c86e-44e5-a525-a045ae5ba592/inquiries?page=0&size=10' \
3
     --header 'accept: application/json'

Try It!


1
{
2
  "content": [
3
    {
4
      "id": "a2047fac-3844-d379-f77e-e633e2b947d1",
5
      "identifier": "idajuul",
6
      "profile": {
7
        "first_name": "Ida Wollenberg",
8
        "last_name": "Juul",
9
        "full_name": "Ida Wollenberg Juul",
10
        "headline": "Head of People and Purpose @ Deloitte Technology and Transformation | Finance and Performance Management Ninja | Helping clients creating transparency | Walk the talk",
11
        "title": "Partner",
12
        "picture": {
13
          "source": "https://images.ai-ark.com/hNgAj22mCaWlGNjlsmUR7ZWo9v8p7M-Mdq99ja2jmoY/exp:1775087999/rs:fill:80:80/plain/s3://ark-person/images/a2047fac-3844-d379-f77e-e633e2b947d1.jpg"
14
        },
15
        "background": {
16
          "source": "https://media.licdn.com/dms/image/v2/D4E16AQFe3EtUyPk7nA/profile-displaybackgroundimage-shrink_350_1400/profile-displaybackgroundimage-shrink_350_1400/0/1674800600245?e=1770854400&v=beta&t=_yEf4SDXGLlzxGSqgd8VtiRkjfL_BVothuHCQdu0-bM"
17
        },
18
        "birth_date": "1600-03-10",
19
        "summary": "Specialties: Project management, proces optimization, business management, financial management, activity and resource management"
20
      },
21
      "link": {
22
        "linkedin": "https://www.linkedin.com/in/idajuul",
23
        "twitter": null,
24
        "github": null,
25
        "facebook": null
26
      },
27
      "location": {
28
        "default": "Copenhagen, Capital Region Of Denmark, Denmark, Europe",
29
        "short": "Copenhagen, Capital Region Of Denmark",
30
        "country": "Denmark",
31
        "state": "Capital Region Of Denmark",
32
        "city": "Copenhagen",
33
        "position": null
34
      },
35
      "languages": {
36
        "primary_locale": {
37
          "country": "US",
38
          "language": "en"
39
        },
40
        "supported_locales": [
41
          {
42
            "country": "US",
43
            "language": "en"
44
          }
45
        ],
46
        "profile_languages": null
47
      },
48
      "industry": "Management Consulting",
49
      "educations": [
50
        {
51
          "school": {
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
Filter
CTRL-/
Search
People Search API
post
People Preview
post
Company Search API
post
Job Post Search API
post
Create or Update a List
post
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
Export People Submissions
get
Export People Webhook Payload
Resend Export People Webhook
patch
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
Email Finder Submissions
get
Find Emails Webhook Payload
Resend Email Finder Webhook
patch
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Powered by 

Intelligence

Copy Page
Personality Analysis API
post
https://api.ai-ark.com/api/developer-portal/v1/people/analysis

Analyzes the skills, headline, and summary of a profile and returns a complete personality profile with ready-to-apply outreach guidance: DISC and OCEAN (Big Five) scores with an archetype label, plus selling and hiring blocks containing field-by-field email advice (subject, salutation, tone, length, bullet points, closing line), whatToSay / whatToAvoid talking points, and key decision traits (risk tolerance, decision speed, decision drivers). Pipe these into your email-generation prompts to personalize outreach at scale.

💳 Credit Usage: 4 credits per request.

🔗 Related Endpoints:
  • People Search — find the people (and their LinkedIn URLs) first (0.5/result)
  • Export Single Person with Email — their BounceBan-verified email (1 credit)
  • Reverse People Lookup — identify a person from an email/phone before analyzing them (0.5/request)

The header Content-Type: application/json must be included in the request.

Body Params
url
string
required
Defaults to https://www.linkedin.com/in/mahyar-mohsenpour
The person's full LinkedIn profile URL. Provide id or url.

https://www.linkedin.com/in/mahyar-mohsenpour
Responses

200
Personality Analysis API Response

Response body
object
Has additional fields

404
Not Found

Updated 4 months ago

Mobile Phone Finder API (V2 - Clay Compatible)
Reverse People Lookup API
Did this page help you?
Language

Shell

Node

Ruby

PHP

Python
Credentials
Header
X-TOKEN

1
curl --request POST \
2
     --url https://api.ai-ark.com/api/developer-portal/v1/people/analysis \
3
     --header 'accept: application/json' \
4
     --header 'content-type: application/json' \
5
     --data '
6
{
7
  "url": "https://www.linkedin.com/in/mahyar-mohsenpour"
8
}
9
'

Try It!


1
{
2
  "model": "SKILL_BASED",
3
  "source": {
4
    "headline": "Senior Software Engineer at Raisin with expertise in Full-Stack Development",
5
    "refId": "mahyar-mohsenpour",
6
    "skills": [
7
      "Nx",
8
      "Workbox",
9
      "Progressive Web Applications (PWAs)",
10
      "Distributed Systems",
11
      "Architecture",
12
      "Kanban",
13
      "Scrum",
14
      "System Monitoring",
15
      "Geographic Information Systems (GIS)",
16
      "Linux",
17
      "Jira",
18
      "Confluence",
19
      "Rspack",
20
      "Vue.js",
21
      "Playwright",
22
      "Vitejs",
23
      "Testing library",
24
      "Next.js",
25
      "GraphQL",
26
      "Redis"
27
    ],
28
    "summary": "I am a seasoned technologist with a diverse skill set encompassing both frontend and backend development, along with specialized expertise in data engineering and ML Ops. My journey in technology has seen me evolve from crafting elegant user interfaces to architecting robust backend systems and optimizing data workflows for machine learning applications. Whether it's designing user-friendly interfaces, architecting backend systems, optimizing data workflows, or deploying machine learning models, I bring a blend of creativity, precision, and technical expertise to every endeavor.\n\nIn backend development, I excel in designing and implementing scalable and efficient software architectures. Leveraging technologies like Node.js, AWS Lambda, Apache Kafka, PostgreSQL, MongoDB, and Redis, I've built resilient backend systems that power complex applications with ease. My commitment to code quality and reliability ensures that every component I develop is meticulously crafted and rigorously tested.\n\nIn the realm of data engineering, My experience includes designing and optimizing data pipelines using cutting-edge technologies such as Azure Data Factory, Azure Serverless Functions, MS SQL, Python, NumPy, and Pandas. I've automated processes, ensuring data accessibility, reliability, and performance, and facilitated seamless data integration across diverse sources.\n\nAs an ML Ops enthusiast, I've spearheaded initiatives to streamline machine learning model deployment and management processes. Leveraging Azure services, Kubernetes, Kapitan, GitLab CI/CD, Unstructured.io, Version Control Systems, and containerization techniques, I've established efficient pipelines for model training, testing, and deployment. My focus on continuous integration and deployment practices ensures that machine learning models are deployed with precision and efficiency.\n\nBeyond technology, I enjoy exploring new technologies and techniques to enhance my skill set and drive innovation in my work. While I spend a significant amount of time at my computer, I also value maintaining a healthy work-life balance. Weekends often find me swimming or immersed in a good book, rejuvenating my mind for the challenges ahead. My adaptability to new technologies and passion for innovation serve me well in navigating the ever-evolving landscape of technology."
29
  },
30
  "score": 98,
31
  "selling": {
32
    "email": {
33
      "closingLine": {
34
        "definition": "The final complete sentence in the email",
35
        "advice": "Simply outline the subsequent actions",
36
        "example": "Such as 'Are you able to chat tomorrow?'"
37
      },
38
      "gif": {
39
        "definition": "Any emoticons/smiley faces/GIFs/pictures in your correspondence",
40
        "advice": "N/A",
41
        "example": "None"
42
      },
43
      "subject": {
44
        "definition": "The title of the email",
45
        "advice": "Formal in nature",
Jump to Content
AI Ark
Home
Get Started
API Reference
MCP
CLI
AI Agents
Clay Templates

Search
CTRL-K
Filter
CTRL-/
Search
People Search API
post
People Preview
post
Company Search API
post
Job Post Search API
post
Create or Update a List
post
Export Single Person with Email
Export Single Person with Email
post
Export Single Person with Email (V2 - Clay Compatible)
post
Export People with Email
Export People with Email
post
Export People Results API
get
Export People Statistics
get
Export People Submissions
get
Export People Webhook Payload
Resend Export People Webhook
patch
Find Emails by Track ID
Find Emails by Track ID
post
Email Finder Results API
get
Email Finder Statistics
get
Email Finder Submissions
get
Find Emails Webhook Payload
Resend Email Finder Webhook
patch
Mobile Finder
Mobile Phone Finder API
post
Mobile Phone Finder API (V2 - Clay Compatible)
post
Intelligence
Personality Analysis API
post
Reverse People Lookup API
post
Credits
Fetch Your Credit
get
MCP
MCP Server
CLI
Command Line
Clay
Clay Templates
AI Agents
AI Agents (Complete Context)
Powered by 

Intelligence

Copy Page
Reverse People Lookup API
post
https://api.ai-ark.com/api/developer-portal/v1/people/reverse-lookup


Identifies a person from an email address or a mobile number: if a person with that email or number exists in the AI Ark database, you get back their full profile (name, title, company, LinkedIn, and more) — similar to a People Search result, excluding valid email and mobile phone. Useful for enriching inbound leads, newsletter signups, form fills, and CRM records where you only have an email or a phone number. A 404 means no profile with this email or number was found.
The search parameter contains the email address to look up and is the only request field.

💳 Credit Usage: 0.5 credits per request.

🔗 Related Endpoints:
  • Export Single Person with Email — get a BounceBan-verified email for the identified person (1 credit)
  • Mobile Phone Finder — get their mobile number (5 credits/result)
  • Personality Analysis — personalize your outreach to this person (4 credits)

📥 Filter value lists: industries.csv (919) · technologies.csv (16,000+) · departments-and-functions.csv (617). All other allowed values are listed inline in the field descriptions below.

Learn how to use this API to enrich leads inside Clay: Watch Video
Learn how to use this API inside Claude: Watch Video

Rate limits: they depend on your plan. Every response reports your limits and what is left of them in the X-RateLimit-* headers, and a 429 carries Retry-After — see Rate limits and quotas.

The header Content-Type: application/json must be included in the request.

Body Params
search
string
required
Defaults to bnorris@cnyric.org
The email address or the mobile number (international format, e.g. +14155550100) to look up — the only request field. Example: bnorris@cnyric.org.

bnorris@cnyric.org
Responses

200
Reverse People Lookup API Response

Response body
object
Has additional fields

404
Data not found

Updated 4 months ago

Personality Analysis API
Fetch Your Credit
Did this page help you?
Language

Shell

Node

Ruby

PHP

Python
Credentials
Header
X-TOKEN

1
curl --request POST \
2
     --url https://api.ai-ark.com/api/developer-portal/v1/people/reverse-lookup \
3
     --header 'accept: application/json' \
4
     --header 'content-type: application/json' \
5
     --data '
6
{
7
  "search": "bnorris@cnyric.org"
8
}
9
'

Try It!


1
{
2
  "id": "5f8583f4-e970-4efa-c429-f4c63a4cd2cf",
3
  "identifier": "bennorrisub",
4
  "profile": {
5
    "first_name": "Benjamin",
6
    "last_name": "Norris",
7
    "full_name": "Benjamin Norris",
8
    "headline": "School District Data Coordinator for the Central New York Regional Information Center",
9
    "title": "School District Data Coordinator",
10
    "picture": {
11
      "source": "https://s3.ai-ark.com/ark-person/images/5f8583f4-e970-4efa-c429-f4c63a4cd2cf.jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Date=20251021T102845Z&X-Amz-SignedHeaders=host&X-Amz-Expires=86400&X-Amz-Credential=HC2GZVQFT79BXWGX0GP2%2F20251021%2Fai-ark%2Fs3%2Faws4_request&X-Amz-Signature=0fedcb24b53b4775a137a028c762930d851abafff5c93ceb8f1558245bac8eb7"
12
    },
13
    "background": {
14
      "source": "https://media.licdn.com/dms/image/v2/C4E16AQFXEpltv0W3aA/profile-displaybackgroundimage-shrink_200_800/profile-displaybackgroundimage-shrink_200_800/0/1631321640721?e=1756944000&v=beta&t=hTM66u5gRjPTsJ4DbMVV3JamCtHMkDpUNMscxUqnixs"
15
    },
16
    "birth_date": "1600-09-24",
17
    "summary": null
18
  },
19
  "link": {
20
    "linkedin": "https://www.linkedin.com/in/bennorrisub",
21
    "twitter": null,
22
    "github": null,
23
    "facebook": null
24
  },
25
  "location": {
26
    "country": "United States",
27
    "state": "New York",
28
    "city": "Syracuse",
29
    "position": null,
30
    "default": "Syracuse, New York, United States, North America",
31
    "short": "Syracuse, New York"
32
  },
33
  "languages": {
34
    "primary_locale": {
35
      "country": "US",
36
      "language": "en"
37
    },
38
    "supported_locales": [
39
      {
40
        "country": "US",
41
        "language": "en"
42
      }
43
    ],
44
    "profile_languages": null
45
  },
