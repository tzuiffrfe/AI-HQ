"""Adaptive thinking budgets and thinker role selection."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from aihq.types import Complexity, TaskClass


class ThinkingBudget(str, Enum):
    NONE = "none"
    MINIMAL = "minimal"
    MODERATE = "moderate"
    DEEP = "deep"
    MAXIMUM = "maximum"


@dataclass
class ThinkingPlan:
    budget: ThinkingBudget
    thinker_model: str | None
    internal_only: bool
    reasoning_effort: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "budget": self.budget.value,
            "thinker_model": self.thinker_model,
            "internal_only": self.internal_only,
            "reasoning_effort": self.reasoning_effort,
            "reason": self.reason,
        }


_TASK_BASE = {
    TaskClass.CASUAL: ThinkingBudget.NONE,
    TaskClass.CONVERSATION: ThinkingBudget.MINIMAL,
    TaskClass.CLASSIFICATION: ThinkingBudget.NONE,
    TaskClass.TRANSLATION: ThinkingBudget.NONE,
    TaskClass.SUMMARIZATION: ThinkingBudget.MINIMAL,
    TaskClass.CODING: ThinkingBudget.MODERATE,
    TaskClass.DEBUGGING: ThinkingBudget.DEEP,
    TaskClass.ARCHITECTURE: ThinkingBudget.DEEP,
    TaskClass.PLANNING: ThinkingBudget.MODERATE,
    TaskClass.RESEARCH: ThinkingBudget.MODERATE,
    TaskClass.DEEP_RESEARCH: ThinkingBudget.DEEP,
    TaskClass.AGENTIC_EXECUTION: ThinkingBudget.DEEP,
    TaskClass.BRAINSTORM: ThinkingBudget.MINIMAL,
    TaskClass.CREATIVE: ThinkingBudget.MINIMAL,
}


def thinking_budget(
    task: TaskClass,
    complexity: Complexity,
    *,
    difficulty: str = "medium",
    user_text: str = "",
) -> ThinkingBudget:
    base = _TASK_BASE.get(task, ThinkingBudget.MINIMAL)
    if complexity == Complexity.SIMPLE:
        if base in {ThinkingBudget.DEEP, ThinkingBudget.MAXIMUM}:
            return ThinkingBudget.MODERATE
        if base == ThinkingBudget.MODERATE and len(user_text) < 40:
            return ThinkingBudget.MINIMAL
        return ThinkingBudget.NONE if base == ThinkingBudget.MINIMAL else ThinkingBudget.MINIMAL
    if complexity == Complexity.COMPLEX:
        if difficulty in {"hard", "very_hard"}:
            return ThinkingBudget.MAXIMUM
        return ThinkingBudget.DEEP
    return base


def _effort_for(budget: ThinkingBudget) -> str:
    return {
        ThinkingBudget.NONE: "off",
        ThinkingBudget.MINIMAL: "low",
        ThinkingBudget.MODERATE: "medium",
        ThinkingBudget.DEEP: "high",
        ThinkingBudget.MAXIMUM: "xhigh",
    }[budget]


def select_thinker(
    task: TaskClass,
    complexity: Complexity,
    *,
    primary_model: str = "hq-offline",
    difficulty: str = "medium",
    user_text: str = "",
) -> ThinkingPlan:
    budget = thinking_budget(task, complexity, difficulty=difficulty, user_text=user_text)
    thinker: str | None = None
    reason = "No internal thinking pass needed."

    if budget in {ThinkingBudget.NONE, ThinkingBudget.MINIMAL}:
        return ThinkingPlan(budget, None, True, _effort_for(budget), reason)

    from aihq.local_lab import TASK_TO_SKILL, best_local_model

    skill = "planning" if task in {TaskClass.ARCHITECTURE, TaskClass.PLANNING} else TASK_TO_SKILL.get(task, "conversation")
    if task in {TaskClass.CODING, TaskClass.DEBUGGING}:
        skill = "coding"
    local = best_local_model(skill, {"quality_floor": 0.55, "complexity": complexity.value})
    if local:
        thinker = str(local.get("model") or local.get("candidate_id") or primary_model)
        reason = f"Measured local thinker {thinker} for {skill}."
    elif budget >= ThinkingBudget.DEEP:
        thinker = primary_model if primary_model != "hq-offline" else None
        reason = "Deep thinking uses primary model when no specialist is promoted."

    return ThinkingPlan(budget, thinker, True, _effort_for(budget), reason)


def should_split_think_answer(budget: ThinkingBudget) -> bool:
    return budget >= ThinkingBudget.MODERATE
