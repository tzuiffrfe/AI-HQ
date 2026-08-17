"""Assumption engine — track known, assumed, unknown, conflicting."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AssumptionState(str, Enum):
    KNOWN = "known"
    ASSUMED = "assumed"
    UNKNOWN = "unknown"
    CONFLICTING = "conflicting"


@dataclass
class Assumption:
    key: str
    value: str
    state: AssumptionState
    reason: str = ""
    blocking: bool = False


@dataclass
class AssumptionSet:
    items: list[Assumption] = field(default_factory=list)

    def add(self, key: str, value: str, state: AssumptionState, *, reason: str = "", blocking: bool = False) -> None:
        existing = next((a for a in self.items if a.key == key), None)
        if existing and existing.value != value and existing.state != AssumptionState.UNKNOWN:
            self.items = [a for a in self.items if a.key != key]
            self.items.append(Assumption(key, value, AssumptionState.CONFLICTING, reason="values disagree", blocking=True))
            return
        if existing:
            existing.value = value
            existing.state = state
            existing.reason = reason or existing.reason
            existing.blocking = blocking or existing.blocking
        else:
            self.items.append(Assumption(key, value, state, reason=reason, blocking=blocking))

    def blocking_items(self) -> list[Assumption]:
        return [a for a in self.items if a.blocking]

    def brief(self) -> str:
        if not self.items:
            return ""
        lines = []
        for item in self.items[:6]:
            tag = item.state.value.upper()
            lines.append(f"[{tag}] {item.key}: {item.value}")
        return "\n".join(lines)

    def to_dict(self) -> list[dict[str, Any]]:
        return [{"key": a.key, "value": a.value, "state": a.state.value, "reason": a.reason, "blocking": a.blocking} for a in self.items]


def infer_assumptions(
    user_text: str,
    *,
    task: str = "",
    project_id: str | None = None,
    repo_inspected: bool = False,
) -> AssumptionSet:
    """Build assumption set from request signals. Prefer inspect-first over ask."""
    assumptions = AssumptionSet()
    lower = user_text.lower()

    if project_id:
        assumptions.add("project", project_id, AssumptionState.KNOWN, reason="explicit project context")

    if repo_inspected:
        assumptions.add("repository", "inspected", AssumptionState.KNOWN, reason="files/config read")
    elif any(w in lower for w in ("fix", "debug", "refactor", "implement", "add", "remove", "update")):
        assumptions.add("repository", "will inspect before asking", AssumptionState.ASSUMED, reason="dev task — inspect first policy")

    if "?" not in user_text and len(user_text.split()) > 3:
        assumptions.add("intent", "actionable request", AssumptionState.ASSUMED, reason="not a pure question")

    if re.search(r"\b(should i|which one|or )\b", lower):
        assumptions.add("decision", "user wants recommendation", AssumptionState.ASSUMED)

    if any(w in lower for w in ("latest", "current", "today", "now", "2026", "2025")):
        assumptions.add("freshness", "current information may be required", AssumptionState.UNKNOWN, blocking=False)

    if task:
        assumptions.add("task_class", task, AssumptionState.KNOWN if task != "conversation" else AssumptionState.ASSUMED)

    return assumptions


def should_ask_clarification(assumptions: AssumptionSet) -> tuple[bool, str]:
    """Ask only when genuinely blocking."""
    blocking = assumptions.blocking_items()
    if blocking:
        keys = ", ".join(b.key for b in blocking[:3])
        return True, f"Need clarity on: {keys}."
    return False, ""


def assumption_preamble(assumptions: AssumptionSet) -> str:
    """Brief statement of key assumptions for the user."""
    assumed = [a for a in assumptions.items if a.state == AssumptionState.ASSUMED]
    if not assumed:
        return ""
    if len(assumed) == 1:
        a = assumed[0]
        return f"Assuming {a.key} = {a.value}."
    parts = [f"{a.key}={a.value}" for a in assumed[:3]]
    return f"Assuming: {', '.join(parts)}."
