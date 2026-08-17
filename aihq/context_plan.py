"""Context layering and budget accounting. Does not dump the whole project."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from aihq.context import context_token_budget
from aihq.types import Complexity, TaskClass


LAYERS = ("global", "project", "task", "temporary", "model_specific")


@dataclass
class ContextPlan:
    budget: int
    layers: dict[str, int] = field(default_factory=dict)
    remaining: int = 0
    dropped: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"budget": self.budget, "layers": self.layers, "remaining": self.remaining, "dropped": self.dropped}


def plan_context(
    task: TaskClass,
    complexity: Complexity,
    *,
    project_tokens: int = 0,
    source_tokens: int = 0,
    memory_tokens: int = 0,
    task_tokens: int = 0,
    model_context: int | None = None,
) -> ContextPlan:
    budget = context_token_budget(complexity, task, model_context=model_context)
    if model_context:
        budget = min(budget, max(256, model_context // 4))
    layers = {
        "global": min(80, budget // 10),
        "project": min(project_tokens, budget // 4),
        "task": min(task_tokens or 80, budget // 6),
        "temporary": min(source_tokens, budget // 2),
        "memory": min(memory_tokens, 120),
    }
    used = sum(layers.values())
    dropped: list[str] = []
    if used > budget:
        overflow = used - budget
        cut = min(layers["temporary"], overflow)
        layers["temporary"] -= cut
        if cut:
            dropped.append("temporary_source_overflow")
        used = sum(layers.values())
    return ContextPlan(budget=budget, layers=layers, remaining=max(0, budget - used), dropped=dropped)
