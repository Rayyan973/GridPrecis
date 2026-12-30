# GridPrécis — Setup Guide

This covers everything needed to clone this repo and run it, both locally and
deployed on AWS.

## 1. Prerequisites

- Python 3.10+
- Git
- Optional API keys (check your quotas before making live calls):
  - [Google AI Studio](https://aistudio.google.com/) key — for Gemini (the Writer/Critic LLM)
  - [Tavily](https://tavily.com) key — for storyline web search
- AWS account — only required if you want persistent storage (S3) or a real
  deployment. Not required to run the pipeline locally (falls back to a local
  JSON file).

## 2. Local setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

test -f .env || cp .env.example .env
```

Edit `.env` if you want live search or Gemini. Leave unused keys empty.

```
GOOGLE_AI_STUDIO_API_KEY=
GEMINI_MODEL=gemini-3.5-flash
JOLPICA_BASE_URL=https://api.jolpi.ca/ergast/f1   # public, no key needed — leave as-is
TAVILY_API_KEY=
AWS_REGION=ap-south-1
S3_BUCKET_NAME=
API_HOST=0.0.0.0
API_PORT=8000
```

If `S3_BUCKET_NAME` is left blank, generated digests are written to
`logs/digest_{season}_{round}.json` and served directly by the API.
Use the same `LOG_DIR` in both processes if you change the default.
To use S3 locally too, set it and make sure valid AWS credentials are
available (`~/.aws/credentials`, `aws configure`, or env vars) — `boto3` picks
these up automatically. See section 4 for creating the bucket.

### Verify the install

```bash
# Live Jolpica and any configured search or model services
.venv/bin/python scripts/test_clients_standalone.py

# Live Jolpica, stub searches and template writing
.venv/bin/python scripts/test_agents_standalone.py

# Offline test suite (no network, no keys needed) — includes mock S3 and Parameter Store
.venv/bin/python -m pytest tests/ -q
```

### Generate a digest

```bash
.venv/bin/python -m app.cron.run_weekly_digest --season 2024 --round 24
```

Add `--force` to regenerate even if a digest for that round already exists.
Omit `--season`/`--round` to auto-detect the most recently completed race.

### Run the API

```bash
.venv/bin/python -m uvicorn app.api.main:app --port 8000
```

- `GET /digest/latest`, `GET /digest/{season}/{round}`, `GET /digests`,
  `GET /health` — see `http://localhost:8000/docs` for interactive docs.

### Run the frontend

```bash
python3 -m http.server --bind 127.0.0.1 -d frontend 8080
```

Open `http://localhost:8080/?api=http://localhost:8000` (the `?api=` query
param points the static frontend at your local API and is remembered in
`localStorage`).

## 3. Data and generation

- No `/generate` endpoint — new digests are only produced by running
  `app.cron.run_weekly_digest` yourself (see above). The frontend is read-only.
- FP1/FP2/FP3 practice-session data isn't available from Jolpica-F1 at all —
  any practice coverage comes only from Tavily web search and is labeled
  accordingly.
- Lap data is sampled (first ~6 laps), not full-race.

## 4. AWS setup (for persistent storage / real deployment)

Nothing in this repo provisions AWS for you — these are manual steps.

### 4.1 S3 bucket

Create a bucket to hold digest JSON (e.g. `gridprecis-digests`):

```bash
aws s3 mb s3://gridprecis-digests --region ap-south-1
```

Set `S3_BUCKET_NAME=gridprecis-digests` in `.env` (local) or Parameter Store
(EC2, below). Layout used: `digests/{season}/{round}.json` +
`digests/latest.json`.

### 4.2 EC2 instance (for a real deployment)

1. Use Ubuntu 22.04 with Python, venv, Git, cron and curl. Set the host timezone to UTC.
2. Security group: inbound TCP `22` (your IP only) and an HTTPS endpoint for the frontend. Restrict port 8000 to the proxy or local clients.
3. Attach an IAM instance profile/role with a policy allowing:
   - `ssm:GetParameter` on `arn:aws:ssm:*:*:parameter/gridprecis/*`
   - `s3:GetObject`, `s3:PutObject`, `s3:ListBucket` scoped to your bucket

### 4.3 SSM Parameter Store (secrets for the EC2 box)

Use region `ap-south-1`. The bucket parameter is required in SSM mode. Omit the two optional keys to use the templates without web search.

```bash
aws ssm put-parameter --name /gridprecis/GOOGLE_AI_STUDIO_API_KEY --type SecureString --value "<key>"
aws ssm put-parameter --name /gridprecis/TAVILY_API_KEY --type SecureString --value "<key>"
aws ssm put-parameter --name /gridprecis/S3_BUCKET_NAME --type String --value "gridprecis-digests"
```

The app pulls these automatically when `USE_SSM=true` is set in its
environment (already wired into the systemd unit and cron job below).

### 4.4 First deploy on the instance

SSH in as `ubuntu` and set `REPO_URL` to your Git remote. The workflow targets
`main`. The local development checkout is on `master` and has no remote configured.
Use your actual branch for manual deployment.

```bash
sudo install -d -o ubuntu -g ubuntu /opt/gridprecis
git clone --branch main "$REPO_URL" /opt/gridprecis
cd /opt/gridprecis
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
bash scripts/setup_cron.sh
```

`scripts/setup_cron.sh` installs the systemd unit (`systemd/gridprecis-api.service`,
runs the API continuously, auto-restarts on failure) and a daily cron job
(`06:00 UTC`) that checks for a new completed race and generates/saves its
digest. Checks still call Jolpica and storage. Existing rounds skip the
pipeline. Use a single publisher. Run the installer as the service user on
a UTC host. For a custom checkout path, export `APP_DIR` first.

Confirm it's running:

```bash
sudo systemctl status gridprecis-api
curl http://localhost:8000/health
```

`/health` also reports `latest_digest_age_hours` and `stale` (true once the
last digest is over ~8 days old), so you can wire an uptime check to it to
investigate missed runs. A missing or unreadable digest yields `stale="unknown"`
and a null age. Check `/digests` separately for storage connectivity.

### 4.5 Frontend hosting

The frontend (`frontend/`) is static — deploy it anywhere (GitHub Pages,
S3+CloudFront, etc.). Point it at your EC2 API via
`https://your-frontend/?api=https://your-api-host` (or bake a different default
into `DEFAULT_API` in `frontend/script.js`).

### 4.6 CI auto-deploy (optional)

Add these GitHub repo secrets: `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY` (and
optionally the variable `APP_DIR`, default `/opt/gridprecis`). Pushing to
`main` then runs `.github/workflows/deploy.yml`, which SSHes in and runs
`scripts/deploy.sh`. It requires a clean, fast-forwardable checkout and
runs pip check and pytest before refreshing the unit and cron entry, restarting
the service and checking both `/health` and `/digests`. Manual runs default
to the checked-out branch. The EC2 user needs permission to install the unit
and restart the service without an interactive prompt.

**This workflow has not been verified against a real instance — test it
manually on your first push before relying on it.**

## 5. Troubleshooting

- `ModuleNotFoundError` on any of `fastapi`/`boto3`/`langgraph` → the venv
  wasn't created/activated, or `pip install -r requirements.txt` didn't
  finish; re-run step 2.
- Empty storylines are expected without Tavily. Check the provider keys and
  `logs/cron.log` if you configured search or Gemini and see fallback text.
- A missing round returns 404. Check that cron and Uvicorn use the same
  bucket or local directory. For failed runs check `logs/last_failure.json`
  and its timestamp. A successful retry leaves this historical record in place.
- On a rate limit, allow the client time to retry. Use `--force` to replace
  an existing digest after adding keys or correcting data.
