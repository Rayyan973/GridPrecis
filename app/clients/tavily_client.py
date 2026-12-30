import logging

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.config import get_settings

log = logging.getLogger(__name__)
TAVILY_URL = "https://api.tavily.com/search"
TIMEOUT = 25

@retry(stop=stop_after_attempt(3), wait=wait_exponential(max=8),
       retry=retry_if_exception_type(requests.RequestException), reraise=True)
def _post(payload):
    response = requests.post(TAVILY_URL, json=payload, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()

def search(query, api_key=None, max_results=5, search_depth="basic", include_answer=True):
    key = api_key or get_settings().TAVILY_API_KEY
    if not key:
        raise RuntimeError("TAVILY_API_KEY is not set")

    data = _post({
        "api_key": key, "query": query, "max_results": max_results,
        "search_depth": search_depth, "include_answer": include_answer
    })
    results = []
    for item in data.get("results") or []:
        results.append({
            "title": item.get("title"),
            "url": item.get("url"),
            "content": (item.get("content") or "")[:1500]
        })
    return {"query": query, "answer": data.get("answer", ""), "results": results}

def search_weekend_storylines(season, round_, race_name="", api_key=None):
    if not api_key and not get_settings().TAVILY_API_KEY:
        return {"season": str(season), "round": str(round_), "searches": []}

    base = f"F1 {season} {race_name} round {round_}"
    queries = [
        f"{base} practice FP1 FP2 FP3 notes",
        f"{base} qualifying results driver quotes",
        f"{base} race incidents weather controversy"
    ]
    searches = []
    for query in queries:
        try:
            searches.append(search(query, api_key=api_key))
        except Exception as error:
            log.warning("Tavily query failed (%s)", type(error).__name__)
            searches.append({"query": query, "answer": "", "results": [], "error": type(error).__name__})
    return {"season": str(season), "round": str(round_), "searches": searches}
