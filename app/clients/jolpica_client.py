import logging

import requests
from tenacity import retry, stop_after_attempt, retry_if_exception_type

from app.config import get_settings

log = logging.getLogger(__name__)
DEFAULT_BASE = "https://api.jolpi.ca/ergast/f1"
TIMEOUT = 20

def _base(base_url=None):
    return (base_url or get_settings().JOLPICA_BASE_URL or DEFAULT_BASE).rstrip("/")

def retry_delay(state):
    error = state.outcome.exception()
    response = error.response
    if response is not None and response.status_code == 429:
        #an entire weekend takes about ten requests
        delay = response.headers.get("Retry-After", "")
        return int(delay) if delay.isdigit() else 60
    return 2**(state.attempt_number-1)

@retry(stop=stop_after_attempt(4), wait=retry_delay,
       retry=retry_if_exception_type(requests.RequestException), reraise=True)
def _get(url):
    log.info("GET %s", url)
    response = requests.get(url, timeout=TIMEOUT, headers={"Accept": "application/json"})
    response.raise_for_status()
    data = response.json()
    return data.get("MRData", data)

def get_schedule(season, base_url=None):
    data = _get(f"{_base(base_url)}/{season}.json?limit=100")
    return {"season": str(season), "races": data["RaceTable"]["Races"]}

def get_round_info(season, round_, base_url=None):
    schedule = get_schedule(season, base_url)
    for race in schedule["races"]:
        if str(race["round"]) == str(round_):
            return race
    return {}

def is_sprint_weekend(season, round_, base_url=None):
    info = get_round_info(season, round_, base_url)
    return bool(info.get("Sprint"))

def _race(season, round_, endpoint, base_url):
    data = _get(f"{_base(base_url)}/{season}/{round_}/{endpoint}")
    races = data["RaceTable"]["Races"]
    return races[0] if races else {}

def get_race_results(season, round_, base_url=None):
    return _race(season, round_, "results.json", base_url)

def get_last_completed_round(season, base_url=None):
    return get_race_results(season, "last", base_url)

def get_qualifying_results(season, round_, base_url=None):
    return _race(season, round_, "qualifying.json", base_url)

def get_sprint_results(season, round_, base_url=None):
    try:
        return _race(season, round_, "sprint.json", base_url)
    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code == 404:
            return {}
        raise

def _standings(season, round_, endpoint, base_url):
    path = str(season) if round_ is None else f"{season}/{round_}"
    data = _get(f"{_base(base_url)}/{path}/{endpoint}.json")
    standings = data["StandingsTable"]["StandingsLists"]
    return standings[0] if standings else {}

def get_driver_standings(season, round_=None, base_url=None):
    return _standings(season, round_, "driverStandings", base_url)

def get_constructor_standings(season, round_=None, base_url=None):
    return _standings(season, round_, "constructorStandings", base_url)

def get_pitstops(season, round_, base_url=None, limit=100):
    race = _race(season, round_, f"pitstops.json?limit={limit}", base_url)
    return race.get("PitStops") or []

def get_laps(season, round_, base_url=None, limit=120):
    #120 timings gives us about 6 laps with 20 drivers
    race = _race(season, round_, f"laps.json?limit={limit}", base_url)
    return race.get("Laps") or []

def fetch_weekend_bundle(season, round_, base_url=None):
    base = _base(base_url)
    info = get_round_info(season, round_, base)
    sprint = bool(info.get("Sprint"))
    race = get_race_results(season, round_, base)
    if not race.get("Results"):
        raise ValueError(f"no race results for {season}/{round_}")

    bundle = {
        "season": str(season),
        "round": str(round_),
        "round_info": info,
        "is_sprint_weekend": sprint,
        "race": race,
        "qualifying": get_qualifying_results(season, round_, base),
        "sprint": get_sprint_results(season, round_, base) if sprint else {},
        "driver_standings": get_driver_standings(season, round_, base),
        "constructor_standings": get_constructor_standings(season, round_, base),
        "pitstops": get_pitstops(season, round_, base),
        "laps_sample": get_laps(season, round_, base),
        "driver_standings_prev": {},
        "constructor_standings_prev": {}
    }
    prev = int(round_)-1
    if prev > 0:
        bundle["driver_standings_prev"] = get_driver_standings(season, prev, base)
        bundle["constructor_standings_prev"] = get_constructor_standings(season, prev, base)
    return bundle
