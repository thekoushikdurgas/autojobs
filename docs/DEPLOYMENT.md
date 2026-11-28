# AutoJobs Production Deployment Runbook

This guide covers deploying:

1. **Backend** (FastAPI + Celery + Beat + PostgreSQL 16 + Redis 7 + Nginx TLS) on **AWS EC2 `t3.micro`**
2. **Frontend** (Next.js 15 App Router SSR) on **AWS Amplify Hosting (`WEB_COMPUTE`)**
3. **CI/CD** via **GitHub Actions** (`.github/workflows/ci.yml` and `.github/workflows/deploy-backend.yml`) + **AWS Amplify native GitHub auto-deploy**

---

## 1. AWS EC2 `t3.micro` Setup (Backend)

### 1.1 Launch Instance & Network

- **AMI**: Ubuntu Server 24.04 LTS (`x86_64`)
- **Instance type**: `t3.micro` (2 vCPU burstable, 1 GiB RAM)
- **Storage**: **25–30 GiB `gp3`** EBS root volume (needed for the TeX Live backend image, Postgres data, and `/srv/autojobs/data/forge`)
- **Elastic IP**: Allocate an Elastic IP and associate it with the instance.
- **DNS**: Create an `A` record for your API subdomain (e.g. `api.yourdomain.com`) pointing to the Elastic IP.
- **Security Group (Inbound rules)**:
  - `22` (TCP): SSH (restrict to your IP, or allow GitHub Actions if using SSH deploy)
  - `80` (TCP): `0.0.0.0/0` (Let's Encrypt ACME HTTP-01 + redirect to HTTPS)
  - `443` (TCP): `0.0.0.0/0` (HTTPS API traffic from AWS Amplify SSR)
  - Do **not** expose `5432`, `6379`, or `8000` publicly.

### 1.2 Bootstrap the Server

SSH into the EC2 instance and run the bootstrap script (configures 2 GB swap, Docker, Compose, Certbot renewal hook, and maintenance crons):

```bash
curl -fsSL https://raw.githubusercontent.com/thekoushikdurgas/autojobs/main/scripts/ec2_bootstrap.sh -o ec2_bootstrap.sh
sudo bash ec2_bootstrap.sh ubuntu
exit
```

Reconnect via SSH so the `ubuntu` user picks up the `docker` group.

### 1.3 Issue Initial TLS Certificate (Let's Encrypt)

Run Certbot standalone once **before** starting Nginx:

```bash
sudo certbot certonly --standalone \
  -d api.yourdomain.com \
  --agree-tos \
  -m you@yourdomain.com
```

After Nginx is running, Certbot renewals use `/var/www/certbot` (already mounted in `docker-compose.prod.yml`) and automatically reload `autojobs_nginx` via `/etc/letsencrypt/renewal-hooks/deploy/reload-autojobs-nginx.sh`.

### 1.4 Configure Backend Environment

Create `/srv/autojobs/backend/.env` from `backend/.env.prod.example`:

- Generate a strong `SECRET_KEY`: `openssl rand -hex 32`
- Set `APP_ENV=production`, `DEBUG=false`, `COOKIE_SECURE=true`, `COOKIE_DOMAIN=` (empty)
- Set `API_DOMAIN=api.yourdomain.com`
- Set `CORS_ORIGINS=https://<your-amplify-domain>` (add your custom frontend domain too, comma-separated)
- Set strong `POSTGRES_PASSWORD` (matching `DATABASE_URL` and `SYNC_DATABASE_URL`) and `ADMIN_PASSWORD`

Lock down permissions:

```bash
chmod 600 /srv/autojobs/backend/.env
```

### 1.5 First Boot & Admin Seed

After pushing to `main` (or triggering `Deploy Backend to EC2` manually), verify containers and seed the admin account once:

```bash
cd /srv/autojobs
docker compose -f docker-compose.prod.yml --env-file ./backend/.env ps
docker compose -f docker-compose.prod.yml --env-file ./backend/.env exec api python -m app.cli seed-admin
curl -fsS https://api.yourdomain.com/api/v1/health
```

---

## 2. AWS Amplify Setup (Frontend)

1. Open **AWS Amplify Console** -> **Create new app** -> **GitHub**.
2. Select repository `thekoushikdurgas/autojobs` and branch `main`.
3. Enable **My app is a monorepo** and set the root directory to `frontend`.
4. Confirm Amplify detects **Next.js - SSR (`WEB_COMPUTE`)** and uses the repository's root `amplify.yml`.
5. Under **Hosting -> Environment variables**, add:
   - `BACKEND_URL` = `https://api.yourdomain.com` (no trailing slash)
   - `NEXT_OUTPUT_STANDALONE` = `false`
6. Save and deploy.
7. Once deployed, copy the Amplify URL (e.g. `https://main.<app-id>.amplifyapp.com`, or your custom Amplify domain) into `CORS_ORIGINS` in `/srv/autojobs/backend/.env` on EC2 and restart the `api` container:

   ```bash
   docker compose -f docker-compose.prod.yml --env-file ./backend/.env up -d api
   ```

> **Why cookies work seamlessly**: All frontend API calls go to `/api/v1/*` on the Amplify domain and are rewritten server-side by Next.js to `${BACKEND_URL}/api/*`. Browser traffic stays same-origin, keeping `HttpOnly; Secure; SameSite=Lax` cookies and CSP `connect-src 'self'` intact.

---

## 3. GitHub Actions CI/CD Secrets

Configure the following secrets in **GitHub -> Settings -> Secrets and variables -> Actions**:

- `EC2_HOST`: EC2 Elastic IP or `api.yourdomain.com`
- `EC2_USER`: SSH username (typically `ubuntu`)
- `EC2_SSH_KEY`: Private SSH key (`.pem` / `id_ed25519` contents) authorized on the EC2 instance
- `GHCR_READ_TOKEN`: GitHub Personal Access Token (classic) with `read:packages` scope (required if `ghcr.io/thekoushikdurgas/autojobs-backend` is private; optional if public)
- `API_DOMAIN`: `api.yourdomain.com` (used for post-deploy HTTPS health verification)
- `BACKEND_ENV`: *(optional, recommended)* Full contents of `/srv/autojobs/backend/.env` — when set, `deploy-backend.yml` atomically writes `/srv/autojobs/backend/.env` (`chmod 600`) on EC2 before restarting containers

### Workflows Summary

- **`.github/workflows/ci.yml`**: Runs on all PRs and pushes to `main` (backend `ruff` + `pytest`, frontend `typecheck` + `lint` + `vitest` + `next build`).
- **`.github/workflows/deploy-backend.yml`**: Runs on pushes to `main` touching backend/infra files (or manual `workflow_dispatch`, which also supports rolling back to a previous `sha-<short>` tag). Builds and caches the backend image on GitHub Actions, pushes to GHCR, deploys to EC2 via SSH, verifies `/api/v1/health`, and prunes old images.
- **Frontend CD**: Handled natively by AWS Amplify on pushes to `main`. Recommended: enable GitHub branch protection on `main` requiring `Backend Lint & Test` and `Frontend Typecheck, Lint, Test & Build` to pass before merging.
