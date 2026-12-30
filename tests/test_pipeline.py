import json

from app.pipeline.agents import data_analyst, writer, critic
from app.pipeline.graph import build_graph, run_pipeline

URL = "https://example.com/fp2"
STUB_SEARCH = {
    "season": "2024", "round": "24",
    "searches": [{
        "query": "practice notes", "answer": "Norris fastest in FP2.",
        "results": [{"title": "FP2 report", "url": URL, "content": "Lando Norris topped FP2 for McLaren."}]
    }]
}
FALSE_CLAIM = "Lewis Hamilton won with 500 points for Ferrari on debut."

def test_analyst_extracts_ground_truth(bundle):
    facts = data_analyst.extract_facts(bundle)
    assert facts["podium"][0]["driver"] == "Lando Norris"
    assert facts["pole"]["driver"] == "Lando Norris"
    assert facts["is_sprint_weekend"] is False
    assert facts["gaps"] == []
    assert facts["retirements"] == ["Liam Lawson", "Valtteri Bottas", "Franco Colapinto", "Sergio Pérez"]
    assert facts["pit_summary"]["total_stops"] == 28
    assert "norris" in facts["pit_summary"]["note"]
    assert facts["constructor_standings_top5"][0]["points"] == "666"

def test_critic_flags_planted_claim(bundle):
    state = {"analyst_facts": data_analyst.extract_facts(bundle), "storylines": {"storylines": []}}
    draft = writer.run(state)["draft"]
    poisoned = draft.copy()
    poisoned["race_recap"] += " " + FALSE_CLAIM
    note = critic.run(dict(state, draft=poisoned))["critic_note"]
    assert any("Hamilton" in flag["quote"] for flag in note["ungrounded_claims"])

    clean = critic.run(dict(state, draft=draft))["critic_note"]
    assert clean["confidence"] == "high"
    assert clean["ungrounded_claims"] == []

def test_full_graph_offline(bundle, digest):
    graph = build_graph(lambda *args: bundle, lambda *args: STUB_SEARCH)
    state = graph.invoke({"season": "2024", "round": "24"})
    result = state["final_digest"]
    assert result["season"] == "2024" and result["round"] == "24"
    for field in ("summary", "sections", "sources", "critic_note", "analyst_facts", "storylines"):
        assert result[field], field
    for key in ("qualifying_recap", "race_recap", "standings_impact", "sprint_recap"):
        assert result["sections"][key] == digest["sections"][key]
    assert result["summary"] == digest["summary"]
    assert result["sources"] == [URL]
    assert "web-search only" in result["sections"]["key_storylines"][0]
    assert result["critic_note"]["revision_applied"] is False
    assert len(state["run_log"]) == 6

def test_writer_revision_uses_critic_feedback():
    draft = {
        "qualifying_recap": "x", "race_recap": FALSE_CLAIM,
        "standings_impact": "y", "key_storylines": [], "sprint_recap": None
    }
    flags = [{"quote": FALSE_CLAIM, "reason": "names not in analyst facts"}]

    def stub_generate(prompt, **kwargs):
        assert "REVISION MODE" in prompt and "FLAGGED BY CRITIC" in prompt
        return json.dumps(dict(draft, race_recap="fixed recap."))

    result = writer.run({"draft": draft, "critic_note": {"ungrounded_claims": flags}}, generate=stub_generate)
    assert result["revision_count"] == 1
    assert result["draft"]["race_recap"] == "fixed recap."
    assert "writer: revision applied" in result["run_log"]

def test_full_graph_caps_revision_at_one_pass(bundle, digest):
    prompts = []
    def bad_generate(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(dict(digest["sections"], race_recap=FALSE_CLAIM))

    result = run_pipeline(2024, 24, lambda *args: bundle, lambda *args: STUB_SEARCH, bad_generate)
    assert result["critic_note"]["revision_applied"] is True
    assert result["critic_note"]["ungrounded_claims"]
    assert sum("FLAGGED BY CRITIC" in p for p in prompts) == 1

def test_sprint_and_missing_data(bundle):
    bundle["is_sprint_weekend"] = True
    bundle["sprint"] = {"SprintResults": [{"Driver": {"givenName": "Test", "familyName": "Driver"}}]}
    bundle["qualifying"] = {}
    bundle["driver_standings"] = {}
    bundle["constructor_standings"] = {}
    result = run_pipeline(2024, 24, lambda *args: bundle, lambda *args: STUB_SEARCH)
    assert "Sprint winner: Test Driver" in result["sections"]["sprint_recap"]
    assert "None" not in str(result["sections"])
    assert result["critic_note"]["confidence"] == "high"

def test_bad_model_output(bundle):
    def generate(prompt, **kwargs):
        if "SEARCH DATA" in prompt:
            return json.dumps({"storylines": [{"title": "fake", "summary": "fake",
                               "confidence": "high", "sources": ["https://fake.invalid"]}]})
        return '{"key_storylines": null}'

    result = run_pipeline(2024, 24, lambda *args: bundle, lambda *args: STUB_SEARCH, generate)
    assert result["sources"] == [URL]
    assert "Norris" in result["sections"]["race_recap"]

def test_web_number_cannot_verify_race_points(bundle):
    facts = data_analyst.extract_facts(bundle)
    stories = {"storylines": [{"title": "Practice", "summary": "500 fans", "sources": [URL]}]}
    draft = {"race_recap": "Norris scored 500 points.", "key_storylines": ["Practice drew 500 fans."]}
    note = critic.check_grounding(draft, facts, stories)
    assert [flag["quote"] for flag in note["ungrounded_claims"]] == [draft["race_recap"]]

def test_writer_without_sources(bundle, digest):
    facts = data_analyst.extract_facts(bundle)
    state = {"analyst_facts": facts, "storylines": {"storylines": []}}
    result = writer.run(state, generate=lambda prompt: json.dumps(digest["sections"]))
    assert result["draft"]["key_storylines"] == ["No storyline data available."]

def test_cited_practice_report(bundle, digest):
    def generate(prompt, **kwargs):
        if "SEARCH DATA" in prompt:
            return json.dumps({"storylines": [{
                "title": "Practice", "summary": "Norris led FP2.", "confidence": "low",
                "sources": [URL, "https://fake.invalid"], "sessions": ["FP2"]
            }]})
        if "ANALYST FACTS:" in prompt:
            return json.dumps(dict(digest["sections"], key_storylines=["Norris led FP2."]))
        return "checked"

    result = run_pipeline(2024, 24, lambda *args: bundle, lambda *args: STUB_SEARCH, generate)
    assert result["sources"] == [URL]
    assert result["sections"]["key_storylines"] == ["Norris led FP2. [low, web-search only]"]
    assert result["critic_note"]["llm_second_opinion"] == "checked"
