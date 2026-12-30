import json
import logging
import re
from pathlib import Path
from urllib.parse import urlsplit

from app.clients import llm_client, tavily_client

log = logging.getLogger(__name__)
PROMPT = (Path(__file__).parents[1] / "prompts/storyline_researcher_prompt.txt").read_text()

def valid_source(url):
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url)
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        return False

def _fallback_synthesis(raw, race_name):
    stories = []
    for search in raw.get("searches", []):
        results = [item for item in search.get("results") or [] if valid_source(item.get("url"))]
        if not results:
            continue
        summary = search.get("answer") or results[0].get("content")
        if not summary:
            continue

        title = search.get("query", "")[:120]
        sessions = re.findall(r"\bFP[123]\b", title + " " + summary)
        stories.append({
            "title": title,
            "summary": summary[:600],
            "sources": [item["url"] for item in results[:3]],
            "confidence": "medium",
            "sessions": list(dict.fromkeys(sessions)) or ["paddock"]
        })
    return {
        "storylines": stories,
        "driver_quotes": [],
        "coverage_note": f"{race_name}: {len(stories)} web items. Practice coverage is web-search only."
    }

def cited_stories(data, urls):
    stories = []
    for item in data["storylines"]:
        if not all(isinstance(item.get(key), str) and item[key].strip() for key in ("title", "summary")):
            continue
        if item.get("confidence") not in ("high", "medium", "low"):
            continue
        sources = [url for url in item["sources"] if url in urls]
        if sources:
            stories.append({
                "title": item["title"], "summary": item["summary"], "sources": sources,
                "confidence": item["confidence"], "sessions": item.get("sessions", [])
            })
    if not stories:
        raise ValueError("no cited storylines")

    quotes = []
    for quote in data.get("driver_quotes", []):
        if quote.get("source") in urls and quote.get("driver") and quote.get("quote"):
            quotes.append(quote)
    return {"storylines": stories, "driver_quotes": quotes, "coverage_note": data.get("coverage_note", "")}

def run(state, search_fn=None, generate=None, **kwargs):
    race = state.get("weekend_bundle", {}).get("race", {})
    name = state.get("race_name") or race.get("raceName", "")
    search = search_fn or tavily_client.search_weekend_storylines
    try:
        raw = search(state["season"], state["round"], name)
    except Exception as error:
        log.warning("search failed (%s)", type(error).__name__)
        raw = {"searches": []}

    stories = _fallback_synthesis(raw, name)
    generate = llm_client.generator(generate)
    if generate and stories["storylines"]:
        urls = set()
        for query in raw["searches"]:
            for result in query.get("results") or []:
                if valid_source(result.get("url")):
                    urls.add(result["url"])
        try:
            prompt = f"{PROMPT}\nRACE: {name}\nSEARCH DATA:\n{json.dumps(raw)[:12000]}"
            stories = cited_stories(llm_client.parse_json(generate(prompt)), urls)
        except Exception as error:
            log.warning("using search excerpts (%s)", type(error).__name__)

    for item in stories["storylines"]:
        text = f"{item['title']} {item['summary']} {item.get('sessions', [])}"
        if re.search(r"\b(FP[123]|practice)\b", text, re.I):
            item["coverage"] = "web-search only"

    return {"storyline_raw": raw, "storylines": stories, "run_log": ["storyline_researcher: synthesis done"]}
