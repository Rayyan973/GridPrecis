"""Jolpica-F1 client (structured race data). Public API, no key needed.

Docs: https://api.jolpi.ca/ergast/f1 (Ergast-compatible).
Covers: schedule, race results, qualifying, sprint, sprint shootout
(via qualifying on sprint weekends where applicable), driver/constructor
standings, pit stops, lap times.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

log = logging.getLogger(__name__)

DEFAULT_BASE = "https://api.jolpi.ca/ergast/f1"
TIMEOUT = 20


def _base(base_url: Optional[str] = None) -> str:
    return (base_url or DEFAULT_BASE).rstrip("/")


@retry(
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((requests.RequestException,)),
    reraise=True,
)
def _get(url: str) -> dict[str, Any]:
    log.info("GET %s", url)
    resp = requests.get(url, timeout=TIMEOUT, headers={"Accept": "application/json"})
    resp.raise_for_status()
    return resp.json()


def _table(payload: dict, *keys: str, default=None):
    node = payload.get("MRData", payload)
    for k in keys:
        if not isinstance(node, dict) or k not in node:
            return default
        node = node[k]
    return node


def get_schedule(season: int | str, base_url: Optional[str] = None) -> dict[str, Any]:
    """Full season schedule (used for sprint detection + most-recent-round logic)."""
    url = f"{_base(base_url)}/{season}.json?limit=100"
    data = _get(url)
    races = _table(data, "RaceTable", "Races", default=[]) or []
    return {"season": str(season), "races": races}


def get_round_info(season: int | str, round_: int | str, base_url: Optional[str] = None) -> dict[str, Any]:
    sched = get_schedule(season, base_url)
    for r in sched["races"]:
        if str(r.get("round")) == str(round_):
            return r
    return {}


def is_sprint_weekend(season: int | str, round_: int | str, base_url: Optional[str] = None) -> bool:
    info = get_round_info(season, round_, base_url)
    return bool(info.get("Sprint"))


def get_race_results(season: int | str, round_: int | str, base_url: Optional[str] = None) -> dict[str, Any]:
    url = f"{_base(base_url)}/{season}/{round_}/results.json"
    data = _get(url)
    races = _table(data, "RaceTable", "Races", default=[]) or []
    return races[0] if races else {}


def get_qualifying_results(season: int | str, round_: int | str, base_url: Optional[str] = None) -> dict[str, Any]:
    url = f"{_base(base_url)}/{season}/{round_}/qualifying.json"
    data = _get(url)
    races = _table(data, "RaceTable", "Races", default=[]) or []
    return races[0] if races else {}


def get_sprint_results(season: int | str, round_: int | str, base_url: Optional[str] = None) -> dict[str, Any]:
    """Sprint race result; {} when not a sprint weekend."""
    url = f"{_base(base_url)}/{season}/{round_}/sprint.json"
    try:
        data = _get(url)
    except requests.HTTPError as e:
        log.warning("sprint fetch failed (likely non-sprint weekend): %s", e)
        return {}
    races = _table(data, "RaceTable", "Races", default=[]) or []
    return races[0] if races else {}


def get_driver_standings(season: int | str, round_: int | str | None = None, base_url: Optional[str] = None) -> dict[str, Any]:
    seg = f"/{round_}" if round_ is not None else ""
    url = f"{_base(base_url)}/{season}{seg}/driverStandings.json"
    data = _get(url)
    lists = _table(data, "StandingsTable", "StandingsLists", default=[]) or []
    return lists[0] if lists else {}


def get_constructor_standings(season: int | str, round_: int | str | None = None, base_url: Optional[str] = None) -> dict[str, Any]:
    seg = f"/{round_}" if round_ is not None else ""
    url = f"{_base(base_url)}/{season}{seg}/constructorStandings.json"
    data = _get(url)
    lists = _table(data, "StandingsTable", "StandingsLists", default=[]) or []
    return lists[0] if lists else {}


def get_pitstops(season: int | str, round_: int | str, base_url: Optional[str] = None, limit: int = 100) -> list[dict[str, Any]]:
    url = f"{_base(base_url)}/{season}/{round_}/pitstops.json?limit={limit}"
    data = _get(url)
    races = _table(data, "RaceTable", "Races", default=[]) or []
    if not races:
        return []
    return races[0].get("PitStops", []) or []


def get_laps(season: int | str, round_: int | str, base_url: Optional[str] = None, limit: int = 120) -> list[dict[str, Any]]:
    """Sample of early-race timing data. NOTE: the API paginates over individual
    driver timings (not laps), so limit=120 yields roughly the first ~6 laps."""
    url = f"{_base(base_url)}/{season}/{round_}/laps.json?limit={limit}"
    data = _get(url)
    races = _table(data, "RaceTable", "Races", default=[]) or []
    if not races:
        return []
    return races[0].get("Laps", []) or []


def get_last_completed_round(season: int | str, base_url: Optional[str] = None) -> dict[str, Any]:
    """Most recently completed round via /current/last/results.json equivalent."""
    url = f"{_base(base_url)}/{season}/last/results.json"
    data = _get(url)
    races = _table(data, "RaceTable", "Races", default=[]) or []
    return races[0] if races else {}


def fetch_weekend_bundle(season: int | str, round_: int | str, base_url: Optional[str] = None) -> dict[str, Any]:
    """One-call bundle used by the Data Analyst agent."""
    b = _base(base_url)
    round_info = get_round_info(season, round_, b)
    sprint = bool(round_info.get("Sprint"))
    bundle: dict[str, Any] = {
        "season": str(season),
        "round": str(round_),
        "round_info": round_info,
        "is_sprint_weekend": sprint,
        "race": get_race_results(season, round_, b),
        "qualifying": get_qualifying_results(season, round_, b),
        "sprint": get_sprint_results(season, round_, b) if sprint else {},
        "driver_standings": get_driver_standings(season, round_, b),
        "constructor_standings": get_constructor_standings(season, round_, b),
        "pitstops": get_pitstops(season, round_, b),
        "laps_sample": get_laps(season, round_, b),
    }
    # Standings delta: compare with previous round when round > 1
    try:
        if int(round_) > 1:
            bundle["driver_standings_prev"] = get_driver_standings(season, int(round_) - 1, b)
            bundle["constructor_standings_prev"] = get_constructor_standings(season, int(round_) - 1, b)
        else:
            bundle["driver_standings_prev"] = {}
            bundle["constructor_standings_prev"] = {}
    except (ValueError, TypeError):
        bundle["driver_standings_prev"] = {}
        bundle["constructor_standings_prev"] = {}
    return bundle
