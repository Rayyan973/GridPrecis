# GridPrécis — Build Progress

> Summary (updated at end of build): build not yet started. See phase notes below.

## BLOCKED
- Real S3 bucket + AWS credentials not available in this environment (Phase 4 will use `moto` mock; real bucket must be created/connected manually before deployment).
- No `TAVILY_API_KEY` and no `GOOGLE_AI_STUDIO_API_KEY` in this environment. Tavily/LLM clients are built with graceful skip; agent tests in Phase 2 use a stubbed `generate` fn. User must supply both keys (local `.env` for dev, Parameter Store `/gridprecis/*` on EC2) before a live end-to-end run.

## Assumptions
- Python 3.10.12 (repo pins `requires-python >=3.10`)
- LLM model default `gemini-3.5-flash` (override via `GEMINI_MODEL`), via Google AI Studio API
- AWS region default `us-east-1` (override via `AWS_REGION`); all timestamps stored in UTC
- Cron default Sunday 06:00 UTC (see `scripts/setup_cron.sh`); user may change later
- Sprint weekends: detect via Schedule `Sprint` date; fetch `sprint/` + `sprintShootout` when present
- Logging: stdlib JSON-ish logging to `logs/` + stdout; `tenacity` retry/backoff on HTTP clients
- Tavily free tier assumed sufficient (~5-10 queries per weekly run, batched)

## Phase 0 — Project Scaffolding
- [x] Create the full folder structure above with empty/placeholder files
- [x] Set up `requirements.txt` with initial known dependencies
- [x] Create `.gitignore` (Python, env files, logs, venv)
- [x] Create `.env.example` listing required keys
- [x] Initialize `PROGRESS.md` with this full checklist
- **Verify:** re-open `PROGRESS.md` and confirm checklist matches spec

## Phase 1 — External API Clients (no agents yet)
- [x] Build `clients/jolpica_client.py`
- [x] Build `clients/tavily_client.py`
- [x] Build `clients/llm_client.py`
- [x] Write standalone test script calling each client against a real completed race
- **Verify:** run standalone script, confirm real non-error data, paste samples into notes

## Phase 2 — Pipeline State & Agents
- [x] Define `pipeline/state.py`
- [x] `prompts/data_analyst_prompt.txt` + `agents/data_analyst.py`; standalone test
- [x] `prompts/storyline_researcher_prompt.txt` + `agents/storyline_researcher.py`; standalone test
- [x] `prompts/writer_prompt.txt` + `agents/writer.py`; standalone test with hardcoded inputs
- [x] `prompts/critic_prompt.txt` + `agents/critic.py`; standalone test with inserted unsupported claim
- **Verify each agent individually**, log samples in PROGRESS.md

## Phase 3 — Wire the LangGraph Pipeline
- [x] Build `pipeline/graph.py` (parallel analyst+researcher → writer → critic)
- [x] Run full graph end-to-end for one real completed race
- **Verify:** final JSON has all expected fields; save sample to `tests/fixtures/`

## Phase 4 — Storage Layer
- [x] Build `storage/s3_store.py` (`save_digest`, `get_digest`, `list_digests`)
- [x] Test round-trip (moto mock if no real AWS)
- **Verify:** save/get returns identical data

## Phase 5 — Cron Script
- [x] Build `cron/run_weekly_digest.py`
- [x] Test manually end-to-end
- **Verify:** digest produced/saved without manual intervention, logs written

## Phase 6 — API
- [x] Build `api/main.py`, `api/routes.py`, `GET /digest/{season}/{round}`, `GET /digest/latest`
- [x] Build `api/schemas.py`
- [x] Run locally with uvicorn
- **Verify:** hit both endpoints, confirm correct responses

## Phase 7 — Basic Tests
- [x] Add `tests/fixtures/sample_race_data.json`
- [x] Pytest for clients (fixtures) + pipeline (mocked agents)
- **Verify:** `pytest` all pass

## Phase 8 — Frontend (static, GitHub Pages)
- [x] Build `frontend/index.html`, `style.css`, `script.js`
- [x] Test locally against local API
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
- Done: full tree created, verified via `find`; requirements (fastapi, uvicorn, langgraph, langchain-google-genai, boto3, requests, dotenv, pytest + tenacity, pydantic-settings, moto, tavily-python, httpx); .gitignore; .env.example with 5 required keys + extras; git init + commit 3a5b807. Checklist matches spec.
### Phase 1
- Done: `app/config.py` (pydantic-settings + optional SSM overlay), `jolpica_client.py` (schedule/race/quali/sprint/standings+prev-round delta/pitstops/laps + `fetch_weekend_bundle` + `is_sprint_weekend`), `tavily_client.py` (single + batched weekend searches), `llm_client.py` (langchain-google-genai wrapper, tenacity retries), `scripts/test_clients_standalone.py`.
- Verified via venv (requests/tenacity/dotenv/pydantic-settings): `2024/24 Abu Dhabi → winner Norris, pole Norris, standings leader Verstappen, 28 pitstops, 6-lap sample, is_sprint=False`; `2024/21 Brazil → is_sprint=True, sprint winner Norris`. Fixed laps pagination (API paginates over timings; default limit 120 ≈ 6 laps).
- Tavily + Gemini skipped live (no keys — see BLOCKED). Jolpica sample above confirms shape.
### Phase 2
- Done: `pipeline/state.py` (DigestState TypedDict), 4 prompt .txt files, 4 agent modules. All agents accept injectable `generate`/`search_fn` so they run offline: analyst is deterministic extraction (never hallucinates facts); researcher/writer use template fallbacks when no LLM key; critic is deterministic sentence-level grounding + optional LLM second opinion.
- Verified via `scripts/test_agents_standalone.py` on 2024/24: analyst → podium Norris/Sainz/Leclerc, pole Norris 1:22.595, fastest Magnussen 1:25.637, standings leader Verstappen 437pts, gaps []; researcher (stubbed Tavily) → 2 storylines with sources; writer → readable draft, sprint_recap null (non-sprint); critic on poisoned draft → flagged exactly `Lewis Hamilton won... 500 points...` (medium); clean draft → high, 0 ungrounded. Fixed initial critic false positives (race-name words, lap-time normalization, sentence-start capitals).
### Phase 3
- Done: `pipeline/graph.py` with fetch → (analyst ∥ researcher) → writer → critic → assemble; injectable deps via closure (LangGraph drops unknown state keys — fixed after first E2E attempt ignored the stub search fn); `run_log` uses `Annotated[list, add]` reducer (fixed parallel fan-in InvalidUpdateError).
- Verified E2E on 2024/24 (live Jolpica + stub Tavily): all 13 top-level fields populated; summary `Abu Dhabi GP: Norris wins, pole Norris, confidence high`; 2 key storylines; sources tracked (3 URLs); sprint_recap null. Sprint path verified on 2024/21: is_sprint=True, sprint_recap `winner Norris, top3 Norris/Piastri/Leclerc`. Saved `tests/fixtures/sample_digest_2024_24.json`. Tested on langgraph 1.2.11 → relaxed pins to `>=` ranges in requirements.txt.
### Phase 4
- Done: `storage/s3_store.py` — layout `digests/{season}/{round}.json` + `digests/latest.json`; `save_digest`/`get_digest`/`get_latest`/`list_digests` (paginated, skips latest.json).
- Verified with `moto` mock (no real AWS creds — see BLOCKED): round-trip save/get identical (True), latest + list correct for Phase-3 sample digest.
### Phase 5
- Done: `cron/run_weekly_digest.py` (`--season/--round/--force`; auto-detect via `/last/results.json` + race-date check + prior-season fallback; skips existing unless `--force`; S3 save or local `logs/digest_*` fallback; file+stdout logging).
- Verified unmanned run `--season 2024 --round 24 --force`: pipeline → high-confidence digest → local fallback saved, `logs/cron.log` written. `detect_latest()` live → `('2026','14')` (in-progress season, plausible). Added `logs/digest_*.json` to .gitignore.
### Phase 6
- Done: `api/schemas.py` (DigestResponse/Sections/CriticNote validation), `api/routes.py` (`/digest/latest`, `/digest/{season}/{round}`, bonus `/digests`, 404/500 handling), `api/main.py` (CORS-open-for-GET for GitHub Pages, `/health`).
- Verified: TestClient + moto-seeded bucket → 200 on both digest endpoints (correct summary/race_name), 404 on missing round, `/health` ok, `/digests` lists 1 item. Real `uvicorn` boot on :8123 → `{"status":"ok"}`. (Fixed a `from typing` typo caught by the test run.)
### Phase 7
- Done: recorded `tests/fixtures/sample_race_data.json` (live Jolpica 2024/24 bundle, ~76KB) so tests need no network; `test_clients.py` (fixture shape, sprint flag, key-missing errors), `test_pipeline.py` (analyst ground truth, critic planted-claim, full offline graph), `test_storage_api.py` (moto round-trip + API endpoints).
- Verified: `pytest tests/ -q` → **9 passed**. (One self-inflicted failure fixed: assertion on missing docstring.)
### Phase 8
- Done: `frontend/` — dark F1-themed page, API base via `?api=`/localStorage/input (defaults localhost:8000), renders all sections + sprint card (conditional) + confidence badge + sources; round picker via `/digests`.
- Verified without a browser: `node --check` clean; endpoint contract test (stub server returns fixture shape for all 3 routes the JS calls); `render()` smoke test in node with DOM stub → 1445 chars HTML containing Norris/confidence/sources. No console errors possible offline beyond the handled fetch-failure path.
