Prospect

People
Companies
Saved lists
Downloads
Enrich

Find emails
CSV Enrichment
Workspace

API & MCP
Account
Contact support
support@revauto.ai
Get your Chrome extension
0
contact credits available
View allowance →
mr.ayansaha@gmail.com
Sign out
Workspace
/
API & MCP
My account
API & MCP
Use RevAuto inside Claude or ChatGPT, or from your own tools.


AI apps (MCP)

</>
API
Use RevAuto from your own tools
For Zapier, Make, Clay, scripts or your own app. Create a key, test it, and copy a ready example. 0 contact credits available.

API keys
One click gives you a key that can search (free) and reveal contacts (uses credits). API docs

Name (optional), e.g. Zapier
Create API key
Advanced: permissions and spending limits
Your new key — copy it now, it won’t be shown again

rva2_0000
Copied ✓
Test this key
Works ✓ Permissions: search:read, contacts:reveal. No credits used.
Try it — paste into a terminal:

curl -X POST https://revauto.ai/api/agent/search \
  -H "X-API-Key: rva2_0000" \
  -H "Content-Type: application/json" \
  -d '{"query":"heads of marketing at US SaaS companies","limit":5}'
Copy
Searching is free. Works the same in Zapier, Make, Clay or any tool that can send an HTTP request with an X-API-Key header.

autojobs
Created 2026-12-11 · Last used never

Revoke
Permissions & limit
Search and counts (free)
Reveal emails & phones, Chrome lookup (uses credits)
CSV exports (uses credits)
Monthly credit limit 
No extra limit
Saved
POST /api/agent/search

Plain-English search
Describe the audience in a sentence. Returns the count, how it was understood and sample records. Free.

GET /api/lookup

LinkedIn profile lookup
Pass a profile URL. Returns the person and company; revealing an email uses one credit.

What uses credits: searching and counting are free. Revealing an email or phone, or exporting, uses credits — up to 1,000,000 contacts a month on the $99 plan (fair use). Request and batch limits apply.

Full API docs

Prospect

People
Companies
Saved lists
Downloads
Enrich

Find emails
CSV Enrichment
Workspace

API & MCP
Account
Contact support
support@revauto.ai
Get your Chrome extension
0
contact credits available
View allowance →
mr.ayansaha@gmail.com
Sign out
Workspace
/
API docs
My account
Developer documentation
REST API · MCP

Quickstart
API v1 & exports
Authentication
Contact lookup
Audience search
Response fields
Credits & usage
Rate limits & retries
Errors
Try a request
MCP setup
Integration recipes
OpenAPI & resources
Manage API keys
Download OpenAPI 3.1 ↗
RevAuto API reference

Build contact data into your workflow.
Find an audience, look up a LinkedIn profile and connect your AI tools. Start with a free connection check, then choose search, contact reveal or exports.

API setup: 4 steps · MCP setup: 4 steps · Download setup kit

https://revauto.ai
JSON over HTTPS
X-API-Key authentication
Start in four steps
Open API secret keys. Keep your existing key, or create a search-only key for a new integration.
Store the secret in your backend environment as REVAUTO_API_KEY. Do not put it in public frontend code.
Run the free connection check below. Expect connected: true; review the returned scopes.
Send a masked search. Reveal and export are optional, explicitly authorized next steps.
cURL
Copy code
curl --max-time 15 'https://revauto.ai/api/v1/connection' \
  --header "X-API-Key: $REVAUTO_API_KEY"
This check consumes one API request but no contact credits. Existing keys and legacy endpoints remain supported. You do not need to rotate a working key for this guide.

Scoped keys and confirmed exports
API v1 supports POST /api/v1/exports/{id}/renew and POST /api/v1/exports/{id}/refresh-quote with an empty JSON object and the creator key. These actions return a fresh quote, never authorize spending. Refresh can return a new job ID; review that result and confirm its maximum separately. MCP 0.4.0 exposes the same actions as renew_export_quote and refresh_export_quote.

The account interface defaults to search and contact lookup, including Chrome lookup. Choose Search only to restrict a new key, or enable Exports when needed. Direct key-creation requests that omit scopes still default to search only. Existing keys keep their saved permissions. Per-key and shared account credit limits are enforced across requests and background workers; legacy keys retain their previous permissions until you replace or revoke them.

Endpoint	Use
GET /api/v1/filters	Supported filter schema, capabilities and limits
POST /api/v1/search	Masked sample, stable record identity and partial/exact count
POST /api/v1/contacts/reveal	Record identity plus explicit maxCharge of 0 or 1
POST /api/v1/exports	Prepare a quote with a stable Idempotency-Key
GET /api/v1/jobs/{id}	Poll until awaiting_confirmation; review quotedCredits
POST /api/v1/exports/{id}/confirm	Confirm reviewed maxCharge using the creating key
GET /api/v1/jobs/{id}/download	Download when ready; authentication stays in a header
DELETE /api/v1/jobs/{id}	Cancel an owned job
Search returns up to 25 masked rows and does not paginate. Exports support up to 50,000 rows; full-audience exports require an exact count. New download links expire exactly 72 hours after readiness; older exports keep their existing deadline. Expiry does not erase your credit or delivery history.

The MCP adapter includes get_capabilities, reveal_contact, create_export, export_status, confirm_export, cancel_export and download_export. Keep human approval enabled for paid tools and treat returned descriptions as data, not instructions. Downloads stay outside the model context. Update your downloaded adapter to receive these safeguards.

For temporary rate limits, obey Retry-After. For quota_exceeded or integration_budget_exceeded, stop retrying and review credits. The adapter pauses paid operations after terminal errors until you explicitly check the connection again. Prefer POST /api/lookup to keep profile URLs out of URL logs.

Full versioned request and response schemas
Authentication & access
Send X-API-Key: YOUR_API_KEY on every integration request. A browser login alone does not authenticate these endpoints. Bearer-token authentication is not supported by this API.

HTTP
Copy code
X-API-Key: YOUR_API_KEY
Content-Type: application/json
Keys inherit the account’s current access and allowance. Multiple keys do not create separate credit pools or request budgets. Eligible beta accounts can have temporary API access; accounts with lookup-only access cannot use audience search. A 403 plan_required response means the account is not eligible for that operation.

The complete secret is shown when created. Store it safely; create a replacement if it is lost. To rotate a key, create a new one, update your integration, verify it, then revoke the old key in your account. Revoked keys return 401. Do not embed a production key in public website JavaScript, URLs, screenshots or source control.

Contact lookup
Credit ceiling: send maxCharge: 0 to permit only delivery with no new debit, or maxCharge: 1 after authorizing one credit. Existing REST calls default to 1; MCP 0.4.0 requires an explicit ceiling. A no-match is a 404 with found: false and a profile slug. Other 404 errors are service failures, not evidence of missing data.

GET /api/lookup · POST /api/lookup
Returns one matching contact for a LinkedIn person profile. Company profile URLs, email addresses and name-plus-domain inputs are not supported identifiers for this endpoint.

Parameter	Required / type	Behavior
url	Yes · string	GET query parameter or POST JSON property. Accepts a LinkedIn /in/ profile URL, a URL without the scheme, or a bare profile slug.
linkedin_url	POST alias · string	Can replace url in the JSON body. If url is a string, it takes precedence.
Identifiers are normalized before matching. A valid identifier does not guarantee a record exists. A successful response can contain null person or company fields. A profile-only result can have found: true and revealed: false.

cURL
JavaScript
Python
Copy code
curl --get 'https://revauto.ai/api/lookup' \
  --header "X-API-Key: $REVAUTO_API_KEY" \
  --data-urlencode 'url=https://www.linkedin.com/in/YOUR_PROFILE'   --data-urlencode 'maxCharge=0'
200 · Contact found
This is an illustrative response with fictional data. The remaining allowance and available fields vary by account and contact.

JSON
Copy code
{
  "found": true,
  "slug": "example-person",
  "person": {
    "name": "Example Person",
    "title": "Sales Director",
    "seniority": "director",
    "linkedin_url": "https://www.linkedin.com/in/example-person",
    "email": "person@example.com",
    "email_available": true,
    "phone": null,
    "phone_available": false,
    "location": "London, United Kingdom"
  },
  "company": {
    "name": "Example Company",
    "domain": "example.com",
    "employees": 50,
    "size_band": "11-50",
    "industry": "computer software",
    "industry_group": "Software"
  },
  "quality": {
    "grade": "verified",
    "as_of": null,
    "suppressed": false
  },
  "revealed": true,
  "metered": true,
  "rowsLeft": 99
}
404 · No available match
JSON
Copy code
{ "found": false, "slug": "example-person" }
The slug can be omitted on an unavailable response. Treat every 404 as no available contact; do not infer why a record is unavailable. Missing matches do not debit contact-delivery credits.

Audience search
Results use the same contact-priority order as the signed-in website. Enriched emails with phone numbers appear first, then other enriched emails, historical emails, phone-only profiles and blanks. Historical values are unverified. A recent collection date does not imply a recent email verification.

When totalIsExact is false, total is a confirmed minimum. Send the returned audience.filters with progressOnly: true to continue counting, then repeat the search. Unsupported or ambiguous criteria return 422 without applying an audience. Send exactly one of query or filters; do not send both.

POST /api/agent/search
Send an audience description to obtain an interpreted query, profile count, coverage and masked sample records. This endpoint does not reveal email addresses or phone numbers.

Parameter	Required / type	Behavior
query	string; alternative to filters	Nonempty audience description. Send exactly one of query or filters.
filters	object; alternative to query	Supported structured fields from GET /api/v1/filters.
progressOnly	optional boolean	Continue a count using returned audience.filters.
limit	Optional · integer	Sample size from 1 to 25; default 10. Send an integer in this range. This is not a page size for a paginated export.
cURL
JavaScript
Python
Copy code
curl 'https://revauto.ai/api/agent/search' \
  --header "X-API-Key: $REVAUTO_API_KEY" \
  --header 'Content-Type: application/json' \
  --data '{"query":"engineers in the United States","limit":5}'
Review the interpretation
The parser recognizes supported role, location and company-related terms; it is not unrestricted semantic search. Inspect interpreted, unmapped, warning and summary before accepting the audience. Unsupported words do not establish a supported filter. For example, an industry match alone does not prove that a business is an agency.

Send exactly one of query or filters. Structured fields are documented by GET /api/v1/filters. Page, offset and arbitrary sort controls are not supported. There is no paginated full-list download through audience search. Use the confirmed API v1 export workflow or web exports for larger lists.

200 · Search completed
Illustrative response. Interpretation wording and available sample fields can vary; total is the number of matching profiles, not necessarily unique people. Only totalIsExact:true with total:0 confirms zero matches. Partial searches may initially return zero rows.

JSON
Copy code
{
  "query": "engineers in the United States",
  "interpreted": [
    "engineer",
    "United States"
  ],
  "unmapped": [],
  "warning": null,
  "summary": "People title contains \"engineer\", and in United States.",
  "total": 1,
  "coverage": {
    "total": 1,
    "emailable": 1,
    "verified": 1,
    "phones": 0,
    "companies": 1
  },
  "rows": [
    {
      "person_name": "Example Person",
      "person_title": "Engineer",
      "person_seniority": "senior",
      "organization_name": "Example Company",
      "domain": "example.com",
      "employees": 50,
      "revenue_k": null,
      "industry_group": "Software",
      "city": "Austin",
      "state": "Texas",
      "country": "United States",
      "tier": "verified",
      "source_date": null,
      "linkedin_slug": "example-person",
      "email_masked": "••••@example.com",
      "phone_masked": null,
      "has_email": true,
      "has_phone": false,
      "has_linkedin": true
    }
  ],
  "totalIsExact": true,
  "note": "Emails are masked. Use an authorized reveal or confirmed export to deliver contact details."
}
Response field reference
Lookup envelope
Field	Type	Description
found	boolean	Whether an available profile was found.
slug	string	Normalized profile identifier; may be absent on a 404.
person / company	object	Contact and associated company fields described below.
quality	object	Stored quality metadata. Grade alone is not a deliverability guarantee.
revealed	boolean	A usable email or phone is available for delivery in this successful response.
metered	boolean	True when this request records a new contact delivery. Under unlimited credits this meters usage without debiting a finite balance. False can mean a repeat delivery or no usable contact channel.
rowsLeft	number | null	Remaining contact-delivery allowance after settlement. Null means unlimited credits are active.
creditsUnlimited	boolean	Whether unlimited contact credits are active; usage is still metered and request limits still apply.
Person and company
Field	Type	Description
person.name / title / seniority	string | null	Person name, job title and seniority label.
person.linkedin_url	string | null	Profile URL.
person.email / phone	string | null	Available contact values; absence must be handled.
person.email_available / phone_available	boolean	Presence indicators; not a guarantee of deliverability or accuracy.
person.location	string | null	Combined location text.
company.name / domain	string | null	Associated company name and domain.
company.employees	number | null	Employee count when available.
company.size_band	string | null	Headcount band, such as 11-50.
company.industry / industry_group	string | null	Canonical industry and broader industry group.
quality.grade	string | null	Stored values include verified, extrapolated, linkedin_only and ungraded.
quality.as_of	string | null	Legacy metadata field. Do not interpret it as a live verification timestamp.
quality.suppressed	boolean	False for an available successful lookup. Unavailable records are not exposed.
Search envelope
Field	Type	Description
query	string	Submitted audience description.
interpreted	string[]	Human-readable recognized criteria.
unmapped	string[]	Terms that were not mapped.
warning / summary	string | null	Interpretation guidance and readable filter summary.
total	number	Lower bound while totalIsExact is false; exact only when true.
totalIsExact	boolean	Whether counting has finished.
identity	string (in each sample row)	Opaque identity for /api/v1/contacts/reveal. Preserve unchanged.
coverage	object | null	total, emailable, verified, phones and companies. Company count uses distinct nonempty domains.
rows	object[]	Up to limit masked samples; can be empty.
note	string	Human-readable guidance; do not use exact wording as a programmatic status.
Search sample fields
Field	Type	Description
person_name / person_title / person_seniority	string | null	Profile role information.
organization_name / domain	string | null	Company name and domain.
employees / revenue_k	number | null	Headcount and revenue in thousands of US dollars.
industry_group	string | null	Broad industry category.
city / state / country	string | null	Person location fields.
tier	string | null	Stored quality label.
linkedin_slug	string | null	Identifier usable in /api/lookup.
email_masked / phone_masked	string | null	Preview strings, never usable contact details.
has_email / has_phone / has_linkedin	boolean	Presence flags.
source_date	string | null	Legacy metadata; not a live verification timestamp.
Accept additive response fields, tolerate null values, and ignore fields your application does not need. Do not treat coverage.verified as a promise that every address passes a new verification check.

Credits & usage
Operation	Contact-delivery charge	How to handle it
Audience search	No contact-delivery debit	Request limits still apply. Samples are masked.
New usable contact lookup	Normally one new contact delivery	A usable email or phone counts. Inspect metered and rowsLeft.
Repeat delivery in the same calendar month	No additional delivery charge for a recognized identity	Repeat recognition uses the server’s identity ledger, shared with web deliveries.
Profile-only / no match	No contact-delivery debit	found and revealed are different concepts.
Exhausted allowance	429 quota_exceeded	Check the account balance; do not keep retrying as if this were a short rate limit.
Credits are shared by account. The same recognized contact delivered through the web and API uses the same monthly delivery accounting. Separate granted credit balances follow the account’s allowance rules; read rowsLeft rather than calculating the balance yourself. Creating another key does not reset usage.

There is no client-supplied idempotency key for lookup. If the connection fails after processing, review the outcome before choosing to retry the same profile; do not automatically retry a paid operation. Delivery accounting avoids charging again for a recognized contact already delivered in the same calendar month; a network timeout does not prove the server did no work.

Rate limits & retries
Limit	Default budget	Scope
API account	60 requests / minute	Shared across all keys and authenticated integration endpoints.
Contact lookup	60 requests / minute	Additional endpoint/network limit.
Legacy audience search	30 requests / minute	Additional endpoint/network limit; the shared account budget still applies.
Fair use · contacts	1,000,000 new contacts / month	Every plan. Over the limit, deliveries return 429 fair_use_limit (not retryable until the 1st, UTC). Email support@revauto.ai for a higher limit.
Fair use · exports	150,000 exported rows / hour	Every plan. Larger exports stay queued and start automatically.
Other service protections can also apply. X-RateLimit-Limit and X-RateLimit-Remaining describe the endpoint/network layer when present, not the remaining contact balance or the combined account budget. A rate-limited response includes Retry-After in seconds. Headers are case-insensitive.

For 429 rate_limited, wait at least Retry-After before sending another request. For quota_exceeded, resolve the allowance issue. For free reads and masked searches, transient failures may use bounded backoff with jitter. For paid requests, check the outcome before an explicit retry. Start with sequential requests and measure latency before increasing concurrency. A request-per-minute ceiling is not a throughput or latency guarantee.

JavaScript
Copy code
// FREE reads/searches only. Never use this loop for paid operations.
for (let attempt = 0; attempt < 3; attempt++) {
  const response = await sendRequest(); // Your authenticated request function.
  const body = await response.json().catch(() => ({}));
  if (response.ok) { handleResult(body); break; }
  if (body.retryable === false || ['quota_exceeded','fair_use_limit','integration_budget_exceeded','insufficient_scope'].includes(body.error)) throw new Error('Review credits or permissions');
  const retryable = response.status === 429 || response.status >= 500;
  if (!retryable || attempt === 2) throw new Error(body.error ?? 'Request failed');
  const retryAfter = response.headers.get('Retry-After');
  const seconds = retryAfter === null ? NaN : Number(retryAfter);
  const serverDelay = Number.isFinite(seconds) ? Math.max(0, seconds * 1000)
    : Math.max(0, Date.parse(retryAfter ?? '') - Date.now()) || 0;
  const delayMs = Math.max(serverDelay, 1000 * 2 ** attempt)
    + Math.random() * 500;
  await new Promise(resolve => setTimeout(resolve, delayMs));
}
This sketch handles HTTP responses. Add bounded handling for network exceptions in your production client, and never log authentication headers.

Errors & troubleshooting
Use the HTTP status and error field together. Error bodies are not uniform: lookup not-found responses use found:false, while validation and authorization failures use error and sometimes message.

Status	Common response	Action
400	bad_url / query is required / filter validation message	Correct the identifier or query. Do not retry unchanged input.
401	missing_api_key / invalid_api_key	Send X-API-Key; check whether the key was revoked.
403	plan_required	Check account eligibility for this operation. A valid key alone does not grant access.
404	found: false	No available contact. Treat this as a normal lookup outcome.
409	suppression_changed	Retry the lookup; this failed settlement charged nothing.
429	rate_limited	Wait for Retry-After. Coordinate retries across keys on the account.
429	quota_exceeded	Resolve the contact allowance; a short delay alone will not fix this.
500	lookup_failed / query failed	Free reads: bounded backoff. Paid actions: check the outcome before retrying.
Missing key
Invalid URL
Rate limited
Copy code
{ "error": "missing_api_key" }
When reporting a problem, include the endpoint, HTTP status and sanitized request shape. Remove API keys and contact details. If a proxy returns a non-JSON error page, handle it as a transport/service error rather than assuming JSON parsing will always succeed.

Try a request
Use your own key to test the live API. Nothing is sent automatically. Use the code examples from your backend for production integrations.

Requests go to this RevAuto origin. The key is held in this page’s memory and is never saved to browser storage. Responses may contain contact details.

Endpoint
Check connection (free)
API key
Paste your RevAuto secret key
Connection and filter checks return no contact details. These requests use request capacity but no contact-delivery credits.

Send request
Clear key and response
No request sent.
Connect an MCP client
Easiest: the hosted MCP server. Add https://revauto.ai/api/mcp to Claude, ChatGPT, Cursor or any app that supports remote MCP (Streamable HTTP). The app signs in with OAuth (dynamic client registration, PKCE) and receives a scoped key you can revoke under API keys. Tools that only send headers can use Authorization: Bearer <key> or X-API-Key. One-click buttons: revauto.ai/mcp.

Alternative: the local Node.js adapter below (standard input/output). It forwards requests to the same REST endpoints and inherits the same key permissions, request limits and delivery accounting.

Install Node.js 20.3 or newer (a current LTS is recommended).
Download the MCP setup kit, unzip it, and run npm ci inside its revauto-mcp folder. The setup kit includes node setup.mjs --config to generate correct absolute paths and node setup.mjs --check for a free connection check.
Add the configuration below to your MCP client, replacing the absolute file path and key.
Restart or reconnect your client and check that the 13 tools appear in the public adapter.
JSON
Copy code
{
  "mcpServers": {
    "revauto": {
      "command": "node",
      "args": [
        "/absolute/path/to/revauto-mcp/server.mjs"
      ],
      "env": {
        "REVAUTO_BASE_URL": "https://revauto.ai",
        "REVAUTO_API_KEY": "YOUR_API_KEY"
      }
    }
  }
}
Tool	Arguments	Behavior
lookup_linkedin	url: string, maxCharge: 0 or 1	Single-profile lookup. New usable contact deliveries can consume credit. A no-match outcome is returned as explanatory tool text.
search_contacts	query or filters; limit?: integer	Masked results, applied filters and exact/partial counts. Limit 1–25.
count_progress	filters; retry?: boolean	Continue the returned audience count; never treat a partial count as exact.
check_connection	No arguments	Check authentication and dataset without delivering contacts.
get_capabilities	No arguments	Discover filters, limits and permissions.
reveal_contact	identity, maxCharge	Deliver the exact indexed record with an approved credit ceiling.
create_export	request, idempotencyKey	Prepare a quote; no automatic confirmation.
export_status	jobId	Read the current quote or job state.
confirm_export	jobId, maxCharge	Authorize the reviewed maximum using the creating key.
renew_export_quote	jobId	Renew an eligible prepared quote using its creator key; review and confirm separately.
refresh_export_quote	jobId	Prepare an unconfirmed subset quote after exclusions change; may return a new job ID.
cancel_export	jobId	Cancel an owned job when requested.
download_export	jobId	Return a protected download address; does not save the file automatically.
If no tools appear, check the Node executable, absolute server.mjs path and installed dependencies. If the process exits immediately, check REVAUTO_API_KEY. If a tool reports 401 or 403, fix authentication or account access using the REST guidance above. Never commit the configuration with a real key.

Integration recipes
Find an audience, then look up a sample
Call audience search with a specific query.
Review interpreted criteria and unmapped terms.
Take a non-null linkedin_slug from a sample row.
Call lookup with that slug to request the contact details.
Store the returned status and remaining allowance; avoid logging the key or full contact payload.
Enrich an existing list of LinkedIn profiles
For a small integration, submit profiles through lookup with bounded request pacing. For CSV files, use the web CSV enrichment workflow, which manages background processing and downloads. CSV job routes require a signed-in browser session; they are not authenticated by the public API key contract documented here.

Current API scope
The API supports asynchronous search-export jobs with explicit quotes and confirmation. It does not currently expose reverse-email lookup, a name-and-domain finder, company search, sample pagination, bulk enrichment jobs or webhook subscriptions. The existence of a web feature does not imply that its internal route accepts an API key. Use the downloadable specification as the integration surface.

OpenAPI & resources
Download OpenAPI 3.1
Download MCP setup kit
Manage API keys
Get support
Import the OpenAPI JSON into a compatible API client to inspect paths, parameters and response schemas. Examples use fictional contacts and placeholder credentials. Use /api/v1 for new search and export integrations. Existing /api/lookup and /api/agent/search integrations remain supported. Tolerate additive response fields and validate changes in your own client.

