from datetime import datetime, timezone
from functools import partial

from langgraph.graph import StateGraph, START, END

from app.clients import jolpica_client
from app.pipeline.agents import data_analyst, storyline_researcher, writer, critic
from app.pipeline.state import DigestState

def _assemble_node(state):
    facts = state["analyst_facts"]
    stories = state["storylines"]
    note = state["critic_note"].copy()
    note.pop("grounded_claims", None)
    note["revision_applied"] = state.get("revision_applied", False)

    sources = []
    for story in stories["storylines"]:
        for url in story["sources"]:
            if url not in sources:
                sources.append(url)
    for quote in stories.get("driver_quotes", []):
        if quote["source"] not in sources:
            sources.append(quote["source"])

    winner = facts["podium"][0]["driver"]
    pole = facts["pole"]["driver"] or "n/a"
    summary = (
        f"{facts['race_name']} ({state['season']} R{state['round']}): "
        f"{winner} wins; pole {pole}. Confidence: {note['confidence']}."
    )
    digest = {
        "season": state["season"],
        "round": state["round"],
        "race_name": facts["race_name"],
        "circuit": facts["circuit"],
        "date": facts["date"],
        "is_sprint_weekend": facts["is_sprint_weekend"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "sections": state["draft"],
        "analyst_facts": facts,
        "storylines": stories,
        "critic_note": note,
        "sources": sources
    }
    return {"final_digest": digest, "run_log": ["assemble: final digest built"]}

def should_revise(state):
    if state["critic_note"]["ungrounded_claims"] and not state.get("revision_count"):
        return "writer"
    return "assemble"

def build_graph(bundle_fn=None, search_fn=None, generate_fn=None):
    get_bundle = bundle_fn or jolpica_client.fetch_weekend_bundle

    def fetch(state):
        bundle = get_bundle(state["season"], state["round"])
        results = bundle.get("race", {}).get("Results")
        if not results or str(results[0].get("position")) != "1" or not data_analyst.driver_name(results[0]):
            raise ValueError("race results missing a winner")
        return {"weekend_bundle": bundle, "run_log": ["fetch: weekend bundle loaded"]}

    graph = StateGraph(DigestState)
    graph.add_node("fetch", fetch)
    graph.add_node("analyst", data_analyst.run)
    graph.add_node("researcher", partial(storyline_researcher.run, search_fn=search_fn, generate=generate_fn))
    graph.add_node("writer", partial(writer.run, generate=generate_fn))
    graph.add_node("critic", partial(critic.run, generate=generate_fn))
    graph.add_node("assemble", _assemble_node)

    graph.add_edge(START, "fetch")
    graph.add_edge("fetch", "analyst")
    graph.add_edge("fetch", "researcher")
    graph.add_edge(["analyst", "researcher"], "writer")
    graph.add_edge("writer", "critic")
    graph.add_conditional_edges("critic", should_revise, ["writer", "assemble"])
    graph.add_edge("assemble", END)
    return graph.compile()

def run_pipeline(season, round_, bundle_fn=None, search_fn=None, generate_fn=None):
    graph = build_graph(bundle_fn, search_fn, generate_fn)
    state = graph.invoke({"season": str(season), "round": str(round_), "run_log": []})
    return state["final_digest"]
