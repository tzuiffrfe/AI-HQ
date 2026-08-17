"""Stage-1 task understanding. Deterministic; no model calls."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from aihq.economy import try_no_model
from aihq.intent import analyze_intent, classify_coding_work, classify_labels, classify_task
from aihq.types import Complexity, TaskClass


DETERMINISTIC_CLASSES = {
    TaskClass.CALCULATION,
    TaskClass.TRIVIAL,
    TaskClass.TRANSFORMATION,
    TaskClass.LOOKUP,
}


@dataclass
class TaskUnderstanding:
    primary: TaskClass
    labels: list[str]
    intent: str
    domain: str
    complexity: str
    urgency: str
    expected_output: str
    risk: str
    tools_needed: bool
    context_needed: bool
    deterministic: bool
    deterministic_kind: str | None = None
    coding_work: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["primary"] = self.primary.value
        return payload


def _domain(labels: list[TaskClass], text: str) -> str:
    lower = text.lower()
    if any(item in {TaskClass.HARDWARE, TaskClass.ELECTRONICS, TaskClass.ROBOTICS} for item in labels):
        return "hardware"
    if TaskClass.GAME_DEVELOPMENT in labels or "godot" in lower:
        return "game"
    if any(item in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH, TaskClass.COMPARISON} for item in labels):
        return "research"
    if any(item in {TaskClass.CODING, TaskClass.DEBUGGING, TaskClass.REFACTORING, TaskClass.ARCHITECTURE} for item in labels):
        return "software"
    if TaskClass.LEARNING in labels or TaskClass.EXPLANATION in labels:
        return "learning"
    return "general"


def _urgency(text: str) -> str:
    lower = text.lower()
    if any(token in lower for token in ("production incident", "critical", "right now", "p0")):
        return "high"
    if any(token in lower for token in ("when you can", "later", "low priority")):
        return "low"
    return "normal"


def _risk(task: TaskClass, text: str) -> str:
    lower = text.lower()
    if any(token in lower for token in ("delete", "drop table", "force push", "rm -rf", "credentials")):
        return "high"
    if task in {TaskClass.SECURITY, TaskClass.ARCHITECTURE, TaskClass.AGENTIC_EXECUTION}:
        return "medium"
    if task in DETERMINISTIC_CLASSES:
        return "low"
    return "low"


def _expected_output(task: TaskClass) -> str:
    mapping = {
        TaskClass.CODING: "code change or patch",
        TaskClass.DEBUGGING: "root cause and a single next fix",
        TaskClass.RESEARCH: "sourced answer with confidence",
        TaskClass.CALCULATION: "numeric result",
        TaskClass.LEARNING: "explanation plus a small exercise",
        TaskClass.PLANNING: "ranked next actions",
    }
    return mapping.get(task, "direct answer")


def understand(user_text: str, *, mode: str | None = None, complexity: Complexity | None = None) -> TaskUnderstanding:
    labels = classify_labels(user_text, mode)
    primary = labels[0] if labels else classify_task(user_text, mode)
    intent = analyze_intent(user_text)
    det = try_no_model(user_text)
    tools = primary in {
        TaskClass.CODING,
        TaskClass.DEBUGGING,
        TaskClass.REFACTORING,
        TaskClass.TESTING,
        TaskClass.REPOSITORY_ANALYSIS,
        TaskClass.LOOKUP,
        TaskClass.AGENTIC_EXECUTION,
    }
    context = tools or primary in {TaskClass.ARCHITECTURE, TaskClass.DOCUMENTATION, TaskClass.SECURITY}
    return TaskUnderstanding(
        primary=primary,
        labels=[item.value for item in labels],
        intent=intent.actual_goal,
        domain=_domain(labels, user_text),
        complexity=(complexity or Complexity.MEDIUM).value,
        urgency=_urgency(user_text),
        expected_output=_expected_output(primary),
        risk=_risk(primary, user_text),
        tools_needed=tools and det is None,
        context_needed=context and det is None,
        deterministic=det is not None or primary in DETERMINISTIC_CLASSES and len(user_text) < 180,
        deterministic_kind=None if det is None else det.kind,
        coding_work=classify_coding_work(user_text) if primary in {TaskClass.CODING, TaskClass.DEBUGGING, TaskClass.REFACTORING} else "",
    )
