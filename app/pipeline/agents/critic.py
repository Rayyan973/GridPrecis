"""Critic agent — ANNOTATION ONLY. Deterministic grounding check (+ optional LLM note).
Never rewrites the draft; appends confidence/sources note."""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)
PROMPT = (Path(__file__).parent.parent / "prompts" / "critic_prompt.txt").read_text()

_SENT = re.compile(r"(?<=[.!?])\s+")


def _norm(tok: str) -> str:
    return re.sub(r"[^a-z0-9]", "", tok.lower())


def _allowed_tokens(facts: dict[str, Any], storylines: dict[str, Any]) -> set[str]:
    toks: set[str] = set()

    def add(val: Any):
        for w in str(val).split():
            toks.add(w.lower())
            if _norm(w):
                toks.add(_norm(w))

    for p in facts.get("podium") or []:
        add(p.get("driver")); add(p.get("constructor")); add(p.get("time_or_gap")); add(p.get("points"))
    for k in ("pole", "fastest_lap"):
        for v in (facts.get(k) or {}).values():
            add(v)
    for s in facts.get("driver_standings_top5", []) + facts.get("constructor_standings_top5", []):
        for v in s.values():
            if v is not None:
                add(v)
    for r in facts.get("retirements") or []:
        add(r)
    add(facts.get("race_name")); add(facts.get("circuit")); add(facts.get("season")); add(facts.get("round"))
    for sl in storylines.get("storylines") or []:
        for w in str(sl.get("title", "")).split() + str(sl.get("summary", "")).split():
            if len(_norm(w)) > 3:
                toks.add(_norm(w))
    for q in storylines.get("driver_quotes") or []:
        add(q.get("driver"))
    return {t for t in toks if t}


_STOP = {"the", "with", "from", "that", "this", "drivers", "constructors", "grand", "prix",
        "fastest", "sprint", "race", "qualifying", "practice", "final", "lap", "term"}


def check_grounding(draft: dict[str, Any], facts: dict[str, Any], storylines: dict[str, Any]) -> dict[str, Any]:
    """Deterministic sentence-level grounding check."""
    allowed = _allowed_tokens(facts, storylines)
    known_drivers = {str(p.get("driver", "")).lower() for p in facts.get("podium", [])}
    known_drivers |= {str(s.get("driver", "")).lower() for s in facts.get("driver_standings_top5", [])}
    story_urls = [u for sl in storylines.get("storylines", []) for u in (sl.get("sources") or [])]

    texts = [draft.get("qualifying_recap", ""), draft.get("race_recap", ""),
             draft.get("standings_impact", ""), *(draft.get("key_storylines") or [])]
    if draft.get("sprint_recap"):
        texts.append(draft["sprint_recap"])

    grounded, ungrounded = [], []
    for text in texts:
        for sent in [s.strip() for s in _SENT.split(text) if s.strip()]:
            words = sent.split()
            # Proper nouns: skip the first word (sentence-start capitalization).
            proper = re.findall(r"\b[A-Z][a-z]+\b", " ".join(words[1:]))
            unknown_proper = [p for p in proper if p.lower() not in allowed and _norm(p) not in allowed
                              and p.lower() not in _STOP]
            numbers = re.findall(r"\b\d[\d:.]*\b", sent)
            unknown_nums = [n for n in numbers if n.lower() not in allowed and _norm(n) not in allowed]
            if unknown_proper or unknown_nums:
                reason_bits = []
                if unknown_proper:
                    reason_bits.append(f"names not in analyst facts/storylines: {unknown_proper}")
                if unknown_nums:
                    reason_bits.append(f"numbers not in analyst facts: {unknown_nums}")
                ungrounded.append({"quote": sent, "reason": "; ".join(reason_bits)})
            else:
                grounded.append(sent)
    n = len(ungrounded)
    confidence = "high" if n == 0 else ("medium" if n <= 2 else "low")
    note = (f"Checked {len(grounded) + n} sentences: {len(grounded)} grounded, {n} ungrounded. "
            f"Facts source: Jolpica-F1 {facts.get('season', '')} R{facts.get('round', '')}. "
            f"Narrative sources: {len(story_urls)} URLs from Tavily. "
            f"FP sessions are web-search only (no Jolpica practice data).")
    return {"grounded_claims": grounded, "ungrounded_claims": ungrounded,
            "confidence": confidence, "sources_note": note}


def run(state: dict, generate: Optional[Callable] = None, **kwargs) -> dict:
    facts = state.get("analyst_facts") or {}
    storylines = state.get("storylines") or {}
    draft = state.get("draft") or {}
    note = check_grounding(draft, facts, storylines)
    # Optional LLM second opinion appended (never overrides deterministic flags)
    if generate is None and os.getenv("GOOGLE_AI_STUDIO_API_KEY"):
        from app.clients import llm_client
        generate = llm_client.generate
    if generate is not None:
        try:
            out = generate(PROMPT + "\n\nFACTS:\n" + json.dumps(facts)[:8000]
                           + "\nSTORYLINES:\n" + json.dumps(storylines)[:6000]
                           + "\nDRAFT:\n" + json.dumps(draft)[:8000], max_output_tokens=1024)
            note["llm_second_opinion"] = out[:2000]
        except Exception as e:
            log.warning("critic LLM second opinion failed: %s", e)
    log.info("critic: %s (%d ungrounded)", note["confidence"], len(note["ungrounded_claims"]))
    return {"critic_note": note, "run_log": [*state.get("run_log", []), "critic: annotated"]}
