"""Tavily web-search client (storyline narratives). Requires TAVILY_API_KEY."""
from __future__ import annotations

import logging
import os
from typing import Any, Optional

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

log = logging.getLogger(__name__)

TAVILY_URL = "https://api.tavily.com/search"
TIMEOUT = 25


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    retry=retry_if_exception_type((requests.RequestException,)),
    reraise=True,
)
def _post(payload: dict[str, Any]) -> dict[str, Any]:
    log.info("Tavily search: %s", payload.get("query"))
    resp = requests.post(TAVILY_URL, json=payload, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def search(
    query: str,
    api_key: Optional[str] = None,
    max_results: int = 5,
    search_depth: str = "basic",
    include_answer: bool = True,
) -> dict[str, Any]:
    """Run one Tavily query. Returns normalized dict with results + answer."""
    key = api_key or os.getenv("TAVILY_API_KEY", "")
    if not key:
        raise RuntimeError("TAVILY_API_KEY is not set")
    payload = {
        "api_key": key,
        "query": query,
        "max_results": max_results,
        "search_depth": search_depth,
        "include_answer": include_answer,
    }
    data = _post(payload)
    results = [
        {"title": r.get("title"), "url": r.get("url"), "content": (r.get("content") or "")[:1500]}
        for r in (data.get("results") or [])
    ]
    return {"query": query, "answer": data.get("answer", ""), "results": results}


def search_weekend_storylines(
    season: int | str,
    round_: int | str,
    race_name: str = "",
    api_key: Optional[str] = None,
) -> dict[str, Any]:
    """Batched storyline searches for a race weekend (kept small for free tier)."""
    base = f"F1 {season} {race_name} round {round_}".strip()
    queries = [
        f"{base} practice FP1 FP2 FP3 notes",
        f"{base} qualifying results driver quotes",
        f"{base} race incidents weather controversy",
    ]
    out = []
    for q in queries:
        try:
            out.append(search(q, api_key=api_key))
        except Exception as e:
            log.warning("Tavily query failed %r: %s", q, e)
            out.append({"query": q, "answer": "", "results": [], "error": str(e)})
    return {"season": str(season), "round": str(round_), "searches": out}
