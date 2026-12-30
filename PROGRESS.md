# GridPrécis progress

## 29 December 2026

The local path works from a clean Python 3.10.12 virtual environment. The two
live 2024 runs used public Jolpica data, the template writer and a temporary
directory. No cloud resources were provisioned.

| Original phase | Checked result |
| --- | --- |
| 0. Setup | Installed requirements in a clean venv. `pip check` passed. |
| 1. Clients | Live 2024 R24 returned 28 pit stops and six sampled laps. R21 returned sprint results. Tested Tavily and Gemini with mocks. |
| 2. Agents | Norris, Sainz and Leclerc on the podium. The critic flagged the planted Hamilton claim with 500 points. |
| 3. Graph | Parallel analysis and research feed one draft. The critic only annotates. The writer can revise once, and the graph checks that revision. |
| 4. Storage | Local JSON and moto S3 round trips passed. Backfills kept the newer round. A retry repaired a missing latest copy. |
| 5. Cron | The no-argument run detected 2026 R23. The next run skipped it. Explicit 2024 R21 and R24 generation and forced refreshes passed. |
| 6. API | Tested all four GET routes, bad input, absent rounds, storage failure and the eight-day freshness boundary. |
| 7. Tests | 30 passed in both the existing and clean venv. No failures or skips. Four dependency warnings from LangGraph, Starlette and Google packages. |
| 8. Frontend | Headless Firefox with Uvicorn and the static server loaded R24, switched to R21, displayed a failed API request and recovered after changing the address. The selection of API persisted after refresh. |
| 9. EC2 preparation | Verified the systemd unit with the checkout path substituted. Both shell scripts passed syntax checks. Tested empty and existing crontabs with fake commands and rejected a dirty deploy checkout. |
| 10. CI | Parsed the workflow and checked the main branch trigger and script path. No push or deployment. |
| 11. Documentation | [README](README.md) covers the local path and limitations. [Setup](SETUP.md) covers the optional services and first deployment. |

### Changes since the original build

- The old health test treated a September timestamp as permanently fresh.
  Tests now fix the clock and cover missing, fresh and stale digests.
- Six lapped finishers in the R24 fixture had been counted as retirements.
  The original JSON sample stays in place as a compatibility fixture.
- The API reads the same local files as cron. Parameter Store settings reach
  storage, search and generation. A missing SSM bucket fails the run.
- Practice reports carry web coverage and confidence labels. The critic
  checks race figures against official data even if a number appears in a
  search excerpt. Model replies with malformed sections fall back to the
  template or the previous draft.
- A live burst hit HTTP 429. The client now respects a numeric Retry-After
  header and otherwise waits a minute on 429. The retry test uses a fake
  clock delay. The subsequent live runs passed.
- Cron checks daily at 06:00 UTC. The deployment script requires a clean
  checkout and fast-forward updates. Manual runs use the current branch.
  The workflow still targets main.

### Live checks still open

1. Run `scripts/test_clients_standalone.py` with authorized Tavily and Gemini
   credentials. Verify a cited digest with the selected model. The Google SDK
   in the current dependency set warns that it is deprecated.
2. On a staging bucket, verify the instance role, SSM reads and both S3 keys.
   The suite uses moto for these services.
3. When deployment is authorized, verify the systemd and cron jobs, the HTTPS
   frontend connection and the first GitHub Actions run. This checkout is
   local to master and has no remote.
