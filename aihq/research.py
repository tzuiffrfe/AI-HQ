from __future__ import annotations

import json
from datetime import datetime, timezone
from enum import Enum

from aihq.paths import DATA
from aihq.types import TaskClass

CACHE_PATH = DATA / "research-cache.jsonl"
MAX_ROWS = 400
COMPACT_AT = MAX_ROWS * 2


class ResearchState(str, Enum):
    """Explicit lifecycle for the research subsystem. Never inject filler text
    into prompts for states other than AVAILABLE/PARTIAL with a usable note."""

    NOT_NEEDED = "not_needed"
    AVAILABLE = "available"
    REQUIRED = "required"
    ATTEMPTED_FAILED = "attempted_failed"
    UNAVAILABLE = "unavailable"
    PARTIAL = "partial"


HONEST_NOTE = (
    "RESEARCH_UNAVAILABLE: research infrastructure exists; live source retrieval is not currently validated. "
    "This entry is an honest query cache, not a knowledge graph. Do not invent citations."
)


def maybe_research(task: TaskClass, depth: int, user_text: str, *, for_prompt: bool = True) -> str:
    if depth <= 0:
        return ""
    prior = lookup_research_cache(user_text)
    if prior is None:
        # One honest cache row per distinct query; repeats never rewrite the file.
        _record(user_text, depth, task, ResearchState.UNAVAILABLE)
    if not for_prompt:
        prior_note = str((prior or {}).get("note") or "")
        if prior and float(prior.get("confidence") or 0) > 0.5 and not prior_note.startswith("RESEARCH_UNAVAILABLE"):
            return prior_note[:400]
        return ""
    note = HONEST_NOTE
    if prior:
        note += f" Same query was cached at {prior.get('date')} with confidence {prior.get('confidence')}."
    return note


def research_status(depth: int, user_text: str) -> ResearchState:
    """Current research state for a query, for telemetry and gates."""
    if depth <= 0:
        return ResearchState.NOT_NEEDED
    prior = lookup_research_cache(user_text)
    if not prior:
        return ResearchState.UNAVAILABLE
    confidence = float(prior.get("confidence") or 0)
    note = str(prior.get("note") or "")
    if confidence > 0.5 and not note.startswith("RESEARCH_UNAVAILABLE"):
        return ResearchState.AVAILABLE
    if confidence > 0.3:
        return ResearchState.PARTIAL
    return ResearchState.UNAVAILABLE


def lookup_research_cache(query: str) -> dict | None:
    if not CACHE_PATH.exists():
        return None
    needle = query.strip().lower()[:240]
    try:
        lines = CACHE_PATH.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in reversed(lines):  # last row for a query wins, like before
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if str(row.get("query") or "").strip().lower()[:240] == needle:
            return row
    return None


def _record(query: str, depth: int, task: TaskClass, state: ResearchState, *, note: str = "", confidence: float = 0.1) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    row = {
        "query": query[:240],
        "source": "hq-research-cache",
        "live_retrieval": False,
        "date": datetime.now(timezone.utc).isoformat(),
        "confidence": confidence,
        "depth": depth,
        "task": task.value,
        "state": state.value,
        "note": (note or HONEST_NOTE)[:400],
    }
    line = json.dumps(row, ensure_ascii=False)
    try:
        existing_lines = CACHE_PATH.read_text(encoding="utf-8").splitlines()
    except OSError:
        existing_lines = []
    existing_lines.append(line)
    if len(existing_lines) > COMPACT_AT:
        existing_lines = existing_lines[-MAX_ROWS:]
        CACHE_PATH.write_text("\n".join(existing_lines) + "\n", encoding="utf-8")
    else:
        with CACHE_PATH.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
