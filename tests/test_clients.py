"""Client tests — fixture-based, no live API calls."""
import json
import os

import pytest

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "sample_race_data.json")


@pytest.fixture()
def bundle():
    with open(FIX) as f:
        return json.load(f)


def test_bundle_fixture_shape(bundle):
    assert bundle["race"]["raceName"] == "Abu Dhabi Grand Prix"
    assert bundle["is_sprint_weekend"] is False
    assert len(bundle["race"]["Results"]) >= 3


def test_sprint_flag_recorded(bundle):
    assert bundle["round_info"].get("Sprint", None) is None  # Abu Dhabi: no sprint
    assert bundle["sprint"] == {}


def test_tavily_requires_key(monkeypatch):
    from app.clients import tavily_client
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="TAVILY_API_KEY"):
        tavily_client.search("test")


def test_llm_requires_key(monkeypatch):
    from app.clients import llm_client
    monkeypatch.delenv("GOOGLE_AI_STUDIO_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GOOGLE_AI_STUDIO_API_KEY"):
        llm_client.generate("hi")
