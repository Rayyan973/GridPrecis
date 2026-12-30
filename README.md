# GridPrécis

A weekly Formula 1 digest for each completed Grand Prix. Pick a round to read
the qualifying, sprint and race recaps, check the championship leaders and see
which claims the critic flagged.

available on http://gridprecis.13.207.117.176.sslip.io/

## Run it locally

Use Python 3.10+ from the project root. A fresh checkout only needs internet
access to Jolpica-F1 to generate a digest. The tests run offline.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest tests/ -q
.venv/bin/python -m app.cron.run_weekly_digest --season 2024 --round 24
.venv/bin/python -m uvicorn app.api.main:app --port 8000
```

In a second terminal, serve the frontend.

```bash
python3 -m http.server --bind 127.0.0.1 -d frontend 8080
```

Open [GridPrécis](http://127.0.0.1:8080/?api=http://127.0.0.1:8000).
Abu Dhabi should show Lando Norris on pole and a Norris, Sainz, Leclerc podium.
Generate 2024 round 21 the same way and reload to try the sprint view. Round
24 stays selected until you pick 21.

With no bucket configured, the generator and API share
`logs/digest_{season}_{round}.json`. Set `LOG_DIR` for a different directory.
See [SETUP.md](SETUP.md) for optional Gemini, Tavily, S3 and EC2 setup.

## How a round gets published

```text
                   ┌─ analyst (Jolpica results) ─┐
weekend bundle ────┤                             ├─ writer ─ critic ─ assemble
                   └─ researcher (Tavily) ────────┘                      │
                                                                         ▼
static page ◀──────────── FastAPI ◀────────────── local JSON or S3 digests
```

- The cron command accepts a season and round, just a season, or neither.
  With no round it checks the last published result. With no season it also
  checks the previous year if the current season has no completed race.
- The EC2 job checks daily at 06:00 UTC. It skips saved rounds unless you pass
  `--force`. A failed run can retry the next day. A check still reads Jolpica
  and storage, even on days with no new digest.
- LangGraph runs the analyst and researcher in parallel. Race figures come
  from Jolpica. The researcher uses three searches when Tavily is enabled.
  Without Gemini the writer formats the facts and available search excerpts.
- The critic annotates the draft. If the name and number check flags a
  sentence, the writer can revise once. The critic checks that draft again.
  Any remaining flags are published alongside the recap.
- S3 holds `digests/{season}/{round}.json` and a copy at `digests/latest.json`.
  A backfill leaves newer rounds in place. Run one publisher at a time.

## Read the digest

| GET | Response |
| --- | --- |
| `/digest/latest` | Highest published season and round |
| `/digest/2024/24` | One round, or 404 if absent |
| `/digests` | Published rounds in numerical order with their keys |
| `/health` | API status, latest digest age in hours and freshness |

The API is read-only. See [the local schema](http://127.0.0.1:8000/docs).
Missing data and storage errors give different responses. A missing digest
returns 404, an invalid path parameter 422 and a storage failure 500.

### Abu Dhabi 2024, without search or model keys

```json
{
    "summary": "Abu Dhabi Grand Prix (2024 R24): Lando Norris wins; pole Lando Norris. Confidence: high.",
    "sections": {
        "qualifying_recap": "Lando Norris took pole with 1:22.595 for the Abu Dhabi Grand Prix.",
        "race_recap": "Abu Dhabi Grand Prix result: 1. Lando Norris (McLaren), 2. Carlos Sainz (Ferrari), 3. Charles Leclerc (Ferrari). Fastest lap: Kevin Magnussen (1:25.637).",
        "standings_impact": "Drivers' leader: Max Verstappen (437 pts). Constructors' leader: McLaren (666 pts).",
        "key_storylines": ["No storyline data available."],
        "sprint_recap": null
    }
}
```

This excerpt omits the facts, sources, critic note and race metadata.
[The original sample](tests/fixtures/sample_digest_2024_24.json) is retained
to test older saved files. It uses example search URLs and predates the fix
for lapped finishers.

## Limits

- Practice coverage comes from web searches only. There is no separate sprint
  shootout feed. The lap sample covers 120 driver timings, about six laps.
  The pit count covers up to 100 returned stops.
- Confidence measures matching names and figures. A sentence can put two
  known drivers in the wrong order and still pass. An optional Gemini second
  opinion is stored separately.
- Freshness measures generation time. A race-free fortnight can trip the
  eight-day warning even with a working scheduler.
- Provider quotas apply. The client waits on Jolpica rate limits. Repeated
  forced runs can take longer and use additional model and search calls.

See [PROGRESS.md](PROGRESS.md) for checks and remaining live verification.
