import json
import logging
from pathlib import Path

from app.clients import llm_client

log = logging.getLogger(__name__)
PROMPT = (Path(__file__).parents[1] / "prompts/writer_prompt.txt").read_text()

def _fallback_draft(facts):
    race = facts.get("race_name", "")
    pole = facts.get("pole") or {}
    qualifying = "Qualifying results unavailable."
    if pole.get("driver"):
        time = " with " + pole["q3_time"] if pole.get("q3_time") else ""
        qualifying = f"{pole['driver']} took pole{time} for the {race}."

    podium = []
    for row in facts.get("podium", []):
        podium.append(f"{row['position']}. {row['driver']} ({row['constructor']})")
    recap = f"{race} result: {', '.join(podium)}." if podium else "Race results unavailable."
    fastest = facts.get("fastest_lap") or {}
    if fastest.get("driver"):
        recap += f" Fastest lap: {fastest['driver']} ({fastest.get('time') or 'n/a'})."

    leaders = []
    for kind in ("driver", "constructor"):
        rows = facts.get(kind + "_standings_top5")
        if rows:
            first = rows[0]
            leaders.append(f"{kind.title()}s' leader: {first[kind]} ({first['points']} pts).")

    sprint = None
    if facts.get("is_sprint_weekend"):
        result = facts["sprint"]
        sprint = "Sprint results unavailable."
        if result.get("winner"):
            sprint = f"Sprint winner: {result['winner']}. Top 3: {', '.join(result['top3'])}."

    return {
        "qualifying_recap": qualifying,
        "race_recap": recap,
        "standings_impact": " ".join(leaders) or "Standings unavailable.",
        "key_storylines": [],
        "sprint_recap": sprint
    }

def check_draft(draft, sprint):
    for key in ("qualifying_recap", "race_recap", "standings_impact"):
        if not isinstance(draft[key], str) or not draft[key].strip():
            raise ValueError(key)

    stories = draft["key_storylines"]
    if not isinstance(stories, list) or not all(isinstance(item, str) for item in stories):
        raise ValueError("invalid storylines")
    recap = draft["sprint_recap"]
    if sprint and (not isinstance(recap, str) or not recap.strip()):
        raise ValueError("missing sprint recap")
    if not sprint and recap is not None:
        raise ValueError("unexpected sprint recap")

def label_stories(draft, stories):
    items = stories.get("storylines") or []
    if not items:
        draft["key_storylines"] = ["No storyline data available."]
        return

    lines = draft["key_storylines"].copy()
    if len(lines) != len(items):
        lines = [f"{item['title']}: {item['summary'][:200]}" for item in items]

    #use the researcher's confidence even if the writer left it out
    for i, item in enumerate(items):
        label = item["confidence"]
        if item.get("coverage"):
            label += ", " + item["coverage"]
        suffix = f" [{label}]"
        if not lines[i].endswith(suffix):
            lines[i] += suffix
    draft["key_storylines"] = lines

def run(state, generate=None, **kwargs):
    facts = state.get("analyst_facts") or {}
    stories = state.get("storylines") or {}
    flags = state.get("critic_note", {}).get("ungrounded_claims")
    generate = llm_client.generator(generate)
    draft = state["draft"].copy() if flags else _fallback_draft(facts)
    result = {"draft": draft, "run_log": ["writer: draft ready"]}

    if flags:
        result["revision_count"] = 1
        result["run_log"] = ["writer: kept previous draft"]
    if not generate:
        label_stories(draft, stories)
        return result

    prompt = f"{PROMPT}\nANALYST FACTS:\n{json.dumps(facts)}\nSTORYLINES:\n{json.dumps(stories)}"
    if flags:
        prompt += f"\nPREVIOUS DRAFT:\n{json.dumps(draft)}\nFLAGGED BY CRITIC:\n{json.dumps(flags)}"

    try:
        output = llm_client.parse_json(generate(prompt))
        check_draft(output, facts.get("is_sprint_weekend"))
        result["draft"] = {key: output[key] for key in draft}
        if flags:
            result["run_log"] = ["writer: revision applied"]
            result["revision_applied"] = True
    except Exception as error:
        log.warning("keeping existing draft (%s)", type(error).__name__)
    label_stories(result["draft"], stories)
    return result
