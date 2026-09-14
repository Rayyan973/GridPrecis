"""Writer agent — drafts digest from analyst facts + storylines (LLM, template fallback)."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)
PROMPT = (Path(__file__).parent.parent / "prompts" / "writer_prompt.txt").read_text()


def _fallback_draft(facts: dict[str, Any], storylines: dict[str, Any]) -> dict[str, Any]:
    pod = facts.get("podium") or []
    pod_str = ", ".join(f"{p['position']}. {p['driver']} ({p['constructor']})" for p in pod) or "unavailable"
    pole = facts.get("pole") or {}
    fl = facts.get("fastest_lap") or {}
    sstand = (facts.get("driver_standings_top5") or [{}])[0]
    cstand = (facts.get("constructor_standings_top5") or [{}])[0]
    sl = storylines.get("storylines") or []
    keys = [f"{s.get('title', '')}: {(s.get('summary') or '')[:200]}" for s in sl] or ["No storyline data available."]
    return {
        "qualifying_recap": f"{pole.get('driver') or 'Pole sitter not in official data'} took pole"
                           f"{(' with ' + pole['q3_time']) if pole.get('q3_time') else ''} for the {facts.get('race_name', '')}.",
        "race_recap": f"{facts.get('race_name', '')} result: {pod_str}. Fastest lap: "
                      f"{fl.get('driver') or 'n/a'} ({fl.get('time') or 'n/a'}).",
        "standings_impact": f"Drivers' leader: {sstand.get('driver')} ({sstand.get('points')} pts). "
                            f"Constructors' leader: {cstand.get('constructor')} ({cstand.get('points')} pts).",
        "key_storylines": keys,
        "sprint_recap": (f"Sprint winner: {(facts.get('sprint') or {}).get('winner')}. "
                         f"Top 3: {', '.join((facts.get('sprint') or {}).get('top3') or [])}.")
                        if facts.get("is_sprint_weekend") else None,
    }


def run(state: dict, generate: Optional[Callable] = None, **kwargs) -> dict:
    facts = state.get("analyst_facts") or {}
    storylines = state.get("storylines") or {}
    if generate is None and os.getenv("GOOGLE_AI_STUDIO_API_KEY"):
        from app.clients import llm_client
        generate = llm_client.generate
    draft: Optional[dict] = None
    if generate is not None:
        try:
            out = generate(PROMPT + "\n\nINPUT 1 — ANALYST FACTS:\n" + json.dumps(facts)[:10000]
                           + "\n\nINPUT 2 — STORYLINES:\n" + json.dumps(storylines)[:8000])
            start, end = out.find("{"), out.rfind("}")
            if start != -1 and end != -1:
                draft = json.loads(out[start:end + 1])
        except Exception as e:
            log.warning("writer LLM failed, using template fallback: %s", e)
    if draft is None:
        draft = _fallback_draft(facts, storylines)
    log.info("writer draft ready (sprint=%s)", draft.get("sprint_recap") is not None)
    return {"draft": draft, "run_log": [*state.get("run_log", []), "writer: draft ready"]}
