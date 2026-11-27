# AutoJobs v1

Self-hosted, single-administrator 24/7 career-page monitoring, explainable resume matching, and Telegram alert platform built per `docs/AutoJobs_v1_PRD.md`.

## Stack

- **Backend (`backend/`)**: Python 3.11+, FastAPI REST (`/api/v1/*`), SQLAlchemy 2.0 async, Alembic, PostgreSQL 16, Redis 7, Celery (`monitor`, `process`, `notify` queues + Beat scheduler).
- **Frontend (`frontend/`)**: Next.js 15 App Router, TypeScript, Tailwind CSS, Lucide icons, TanStack Table, Vitest.
- **Deployment (`docker-compose.yml`)**: Docker Compose + Nginx TLS reverse proxy (`nginx/default.conf`).

## Built-in Career Page Adapters

- `nvidia` (Workday CXS JSON API + detail enrichment)
- `google` (Google Careers JSON / JSON-LD / `AF_initDataCallback` + HTML fallback)
- `workday` (Generic Workday CXS JSON API + detail enrichment)
- `greenhouse` (Greenhouse Job Board public JSON API)
- `lever` (Lever public postings JSON API)
- `ashby` (Ashby public posting API)
- `smartrecruiters` (SmartRecruiters public postings API)
- `generic_json` / `generic_html` / `playwright` (optional browser render)

## Quick Start (Docker Compose)

1. Copy environment files and set strong secrets:

   ```bash
   cp backend/.env.example backend/.env
   # Edit backend/.env: set SECRET_KEY (32+ chars), ADMIN_PASSWORD, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
   ```

2. Start all services:

   ```bash
   docker compose up -d --build
   ```

3. Seed the single administrator, default settings, initial resume profile, and starter companies (NVIDIA & Google):

   ```bash
   docker compose exec api python -m app.cli seed-admin
   ```

4. Open the dashboard at `http://localhost:3000` (or via HTTPS custom domain with `docker compose --profile proxy up -d`).

## Adding a New Company Adapter

1. Create a subclass of `BaseCareerAdapter` in `backend/app/adapters/` implementing `fetch_jobs`, `extract_jobs`, and `normalize_job`.
2. Register the adapter key in `backend/app/adapters/registry.py` and `VALID_SOURCE_TYPES` in `backend/app/services/company_service.py`.
3. Add the company via the Dashboard (`/companies`) or CSV/JSON import with the new `source_type`.

## Database Backup & Restore

- **Backup**: run `scripts/backup_db.sh` (recommended via host cron).
- **Restore**:

  ```bash
  gunzip -c /var/backups/autojobs/autojobs_<timestamp>.sql.gz | docker exec -i autojobs_db psql -U postgres -d autojobs
  ```
