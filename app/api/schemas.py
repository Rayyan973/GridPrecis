"""Response schemas (validation for stored digests served by the API)."""
from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class Sections(BaseModel):
    qualifying_recap: str = ""
    race_recap: str = ""
    standings_impact: str = ""
    key_storylines: list[str] = Field(default_factory=list)
    sprint_recap: Optional[str] = None


class CriticNote(BaseModel):
    confidence: Optional[str] = None
    sources_note: Optional[str] = None
    ungrounded_claims: list[dict[str, Any]] = Field(default_factory=list)


class DigestResponse(BaseModel):
    season: str
    round: str
    race_name: str = ""
    circuit: str = ""
    date: str = ""
    is_sprint_weekend: bool = False
    generated_at_utc: str = ""
    summary: str = ""
    sections: Sections = Field(default_factory=Sections)
    analyst_facts: dict[str, Any] = Field(default_factory=dict)
    storylines: dict[str, Any] = Field(default_factory=dict)
    critic_note: CriticNote = Field(default_factory=CriticNote)
    sources: list[str] = Field(default_factory=list)


class DigestListItem(BaseModel):
    season: str
    round: str
    key: str = ""
