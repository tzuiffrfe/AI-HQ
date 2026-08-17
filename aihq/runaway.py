"""Stop conditions for loops. Explain why work halted; never retry identically."""

from __future__ import annotations

from typing import Any

MAX_MODEL_CALLS = 12
MAX_IDENTICAL = 3
CONTEXT_EXPLOSION_RATIO = 1.15


def check_runaway(
    *,
    model_calls: int = 0,
    last_actions: list[str] | None = None,
    budget_exhausted: bool = False,
    context_tokens: int | None = None,
    context_budget: int | None = None,
    task_complete: bool = False,
) -> dict[str, Any]:
    reasons: list[str] = []
    if task_complete:
        reasons.append("task already complete")
    if budget_exhausted:
        reasons.append("budget limit")
    if model_calls >= MAX_MODEL_CALLS:
        reasons.append(f"model-call ceiling ({MAX_MODEL_CALLS})")
    actions = [item for item in (last_actions or []) if item]
    if len(actions) >= MAX_IDENTICAL and len(set(actions[-MAX_IDENTICAL:])) == 1:
        reasons.append("repeated identical actions")
    if context_tokens is not None and context_budget:
        if context_tokens > context_budget * CONTEXT_EXPLOSION_RATIO:
            reasons.append("context explosion")
    return {
        "stop": bool(reasons),
        "reasons": reasons,
        "identical_retry": False,
        "note": "Stop reasons are local guards, not vendor scores.",
    }


def format_stop(payload: dict[str, Any]) -> str:
    if not payload.get("stop"):
        return ""
    lines = ["STOPPED"]
    for reason in payload.get("reasons") or []:
        lines.append(f"- {reason}")
    lines.append("Identical retry: no")
    return "\n".join(lines)
