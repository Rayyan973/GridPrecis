# GridPrécis — Weekly F1 Race-Weekend Digest

Agentic pipeline (LangGraph) that generates a weekly Formula 1 digest after each race:
structured facts (Jolpica-F1) + narrative storylines (Tavily web search) → drafted digest
(Gemini) → annotation-only critic → flat JSON on S3 → FastAPI → static frontend.

## Architecture

```
                  ┌──────────────┐
                  │ Jolpica-F1   │  results/quali/sprint/standings/pitstops/laps
                  └──────┬───────┘
                         │ fetch_weekend_bundle()
                         ▼
┌──────────┐    ┌────────────────┐    ┌──────────────┐    ┌────────┐    ┌──────────┐
│  fetch   │───▶│ data_analyst   │───▶│    writer    │───▶│ critic │───▶│ assemble │
│ (bundle) │───▶│ (ground truth) │    │ (draft)      │    │(annotate│    │ (digest) │
└──────────┘    └────────────────┘    └──────────────┘    │ only!) │    └────┬─────┘
       ┌──────────────────┐              ▲                └────────┘         │
       │ storyline_       │──────────────┘                                  ▼
       │ researcher       │                                  S3: digests/{season}/{round}.json
       │ (Tavily+Tavily→LLM)                                                + digests/latest.json
       └──────────────────┘                                                 │
                  ▲                                                         ▼
           Tavily search API                                    FastAPI (EC2 :8000)
                                                                  │  ▲ cron Sun 06:00 UTC
                                                                  ▼  │ (same box, separate script)
                                                        static frontend (GitHub Pages)
```

Analyst + Researcher run **in parallel**; Writer joins both; Critic only annotates
(confidence/sources note) — **no revision loop** by design.

## Repo layout

```
app/api/         FastAPI (main.py, routes.py, schemas.py)
app/cron/        run_weekly_digest.py (most-recent-round detect → pipeline → S3)
app/pipeline/    graph.py, state.py, agents/, prompts/
app/clients/     jolpica_client.py, tavily_client.py, llm_client.py
app/storage/     s3_store.py (save/get/latest/list)
frontend/        index.html, style.css, script.js (vanilla, GitHub Pages)
scripts/         deploy.sh, setup_cron.sh, test_*_standalone.py
systemd/         gridprecis-api.service
tests/           pytest suite + fixtures/
```

## Local setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill GOOGLE_AI_STUDIO_API_KEY, TAVILY_API_KEY, S3_BUCKET_NAME
.venv/bin/python scripts/test_clients_standalone.py   # Phase-1 live check
.venv/bin/python -m pytest tests/ -q                  # offline suite (9 tests)
.venv/bin/python -m app.cron.run_weekly_digest --season 2024 --round 24
.venv/bin/python -m uvicorn app.api.main:app --port 8000
# frontend: serve frontend/ statically, e.g. python3 -m http.server -d frontend 8080
# then open http://localhost:8080/?api=http://localhost:8000
```

API: `GET /digest/{season}/{round}`, `GET /digest/latest`, `GET /digests`, `GET /health`
(see `/docs` when running).

## EC2 deployment (manual — nothing here provisions AWS)

1. **Bucket:** create S3 bucket (e.g. `gridprecis-digests`), note the name.
2. **Instance:** Ubuntu 22.04 `t3.micro`, SG inbound TCP `22` (your IP) + `8000`.
   Attach IAM instance profile allowing `ssm:GetParameter` on `/gridprecis/*`
   and `s3:Get/Put/List` scoped to the bucket.
3. **Parameter Store** (region `us-east-1`): `/gridprecis/GOOGLE_AI_STUDIO_API_KEY`,
   `/gridprecis/TAVILY_API_KEY`, `/gridprecis/S3_BUCKET_NAME`.
4. **First deploy:** clone to `/opt/gridprecis`, `python3 -m venv .venv`,
   `pip install -r requirements.txt`, then `bash scripts/setup_cron.sh`
   (installs systemd unit + weekly cron Sun 06:00 UTC).
5. **CI:** add GitHub Secrets `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`
   (optional var `APP_DIR`, default `/opt/gridprecis`). Push to `main`
   triggers `.github/workflows/deploy.yml` → SSH → `scripts/deploy.sh`
   (pytest gate + restart + `/health` gate). **Untested vs a real instance —
   verify manually on first run.**

## Known limitations

- **No practice-session (FP1/FP2/FP3) data in Jolpica-F1.** All practice coverage
  comes from the Storyline Researcher's Tavily web search and may be thinner than
  qualifying/race sections; such items are labeled web-search-only with confidence.
- **Lap data is sampled** (first ~6 laps) — the API paginates over timings, so a
  full-race dump is impractical; the analyst never claims full-race timing facts.
- **Critic is annotation-only** — ungrounded claims are flagged, never auto-fixed.
- **Free-tier ceilings:** Gemini Flash RPM, Tavily monthly searches, t3.micro RAM
  (`--workers 1` + swap recommended).

## Example output (2024 R24 Abu Dhabi, offline fallbacks)

```json
{
 "summary": "Abu Dhabi Grand Prix (2024 R24): Lando Norris wins; pole Lando Norris. Confidence: high.",
 "sections": {
  "qualifying_recap": "Lando Norris took pole with 1:22.595 for the Abu Dhabi Grand Prix.",
  "race_recap": "Abu Dhabi Grand Prix result: 1. Lando Norris (McLaren), 2. Carlos Sainz (Ferrari), 3. Charles Leclerc (Ferrari). Fastest lap: Kevin Magnussen (1:25.637).",
  "standings_impact": "Drivers' leader: Max Verstappen (437 pts). Constructors' leader: McLaren (666 pts).",
  "key_storylines": ["F1 2024 Abu Dhabi practice notes: McLaren looked strong in FP2.", "..."],
  "sprint_recap": null
 },
 "critic_note": {
  "confidence": "high",
  "sources_note": "Checked 10 sentences: 10 grounded, 0 ungrounded. Facts source: Jolpica-F1 2024 R24. ..."
 }
}
```

Full sample: `tests/fixtures/sample_digest_2024_24.json`. Build log: `PROGRESS.md`.
