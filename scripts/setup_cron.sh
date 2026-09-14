#!/usr/bin/env bash
# One-time cron setup on the EC2 instance: weekly digest, Sundays 06:00 UTC.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/gridprecis}"

# Install service unit
sudo cp "$APP_DIR/systemd/gridprecis-api.service" /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now gridprecis-api.service

# Weekly cron (logs handled by the app itself in logs/cron.log).
# USE_SSM=true so secrets come from Parameter Store, matching the systemd unit.
CRON="0 6 * * SUN cd $APP_DIR && USE_SSM=true AWS_REGION=us-east-1 $APP_DIR/.venv/bin/python -m app.cron.run_weekly_digest >> $APP_DIR/logs/cron.log 2>&1"
( crontab -l 2>/dev/null | grep -v "run_weekly_digest" ; echo "$CRON" ) | crontab -
echo "[setup] installed: $CRON"
crontab -l
