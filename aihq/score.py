"""Capability scoring. Route by fit, not by a hardcoded model name."""

from __future__ import annotations

from typing import Any

from aihq.types import Complexity, TaskClass


def required_capabilities(task: TaskClass, user_text: str = "") -> list[str]:
    lower = user_text.lower()
    caps: list[str] = ["chat"]
    if task in {TaskClass.CODING, TaskClass.DEBUGGING}:
        caps.append("code")
    if task in {TaskClass.ARCHITECTURE, TaskClass.AGENTIC_EXECUTION, TaskClass.DEEP_RESEARCH}:
        caps.append("reasoning")
    if task == TaskClass.AGENTIC_EXECUTION:
        caps.append("tools")
    if any(token in lower for token in ("screenshot", "image", "photo", "chart", "diagram", "ui mock")):
        caps.append("vision")
    return caps


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, str):
        stripped = value.strip().strip("[]")
        if not stripped:
            return []
        return [part.strip() for part in stripped.split(",") if part.strip()]
    return []


def capability_fit(row: dict[str, Any], needed: list[str], task: TaskClass) -> float:
    caps = set(_as_list(row.get("capabilities")))
    tasks = set(_as_list(row.get("tasks")))
    if needed and not set(needed).issubset(caps | {"chat", "code", "coding"}):
        if "code" in needed and ("coding" in caps or "code" in caps or "coding" in tasks):
            pass
        elif task.value in tasks:
            pass
        else:
            return 0.15
    if task.value in tasks:
        return 1.0
    return 0.72


def latency_score(row: dict[str, Any], prefer_fast: bool) -> float:
    klass = str(row.get("latency_class") or "MEDIUM").upper()
    table = {"FAST": 1.0, "MEDIUM": 0.7, "SLOW": 0.35, "UNKNOWN": 0.55}
    base = table.get(klass, 0.55)
    if prefer_fast and klass == "FAST":
        return 1.15
    if prefer_fast and klass == "SLOW":
        return 0.2
    return base


def score_model(
    row: dict[str, Any],
    *,
    task: TaskClass,
    complexity: Complexity,
    needed: list[str],
    prefer_fast: bool = False,
    privacy: bool = False,
    health: dict[str, Any] | None = None,
) -> float:
    quality = float(row.get("quality_floor") or 0.0)
    reliability = float((health or {}).get("reliability", row.get("reliability") or 1.0))
    if health and health.get("calls"):
        from aihq.optimize import blend_evidence, lab_row_for

        evidence = blend_evidence(quality, health, lab_row_for(str(row.get("id") or "")))
        quality = evidence["adjusted"]
    fit = capability_fit(row, needed, task)
    tools = 1.0 if (not (task == TaskClass.AGENTIC_EXECUTION) or row.get("supports_tools") or "tools" in _as_list(row.get("capabilities"))) else 0.4
    context_ok = 1.0
    lat = latency_score(row, prefer_fast)
    privacy_s = 1.1 if privacy and row.get("free") and str(row.get("provider") or "").startswith(("offline", "local")) else 1.0
    if privacy and not (row.get("free") or str(row.get("provider") or "").startswith(("offline", "local"))):
        privacy_s = 0.05
    cost = row.get("cost_input_per_m") or 0
    try:
        cost_n = float(cost)
    except (TypeError, ValueError):
        cost_n = 0.0 if row.get("free") else 40.0
    token_penalty = 0.02 * max(cost_n, 0.0)
    fail = float((health or {}).get("error_rate") or 0.0)
    if reliability < 0.5:
        fail = max(fail, 0.4)
    complexity_need = {"simple": 0.55, "medium": 0.65, "complex": 0.8}[complexity.value]
    if quality + 0.02 < complexity_need and complexity == Complexity.COMPLEX:
        fit *= 0.6
    return (
        1.4 * fit
        + 1.1 * quality
        + 1.0 * reliability
        + 0.6 * tools
        + 0.4 * context_ok
        + 0.8 * lat
        + 0.5 * privacy_s
        - 0.04 * cost_n
        - token_penalty
        - 1.2 * fail
    )
