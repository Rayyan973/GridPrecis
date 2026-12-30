#!/usr/bin/env bash
set -euo pipefail

export APP_DIR="${APP_DIR:-/opt/gridprecis}"
cd "$APP_DIR"
branch=$(git branch --show-current)
if [[ -z "$branch" || "$branch" != "${BRANCH:-$branch}" || -n "$(git status --porcelain)" ]]; then
    echo "[deploy] check the branch and local changes before deploying" >&2
    exit 1
fi

echo "[deploy] fetching $branch"
git fetch origin "$branch"
git merge-base --is-ancestor HEAD FETCH_HEAD
git merge --ff-only FETCH_HEAD

if [[ ! -d .venv ]]; then
    python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest tests/ -q

bash scripts/setup_cron.sh
sudo systemctl restart gridprecis-api.service
curl -fsS --retry 5 --retry-connrefused --max-time 10 http://localhost:8000/health
curl -fsS --max-time 15 http://localhost:8000/digests >/dev/null
echo "[deploy] API and storage ready"
