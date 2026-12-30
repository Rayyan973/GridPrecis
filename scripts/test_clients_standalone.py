#live checks for Abu Dhabi and the sprint in Brazil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.clients import jolpica_client, tavily_client, llm_client
from app.config import get_settings

def main():
    settings = get_settings()
    bundle = jolpica_client.fetch_weekend_bundle(2024, 24)
    winner = bundle["race"]["Results"][0]["Driver"]["familyName"]
    pole = bundle["qualifying"]["QualifyingResults"][0]["Driver"]["familyName"]
    leader = bundle["driver_standings"]["DriverStandings"][0]["Driver"]["familyName"]
    print("race name:", bundle["race"]["raceName"], "| winner:", winner)
    print("is_sprint_weekend:", bundle["is_sprint_weekend"])
    print("quali pole:", pole)
    print("driver standings leader:", leader)
    print("pitstops count:", len(bundle["pitstops"]), "| laps sample:", len(bundle["laps_sample"]))
    assert winner == pole == "Norris" and leader == "Verstappen"
    assert not bundle["is_sprint_weekend"]

    assert jolpica_client.is_sprint_weekend(2024, 21)
    sprint = jolpica_client.get_sprint_results(2024, 21)
    rows = sprint.get("SprintResults") or sprint["Results"]
    print("sprint winner:", rows[0]["Driver"]["familyName"])
    assert rows[0]["Driver"]["familyName"] == "Norris"

    if settings.TAVILY_API_KEY:
        data = tavily_client.search("F1 2024 Abu Dhabi Grand Prix results", max_results=2)
        print("answer:", (data.get("answer") or "")[:300])
        assert data["results"]
        print("results:", len(data["results"]), data["results"][0]["title"])
    else:
        print("SKIP (no TAVILY_API_KEY)")

    if settings.GOOGLE_AI_STUDIO_API_KEY:
        text = llm_client.generate("Say 'GridPrecis client OK' and nothing else.", max_output_tokens=32)
        print("llm output:", text[:200])
        assert "GridPrecis client OK" in text
    else:
        print("SKIP (no GOOGLE_AI_STUDIO_API_KEY)")
    print("STANDALONE_CLIENT_TEST_DONE")

if __name__ == "__main__":
    main()
