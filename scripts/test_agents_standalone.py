#check each agent against Abu Dhabi with recorded search results
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.clients import jolpica_client, llm_client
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

@patch.object(llm_client, "generator", return_value=None)
def main(_generate):
    bundle = jolpica_client.fetch_weekend_bundle(2024, 24)
    state = {"weekend_bundle": bundle, "season": "2024", "round": "24"}
    state.update(data_analyst.run(state))
    facts = state["analyst_facts"]
    print("podium:", [(row["position"], row["driver"], row["points"]) for row in facts["podium"]])
    print("pole:", facts["pole"], "| fastest:", facts["fastest_lap"])
    print("standings leader:", facts["driver_standings_top5"][0], "| gaps:", facts["gaps"])
    assert facts["podium"][0]["driver"] == "Lando Norris"
    assert facts["is_sprint_weekend"] is False

    state.update(storyline_researcher.run(state, search_fn=lambda *args: STUB_SEARCH))
    stories = state["storylines"]["storylines"]
    print("storylines:", len(stories), "| note:", state["storylines"]["coverage_note"])
    assert len(stories) >= 2 and all(item["sources"] for item in stories)

    state.update(writer.run(state))
    draft = state["draft"]
    print("quali:", draft["qualifying_recap"])
    print("race:", draft["race_recap"])
    assert "Norris" in draft["race_recap"] and draft["sprint_recap"] is None

    clean = critic.run(state)["critic_note"]
    print("clean-draft confidence:", clean["confidence"], "| ungrounded:", len(clean["ungrounded_claims"]))
    assert clean["confidence"] == "high"

    #plant one false result
    draft["race_recap"] += " Lewis Hamilton won the race with a record 500 points in his debut for Ferrari."
    note = critic.run(state)["critic_note"]
    print("confidence:", note["confidence"])
    print("flagged:", json.dumps(note["ungrounded_claims"], indent=1))
    assert any("Hamilton" in flag["quote"] for flag in note["ungrounded_claims"])
    print("AGENT_ISOLATION_TESTS_DONE")

if __name__ == "__main__":
    main()
