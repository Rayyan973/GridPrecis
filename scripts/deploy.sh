#!/usr/bin/env bash
# GridPrécis deploy script — runs ON the EC2 instance (via SSH from CI or manually).
# Pulls latest main, installs deps, restarts the API service.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/gridprecis}"
BRANCH="${BRANCH:-main}"

cd "$APP_DIR"
echo "[deploy] fetching $BRANCH..."
git fetch origin "$BRANCH"
git reset --hard "origin/$BRANCH"

echo "[deploy] installing deps..."
if [ ! -d .venv ]; then python3 -m venv .venv; fi
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

echo "[deploy] smoke-testing..."
.venv/bin/python -m pytest tests/ -q

echo "[deploy] restarting service..."
sudo systemctl daemon-reload
sudo systemctl restart gridprecis-api.service
sleep 3
curl -sf http://localhost:8000/health || { echo "[deploy] health check FAILED"; exit 1; }
echo "[deploy] OK — API healthy."
