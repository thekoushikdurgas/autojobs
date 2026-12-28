# AutoJobs Security, Observability & DevOps Audit Report

**Auditor:** Agent 01 (`arch-auditor`)  
**Scope:** `backend/` and `frontend/` (Phase B Read-Only Audit)

---

## 1. Executive Summary

AutoJobs has strong baseline protections in place (SQLAlchemy ORM parameterization, zero `dangerouslySetInnerHTML`/`innerHTML` sinks in `frontend/src/`, Next.js security headers/CSP in `frontend/next.config.ts`, `SecretRedactionFilter` in `backend/app/logging_config.py`, and fail-closed `require_admin`/`get_current_user` dependencies in `backend/app/api/deps.py`). However, there are **5 high/medium-priority security & DevOps gaps** around SSRF in Playwright/LLM provider URLs, `X-Forwarded-For` rate-limit spoofing, TLS downgrade (`verify=False`), workspace secret hygiene, and process-local cache invalidation.

---

## 2. Findings & Severity

| Severity | Area | File / Location | Finding | Recommendation |
| --- | --- | --- | --- | --- |
| **High** | Secret Hygiene | `autojobs-ec2-key.pem`, `backend/.env` | EC2 SSH private key (`autojobs-ec2-key.pem`) sits in repo root; `backend/.env` contains production EC2 IP (`184.196.137.240`), DB password (`autojobs_dev_pass`), and live API keys. | Move `.pem` outside repo, rotate SSH key & DB password, and keep local `.env` pointed at local dev DB/Redis. |
| **High** | SSRF | `backend/app/adapters/playwright_adapter.py` | `PlaywrightHtmlAdapter.fetch_jobs()` validates `self.source_url` via `validate_public_url()` before launch, but does **not** install `page.route(...)` to block 302 redirects or subresource requests to `169.254.169.254` (EC2 IMDS) or localhost/RFC1918. | Add `page.route("**/*", ...)` calling `validate_public_url(..., resolve_dns=True)` and aborting non-public targets. |
| **Medium** | SSRF / TLS | `backend/app/forge/settings_store.py:456`, `backend/app/forge/llm_client.py:300` | User-configurable LLM provider `base_url` uses `httpx.AsyncClient` directly without `validate_public_url` (allowing authenticated SSRF if exposed beyond trusted admin). | Validate non-Ollama provider `base_url` via `validate_public_url` (with explicit localhost allowlist only for local Ollama). |
| **Medium** | Auth / Rate Limit | `backend/app/api/auth.py:30-32` | `_client_host()` trusts the first IP in `X-Forwarded-For` unconditionally, allowing attackers to bypass `LOGIN_MAX_ATTEMPTS=5` / registration rate limits by spoofing `X-Forwarded-For`. | Only trust `X-Forwarded-For` when `request.client.host` is a configured trusted proxy (e.g., Nginx/ALB). |
| **Medium** | TLS Verification | `backend/app/adapters/generic.py:109-121`, `backend/app/outreach/opensearch_service.py` | `fetch_html_response()` retries with `verify=False` on missing intermediate CA; `OPEN_SEARCH_SSL_SKIP_VERIFY=true` disables TLS verification for OpenSearch. | Prefer custom CA bundle (`SSL_CERT_FILE`) over `verify=False` and enable cert verification for OpenSearch. |
| **Low** | SSRF DNS TOCTOU | `backend/app/services/url_safety.py`, `http_client.py` | `validate_public_url()` defaults to `resolve_dns=False` on import/create, and `_validate_redirect` silently ignores `socket.gaierror`. | Fail closed on DNS errors in production and keep `resolve_dns=True` on all outbound scraper fetches. |
| **Low** | Multi-Worker Cache | `backend/app/services/cache.py`, `main.py` | `api_cache` is process-local `TTLCache`; scaling `api` beyond 1 worker will cause stale `auth:user:{id}` (300s) and `companies:list` (300s) across workers. | Keep `api` at 1 worker (current `docker-compose.yml`) or back `api_cache` invalidation with Redis pub/sub. |

---

## 3. Verified Clean / Positive Controls

- **XSS (`frontend/src/`)**: `0` occurrences of `dangerouslySetInnerHTML`, `innerHTML`, `eval(`, or `document.write`. `frontend/next.config.ts` enforces `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Strict-Transport-Security`, and `Content-Security-Policy` (note: `script-src` retains `'unsafe-inline'`).
- **SQL Injection (`backend/app/`)**: All queries use SQLAlchemy 2.0 ORM / bound parameters; `0` raw f-string SQL queries detected.
- **PII & Secret Logging (`backend/app/logging_config.py`)**: `SecretRedactionFilter` redacts Telegram `bot<id>:<token>`, `Authorization: Bearer ...`, `password=`/`secret=`/`token=`/`credential=` key-values, and `SECRET_KEY` before log emission.
- **Observability & Worker/DB Health**:
  - `celery_app.py` runs a daemon heartbeat thread (`touch_worker_heartbeats` every 30s) so queue backlogs do not trigger false offline status.
  - `scheduler_tasks.py` runs `reap_stale_monitoring_runs` (120s) and `recover_pending_jobs` (120s).
  - `monitor_tasks.py` releases DB sessions before network I/O (`ADAPTER_FETCH_TIMEOUT_SECONDS=75`).
  - `database.py` uses `NullPool` for Celery and `pool_pre_ping=True` + `pool_recycle<=180` for FastAPI; `main.py` maps transient DB disconnects/timeouts to `503 Retry-After: 2`.
