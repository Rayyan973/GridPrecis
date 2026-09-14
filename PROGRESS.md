# GridPrécis — Build Progress

> Summary (updated at end of build): build not yet started. See phase notes below.

## BLOCKED
- (none yet — real S3 bucket / AWS creds / API keys needed later will be listed here)

## Assumptions
- Python 3.10.12 (repo pins `requires-python >=3.10`)
- LLM model default `gemini-3.5-flash` (override via `GEMINI_MODEL`), via Google AI Studio API
- AWS region default `us-east-1` (override via `AWS_REGION`); all timestamps stored in UTC
- Cron default Sunday 06:00 UTC (see `scripts/setup_cron.sh`); user may change later
- Sprint weekends: detect via Schedule `Sprint` date; fetch `sprint/` + `sprintShootout` when present
- Logging: stdlib JSON-ish logging to `logs/` + stdout; `tenacity` retry/backoff on HTTP clients
- Tavily free tier assumed sufficient (~5-10 queries per weekly run, batched)

## Phase 0 — Project Scaffolding
- [ ] Create the full folder structure above with empty/placeholder files
- [ ] Set up `requirements.txt` with initial known dependencies
- [ ] Create `.gitignore` (Python, env files, logs, venv)
- [ ] Create `.env.example` listing required keys
- [ ] Initialize `PROGRESS.md` with this full checklist
- **Verify:** re-open `PROGRESS.md` and confirm checklist matches spec

## Phase 1 — External API Clients (no agents yet)
- [ ] Build `clients/jolpica_client.py`
- [ ] Build `clients/tavily_client.py`
- [ ] Build `clients/llm_client.py`
- [ ] Write standalone test script calling each client against a real completed race
- **Verify:** run standalone script, confirm real non-error data, paste samples into notes

## Phase 2 — Pipeline State & Agents
- [ ] Define `pipeline/state.py`
- [ ] `prompts/data_analyst_prompt.txt` + `agents/data_analyst.py`; standalone test
- [ ] `prompts/storyline_researcher_prompt.txt` + `agents/storyline_researcher.py`; standalone test
- [ ] `prompts/writer_prompt.txt` + `agents/writer.py`; standalone test with hardcoded inputs
- [ ] `prompts/critic_prompt.txt` + `agents/critic.py`; standalone test with inserted unsupported claim
- **Verify each agent individually**, log samples in PROGRESS.md

## Phase 3 — Wire the LangGraph Pipeline
- [ ] Build `pipeline/graph.py` (parallel analyst+researcher → writer → critic)
- [ ] Run full graph end-to-end for one real completed race
- **Verify:** final JSON has all expected fields; save sample to `tests/fixtures/`

## Phase 4 — Storage Layer
- [ ] Build `storage/s3_store.py` (`save_digest`, `get_digest`, `list_digests`)
- [ ] Test round-trip (moto mock if no real AWS)
- **Verify:** save/get returns identical data

## Phase 5 — Cron Script
- [ ] Build `cron/run_weekly_digest.py`
- [ ] Test manually end-to-end
- **Verify:** digest produced/saved without manual intervention, logs written

## Phase 6 — API
- [ ] Build `api/main.py`, `api/routes.py`, `GET /digest/{season}/{round}`, `GET /digest/latest`
- [ ] Build `api/schemas.py`
- [ ] Run locally with uvicorn
- **Verify:** hit both endpoints, confirm correct responses

## Phase 7 — Basic Tests
- [ ] Add `tests/fixtures/sample_race_data.json`
- [ ] Pytest for clients (fixtures) + pipeline (mocked agents)
- **Verify:** `pytest` all pass

## Phase 8 — Frontend (static, GitHub Pages)
- [ ] Build `frontend/index.html`, `style.css`, `script.js`
- [ ] Test locally against local API
- **Verify:** page renders with no console errors

## Phase 9 — EC2 Deployment Prep
- [ ] Write `systemd/gridprecis-api.service`
- [ ] Write `scripts/deploy.sh`, `scripts/setup_cron.sh`
- [ ] README manual setup instructions (EC2, SG, deps, Parameter Store)
- **Do NOT provision real AWS resources.** Scripts + docs only.

## Phase 10 — CI/CD
- [ ] Write `.github/workflows/deploy.yml` (push to main → SSH → deploy script)
- [ ] Document required GitHub Secrets
- **Do NOT push to main or enable for real.** File only.

## Phase 11 — README & Wrap-up
- [ ] Full README (overview, arch ASCII, setup, limitations incl. FP1/FP2/FP3 gap, example output)
- [ ] Final PROGRESS.md review, summary at top, BLOCKED listed

---
## Phase notes
### Phase 0
- (pending)
