"""Compact per-session task state — reuse established facts without re-exploration."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from aihq.memory_engine import WorkingMemory, load_working_memory, save_working_memory


@dataclass
class TaskState:
    task_id: str
    goal: str = ""
    constraints: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    facts: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    tests_run: list[str] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)

    def compact(self, *, max_chars: int = 480) -> str:
        lines: list[str] = []
        if self.goal:
            lines.append(f"GOAL: {self.goal[:180]}")
        if self.constraints:
            lines.append(f"CONSTRAINTS: {'; '.join(self.constraints[:4])}")
        if self.files:
            lines.append(f"FILES: {', '.join(self.files[:8])}")
        if self.facts:
            lines.append(f"KNOWN: {'; '.join(self.facts[:5])}")
        if self.decisions:
            lines.append(f"DECISIONS: {'; '.join(self.decisions[:4])}")
        if self.tests_run:
            lines.append(f"TESTS: {'; '.join(self.tests_run[:4])}")
        if self.unresolved:
            lines.append(f"OPEN: {'; '.join(self.unresolved[:4])}")
        text = "\n".join(lines)
        if len(text) <= max_chars:
            return text
        return text[: max_chars - 20].rstrip() + "\n[state truncated]"

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "goal": self.goal,
            "constraints": list(self.constraints),
            "files": list(self.files),
            "facts": list(self.facts),
            "decisions": list(self.decisions),
            "tests_run": list(self.tests_run),
            "unresolved": list(self.unresolved),
            "paths": list(self.paths),
        }

    @classmethod
    def from_working_memory(cls, wm: WorkingMemory, task_id: str) -> TaskState:
        return cls(
            task_id=task_id,
            goal=wm.goal,
            files=list(wm.relevant_files),
            decisions=list(wm.decisions),
            tests_run=[item for item in wm.done if item.lower().startswith("test")][:6],
            unresolved=list(wm.open_questions) + list(wm.failed),
            facts=[wm.current_plan] if wm.current_plan else [],
        )


def task_id_for(user_text: str, project_id: str | None, topic: str) -> str:
    blob = f"{project_id or ''}|{topic}|{user_text.strip()[:96]}"
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def _dedupe_append(items: list[str], value: str, limit: int = 12) -> None:
    text = (value or "").strip()
    if not text:
        return
    if text in items:
        return
    items.append(text)
    if len(items) > limit:
        del items[:-limit]


def _extract_files(text: str) -> list[str]:
    found = re.findall(r"(?:^|[\s`'\"])([\w./-]+\.(?:py|ts|tsx|js|md|yaml|yml|json|gd))", text)
    return [item for item in found if "/" in item or "." in item][:8]


def update_from_turn(
    state: TaskState,
    *,
    user_text: str,
    response_text: str,
    inference_path: str,
    gate_reason: str,
    goal: str = "",
    verification_failures: list[str] | None = None,
) -> TaskState:
    if goal and not state.goal:
        state.goal = goal[:240]
    _dedupe_append(state.paths, inference_path, limit=8)
    for path in _extract_files(user_text) + _extract_files(response_text):
        _dedupe_append(state.files, path, limit=16)
    if gate_reason and inference_path != "model":
        _dedupe_append(state.facts, gate_reason[:160], limit=10)
    if verification_failures:
        for item in verification_failures[:4]:
            _dedupe_append(state.unresolved, str(item), limit=8)
    return state


def load_or_create(task_id: str, goal: str = "") -> TaskState:
    wm = load_working_memory(task_id)
    if any([wm.goal, wm.relevant_files, wm.decisions, wm.open_questions]):
        state = TaskState.from_working_memory(wm, task_id)
        if goal and not state.goal:
            state.goal = goal[:240]
        return state
    return TaskState(task_id=task_id, goal=goal[:240] if goal else "")


def persist(state: TaskState) -> None:
    wm = WorkingMemory(
        goal=state.goal,
        current_plan=state.facts[0] if state.facts else "",
        done=list(state.tests_run),
        failed=[item for item in state.unresolved if "fail" in item.lower()],
        open_questions=[item for item in state.unresolved if "fail" not in item.lower()],
        relevant_files=list(state.files),
        decisions=list(state.decisions),
    )
    save_working_memory(state.task_id, wm)
