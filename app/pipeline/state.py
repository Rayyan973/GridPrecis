from operator import add
from typing import Annotated
from typing_extensions import TypedDict

class DigestState(TypedDict, total=False):
    season: str
    round: str
    race_name: str
    is_sprint_weekend: bool

    weekend_bundle: dict
    analyst_facts: dict
    storyline_raw: dict
    storylines: dict
    draft: dict
    critic_note: dict
    revision_count: int
    revision_applied: bool
    final_digest: dict
    run_log: Annotated[list[str], add] #parallel nodes only return their own entries
