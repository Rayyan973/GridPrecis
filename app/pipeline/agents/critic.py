#only annotate the draft. the writer handles any changes
import json
import logging
import re
from pathlib import Path

from app.clients import llm_client

log = logging.getLogger(__name__)
PROMPT = (Path(__file__).parents[1] / "prompts/critic_prompt.txt").read_text()
STOP = {"the", "with", "from", "that", "this", "drivers", "constructors", "grand", "prix",
        "fastest", "sprint", "race", "qualifying", "practice", "final", "lap", "term", "top"}
NUMBER = re.compile(r"\b\d+(?:[:.]\d+)*\b")

def allowed_tokens(facts, stories):
    words = set()
    numbers = set()

    def add(value):
        if isinstance(value, dict):
            for item in value.values():
                add(item)
        elif isinstance(value, list):
            for item in value:
                add(item)
        elif value is not None:
            words.update(re.findall(r"\w+", str(value).lower()))
            numbers.update(NUMBER.findall(str(value)))

    add(facts)
    official_numbers = numbers.copy()
    for story in stories.get("storylines", []):
        if story.get("sources"):
            add(story.get("title"))
            add(story.get("summary"))
    for quote in stories.get("driver_quotes", []):
        add(quote.get("driver"))
    return words, official_numbers, numbers

def check_grounding(draft, facts, storylines):
    words, official_numbers, all_numbers = allowed_tokens(facts, storylines)
    words.update(STOP)
    texts = [draft.get("qualifying_recap"), draft.get("race_recap"),
             draft.get("standings_impact"), draft.get("sprint_recap")]
    checks = [(text, official_numbers) for text in texts]
    for story in draft.get("key_storylines") or []:
        checks.append((story, all_numbers))

    grounded, flags = [], []
    for text, numbers in checks:
        for sentence in re.split(r"(?<=[.!?])\s+", text or ""):
            sentence = sentence.strip()
            if not sentence:
                continue

            #skip the capital at the start of a sentence
            rest = " ".join(sentence.split()[1:])
            names = re.findall(r"\b[A-Z][a-z]+\b", rest)
            unknown = [name for name in names if name.lower() not in words]
            missing = [n for n in NUMBER.findall(sentence) if n not in numbers]
            reasons = []
            if unknown:
                reasons.append(f"names not in analyst facts/storylines: {unknown}")
            if missing:
                reasons.append(f"numbers not in analyst facts: {missing}")
            if reasons:
                flags.append({"quote": sentence, "reason": "; ".join(reasons)})
            else:
                grounded.append(sentence)

    count = len(flags)
    confidence = "high"
    if count > 2:
        confidence = "low"
    elif count:
        confidence = "medium"

    urls = set()
    for story in storylines.get("storylines", []):
        urls.update(story.get("sources") or [])
    note = (
        f"Checked {len(grounded)+count} sentences: {len(grounded)} grounded, {count} ungrounded. "
        f"Facts source: Jolpica-F1 {facts.get('season', '')} R{facts.get('round', '')}. "
        f"Narrative sources: {len(urls)} URLs from Tavily. "
        "FP sessions are web-search only (no Jolpica practice data)."
    )
    return {"grounded_claims": grounded, "ungrounded_claims": flags,
            "confidence": confidence, "sources_note": note}

def run(state, generate=None, **kwargs):
    facts = state.get("analyst_facts") or {}
    stories = state.get("storylines") or {}
    draft = state.get("draft") or {}
    note = check_grounding(draft, facts, stories)
    generate = llm_client.generator(generate)
    if generate:
        prompt = f"{PROMPT}\nFACTS:\n{json.dumps(facts)}\nSTORYLINES:\n{json.dumps(stories)}"
        prompt += f"\nDRAFT:\n{json.dumps(draft)}"
        try:
            note["llm_second_opinion"] = generate(prompt, max_output_tokens=1024)[:2000]
        except Exception as error:
            log.warning("critic second opinion failed (%s)", type(error).__name__)
    return {"critic_note": note, "run_log": ["critic: annotated"]}
