#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/gridprecis}"
AWS_REGION="${AWS_REGION:-ap-south-1}"
if [[ ! "$AWS_REGION" =~ ^[a-z0-9-]+$ ]]; then
    echo "invalid AWS_REGION" >&2
    exit 1
fi
cd "$APP_DIR"
if [[ ! "$APP_DIR" =~ ^/[a-zA-Z0-9_./-]+$ ]]; then
    echo "use an absolute APP_DIR without spaces or shell characters" >&2
    exit 1
fi

#cron on Ubuntu uses the host timezone
if [[ "$(date +%z)" != "+0000" ]]; then
    echo "set the cron host to UTC before installing" >&2
    exit 1
fi

mkdir -p logs
sed -e "s|/opt/gridprecis|$APP_DIR|g" -e "s|^Environment=AWS_REGION=.*|Environment=AWS_REGION=$AWS_REGION|" systemd/gridprecis-api.service |
    sudo tee /etc/systemd/system/gridprecis-api.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now gridprecis-api.service

#keep the rest of this user's crontab, including other checkouts
if ! current=$(LC_ALL=C crontab -l 2>&1); then
    if [[ "$current" != "no crontab for "* ]]; then
        echo "$current" >&2
        exit 1
    fi
    current=""
fi
prefix="cd $APP_DIR && USE_SSM=true AWS_REGION="
job="$APP_DIR/.venv/bin/python -m app.cron.run_weekly_digest"
cmd="$prefix$AWS_REGION $job"
{
    if [[ -n "$current" ]]; then
        printf '%s\n' "$current" | awk -v prefix="$prefix" -v job="$job" '!(index($0,prefix) && index($0,job))'
    fi
    echo "0 6 * * * $cmd > /dev/null 2>> $APP_DIR/logs/cron.log"
} | crontab -
echo "[setup] installed daily check at 06:00 UTC"
