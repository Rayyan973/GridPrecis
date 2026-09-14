"""Phase-2 verification: each agent in isolation (no LLM/Tavily keys needed).

1. Data Analyst vs real Jolpica bundle (2024/24) → structured facts
2. Storyline Researcher with stubbed Tavily data → storylines
3. Writer with hardcoded 1+2 outputs → readable draft
4. Critic vs draft with deliberately inserted false claim → must flag it
"""
import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.basicConfig(level=logging.WARNING)

from app.clients import jolpica_client
from app.pipeline.agents import data_analyst, storyline_researcher, writer, critic

STUB_SEARCH = {
    "season": "2024", "round": "24",
    "searches": [
        {"query": "F1 2024 Abu Dhabi practice notes", "answer": "McLaren looked strong in FP2.",
         "results": [
             {"title": "Abu Dhabi FP2 report: Norris fastest", "url": "https://example.com/fp2",
              "content": "Lando Norris topped FP2 for McLaren, with practice running in hot evening conditions."},
             {"title": "Hamilton farewell quotes", "url": "https://example.com/ham",
              "content": "Lewis Hamilton said farewell to Mercedes ahead of his final race with the team."}]},
        {"query": "F1 2024 Abu Dhabi incidents", "answer": "Verstappen-Piastri clash at turn 1.",
         "results": [
             {"title": "Verstappen penalised for Piastri clash", "url": "https://example.com/clash",
              "content": "Max Verstappen received a 10-second penalty for contact with Oscar Piastri at turn 1."}]},
    ],
}


def main():
    print("=== 1. Data Analyst (live Jolpica 2024/24) ===")
    bundle = jolpica_client.fetch_weekend_bundle(2024, 24)
    s1 = data_analyst.run({"weekend_bundle": bundle, "season": "2024", "round": "24"})
    facts = s1["analyst_facts"]
    print("podium:", [(p["position"], p["driver"], p["points"]) for p in facts["podium"]])
    print("pole:", facts["pole"], "| fastest:", facts["fastest_lap"])
    print("standings leader:", facts["driver_standings_top5"][0], "| gaps:", facts["gaps"])
    assert facts["podium"][0]["driver"] == "Lando Norris", "unexpected winner"
    assert facts["is_sprint_weekend"] is False

    print("\n=== 2. Storyline Researcher (stubbed Tavily) ===")
    s2 = storyline_researcher.run(
        {"season": "2024", "round": "24", "race_name": facts["race_name"]},
        search_fn=lambda *a: STUB_SEARCH)
    sl = s2["storylines"]
    print("storylines:", len(sl["storylines"]), "| note:", sl["coverage_note"][:120])
    assert len(sl["storylines"]) >= 2 and all(x.get("sources") for x in sl["storylines"])

    print("\n=== 3. Writer (hardcoded 1+2) ===")
    s3 = writer.run({"analyst_facts": facts, "storylines": sl})
    d = s3["draft"]
    print("quali:", d["qualifying_recap"][:150])
    print("race:", d["race_recap"][:200])
    assert "Norris" in d["race_recap"] and d["sprint_recap"] is None

    print("\n=== 4. Critic (draft + INSERTED FALSE CLAIM) ===")
    poisoned = dict(d)
    poisoned["race_recap"] = d["race_recap"] + " Lewis Hamilton won the race with a record 500 points in his debut for Ferrari."
    note = critic.run({"analyst_facts": facts, "storylines": sl, "draft": poisoned})["critic_note"]
    print("confidence:", note["confidence"])
    print("flagged:", json.dumps(note["ungrounded_claims"], indent=1)[:600])
    assert any("Hamilton" in u["quote"] for u in note["ungrounded_claims"]), "critic MISSED the planted claim!"
    # Clean draft should be high confidence
    clean = critic.run({"analyst_facts": facts, "storylines": sl, "draft": d})["critic_note"]
    print("clean-draft confidence:", clean["confidence"], "| ungrounded:", len(clean["ungrounded_claims"]))

    print("\nAGENT_ISOLATION_TESTS_DONE")


if __name__ == "__main__":
    main()
