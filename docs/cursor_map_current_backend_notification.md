# Map current backend notification pipeline
_Exported on 9/27/2026 at 08:56:30 GMT+5:30 from Cursor (3.22.7)_

---

**User**

Project at e:\ayan\formsadda\coleage_notification (monorepo; backend is FastAPI + Strawberry GraphQL + SQLAlchemy async + Celery). MANDATORY rule: before using Read/Grep/Glob, run graphify first, e.g. `graphify query "notification pipeline dedup content delivery" --graph backend/graphify-out/graph.json` from repo root (shell is PowerShell). Then use Read/Grep as needed. Do not modify any files.

Thoroughness: very thorough. Map the CURRENT notification flow end to end in backend/app and report:
1. Files and function names for: crawler -> extractor -> dedup (workers/dedup/task.py check_and_save_notification) -> content generation (workers/content/task.py generate_content, services ai_generator) -> delivery (workers/delivery/task.py trigger_delivery). Include what each step reads/writes.
2. Models: Notification, Article, Subscription, User, DeliveryLog, and any user preference / quiet hours / consent / rate limit fields. List columns briefly and enums (NotificationType, NotificationChannel, statuses).
3. Whether anything already exists for: relevance scoring, urgency/priority, suppression, per-user decisions, quiet hours, rate limiting, content validation, push/in-app/digest channels, feedback (opens/clicks), analytics, evaluation. Search for files like services/*decision*, *policy*, *jev*, *validator*, *state*, analytics.
4. LLM service layer: services/llm/ base/factory/omnirouter, how prompts are called, whether JSON/structured outputs are used.
5. Celery queues and celery_app.py routing and beat schedule.
6. Alembic migrations dir and latest revision id/file.
7. backend/tests layout.
8. Existing docs in backend/docs besides prompts/.
Return concise structured findings with file paths and line numbers.

---

**Cursor**

Mapping the notification pipeline end-to-end. Starting with graphify queries, then targeted file reads.


## 1. End-to-end notification pipeline (current)

### Flow overview

```
Beat (scheduler) ──► discover/crawl ──► extract ──► _check_and_save (dedup) ──► generate_content ──► publish ──► trigger_delivery
         │                    │              │                    │                      │              │
   poll_due_scheduled    Organisation    Notification         Notification+Article    PUBLISHED    DeliveryLog+email/webhook
   (primary path)        CrawlLog        (DRAFT)              quality gates
```

**Note:** Extractor and discovery call `_check_and_save()` **inline** (same process as extract worker). The Celery task `check_and_save_notification` exists but is not queued from the main crawl path.

---

### Step 0 — Scheduling / crawl entry

| File | Functions | Reads | Writes |
|------|-----------|-------|--------|
| `backend/app/workers/celery_app.py` L95–125 | Beat schedule | `settings.LEGACY_BEAT_CRAWL_ENABLED` | — |
| `backend/app/workers/scheduler/task.py` L14–56 | `poll_due_scheduled_tasks`, `_poll_due`, `execute_scheduled_task` | `ScheduledTask`, `ScheduledTaskRun` | Enqueues `execute_scheduled_task` → discovery/crawl (queue `crawl`) |
| `backend/app/workers/crawler/task.py` L7–40 | `crawl_all_sources`, `_crawl_all_sources` | `Organisation` (active) | Queues `crawl_source` (legacy, opt-in) |
| `backend/app/workers/discovery/task.py` L32–40, L55+ | `_queue_html_extract`, `discover_site_pages` | `Organisation`, `OrganisationPage` | Queues `extract_from_html` (queue `extract`); uses `LOW_RELEVANCE_SCORE_THRESHOLD` for page scoring (L293, L651, L894) |

---

### Step 1 — Crawler

**File:** `backend/app/workers/crawler/task.py`

| Function | Lines | Reads | Writes / side effects |
|----------|-------|-------|----------------------|
| `crawl_source` / `_crawl_source` | L43–198 | `Organisation`, latest `Notification` (published) | Updates `Organisation.last_content_hash`, `last_crawled_at`; inserts `CrawlLog`; marks up to 5 published notifications `needs_verification=True`, appends `update_log`; saves HTML via `resource_storage_service.save_org_resource`; on change → queues `extract_from_html` (L167–170, queue `extract`) |
| `crawl_all_sources` | L7–40 | Active `Organisation` | Queues `crawl_source` per org (skips orgs with `last_full_discovery_at`) |
| `deep_crawl_source` | (imported L87) | — | AI discovery when no `crawl_url`; re-queues `crawl_source` |

**Helpers:** `backend/app/workers/crawler/change_detector.py` — `compute_content_hash` (L46+), `has_changed`, `extract_notification_links`, `extract_page_text`; `backend/app/workers/crawler/http_client.py` — `fetch_url`.

---

### Step 2 — Extractor

**File:** `backend/app/workers/extractor/task.py`

| Function | Lines | Reads | Writes / side effects |
|----------|-------|-------|----------------------|
| `extract_from_html` / `_extract_from_html` | L7–190 | `Organisation`; fetches live HTML if empty; page text/links | Quality filters (`is_title_rejected`, `is_nav_dump_text`, `is_stale_notice`); calls `ai_extract` / `ai_extract_bulk` / `rule_based_extract_from_html`; **`await _check_and_save(extracted)`** (L77); increments page counter via `increment_page_notifications_found` |

**AI extraction:** `backend/app/workers/extractor/ai_extractor.py`
- `ai_extract` L200–314 — OmniRouter JSON extraction + priority/confidence; fallback to main LLM
- `ai_extract_bulk` L317+ — multi-item page extraction

**Alternate path:** `backend/app/workers/discovery/task.py` L823–951 — PDF/page resources → `_check_and_save` directly.

---

### Step 3 — Dedup / save

**File:** `backend/app/workers/dedup/task.py`

| Function | Lines | Reads | Writes / side effects |
|----------|-------|-------|----------------------|
| `check_and_save_notification` | L5–15 | — | Celery wrapper → `_check_and_save` |
| `_check_and_save` | L18–82 | `notification_data` dict | Quality gate (L39–57); **`notification_service.create_notification`** (L61–63); commits `Notification`; if `CONTENT_GENERATION_ENABLED` → `generate_content.apply_async` (L80, queue `content`); else `finalize_without_content` + optional `queue_delivery` |

**Dedup logic:** `backend/app/services/notification_service.py` L264–372
- SHA256 `content_hash` exact match (L268–275)
- Fuzzy title duplicate via `_find_fuzzy_duplicate` (L277–279)
- Creates `Notification` status `DRAFT`, sets slug/hub/category/quality_score

**Pipeline helpers:** `backend/app/services/notification_pipeline.py`
- `queue_delivery` L54–60 → `trigger_delivery.apply_async` (queue `delivery`)
- `finalize_without_content` L63–128 — translation + publish or `PENDING_REVIEW`
- `publish_notification_with_side_effects` L131–178 — publish + delivery + SSE event

---

### Step 4 — Content generation

**File:** `backend/app/workers/content/task.py`

| Function | Lines | Reads | Writes / side effects |
|----------|-------|-------|----------------------|
| `generate_content` / `_generate_content` | L5–264 | `Notification` + `organisation`; `settings` | Calls **`generate_notification_content`** (L122); updates Notification (translations, AEO, `quality_score`, originality/thin-content gates L190–206); creates **`Article`** (L173–188); auto-publish via `notification_service.publish` (L236–243) or `PENDING_REVIEW`; on publish → `queue_delivery` (L264) |

**Generator:** `backend/app/workers/content/ai_generator.py` L4–46
- Provider selection: `CONTENT_LLM_PROVIDER` → else OmniRouter if keyed → else `LLM_PROVIDER`
- Calls `llm.generate_article()`; validates required keys; fallbacks + translation attach

---

### Step 5 — Delivery

**File:** `backend/app/workers/delivery/task.py`

| Function | Lines | Reads | Writes / side effects |
|----------|-------|-------|----------------------|
| `trigger_delivery` / `_trigger_delivery` | L7–235 | `Notification`, `Article`, `Organisation`, matching `Subscription`, `User`, existing `DeliveryLog` | Skips if `!ALERT_DISPATCH_ENABLED` (L70–72); per subscriber: dedupe SENT log (L134–145), skip `muted` (L146–147), skip `digest_mode=="daily"` (L148–149); inserts **`DeliveryLog`** PENDING→SENT/FAILED/SKIPPED; **EMAIL** via `email_service` (L166–174); other channels via `channel_adapters.send_channel_alert` (L176–218) |
| `send_daily_digests` | L238–281 | `Subscription` (digest_mode=daily), `notification_service.closing_soon` | Daily email digest (08:00 IST beat) |
| `send_next_cycle_reminders` | L284–341 | Published notifications with `next_hub_url`, hub-matched subscriptions | Weekly hub reminder emails |
| `notify_incident_subscribers` | L18–62 | Notification + subscribers | Correction/incident emails |

**Subscriber matching:** `backend/app/services/subscription_service.py` L63–92 — filters by `organisation_id`, `notification_type`, `hub_slug`, `state`; dedupes by `(user_id, channel)`.

**Non-email channels:** `backend/app/services/channel_adapters.py` L10–40 — webhook POST only when flag + URL configured; never fakes success.

---

## 2. Models & enums

### `Notification` — `backend/app/models/notification.py` L60–211

**Enums:**
- `NotificationType` L30–49 — 19 values (`admission` … `education_loan`, `other`)
- `NotificationStatus` L52–57 — `draft`, `pending_review`, `published`, `archived`, `duplicate`

**Key column groups:**
- Identity/org: `id`, `organisation_id`, `title`, `content_raw`, `summary`, `notification_type`, `status`
- Dates (14-type system): `application_*`, `registration_*`, `exam_date`, `result_date`, `counselling_date`, `merit_list_date`, `correction_*`, `city_intimation_date`, `admit_card_date`, `answer_key_date`, `admission_deadline`
- Dedup: `is_duplicate`, `duplicate_of_id`, `content_hash`
- SEO/AEO: `seo_slug`, `hub_slug`, `category_slug`, `direct_answer`, `student_guide`, `faqs`, multilingual fields, `translations`
- Intelligence (Sprint 1): `source_authority`, `resource_quality_score`, `status_label`, **`deadline_urgency`**, `what_happened/to_do/happens_next`, `change_indicators`, `fact_confidence`, `student_segments`, `opportunity_classification`, **`opportunity_score`**
- Quality gates: `quality_score`, `hallucination_check`, `originality_check`, `editorial_qa_result`, `publication_blocked_reason`, `needs_verification`, `trust_flag_override`

**No User-level preference fields on Notification.**

### `Article` — `backend/app/models/article.py` L19–54
- `title`, `content_html/markdown`, SEO meta, multi-channel copy (`whatsapp_message`, `telegram_message`, `push_notification_title/body`, `social_caption`)
- `ArticleStatus`: `draft`, `published` (L14–16)
- `generated_by` (LLM provider slug)

### `Subscription` — `backend/app/models/subscription.py` L23–49
- Filters: `organisation_id`, `notification_type`, `state`, `course`, `exam`, `hub_slug`
- **User prefs:** `digest_mode` (default `"instant"`), **`muted`** (bool), `channel`, `is_active`
- **No:** quiet_hours, timezone, rate-limit counters, consent flags

### `User` — `backend/app/models/user.py` L20–42
- `email`, `name`, `phone`, `password_hash`, `role` (`admin`|`user`), `is_active`, **`email_verified`**, **`lead_score`**
- **No:** quiet hours, notification consent, per-channel prefs (those live on Subscription)

### `DeliveryLog` — `backend/app/models/delivery_log.py` L24–45
- `notification_id`, `user_id`, `subscription_id`, `channel`, `status`, `error_message`, `sent_at`, `created_at`
- **`DeliveryStatus`:** `pending`, `sent`, `failed`, `bounced`, `skipped`

---

## 3. Existing capabilities (relevance, urgency, suppression, etc.)

| Capability | Status | Location |
|------------|--------|----------|
| **Relevance scoring (discovery)** | **Live in crawl/discovery** | `LOW_RELEVANCE_SCORE_THRESHOLD` (`config.py` L188); used in `discovery/task.py`, `scheduled_task_service.py` |
| **Extraction confidence / routing** | **Service + tests**; not auto-wired in `_check_and_save` | `notification_quality.route_extraction_status` L1857+; `score_extraction_confidence`, `attach_extraction_confidence` |
| **Opportunity / urgency scoring** | **Service + `/intelligence` API**; **not in Celery pipeline** | `notification_intelligence_service.py` L295+ (`OpportunityDimensionScores.urgency`, `deadline_urgency` on model L167–168) |
| **Quality score (publish gate)** | **Live** | `seo_taxonomy.quality_score`; publish requires ≥50 (`notification_service.publish` L392–398); content gen withholds auto-publish if thin/low score (`content/task.py` L214–233) |
| **Suppression (bounce list)** | **Testing/simulation only** | `delivery_testing_service.py` L168–291 — hardcoded suppression emails; **not used in `_trigger_delivery`** |
| **Quiet hours (22:00–07:00 IST)** | **Testing/simulation only** | `delivery_testing_service.audit_recipient_readiness` L307–320; tests at `tests/test_notification_delivery.py` L108–130; **not in production delivery** |
| **Rate limiting (daily cap)** | **Testing/simulation only** | `delivery_testing_service` L293–305 (`max_daily_alerts=3`); **not in `_trigger_delivery`** |
| **Per-user decisions** | **Partial** | Subscription: `muted`, `digest_mode`; delivery skips muted + daily digest subs (`delivery/task.py` L146–149) |
| **Content validation** | **Live at publish + content gen** | `unsafe_publication_blocker_service.py`; `notification_quality` (thin content, originality, FAQs); `notification_service.publish` L406–431 |
| **Push / in-app / digest** | **Partial** | Article stores push copy; `channel_adapters` for push/webhook; **`send_daily_digests`** beat task L106–110; no in-app notification store/model |
| **Feedback (opens/clicks)** | **CTA clicks only** | `backend/app/api/analytics.py` L26–46 — `CtaEvent` model; increments `User.lead_score`; **no email open tracking** |
| **Analytics / KPIs** | **API endpoints** | `analytics.py` L59–92 → `stats_service`; GraphQL personalization KPIs (`queries/__init__.py` L860+) |
| **Evaluation / intelligence API** | **REST under `/intelligence`** | `backend/app/api/intelligence.py` — scoring, duplicate detection, lifecycle, publication safety, delivery readiness audit (L1515+) |

**JEV / decision / policy / validator files:**
- JEV model docs: `backend/docs/prompts/ONE JEV MODEL.md`, `Generated model.md`, `STATE.md`
- Policy/validator **services** (not Celery-wired): `unsafe_publication_blocker_service.py`, `notification_intelligence_service.py`, `delivery_testing_service.py`
- State docs: `backend/docs/codebase/13–22-define-which-state-*.md`, `backend/docs/project/802–808-build-*-state.md`
- No `services/*decision*` file; routing decision logic in `notification_quality.route_extraction_status` L1857

---

## 4. LLM service layer

| File | Role |
|------|------|
| `backend/app/services/llm/base.py` | `BaseLLMService` (L147); **`EXTRACTION_PROMPT`** (L5–75) and **`ARTICLE_PROMPT`** (L78–144) require **JSON-only** output; `_parse_json_response` (L154–208); `extract_structured` (L210), **`generate_article`** (L222–244) |
| `backend/app/services/llm/factory.py` | `get_llm_service()` (L102), `get_omnirouter_service()` (L112), `get_llm_service_for_provider()` (L67); providers: openai, gemini, groq, openrouter, omnirouter, nvidia |
| `backend/app/services/llm/omnirouter_service.py` | OpenAI-compatible gateway; `complete()` (L73+); model normalization to `auto`/`combo` |
| Implementations | `openai_service.py`, `gemini_service.py`, `groq_service.py`, `openrouter_service.py`, `nvidia_service.py` |

**Call paths:**
- **Extraction:** `ai_extractor.ai_extract` → OmniRouter → JSON (`ai_extractor.py` L200–220)
- **Content:** `ai_generator.generate_notification_content` → `llm.generate_article(notification_dict)` → JSON article + channel copy (`ai_generator.py` L22–23)
- **Structured output:** Yes — prompts explicitly demand JSON; `_parse_json_response` strips markdown fences and thinking tags

---

## 5. Celery queues, routing, beat

**File:** `backend/app/workers/celery_app.py`

**Queues (L7–15):** `crawl`, `extract`, `dedup`, `content`, `delivery`, `import`, `discover`

**Routes (L49–60):**
- `app.workers.crawler.*` → `crawl`
- `app.workers.extractor.*` → `extract`
- `app.workers.discovery.task.extract_from_*` → `extract`; other discovery → `discover`
- `app.workers.dedup.*` → `dedup`
- `app.workers.content.*` → `content`
- `app.workers.delivery.*` → `delivery`
- `app.workers.scheduler.*` → `crawl`
- `app.workers.org_import.*` → `import`

**Beat schedule (L95–125, timezone `Asia/Kolkata`):**
| Task | Schedule | Queue |
|------|----------|-------|
| `poll_due_scheduled_tasks` | every minute | crawl |
| `poll_crawling_runs` | every minute | crawl |
| `send_daily_digests` | 08:00 daily | delivery |
| `send_next_cycle_reminders` | Mon 09:00 | delivery |
| `crawl_all_sources` (if `LEGACY_BEAT_CRAWL_ENABLED`) | every `CRAWL_FREQUENCY_MINUTES` | crawl |

**Config flags:** `AUTO_APPROVE_NOTIFICATIONS`, `CONTENT_GENERATION_ENABLED`, `ALERT_DISPATCH_ENABLED` — `backend/app/config.py` L160–164

---

## 6. Alembic migrations

- **Dir:** `backend/migrations/versions/` (14 revisions)
- **Latest head:** `cddc364bd535` — `cddc364bd535_add_intelligence_pipeline_fields.py` (revises `f2a3b4c5d6e7`, dated 2026-09-16)
- Adds intelligence pipeline columns: `source_authority`, `deadline_urgency`, `opportunity_*`, extended dates, `what_happened`, quality gate fields, etc. (L20+)

**Chain (newest → oldest):** `cddc364bd535` → `f2a3b4c5d6e7` → `e1f2a3b4c5d6` → `d0e1f2a3b4c5` → … → `e8955021f050_initial_migration`

---

## 7. `backend/tests` layout

- **~134 test files** under `backend/tests/`
- **`conftest.py`** — shared fixtures (sample HTML, notification text)
- **`schema_snapshot.graphql`** — GraphQL contract snapshot
- **Categories (representative):**
  - Pipeline: `test_auto_approve_pipeline.py`, `test_duplicate_detection.py`, `test_notification_delivery.py`, `test_delivery_channels.py`, `test_e2e_ai_crawler.py`
  - Quality/intelligence: `test_extraction_confidence_scoring.py`, `test_priority_scoring.py`, `test_unsafe_publication_blocker.py`, `test_originality_check.py`, `test_thin_content_cap.py`
  - State/requirements: `test_state_*_requirements.py`, `test_strong/eventual_consistency_requirements.py`
  - GraphQL/API: `test_bulk_approve_notifications.py`, `test_graphql_*`, `test_event_apis.py`
  - Services: `test_omnirouter_service.py`, `test_translation_service.py`, `test_scheduled_task_service.py`
- Tests generally require live DB (noted in AGENTS.md); many are requirement/spec tests rather than unit mocks.

---

## 8. `backend/docs` (excluding `prompts/`)

**Top-level files:**
- `backend/docs/CHECKLIST_STATUS.md` — platform checklist rollup
- `backend/docs/agent-docs-map.md` — agent navigation map

**Subdirectories (non-prompts):**
| Dir | Contents |
|-----|----------|
| `codebase/` | ~1000-item FastAPI/state checklists, ADR-style docs (`why-fastapi-graphql-formsadda.md`, `main-472-define-reusable-validators.md`, state consistency 13–22, etc.) |
| `project/` | ~900 numbered implementation tasks (906-build-suppression-handling, 878-test-search-relevance, lifecycle states 802–808, analytics 958/910/870, etc.) |
| `postman/` | Postman collection + env JSON + README |
| `nvidia/` | Model docs (Kimi-k3, GLM-5-3, Riva Translate) |

**Referenced in CHECKLIST but live under `codebase/`:** `why-fastapi-graphql-formsadda.md`, `fastapi-graphql-1000-checklist.md`, state-management counterparts.

---

## Key architectural gaps (for planning)

1. **Intelligence layer is parallel, not inline:** `notification_intelligence_service`, `delivery_testing_service`, and `unsafe_publication_blocker_service` are exposed via `backend/app/api/intelligence.py` but **not invoked** from `_check_and_save`, `generate_content`, or `_trigger_delivery`.
2. **Production delivery is simpler than tests:** Real dispatch checks `muted`, `digest_mode`, duplicate SENT logs, and channel flags — but **not** quiet hours, frequency caps, or suppression lists.
3. **Dedup queue mostly bypassed:** Extract path calls `_check_and_save` synchronously inside the extract worker; the `dedup` queue task is available but not the primary enqueue path.

