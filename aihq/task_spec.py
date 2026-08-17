"""Task quality / effort / budget-sensitivity labels used by planning."""

from __future__ import annotations

from dataclasses import dataclass

from aihq.efficiency import CHEAP_TASKS, EXPENSIVE_TASKS
from aihq.types import Complexity, TaskClass


@dataclass(frozen=True)
class TaskSpec:
    task_class: TaskClass
    quality: str
    effort: str
    budget_sensitivity: str

    def as_dict(self) -> dict[str, str]:
        return {
            "task_class": self.task_class.value,
            "quality": self.quality,
            "effort": self.effort,
            "budget_sensitivity": self.budget_sensitivity,
        }


def required_quality(task: TaskClass, complexity: Complexity, user_text: str) -> str:
    lower = user_text.lower()
    if any(token in lower for token in ("production incident", "security review", "data loss", "critical")):
        return "critical"
    if task in EXPENSIVE_TASKS and complexity == Complexity.COMPLEX:
        return "high"
    if complexity == Complexity.SIMPLE and task in CHEAP_TASKS:
        return "low"
    if task in {TaskClass.CODING, TaskClass.PLANNING, TaskClass.RESEARCH} and complexity == Complexity.MEDIUM:
        return "normal"
    if complexity == Complexity.COMPLEX:
        return "high"
    return "normal"


def effort_level(task: TaskClass, complexity: Complexity, user_text: str) -> str:
    lower = user_text.lower()
    if any(token in lower for token in ("quick", "just tell me", "one liner", "tl;dr")):
        return "fast"
    if any(token in lower for token in ("deep dive", "root cause", "architecture", "properly")):
        return "deep"
    if complexity == Complexity.SIMPLE:
        return "fast"
    if complexity == Complexity.COMPLEX or task in EXPENSIVE_TASKS:
        return "deep"
    return "balanced"


def budget_sensitivity(mode_value: str | None) -> str:
    mode = (mode_value or "smart").lower()
    if mode in {"cheap", "ultra_free", "free", "save", "fast", "local", "private"}:
        return "aggressive_saving"
    if mode in {"quality", "max_quality", "best", "local_quality", "local_max"}:
        return "quality_first"
    return "balanced"


def build_spec(task: TaskClass, complexity: Complexity, user_text: str, mode_value: str | None) -> TaskSpec:
    return TaskSpec(
        task_class=task,
        quality=required_quality(task, complexity, user_text),
        effort=effort_level(task, complexity, user_text),
        budget_sensitivity=budget_sensitivity(mode_value),
    )
