"""Shared LangGraph state schema. Single source of truth for the pipeline."""
from __future__ import annotations

from typing import Any, Optional
from typing_extensions import TypedDict


class DigestState(TypedDict, total=False):
    # Identifiers
    season: str
    round: str
    race_name: str
    is_sprint_weekend: bool
    # Stage outputs
    weekend_bundle: dict[str, Any]  # raw Jolpica bundle (Data Analyst input)
    analyst_facts: dict[str, Any]  # structured ground-truth facts
    storyline_raw: dict[str, Any]  # raw Tavily searches (Researcher input)
    storylines: dict[str, Any]  # synthesized narrative context
    draft: dict[str, Any]  # writer sections
    critic_note: dict[str, Any]  # annotation-only confidence/sources note
    final_digest: dict[str, Any]  # assembled output served/stored
    run_log: list[str]  # lightweight trace appended by each node
