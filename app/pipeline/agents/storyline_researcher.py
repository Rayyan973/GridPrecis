"""Storyline Researcher — Tavily narrative context + LLM synthesis (with offline fallback)."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)
PROMPT = (Path(__file__).parent.parent / "prompts" / "storyline_researcher_prompt.txt").read_text()


def _fallback_synthesis(raw: dict[str, Any], race_name: str) -> dict[str, Any]:
    """Deterministic fallback when no LLM key: structure raw searches directly."""
    storylines, quotes = [], []
    for s in raw.get("searches", []):
        if s.get("results"):
            top = s["results"][0]
            storylines.append({
                "title": s.get("query", "")[:120],
                "summary": (s.get("answer") or top.get("content", ""))[:600] or "See sources.",
                "sources": [r.get("url") for r in s["results"][:3] if r.get("url")],
                "confidence": "medium",
                "sessions": ["paddock"],
            })
    return {"storylines": storylines, "driver_quotes": quotes,
            "coverage_note": (f"Offline synthesis for {race_name}: {len(storylines)} web items grouped by query. "
                              "FP1/FP2/FP3 coverage is web-search only (Jolpica has no practice data).")}


def run(state: dict, search_fn: Optional[Callable] = None, generate: Optional[Callable] = None, **kwargs) -> dict:
    season, round_ = state.get("season", ""), state.get("round", "")
    race_name = state.get("race_name", "") or ((state.get("weekend_bundle") or {}).get("race") or {}).get("raceName", "")

    if search_fn is None:
        from app.clients import tavily_client
        search_fn = tavily_client.search_weekend_storylines
    try:
        raw = search_fn(season, round_, race_name)
    except Exception as e:
        log.warning("tavily search failed: %s", e)
        raw = {"season": season, "round": round_, "searches": [], "error": str(e)}

    if generate is None and os.getenv("GOOGLE_AI_STUDIO_API_KEY"):
        from app.clients import llm_client
        generate = llm_client.generate

    storylines: Optional[dict] = None
    if generate is not None:
        try:
            out = generate(PROMPT + "\n\nRACE: " + race_name + "\nSEARCH DATA:\n" + json.dumps(raw)[:12000])
            start, end = out.find("{"), out.rfind("}")
            if start != -1 and end != -1:
                storylines = json.loads(out[start:end + 1])
        except Exception as e:
            log.warning("researcher LLM synthesis failed, using fallback: %s", e)
    if storylines is None:
        storylines = _fallback_synthesis(raw, race_name)

    log.info("researcher: %d storylines", len(storylines.get("storylines", [])))
    return {"storyline_raw": raw, "storylines": storylines,
            "run_log": [*state.get("run_log", []), "storyline_researcher: synthesis done"]}
