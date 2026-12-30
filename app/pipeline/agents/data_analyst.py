#all race figures come directly from Jolpica

def driver_name(row):
    driver = row.get("Driver") or {}
    return f"{driver.get('givenName', '')} {driver.get('familyName', '')}".strip()

def constructor_name(row):
    return (row.get("Constructor") or {}).get("name", "")

def standings(bundle, kind):
    key = kind.lower() + "_standings"
    rows = kind + "Standings"
    id_key = kind.lower() + "Id"
    prev = {}
    for row in (bundle.get(key + "_prev") or {}).get(rows) or []:
        ident = row[kind][id_key]
        prev[ident] = row.get("position")

    top = []
    current = (bundle.get(key) or {}).get(rows) or []
    for row in current[:5]:
        ident = row[kind].get(id_key)
        name = driver_name(row) if kind == "Driver" else constructor_name(row)
        try:
            delta = int(prev.get(ident)) - int(row.get("position"))
        except (TypeError, ValueError):
            delta = None

        top.append({
            "position": row.get("position"), kind.lower(): name,
            "points": row.get("points"), "delta_positions": delta
        })
    return top

def extract_facts(bundle):
    race = bundle.get("race") or {}
    results = race.get("Results") or []
    gaps = []
    podium = []
    for row in results[:3]:
        podium.append({
            "position": row.get("position"),
            "driver": driver_name(row),
            "constructor": constructor_name(row),
            "time_or_gap": (row.get("Time") or {}).get("time", row.get("status", "")),
            "points": row.get("points")
        })
    if not podium:
        gaps.append("race results missing")

    qualifying = (bundle.get("qualifying") or {}).get("QualifyingResults")
    pole = {"driver": None, "constructor": None, "q3_time": None}
    if qualifying:
        first = qualifying[0]
        pole = {
            "driver": driver_name(first), "constructor": constructor_name(first),
            "q3_time": first.get("Q3")
        }
    else:
        gaps.append("qualifying results missing")

    fastest = {"driver": None, "time": None, "lap": None}
    retirements = []
    for row in results:
        lap = row.get("FastestLap") or {}
        if str(lap.get("rank")) == "1":
            fastest = {
                "driver": driver_name(row), "lap": lap.get("lap"),
                "time": (lap.get("Time") or {}).get("time")
            }

        status = (row.get("status") or "").lower()
        if status in ("", "finished", "lapped", "disqualified", "did not start") or status.startswith("+"):
            continue
        if driver_name(row):
            retirements.append(driver_name(row))
    if not fastest["driver"]:
        gaps.append("fastest lap not identified")

    sprint = {"winner": None, "top3": [], "note": "not a sprint weekend"}
    if bundle.get("is_sprint_weekend"):
        data = bundle.get("sprint") or {}
        rows = data.get("SprintResults") or data.get("Results") or []
        if rows:
            names = [driver_name(row) for row in rows[:3]]
            sprint = {"winner": names[0], "top3": names, "note": "sprint race held"}
        else:
            sprint["note"] = "sprint weekend but sprint data missing"
            gaps.append("sprint data missing")

    stops = len(bundle.get("pitstops") or [])
    note = f"{stops} recorded stops"
    for lap in bundle.get("laps_sample") or []:
        if str(lap.get("number")) != "1":
            continue
        for timing in lap.get("Timings") or []:
            if str(timing.get("position")) == "1":
                note += f"; early leader (lap 1): {timing['driverId']}"
                break

    drivers = standings(bundle, "Driver")
    constructors = standings(bundle, "Constructor")
    if not drivers or not constructors:
        gaps.append("incomplete standings")

    return {
        "race_name": race.get("raceName", ""),
        "season": bundle.get("season", ""),
        "round": bundle.get("round", ""),
        "circuit": (race.get("Circuit") or {}).get("circuitName", ""),
        "date": race.get("date", ""),
        "is_sprint_weekend": bool(bundle.get("is_sprint_weekend")),
        "podium": podium,
        "pole": pole,
        "fastest_lap": fastest,
        "sprint": sprint,
        "driver_standings_top5": drivers,
        "constructor_standings_top5": constructors,
        "retirements": retirements,
        "pit_summary": {"total_stops": stops, "note": note},
        "gaps": gaps
    }

def run(state, **kwargs):
    facts = extract_facts(state["weekend_bundle"])
    return {
        "analyst_facts": facts,
        "race_name": facts["race_name"],
        "is_sprint_weekend": facts["is_sprint_weekend"],
        "run_log": ["data_analyst: facts extracted"]
    }

run_data_analyst = run
