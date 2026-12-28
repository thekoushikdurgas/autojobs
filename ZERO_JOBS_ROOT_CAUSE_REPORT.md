# AutoJobs Zero-Jobs Root Cause Classification Report

- **Audit Timestamp (UTC):** `2026-12-27T07:32:37.944819+00:00`
- **Source Data:** `company_audit_baseline.json` (from `backend/data/backups/20261219_223425/autojobs_backup.sqlite`) & `website_scrape_error.md`
- **Total Zero-Job Companies:** **649** / 1228 (Reconciled: `PASS`)

> **Note on Backup vs Live Error Snapshot (`website_scrape_error.md`):** `website_scrape_error.md` captured 493 failing sources from live PostgreSQL (including 161 `403` and 105 `404`), whereas the `20261219_223425` backup reflects `company_sources` after some sources were disabled or cleared. Both datasets show the exact same structural failure modes: `630 / 649` (97.1%) zero-job companies are on `generic_html`.

## 1. Classification Breakdown (All 649 Zero-Job Companies)

| Category | Count | Share | Description |
| --- | ---: | ---: | --- |
| `http_200_zero_jobs_spa_or_unmatched_dom` | 214 | 33.0% | HTTP 200 returned on `generic_html` with 0 extracted jobs (JS SPA shell, soft-block, or unmatched DOM recorded as clean success) |
| `http_403_waf` | 111 | 17.1% | HTTP 403 Forbidden (Cloudflare/Akamai/bot WAF block) |
| `http_404_not_found` | 87 | 13.4% | HTTP 404 Not Found (wrong or moved `/careers` URL) |
| `ssl_tls_error` | 64 | 9.9% | SSL/TLS certificate verification or handshake failure |
| `connect_timeout` | 64 | 9.9% | TCP/HTTP ConnectTimeout (host unreachable, firewall-dropped, or legacy domain) |
| `dns_resolution_failed` | 37 | 5.7% | DNS lookup failure (`Errno -2/-3/-5` — defunct/acquired domain or missing apex A record) |
| `connection_reset_or_refused` | 24 | 3.7% | TLS/TCP connection reset or `RemoteProtocolError` (WAF fingerprint block / dropped socket) |
| `ats_api_zero_open_jobs` | 18 | 2.8% | Structured ATS API (`smartrecruiters`/`ashby`/`lever`/`greenhouse`) returned 0 jobs |
| `http_429_rate_limit` | 12 | 1.8% | HTTP 429 Too Many Requests rate-limit |
| `read_timeout_spa` | 5 | 0.8% | HTTP ReadTimeout (>20s) on heavy JS/WAF tarpit |
| `http_5xx_origin_error` | 5 | 0.8% | HTTP 5xx origin/Cloudflare error (`500`/`503`/`522`/`526`) |
| `http_4xx_other_or_redirect` | 3 | 0.5% | Other HTTP 4xx (`401`/`406`) or redirect loop |
| `other_scrape_error` | 3 | 0.5% | other_scrape_error |
| `ssrf_blocked_ip` | 1 | 0.2% | Blocked by SSRF check (`UnsafeURLError`, e.g., DNS returned non-public IP `1:1:1:1:1:1:1:1`) |
| `no_sources` | 1 | 0.2% | Company has 0 `CompanySource` rows |

## 2. Representative Samples per Category (Top 5 each)

### `http_200_zero_jobs_spa_or_unmatched_dom` (214)
- **#55 Kroger** (`generic_html`, `healthy`): `HTTP 200 succeeded with 0 jobs extracted (SPA shell / soft-block / unmatched DOM)`
- **#66 Microsoft** (`generic_html`, `healthy`): `HTTP 200 succeeded with 0 jobs extracted (SPA shell / soft-block / unmatched DOM)`
- **#77 Comcast** (`generic_html`, `healthy`): `HTTP 200 succeeded with 0 jobs extracted (SPA shell / soft-block / unmatched DOM)`
- **#81 UPS** (`generic_html`, `healthy`): `HTTP 200 succeeded with 0 jobs extracted (SPA shell / soft-block / unmatched DOM)`
- **#87 Energy Transfer Equity** (`generic_html`, `healthy`): `HTTP 200 succeeded with 0 jobs extracted (SPA shell / soft-block / unmatched DOM)`

### `http_403_waf` (111)
- **#79 United Technologies** (`generic_html`, `disabled`): `HTTPStatusError: Client error '403 Forbidden' for url 'https://careers.rtx.com/'`
- **#104 American Airlines Group** (`generic_html`, `disabled`): `HTTPStatusError: Client error '403 Forbidden' for url 'https://aa.com/careers'`
- **#127 INTL FCStone** (`generic_html`, `disabled`): `HTTPStatusError: Client error '403 Forbidden' for url 'https://www.stonex.com/en-us/'`
- **#128 Massachusetts Mutual Life Insurance** (`generic_html`, `disabled`): `HTTPStatusError: Client error '403 Forbidden' for url 'https://www.massmutual.com/careers'`
- **#142 Avnet** (`generic_html`, `disabled`): `HTTPStatusError: Client error '403 Forbidden' for url 'https://avnet.com/careers'`

### `http_404_not_found` (87)
- **#39 Berkshire Hathaway** (`generic_html`, `disabled`): `HTTPStatusError: Client error '404 Not Found' for url 'https://berkshirehathaway.com/careers'`
- **#83 Aetna** (`generic_html`, `disabled`): `HTTPStatusError: Client error '404 Not Found' for url 'https://www.aetna.com/careers'`
- **#121 DuPont** (`generic_html`, `disabled`): `HTTPStatusError: Client error '404 Not Found' for url 'https://dupont.com/careers'`
- **#160 Capital One Financial** (`generic_html`, `disabled`): `HTTPStatusError: Client error '404 Not Found' for url 'https://www.capitalone.com/careers/'`
- **#163 Raytheon** (`generic_html`, `disabled`): `HTTPStatusError: Client error '404 Not Found' for url 'https://www.raytheon.com/careers'`

### `ssl_tls_error` (64)
- **#138 Time Warner** (`generic_html`, `disabled`): `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: Hostname mismatch, certificate is not valid for 'www.warnermedia.com'. (_ssl.c:1011)`
- **#164 Time Warner Cable** (`generic_html`, `disabled`): `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: Hostname mismatch, certificate is not valid for 'twc.com'. (_ssl.c:1011)`
- **#186 Devon Energy** (`generic_html`, `disabled`): `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1011)`
- **#194 Hartford Financial Services Group** (`generic_html`, `disabled`): `ConnectError: [SSL: SSLV3_ALERT_HANDSHAKE_FAILURE] ssl/tls alert handshake failure (_ssl.c:1011)`
- **#202 CenturyLink** (`generic_html`, `disabled`): `ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1011)`

### `connect_timeout` (64)
- **#155 EMC** (`generic_html`, `disabled`): `ConnectTimeout:`
- **#203 Altria Group** (`generic_html`, `disabled`): `ConnectTimeout:`
- **#207 ConAgra Foods** (`generic_html`, `disabled`): `ConnectTimeout:`
- **#231 Monsanto** (`generic_html`, `disabled`): `ConnectTimeout:`
- **#244 Kellogg** (`generic_html`, `disabled`): `ConnectTimeout:`

### `dns_resolution_failed` (37)
- **#103 CHS** (`generic_html`, `disabled`): `ConnectError: [Errno -2] Name or service not known`
- **#131 Twenty-First Century Fox** (`generic_html`, `disabled`): `ConnectError: [Errno -5] No address associated with hostname`
- **#398 TravelCenters of America** (`generic_html`, `disabled`): `ConnectError: [Errno -2] Name or service not known`
- **#448 AK Steel Holding** (`generic_html`, `disabled`): `ConnectError: [Errno -5] No address associated with hostname`
- **#452 Cablevision Systems** (`generic_html`, `disabled`): `ConnectError: [Errno -5] No address associated with hostname`

### `connection_reset_or_refused` (24)
- **#107 Delta Air Lines** (`generic_html`, `disabled`): `ConnectError: All connection attempts failed`
- **#145 Exelon** (`generic_html`, `disabled`): `ConnectError: All connection attempts failed`
- **#196 Anadarko Petroleum** (`generic_html`, `disabled`): `ConnectError: All connection attempts failed`
- **#199 Kraft Foods Group** (`generic_html`, `disabled`): `ConnectError: All connection attempts failed`
- **#233 Genuine Parts** (`generic_html`, `disabled`): `ConnectError: All connection attempts failed`

### `ats_api_zero_open_jobs` (18)
- **#113 United Continental Holdings** (`smartrecruiters`, `healthy`): `Structured ATS (smartrecruiters) succeeded with 0 open jobs`
- **#133 Sears Holdings** (`smartrecruiters`, `healthy`): `Structured ATS (smartrecruiters) succeeded with 0 open jobs`
- **#174 Kimberly-Clark** (`smartrecruiters`, `healthy`): `Structured ATS (smartrecruiters) succeeded with 0 open jobs`
- **#228 Office Depot** (`smartrecruiters`, `healthy`): `Structured ATS (smartrecruiters) succeeded with 0 open jobs`
- **#234 Omnicom Group** (`smartrecruiters`, `healthy`): `Structured ATS (smartrecruiters) succeeded with 0 open jobs`

### `http_429_rate_limit` (12)
- **#89 Prudential Financial** (`generic_html`, `failing`): `TransientHTTPError: HTTP 429 from https://prudential.com/careers`
- **#109 HCA Holdings** (`generic_html`, `failing`): `TransientHTTPError: HTTP 429 from https://hcahealthcare.com/careers`
- **#425 Live Nation Entertainment** (`generic_html`, `failing`): `TransientHTTPError: HTTP 429 from https://livenation.com/careers`
- **#483 Asbury Automotive Group** (`generic_html`, `failing`): `TransientHTTPError: HTTP 429 from https://asburyauto.com/careers`
- **#560 Constellation Brands** (`generic_html`, `failing`): `TransientHTTPError: HTTP 429 from https://cbrands.com/careers`

### `read_timeout_spa` (5)
- **#106 Best Buy** (`generic_html`, `disabled`): `ReadTimeout:`
- **#323 MGM Resorts International** (`generic_html`, `disabled`): `ReadTimeout:`
- **#551 Raymond James Financial** (`generic_html`, `disabled`): `ReadTimeout:`
- **#621 KeyCorp** (`generic_html`, `disabled`): `ReadTimeout:`
- **#825 Sigma-Aldrich** (`generic_html`, `disabled`): `ReadTimeout:`

### `http_5xx_origin_error` (5)
- **#141 Tech Data** (`generic_html`, `disabled`): `TransientHTTPError: HTTP 503 from https://techdata.com/careers`
- **#616 Envision Healthcare Holdings** (`generic_html`, `disabled`): `TransientHTTPError: HTTP 500 from https://evhc.net/careers`
- **#885 PriceSmart** (`generic_html`, `disabled`): `TransientHTTPError: HTTP 500 from https://pricesmart.com/careers`
- **#904 Maxim Integrated Products** (`generic_html`, `disabled`): `TransientHTTPError: HTTP 522 from https://maximintegrated.com/careers`
- **#912 Cimarex Energy** (`generic_html`, `disabled`): `TransientHTTPError: HTTP 526 from https://cimarex.com/careers`

### `http_4xx_other_or_redirect` (3)
- **#75 State Farm Insurance Cos.** (`generic_html`, `disabled`): `HTTPStatusError: Client error '401 Unauthorized' for url 'https://www.statefarm.com/careers'`
- **#733 Cooper-Standard Holdings** (`generic_html`, `disabled`): `HTTPStatusError: Redirect response '307 Temporary Redirect' for url 'https://cooperstandard.com/careers'`
- **#1069 Indian Oil Corporation Ltd.** (`generic_html`, `disabled`): `HTTPStatusError: Redirect response '307 Temporary Redirect' for url 'https://iocl.com/latest-job-opening'`

### `other_scrape_error` (3)
- **#276 Facebook** (`generic_html`, `disabled`): `HTTPStatusError: Client error '400 Bad Request' for url 'https://www.facebook.com/login/?next=https%3A%2F%2Fwww.facebook.com%2Fcareers'`
- **#673 Sally Beauty Holdings** (`generic_html`, `disabled`): `HTTPStatusError: Client error '410 Gone' for url 'https://www.sallybeauty.com/careers.html'`
- **#716 Cerner** (`generic_html`, `disabled`): `ReadError:`

### `ssrf_blocked_ip` (1)
- **#111 Tesoro** (`generic_html`, `disabled`): `UnsafeURLError: Blocked non-public IP address: 1:1:1:1:1:1:1:1`

### `no_sources` (1)
- **#1228 CGI** (`none`, `no_sources`): `No CompanySource row registered`

## 3. Full Machine-Readable Dataset

All **649** classified zero-job companies are exported in `zero_jobs_classification.json`.
