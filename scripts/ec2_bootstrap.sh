#!/usr/bin/env bash
set -euo pipefail

# Idempotent Ubuntu 24.04 bootstrap script for AutoJobs backend on AWS EC2 t3.micro.
# Run as root or with sudo:
#   sudo bash scripts/ec2_bootstrap.sh [deploy_user]

DEPLOY_USER="${1:-${SUDO_USER:-ubuntu}}"
APP_DIR="/srv/autojobs"
SWAP_SIZE_MB="${SWAP_SIZE_MB:-2048}"

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run as root (e.g., sudo bash $0)." >&2
  exit 1
fi

echo "[1/6] Configuring ${SWAP_SIZE_MB}MB swap file for t3.micro OOM protection..."
if [ ! -f /swapfile ]; then
  fallocate -l "${SWAP_SIZE_MB}M" /swapfile || dd if=/dev/zero of=/swapfile bs=1M count="${SWAP_SIZE_MB}"
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
else
  swapon /swapfile 2>/dev/null || true
fi
sysctl -w vm.swappiness=10 >/dev/null
cat >/etc/sysctl.d/99-autojobs-swap.conf <<'EOF'
vm.swappiness=10
vm.vfs_cache_pressure=50
EOF

echo "[2/6] Installing Docker Engine, Compose plugin, and Certbot..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y --no-install-recommends ca-certificates curl gnupg lsb-release certbot

if ! command -v docker >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    >/etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y --no-install-recommends docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi

systemctl enable --now docker
if id "$DEPLOY_USER" >/dev/null 2>&1; then
  usermod -aG docker "$DEPLOY_USER"
fi

echo "[3/6] Creating application directories under ${APP_DIR}..."
mkdir -p "${APP_DIR}/backend" "${APP_DIR}/nginx" "${APP_DIR}/scripts" /var/www/certbot /var/backups/autojobs
chown -R "${DEPLOY_USER}:${DEPLOY_USER}" "${APP_DIR}"

echo "[4/6] Configuring Certbot renewal hook for Nginx reload..."
mkdir -p /etc/letsencrypt/renewal-hooks/deploy
cat >/etc/letsencrypt/renewal-hooks/deploy/reload-autojobs-nginx.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
if docker ps --format '{{.Names}}' | grep -qx 'autojobs_nginx'; then
  docker exec autojobs_nginx nginx -s reload
fi
EOF
chmod +x /etc/letsencrypt/renewal-hooks/deploy/reload-autojobs-nginx.sh

echo "[5/6] Configuring cron jobs (daily DB & mail S3 backups + weekly Docker image prune)..."
cat >/etc/cron.d/autojobs-maintenance <<'EOF'
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
0 2 * * * root S3_BUCKET=autojobss AWS_DEFAULT_REGION=us-east-1 [ -x /srv/autojobs/scripts/backup_db.sh ] && /srv/autojobs/scripts/backup_db.sh >> /var/log/autojobs-backup.log 2>&1
15 2 * * * root S3_BUCKET=autojobss AWS_DEFAULT_REGION=us-east-1 [ -x /srv/autojobs/scripts/backup_mails.sh ] && /srv/autojobs/scripts/backup_mails.sh >> /var/log/autojobs-backup.log 2>&1
0 3 * * 0 root docker system prune -af --filter "until=168h" >> /var/log/autojobs-prune.log 2>&1; journalctl --vacuum-time=7d >> /var/log/autojobs-prune.log 2>&1
EOF
chmod 644 /etc/cron.d/autojobs-maintenance

echo "[6/6] Bootstrap complete."
echo "Next steps:"
echo "  1. Log out and back in so '${DEPLOY_USER}' picks up the docker group."
echo "  2. Issue initial TLS cert (before starting nginx):"
echo "     sudo certbot certonly --standalone -d api.yourdomain.com --agree-tos -m you@yourdomain.com"
echo "  3. Copy backend/.env.prod.example to ${APP_DIR}/backend/.env and set real secrets."
echo "  4. Start the stack and seed the admin account (see docs/DEPLOYMENT.md)."
