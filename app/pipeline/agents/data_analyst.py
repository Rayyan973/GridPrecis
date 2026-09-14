"""Data Analyst agent — the ONLY source of hard facts. Deterministic extraction
from the Jolpica bundle (no LLM: structured data must never be hallucinated)."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)
PROMPT = (Path(__file__).parent.parent / "prompts" / "data_analyst_prompt.txt").read_text()


def _drv(r: dict) -> str:
    d = r.get("Driver") or {}
    return f"{d.get('givenName', '')} {d.get('familyName', '')}".strip()


def _con(r: dict) -> str:
    return (r.get("Constructor") or {}).get("name", "")


def _standings_delta(curr: dict, prev: dict, key: str) -> dict[str, int | None]:
    prev_pos = {}
    for s in (prev.get(key) or []):
        ident = (s.get("Driver") or s.get("Constructor") or {}).get("driverId") or \
                (s.get("Driver") or s.get("Constructor") or {}).get("constructorId")
        prev_pos[ident] = s.get("position")
    out = {}
    for s in (curr.get(key) or []):
        ident = (s.get("Driver") or s.get("Constructor") or {}).get("driverId") or \
                (s.get("Driver") or s.get("Constructor") or {}).get("constructorId")
        try:
            out[ident] = int(prev_pos[ident]) - int(s.get("position")) if ident in prev_pos else None
        except (TypeError, ValueError):
            out[ident] = None
    return out


def extract_facts(bundle: dict[str, Any]) -> dict[str, Any]:
    race = bundle.get("race") or {}
    quali = bundle.get("qualifying") or {}
    sprint = bundle.get("sprint") or {}
    gaps: list[str] = []

    results = race.get("Results") or []
    podium = [
        {"position": r.get("position"), "driver": _drv(r), "constructor": _con(r),
         "time_or_gap": (r.get("Time") or {}).get("time", r.get("status", "")),
         "points": r.get("points")}
        for r in results[:3]
    ]
    if not podium:
        gaps.append("race results missing")

    qres = quali.get("QualifyingResults") or []
    pole = {"driver": None, "constructor": None, "q3_time": None}
    if qres:
        pole = {"driver": _drv(qres[0]), "constructor": _con(qres[0]), "q3_time": qres[0].get("Q3")}
    else:
        gaps.append("qualifying results missing")

    fastest = {"driver": None, "time": None, "lap": None}
    for r in results:
        fl = r.get("FastestLap") or {}
        if fl.get("rank") == "1":
            fastest = {"driver": _drv(r), "time": (fl.get("Time") or {}).get("time"), "lap": fl.get("lap")}
            break
    if not fastest["driver"]:
        gaps.append("fastest lap not identified")

    sprint_out = {"winner": None, "top3": [], "note": "not a sprint weekend"}
    if bundle.get("is_sprint_weekend"):
        sres = sprint.get("SprintResults") or sprint.get("Results") or []
        if sres:
            sprint_out = {"winner": _drv(sres[0]), "top3": [_drv(r) for r in sres[:3]], "note": "sprint race held"}
        else:
            sprint_out = {"winner": None, "top3": [], "note": "sprint weekend but sprint data missing"}
            gaps.append("sprint data missing")

    drv = bundle.get("driver_standings") or {}
    drv_prev = bundle.get("driver_standings_prev") or {}
    d_delta = _standings_delta(drv, drv_prev, "DriverStandings")
    top_drv = []
    for s in (drv.get("DriverStandings") or [])[:5]:
        ident = (s.get("Driver") or {}).get("driverId")
        top_drv.append({"position": s.get("position"),
                        "driver": f"{(s.get('Driver') or {}).get('givenName', '')} {(s.get('Driver') or {}).get('familyName', '')}".strip(),
                        "points": s.get("points"), "delta_positions": d_delta.get(ident)})

    con = bundle.get("constructor_standings") or {}
    con_prev = bundle.get("constructor_standings_prev") or {}
    c_delta = _standings_delta(con, con_prev, "ConstructorStandings")
    top_con = []
    for s in (con.get("ConstructorStandings") or [])[:5]:
        ident = (s.get("Constructor") or {}).get("constructorId")
        top_con.append({"position": s.get("position"), "constructor": (s.get("Constructor") or {}).get("name"),
                        "points": s.get("points"), "delta_positions": c_delta.get(ident)})

    retirements = [_drv(r) for r in results if (r.get("status") or "").lower() not in ("finished", "+1 lap", "+2 laps", "+3 laps") and not str(r.get("status", "")).startswith("+")]
    retirements = [d for d in retirements if d]
    pits = bundle.get("pitstops") or []
    laps = bundle.get("laps_sample") or []
    leader_lap1 = None
    if laps:
        timings = (laps[0].get("Timings") or [])
        if timings:
            leader_lap1 = timings[0].get("driverId")

    return {
        "race_name": race.get("raceName", ""), "season": bundle.get("season", ""),
        "round": bundle.get("round", ""), "circuit": (race.get("Circuit") or {}).get("circuitName", ""),
        "date": race.get("date", ""), "is_sprint_weekend": bool(bundle.get("is_sprint_weekend")),
        "podium": podium, "pole": pole, "fastest_lap": fastest, "sprint": sprint_out,
        "driver_standings_top5": top_drv, "constructor_standings_top5": top_con,
        "retirements": retirements,
        "pit_summary": {"total_stops": len(pits),
                        "note": f"{len(pits)} recorded stops; early leader (lap 1): {leader_lap1}" if leader_lap1 else f"{len(pits)} recorded stops"},
        "gaps": gaps,
    }


def run(state: dict, **kwargs) -> dict:
    """LangGraph node: reads state['weekend_bundle'], writes state['analyst_facts']."""
    bundle = state.get("weekend_bundle") or {}
    facts = extract_facts(bundle)
    log.info("analyst facts: %s R%s podium=%s", facts["season"], facts["round"],
             [p["driver"] for p in facts["podium"]])
    return {"analyst_facts": facts,
            "race_name": facts["race_name"],
            "is_sprint_weekend": facts["is_sprint_weekend"],
            "run_log": [*state.get("run_log", []), "data_analyst: facts extracted"]}

# Backwards-compat alias for tests
run_data_analyst = run
