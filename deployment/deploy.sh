#!/usr/bin/env bash
# BC Legal Database — deploy / update an existing VPS installation
# Usage: bash deploy.sh
# Run from the app directory (/var/www/bc-legal) on the VPS.

set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
FRONTEND_WEBROOT="/var/www/bc-legal/frontend"

echo "==> Pulling latest code"
git -C "$APP_DIR" pull origin main

echo "==> Rebuilding containers"
docker compose -f "$APP_DIR/docker-compose.prod.yml" build --pull

echo "==> Restarting API + worker (zero-downtime rolling)"
docker compose -f "$APP_DIR/docker-compose.prod.yml" up -d --no-deps api worker

echo "==> Syncing frontend files"
mkdir -p "$FRONTEND_WEBROOT"
cp -r "$APP_DIR/frontend/." "$FRONTEND_WEBROOT/"

echo "==> Reloading Nginx"
nginx -t && systemctl reload nginx

echo "==> Deploy complete — $(date)"
