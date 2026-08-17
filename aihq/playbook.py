"""Reusable efficiency rules. These are routing/prompt constraints, not UI copy."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from aihq.paths import PLAYBOOK_PATH
from aihq.types import Complexity, TaskClass
from aihq.yamlutil import load_yaml_file


@lru_cache(maxsize=1)
def load_playbook() -> dict[str, Any]:
    if not PLAYBOOK_PATH.exists():
        return {"version": "0", "rules": []}
    return load_yaml_file(PLAYBOOK_PATH)


def playbook_rules(*, task: TaskClass | None = None, skill_ids: list[str] | None = None) -> list[dict[str, Any]]:
    wanted = set(skill_ids or [])
    rows = []
    for row in load_playbook().get("rules") or []:
        tasks = {str(item) for item in (row.get("tasks") or [])}
        skills = {str(item) for item in (row.get("skills") or [])}
        if tasks and task is not None and task.value not in tasks and "all" not in tasks:
            if not (wanted and wanted & skills):
                continue
        rows.append(row)
    return rows


def playbook_policy_text(task: TaskClass, skill_ids: list[str]) -> str:
    lines = [str(row.get("instruction") or "") for row in playbook_rules(task=task, skill_ids=skill_ids) if row.get("instruction")]
    return " ".join(line for line in lines if line).strip()


def compress_prompt(text: str, *, max_chars: int = 1200) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 18].rstrip() + " [truncated]"


def research_stages(quality: str, effort: str) -> list[str]:
    stages = ["search_extract", "cheap_synthesis", "source_filter"]
    if quality in {"high", "critical"} or effort == "deep":
        stages.append("premium_reasoning")
    stages.append("final_answer")
    return stages


def should_escalate(*, quality: str, complexity: Complexity, failed: bool, tests_failed: bool) -> bool:
    if tests_failed or failed:
        return True
    return quality == "critical" and complexity == Complexity.COMPLEX
