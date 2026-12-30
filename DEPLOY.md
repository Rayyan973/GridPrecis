# GridPrécis on AWS

This walkthrough uses one Ubuntu EC2 instance, a private S3 bucket and a domain
or subdomain you control. Caddy serves the frontend and proxies the API under
the same HTTPS address. The daily job runs on the instance. You can start
without Gemini, Tavily, GitHub Pages or a Git remote.

Use **ap-south-1 (Mumbai)** throughout. The installer uses this region for both the API and cron by default.
If you change regions, export AWS_REGION before installation and update the SSM policy ARN. Commands marked **local** run on your computer from the
project root. Commands marked **server** run in SSH as `ubuntu`.

## 1. Verify the local build

**Local** — the existing virtual environment is ready. On a fresh checkout,
create it with `python3 -m venv .venv` first.

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest tests/ -q
```

Expect 31 passes. To verify the public feed without spending model or search
credits, run this isolated check.

```bash
USE_SSM=false S3_BUCKET_NAME= TAVILY_API_KEY= GOOGLE_AI_STUDIO_API_KEY= \
  LOG_DIR="$(mktemp -d)" .venv/bin/python -m app.cron.run_weekly_digest --season 2024 --round 24
```

Look for Lando Norris as winner and pole sitter. If Jolpica rate limits the
request, let the retry finish.

## 2. Set a budget and create storage

1. Sign in to AWS with MFA. Set a monthly cost alert under **Billing → Budgets**
   before launching the instance. Alerts do not cap spending. Check the
   [AWS calculator](https://calculator.aws/) for EC2, EBS, public IPv4, S3 and
   traffic. A domain and provider usage may cost extra.
2. In **S3 → Create bucket**, select a general purpose bucket in ap-south-1.
   Choose a globally unique name such as `gridprecis-digests-your-unique-suffix`.
   Keep **Block all public access** on, ACLs disabled and default SSE-S3 encryption.
3. In **Systems Manager → Parameter Store → Create parameter**, choose Standard
   tier, name `/gridprecis/S3_BUCKET_NAME`, type `String` and enter the bucket
   name alone, without `s3://` or a trailing slash. Leave the provider parameters
   absent until step 9.

## 3. Give EC2 permission to read settings and store digests

In **IAM → Policies → Create policy → JSON**, paste the following. Replace
`BUCKET_NAME` twice and `ACCOUNT_ID` with your 12-digit AWS account ID.
Save as `GridPrecisDigestAccess`.

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": "s3:ListBucket",
            "Resource": "arn:aws:s3:::BUCKET_NAME"
        },
        {
            "Effect": "Allow",
            "Action": ["s3:GetObject", "s3:PutObject"],
            "Resource": "arn:aws:s3:::BUCKET_NAME/digests/*"
        },
        {
            "Effect": "Allow",
            "Action": "ssm:GetParameter",
            "Resource": "arn:aws:ssm:ap-south-1:ACCOUNT_ID:parameter/gridprecis/*"
        }
    ]
}
```

In **IAM → Roles → Create role**, choose AWS service, then EC2. Attach the
policy and name the role `GridPrecisEC2`. The application uses temporary
[instance role credentials](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/iam-roles-for-amazon-ec2.html).
You do not need AWS access keys in the repository. This policy assumes the
default encryption keys. Customer-managed keys need their own KMS permissions.

## 4. Launch the instance and configure DNS

In **EC2 → Launch instance**, use these settings.

| Field | Choice |
| --- | --- |
| Name | gridprecis |
| Image | Ubuntu Server 22.04 LTS, x86_64, Canonical |
| Instance | t3.small for 2 GiB RAM during installation and testing |
| Disk | 16 GiB gp3, encrypted |
| Key pair | Create a dedicated ED25519 or RSA key and save the PEM securely |
| Network | Public subnet with an internet gateway and outbound HTTPS access |
| Advanced details | Select the GridPrecisEC2 instance profile and require IMDSv2 |

Create a [security group](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/security-group-rules-reference.html)
with these inbound rules. Keep port 8000 closed to the internet.

| Protocol | Port | Source |
| --- | --- | --- |
| SSH | TCP 22 | My IP only |
| HTTP | TCP 80 | 0.0.0.0/0 |
| HTTPS | TCP 443 | 0.0.0.0/0 |

Allocate an **Elastic IP** and associate it with the instance. At your DNS
provider create an `A` record, for example `f1.example.com`, pointing to that
IP. Substitute your actual hostname everywhere below. Do not add an IPv6
record unless you have configured IPv6.

No domain yet? Complete steps 5 and 6 and use the private preview there.
Public HTTPS in step 7 assumes working DNS.

## 5. Prepare Ubuntu and upload the current working tree

**Local** — put your downloaded key in a private directory and substitute
the real path and Elastic IP. Keep this shell open for the upload.

```bash
KEY="$HOME/.ssh/gridprecis.pem"
HOST="YOUR_ELASTIC_IP"
chmod 600 "$KEY"
ssh -i "$KEY" "ubuntu@$HOST"
```

Verify the host fingerprint on the first connection. **Server** — these
commands assume a fresh instance dedicated to this project.

```bash
sudo timedatectl set-timezone UTC
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip git curl cron rsync
sudo systemctl enable --now cron
sudo install -d -o ubuntu -g ubuntu /opt/gridprecis
exit
```

**Local** — use your current files, including uncommitted fixes and new
tests. Install `rsync` locally if missing. This copies only the listed project
paths and excludes local secrets, environments, Git history and logs.

```bash
rsync -av -e "ssh -i $KEY" \
  --exclude='__pycache__/' --exclude='*.pyc' --exclude='.env*' \
  app frontend scripts systemd tests requirements.txt \
  "ubuntu@$HOST:/opt/gridprecis/"
ssh -i "$KEY" "ubuntu@$HOST"
```

## 6. Install, generate and verify the first digest

**Server** — keep the virtual environment in the location the systemd unit expects.

```bash
cd /opt/gridprecis
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest tests/ -q
```

Stop if tests fail. Check SSM and S3 permissions before starting the scheduler.

```bash
export USE_SSM=true AWS_REGION=ap-south-1
.venv/bin/python -c 'from app.storage.s3_store import list_digests; print(list_digests())'
.venv/bin/python -m app.cron.run_weekly_digest
bash scripts/setup_cron.sh
sudo systemctl is-active gridprecis-api
crontab -l
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/digests
curl -fsS http://127.0.0.1:8000/digest/latest | .venv/bin/python -m json.tool
```

If you get `ParameterNotFound`, check that `/gridprecis/S3_BUCKET_NAME` is in
Mumbai in the same AWS account. For `AccessDenied`, check the region and account
in the SSM policy ARN from step 3. After changing regions, rerun the installer
and restart the API with `sudo systemctl restart gridprecis-api`.

An empty new bucket should list `[]` before generation. Afterwards, look in
S3 for `digests/latest.json` and `digests/YYYY/N.json`. The latest endpoint
should contain a race, a winner and sections. Health should show `stale: false`.
The status field alone can still be OK during storage failures.

The installer runs the check daily at **06:00 UTC (11:30 am IST)**. Repeat the
no-argument command once. Expect an existing-round skip. To add historical
rounds for the picker, run the following before enabling paid providers.

```bash
.venv/bin/python -m app.cron.run_weekly_digest --season 2024 --round 24
.venv/bin/python -m app.cron.run_weekly_digest --season 2024 --round 21
```

**Optional private preview** — in the local shell with `KEY` and `HOST` set,
run `ssh -i "$KEY" -N -L 8000:127.0.0.1:8000 "ubuntu@$HOST"`. In a second
local terminal run `python3 -m http.server --bind 127.0.0.1 -d frontend 8080`.
Open http://127.0.0.1:8080/?api=http://127.0.0.1:8000. Close the tunnel with Ctrl+C.

## 7. Serve the site over HTTPS

**Server** — install Caddy using the [stable Ubuntu instructions](https://caddyserver.com/docs/install#debian-ubuntu-raspbian).
Use the following on a fresh host.

```bash
sudo apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl gnupg
curl -fsSL https://dl.cloudsmith.io/public/caddy/stable/gpg.key | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -fsSL https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo chmod a+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg /etc/apt/sources.list.d/caddy-stable.list
sudo apt-get update
sudo apt-get install -y caddy
```

Publish only the three frontend files. The deployed copy uses the site's
origin as its API default. This keeps the local development default intact.

```bash
cd /opt/gridprecis
sudo install -d -m 755 /srv/gridprecis
sudo install -m 644 frontend/index.html frontend/style.css frontend/script.js /srv/gridprecis/
sudo sed -i 's|const DEFAULT_API = "http://localhost:8000";|const DEFAULT_API = location.origin;|' /srv/gridprecis/script.js
grep 'const DEFAULT_API' /srv/gridprecis/script.js
```

Confirm the last command shows `location.origin`. Set your actual hostname and
confirm it resolves to the Elastic IP. On this dedicated server, save the
original Caddy configuration before replacing it.

```bash
SITE=f1.example.com
getent ahostsv4 "$SITE"
sudo cp -n /etc/caddy/Caddyfile /etc/caddy/Caddyfile.original
sudo tee /etc/caddy/Caddyfile >/dev/null <<EOF
$SITE {
    @api path /health /digests /digest/*
    handle @api {
        reverse_proxy 127.0.0.1:8000
    }
    handle {
        root * /srv/gridprecis
        file_server
    }
}
EOF
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl enable --now caddy
sudo systemctl reload caddy
```

Caddy handles [HTTPS certificates and renewal](https://caddyserver.com/docs/automatic-https).
Leave ports 80 and 443 reachable. The proxy exposes the read endpoints only.
FastAPI's interactive docs remain available over the SSH tunnel.

## 8. Test from outside AWS

**Local** — use your real hostname.

```bash
SITE=f1.example.com
curl -fsS "https://$SITE/health"
curl -fsS "https://$SITE/digests"
curl -fsS "https://$SITE/digest/latest" | python3 -m json.tool
curl -s -o /dev/null -w '%{http_code}\n' "https://$SITE/digest/2024/99"
```

The last command should print 404. Open the homepage in a private browser
window with no query string. Verify the latest round, switch to 2024 R21 for
the sprint, and check that R24 has no sprint section. Try a phone on mobile
data to confirm the site works away from your network.

## 9. Enable live storylines and writing

The public site can run in results-only mode. Add both providers to finish
the narrative workflow. Check their pricing, quotas and billing settings first.

1. Get keys from [Google AI Studio](https://aistudio.google.com/apikey) and
   [Tavily](https://app.tavily.com/). In ap-south-1 Parameter Store, add
   `/gridprecis/GOOGLE_AI_STUDIO_API_KEY` and `/gridprecis/TAVILY_API_KEY`
   as Standard `SecureString` values with the default AWS-managed SSM key.
2. Verify that your account supports the model in `app/config.py` against
   [Google's model list](https://ai.google.dev/gemini-api/docs/models).
   If needed, put `GEMINI_MODEL=YOUR_AVAILABLE_MODEL_ID` in
   `/opt/gridprecis/.env` using a text editor. The application only reads the
   bucket and two keys from Parameter Store. Keep the keys out of the file.
3. **Server** — run the following. These commands can use provider credits.

```bash
cd /opt/gridprecis
export USE_SSM=true AWS_REGION=ap-south-1
.venv/bin/python scripts/test_clients_standalone.py
```

Check that Tavily returned results, Gemini responded and neither provider was
skipped. The current Google SDK emits a deprecation warning. If the live check
fails, resolve the key, model access or SDK issue before replacing a digest.

```bash
.venv/bin/python -m app.cron.run_weekly_digest --force
sudo systemctl restart gridprecis-api
tail -n 30 logs/cron.log
curl -fsS http://127.0.0.1:8000/digest/latest | .venv/bin/python -c '
import json, sys
d = json.load(sys.stdin)
print(d["sections"]["key_storylines"])
print(d["sources"])
print(d["critic_note"].get("llm_second_opinion"))
'
```

Check for real source URLs, appropriate confidence labels, and a model
response. Check logs for search, writer or critic fallback warnings. Read
the recap against the linked reports. A successful command can still produce
a template digest. The next scheduled run picks up new credentials automatically.

## 10. Maintain the instance

- **Updates** — repeat the rsync command in step 5, install requirements and
  run tests in step 6. Restart `gridprecis-api` and repeat the three-file
  publication block in step 7 after frontend changes. Recheck step 8.
  Rsync here leaves old files in place. Review renamed or removed files.
- **Scheduling** — check `crontab -l`, `systemctl is-active cron` and
  `tail -n 50 /opt/gridprecis/logs/cron.log` after 06:00 UTC. The last failure
  file can refer to an older run. The eight-day stale warning can be normal
  between races. Set up log rotation before leaving the host unattended.
- **Troubleshooting** — a 502 suggests checking `sudo systemctl status gridprecis-api`
  and `tail -n 50 /opt/gridprecis/logs/api.log`. For TLS errors check DNS,
  ports and `sudo journalctl -u caddy -n 50 --no-pager`. For 500 errors check
  the instance role, bucket, SSM parameter names and region.
- **GitHub Actions** — optional. This checkout started on `master` without a
  remote. The included workflow targets `main` and expects a Git checkout on
  EC2. It cannot update an rsync-only directory or republish `/srv/gridprecis`
  as written. Keep it disabled until you have a remote, a clean matching EC2
  checkout, a deployment step for the frontend and a runner with authorized
  network access. Keep SSH restricted. Do not open port 22 globally for CI.
- **Costs** — [public IPv4 is billed even when idle](https://aws.amazon.com/vpc/pricing/).
  When retiring the project, preserve wanted data, terminate the unused
  instance, release the Elastic IP and review retained volumes, snapshots,
  bucket contents, DNS and provider subscriptions separately.
