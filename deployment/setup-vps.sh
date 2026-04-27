#!/usr/bin/env bash
# BC Legal Database — Hostinger VPS initial setup
# Run as root on a fresh Ubuntu 22.04 VPS.
# Usage: bash setup-vps.sh yourdomain.com

set -euo pipefail

DOMAIN="${1:?Usage: $0 <yourdomain.com>}"
APP_DIR="/var/www/bc-legal"
APP_USER="bc-legal"

echo "==> [1/8] System update"
apt-get update -qq && apt-get upgrade -y -qq

echo "==> [2/8] Install dependencies"
apt-get install -y -qq \
  curl git nginx certbot python3-certbot-nginx \
  ufw fail2ban

echo "==> [3/8] Install Docker"
curl -fsSL https://get.docker.com | sh
systemctl enable docker
systemctl start docker

echo "==> [4/8] Create app user"
id -u "$APP_USER" &>/dev/null || useradd -m -s /bin/bash "$APP_USER"
usermod -aG docker "$APP_USER"

echo "==> [5/8] Configure firewall"
ufw default deny incoming
ufw default allow outgoing
ufw allow ssh
ufw allow http
ufw allow https
ufw --force enable

echo "==> [6/8] Configure fail2ban"
systemctl enable fail2ban
systemctl start fail2ban

echo "==> [7/8] Clone/copy application"
mkdir -p "$APP_DIR"
chown "$APP_USER:$APP_USER" "$APP_DIR"

# If running from a local checkout, copy the files:
# rsync -av --exclude='.git' --exclude='data/' . "$APP_DIR/"
# Or clone from GitHub:
# sudo -u "$APP_USER" git clone https://github.com/yourorg/bc-legal-database "$APP_DIR"

echo "==> [8/8] Configure Nginx"
cp "$(dirname "$0")/nginx.conf" /etc/nginx/sites-available/bc-legal
sed -i "s/yourdomain.com/$DOMAIN/g" /etc/nginx/sites-available/bc-legal
ln -sf /etc/nginx/sites-available/bc-legal /etc/nginx/sites-enabled/bc-legal
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

echo ""
echo "==> Setup complete!"
echo ""
echo "Next steps:"
echo "  1. Copy your .env file to $APP_DIR/.env"
echo "  2. cd $APP_DIR && docker compose -f docker-compose.prod.yml up -d"
echo "  3. Copy frontend files: cp -r $APP_DIR/frontend /var/www/bc-legal/frontend"
echo "  4. Issue TLS cert: certbot --nginx -d $DOMAIN"
echo "  5. Run initial ingestion (see README)"
