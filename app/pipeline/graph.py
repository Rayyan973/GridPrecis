"""LangGraph pipeline: fetch → (analyst ∥ researcher) → writer → critic → assemble.

Annotation-only critic: no revision loop (per spec).
"""
from __future__ import annotations

import datetime
import logging
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)


def _assemble_node(state: dict) -> dict:
    facts = state.get("analyst_facts") or {}
    draft = state.get("draft") or {}
    stories = state.get("storylines") or {}
    note = state.get("critic_note") or {}
    urls: list[str] = []
    for sl in stories.get("storylines") or []:
        urls.extend(sl.get("sources") or [])
    seen, sources = set(), []
    for u in urls:
        if u and u not in seen:
            seen.add(u)
            sources.append(u)
    pod = facts.get("podium") or []
    winner = pod[0]["driver"] if pod else "unknown"
    summary = (f"{facts.get('race_name', 'Race')} ({facts.get('season', '')} R{facts.get('round', '')}): "
               f"{winner} wins; pole {((facts.get('pole') or {}).get('driver')) or 'n/a'}. "
               f"Confidence: {note.get('confidence', 'n/a')}.")
    digest = {
        "season": str(state.get("season", "")), "round": str(state.get("round", "")),
        "race_name": facts.get("race_name", ""), "circuit": facts.get("circuit", ""),
        "date": facts.get("date", ""), "is_sprint_weekend": bool(facts.get("is_sprint_weekend", False)),
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "summary": summary,
        "sections": {
            "qualifying_recap": draft.get("qualifying_recap", ""),
            "race_recap": draft.get("race_recap", ""),
            "standings_impact": draft.get("standings_impact", ""),
            "key_storylines": draft.get("key_storylines", []),
            "sprint_recap": draft.get("sprint_recap"),
        },
        "analyst_facts": facts, "storylines": stories,
        "critic_note": {"confidence": note.get("confidence"), "sources_note": note.get("sources_note"),
                        "ungrounded_claims": note.get("ungrounded_claims", []),
                        **({"llm_second_opinion": note["llm_second_opinion"]} if "llm_second_opinion" in note else {})},
        "sources": sources,
    }
    return {"final_digest": digest, "run_log": [*state.get("run_log", []), "assemble: final digest built"]}


def build_graph(bundle_fn=None, search_fn=None, generate_fn=None):
    """Parallel analyst+researcher → writer → critic → assemble.

    Optional deps are bound via closure (LangGraph drops unknown state keys,
    so they cannot travel inside `state`).
    """
    from langgraph.graph import StateGraph, START, END
    from app.pipeline.state import DigestState

    def fetch(state: dict) -> dict:
        from app.clients import jolpica_client
        fn = bundle_fn or jolpica_client.fetch_weekend_bundle
        bundle = fn(state["season"], state["round"])
        return {"weekend_bundle": bundle, "run_log": ["fetch: weekend bundle loaded"]}

    def researcher(state: dict) -> dict:
        from app.pipeline.agents import storyline_researcher
        kw: dict[str, Any] = {}
        if search_fn:
            kw["search_fn"] = search_fn
        if generate_fn:
            kw["generate"] = generate_fn
        return storyline_researcher.run(state, **kw)

    def writer(state: dict) -> dict:
        from app.pipeline.agents import writer as writer_mod
        return writer_mod.run(state, **({"generate": generate_fn} if generate_fn else {}))

    def critic(state: dict) -> dict:
        from app.pipeline.agents import critic as critic_mod
        return critic_mod.run(state, **({"generate": generate_fn} if generate_fn else {}))

    def analyst(state: dict) -> dict:
        from app.pipeline.agents import data_analyst
        return data_analyst.run(state)

    g: Any = StateGraph(DigestState)
    g.add_node("fetch", fetch)
    g.add_node("analyst", analyst)
    g.add_node("researcher", researcher)
    g.add_node("writer", writer)
    g.add_node("critic", critic)
    g.add_node("assemble", _assemble_node)
    g.add_edge(START, "fetch")
    g.add_edge("fetch", "analyst")
    g.add_edge("fetch", "researcher")
    g.add_edge("analyst", "writer")
    g.add_edge("researcher", "writer")
    g.add_edge("writer", "critic")
    g.add_edge("critic", "assemble")
    g.add_edge("assemble", END)
    return g.compile()


def run_pipeline(season: int | str, round_: int | str,
                 bundle_fn: Optional[Callable] = None,
                 search_fn: Optional[Callable] = None,
                 generate_fn: Optional[Callable] = None) -> dict[str, Any]:
    """Run the full graph; injectable deps for offline tests."""
    app = build_graph(bundle_fn=bundle_fn, search_fn=search_fn, generate_fn=generate_fn)
    final = app.invoke({"season": str(season), "round": str(round_), "run_log": []})
    return final.get("final_digest") or {}
