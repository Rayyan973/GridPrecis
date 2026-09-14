"""Pipeline tests — fully mocked (no network, no LLM keys)."""
import json
import os

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "sample_race_data.json")
STUB_SEARCH = {
    "season": "2024", "round": "24",
    "searches": [
        {"query": "practice notes", "answer": "Norris fastest in FP2.",
         "results": [{"title": "FP2 report", "url": "https://example.com/fp2",
                      "content": "Lando Norris topped FP2 for McLaren."}]},
    ],
}


def _bundle():
    with open(FIX) as f:
        return json.load(f)


def test_analyst_extracts_ground_truth():
    from app.pipeline.agents import data_analyst
    facts = data_analyst.extract_facts(_bundle())
    assert facts["podium"][0]["driver"] == "Lando Norris"
    assert facts["pole"]["driver"] == "Lando Norris"
    assert facts["is_sprint_weekend"] is False
    assert facts["gaps"] == []


def test_critic_flags_planted_claim():
    from app.pipeline.agents import data_analyst, writer, critic
    facts = data_analyst.extract_facts(_bundle())
    draft = writer.run({"analyst_facts": facts, "storylines": {"storylines": []}})["draft"]
    poisoned = dict(draft)
    poisoned["race_recap"] += " Lewis Hamilton won with 500 points for Ferrari on debut."
    note = critic.run({"analyst_facts": facts, "storylines": {"storylines": []}, "draft": poisoned})["critic_note"]
    assert any("Hamilton" in u["quote"] for u in note["ungrounded_claims"])
    clean = critic.run({"analyst_facts": facts, "storylines": {"storylines": []}, "draft": draft})["critic_note"]
    assert clean["confidence"] == "high" and clean["ungrounded_claims"] == []


def test_full_graph_offline():
    from app.pipeline.graph import run_pipeline
    d = run_pipeline(2024, 24, bundle_fn=lambda *a: _bundle(), search_fn=lambda *a: STUB_SEARCH)
    assert d["season"] == "2024" and d["round"] == "24"
    for field in ("summary", "sections", "sources", "critic_note", "analyst_facts", "storylines"):
        assert d[field], field
    assert d["sections"]["qualifying_recap"] and d["sections"]["race_recap"]
    assert d["sections"]["sprint_recap"] is None
