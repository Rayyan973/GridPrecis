"""Standalone Phase-1 verification: calls each client against real completed race.

Usage: python scripts/test_clients_standalone.py  (reads .env if present)
Targets a known-completed race: 2024 round 24 (Abu Dhabi, non-sprint)
plus sprint detection check on 2024 round 21 (Brazil, sprint).
"""
import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from app.clients import jolpica_client, tavily_client, llm_client

SEASON, ROUND = 2024, 24


def main():
    print("=== Jolpica: weekend bundle 2024/24 ===")
    bundle = jolpica_client.fetch_weekend_bundle(SEASON, ROUND)
    print("race name:", bundle["race"].get("raceName"), "| winner:",
          (bundle["race"].get("Results") or [{}])[0].get("Driver", {}).get("familyName"))
    print("is_sprint_weekend:", bundle["is_sprint_weekend"])
    print("quali pole:", ((bundle["qualifying"].get("QualifyingResults") or [{}])[0].get("Driver", {}).get("familyName")))
    print("driver standings leader:", ((bundle["driver_standings"].get("DriverStandings") or [{}])[0].get("Driver", {}).get("familyName")))
    print("pitstops count:", len(bundle["pitstops"]), "| laps sample:", len(bundle["laps_sample"]))

    print("\n=== Jolpica: sprint detection 2024/21 (expect True) ===")
    print("is_sprint_weekend:", jolpica_client.is_sprint_weekend(2024, 21))
    sp = jolpica_client.get_sprint_results(2024, 21)
    print("sprint winner:", ((sp.get("SprintResults") or sp.get("Results") or [{}])[0].get("Driver", {}).get("familyName")))

    print("\n=== Tavily ===")
    if os.getenv("TAVILY_API_KEY"):
        t = tavily_client.search("F1 2024 Abu Dhabi Grand Prix results", max_results=2)
        print("answer:", (t.get("answer") or "")[:300])
        print("results:", len(t["results"]), (t["results"][0]["title"] if t["results"] else None))
    else:
        print("SKIP (no TAVILY_API_KEY)")

    print("\n=== Gemini LLM ===")
    if os.getenv("GOOGLE_AI_STUDIO_API_KEY"):
        out = llm_client.generate("Say 'GridPrecis client OK' and nothing else.", max_output_tokens=32)
        print("llm output:", out[:200])
    else:
        print("SKIP (no GOOGLE_AI_STUDIO_API_KEY)")

    print("\nSTANDALONE_CLIENT_TEST_DONE")


if __name__ == "__main__":
    main()
