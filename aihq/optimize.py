"""4.4 overlay: evidence-adjusted scoring, BEST routing, explainable picks.

Does not replace SMART cheapest-reliable. Policy stays in economy YAML; this
module is mechanism.
"""

from __future__ import annotations

from typing import Any

from aihq.types import Complexity, TaskClass

TASK_WINNERS = (
    "BEST ROUTER",
    "BEST SIMPLE TASK",
    "BEST LOCAL CHAT",
    "BEST CODING",
    "BEST HARD CODING",
    "BEST DEBUGGING",
    "BEST ARCHITECTURE",
    "BEST AGENT",
    "BEST TOOL USE",
    "BEST RESEARCH",
    "BEST LONG CONTEXT",
    "BEST PRIVATE TASK",
    "BEST FAST TASK",
    "BEST CHEAP TASK",
    "BEST QUALITY TASK",
)


def execution_tier(complexity: Complexity, task: TaskClass, *, paid_ok: bool) -> str:
    if complexity == Complexity.SIMPLE and task in {
        TaskClass.CASUAL,
        TaskClass.CONVERSATION,
        TaskClass.CLASSIFICATION,
        TaskClass.TRANSLATION,
        TaskClass.EXTRACTION,
    }:
        return "NO_MODEL"
    if complexity == Complexity.SIMPLE:
        return "LOCAL_MODEL"
    if complexity == Complexity.MEDIUM:
        return "MID_MODEL" if paid_ok else "LOCAL_MODEL"
    if task in {TaskClass.ARCHITECTURE, TaskClass.AGENTIC_EXECUTION, TaskClass.DEEP_RESEARCH} and paid_ok:
        return "STRONG_MODEL"
    return "LOCAL_MODEL"


def blend_evidence(prior_quality: float, health: dict[str, Any] | None, lab: dict[str, Any] | None) -> dict[str, float]:
    health = health or {}
    lab = lab or {}
    measured = lab.get("quality")
    if measured is None and health.get("calls"):
        measured = health.get("success")
    tool = lab.get("tool_success")
    if tool is True:
        tool_n = 0.97
    elif tool is False:
        tool_n = 0.2
    else:
        tool_n = None
    parts = [0.62 * float(prior_quality or 0)]
    if measured is not None:
        parts.append(0.28 * float(measured))
    if tool_n is not None:
        parts.append(0.10 * tool_n)
    total_w = 0.62 + (0.28 if measured is not None else 0) + (0.10 if tool_n is not None else 0)
    adjusted = sum(parts) / total_w if total_w else float(prior_quality or 0)
    return {
        "prior": round(float(prior_quality or 0), 3),
        "measured": round(float(measured), 3) if measured is not None else None,  # type: ignore[arg-type]
        "tool": round(tool_n, 3) if tool_n is not None else None,  # type: ignore[arg-type]
        "adjusted": round(adjusted, 3),
    }


def latency_cost_seconds(row: dict[str, Any], health: dict[str, Any] | None, lab: dict[str, Any] | None) -> float:
    lab = lab or {}
    health = health or {}
    ttft = lab.get("ttft_ms") or health.get("avg_latency_ms")
    tok_s = lab.get("tok_s")
    klass = str(row.get("latency_class") or "MEDIUM").upper()
    fallback = {"FAST": 0.08, "MEDIUM": 0.9, "SLOW": 3.5, "UNKNOWN": 1.2}.get(klass, 1.0)
    if ttft is None and tok_s is None:
        return fallback
    first = float(ttft or 0) / 1000.0
    gen = 80.0 / max(float(tok_s or 12), 0.5)
    return max(0.02, first + gen * 0.15)


def quality_per_second(adjusted_quality: float, seconds: float) -> float:
    return float(adjusted_quality) / max(float(seconds), 0.05)


def lab_row_for(model_id: str) -> dict[str, Any] | None:
    try:
        from aihq.local_lab import load_profiles
    except Exception:  # noqa: BLE001
        return None
    matches = [p for p in load_profiles() if str(p.get("model")) == model_id or str(p.get("model")).endswith(model_id)]
    if not matches:
        return None
    matches.sort(key=lambda p: float(p.get("quality") or 0), reverse=True)
    return matches[0]


def choose_best_available(
    task: TaskClass,
    complexity: Complexity,
    user_text: str,
    *,
    paid_ok: bool,
    privacy: bool,
    prefer_fast: bool,
    floor: float,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], str]:
    from aihq.capabilities import capability_table
    from aihq.score import required_capabilities, score_model
    from aihq.telemetry import health_for

    needed = required_capabilities(task, user_text)
    rejected: list[dict[str, Any]] = []
    scored: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
    for row in capability_table().get("models") or []:
        mid = str(row.get("id") or "")
        provider = str(row.get("provider") or "")
        if row.get("auto_route") is False:
            rejected.append({"id": mid, "reason": "not promoted (auto_route false)"})
            continue
        if not paid_ok and not row.get("free"):
            rejected.append({"id": mid, "reason": "paid policy not justified / spillover off"})
            continue
        if privacy and not (row.get("free") or provider.startswith(("offline", "local"))):
            rejected.append({"id": mid, "reason": "privacy: cloud rejected"})
            continue
        health = health_for(provider, mid)
        if health.get("disabled"):
            rejected.append({"id": mid, "reason": f"temporarily disabled ({health.get('success')} success)"})
            continue
        lab = lab_row_for(mid)
        evidence = blend_evidence(float(row.get("quality_floor") or 0), health, lab)
        if evidence["adjusted"] < floor and not row.get("free"):
            rejected.append({"id": mid, "reason": f"adjusted quality {evidence['adjusted']} below floor {floor:.2f}"})
            continue
        row_scored = dict(row)
        row_scored["quality_floor"] = evidence["adjusted"]
        raw = score_model(
            row_scored,
            task=task,
            complexity=complexity,
            needed=needed,
            prefer_fast=prefer_fast,
            privacy=privacy,
            health=health,
        )
        seconds = latency_cost_seconds(row, health, lab)
        qps = quality_per_second(evidence["adjusted"], seconds)
        total = raw + 0.9 * qps
        scored.append((total, row, {"evidence": evidence, "qps": round(qps, 3), "seconds": round(seconds, 3), "score": round(total, 3)}))
    if not scored:
        return None, rejected, execution_tier(complexity, task, paid_ok=False)
    scored.sort(key=lambda item: item[0], reverse=True)
    winner, meta = scored[0][1], scored[0][2]
    for _score, row, extra in scored[1:6]:
        rejected.append({"id": row.get("id"), "reason": f"lower score {extra.get('score')} vs {meta.get('score')}"})
    return winner, rejected, execution_tier(complexity, task, paid_ok=paid_ok)


def task_winners() -> dict[str, str]:
    from aihq.local_lab import classify_local, load_profiles, profile_hardware

    profiles = [p for p in load_profiles() if p.get("viable")]
    hw = profile_hardware()
    classified = classify_local(profiles, [], hw) if profiles else {}
    offline = "hq-offline"
    return {
        "BEST ROUTER": offline,
        "BEST SIMPLE TASK": offline,
        "BEST LOCAL CHAT": str(classified.get("BEST LOCAL FAST") or offline),
        "BEST CODING": str(classified.get("BEST LOCAL CODER") or offline),
        "BEST HARD CODING": "gpt-5.6-terra (QUALITY/MAX_QUALITY only; not SMART default)",
        "BEST DEBUGGING": str(classified.get("BEST LOCAL CODER") or offline),
        "BEST ARCHITECTURE": "offline unless QUALITY paid allowed",
        "BEST AGENT": str(classified.get("BEST LOCAL AGENT") or offline),
        "BEST TOOL USE": str(classified.get("BEST LOCAL AGENT") or offline),
        "BEST RESEARCH": offline,
        "BEST LONG CONTEXT": "measured local if promoted else offline",
        "BEST PRIVATE TASK": "local / offline",
        "BEST FAST TASK": str(classified.get("BEST LOCAL FAST") or offline),
        "BEST CHEAP TASK": offline,
        "BEST QUALITY TASK": "max_quality catalog pick when paid allowed",
        "BEST OVERALL LOCAL": str(classified.get("BEST LOCAL VALUE") or "NOT RECOMMENDED LOCALLY"),
    }


def compare_candidates(a: str, b: str) -> dict[str, Any]:
    left = lab_row_for(a) or {"model": a, "quality": None, "viable": False}
    right = lab_row_for(b) or {"model": b, "quality": None, "viable": False}

    def pack(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "model": row.get("model"),
            "runtime": row.get("runtime"),
            "quality": row.get("quality"),
            "tok_s": row.get("tok_s"),
            "ttft_ms": row.get("ttft_ms"),
            "tool_success": row.get("tool_success"),
            "viable": row.get("viable"),
        }

    return {"a": pack(left), "b": pack(right), "note": "Promote only if the candidate beats the winner on quality without a large latency regression."}


def pareto_for_task(task: TaskClass) -> dict[str, str]:
    winners = task_winners()
    mapping = {
        TaskClass.CASUAL: ("BEST FAST TASK", "BEST CHEAP TASK", "BEST SIMPLE TASK"),
        TaskClass.CODING: ("BEST FAST TASK", "BEST CHEAP TASK", "BEST CODING"),
        TaskClass.DEBUGGING: ("BEST FAST TASK", "BEST CHEAP TASK", "BEST DEBUGGING"),
        TaskClass.ARCHITECTURE: ("BEST FAST TASK", "BEST CHEAP TASK", "BEST ARCHITECTURE"),
        TaskClass.AGENTIC_EXECUTION: ("BEST FAST TASK", "BEST CHEAP TASK", "BEST AGENT"),
    }
    keys = mapping.get(task, ("BEST FAST TASK", "BEST CHEAP TASK", "BEST QUALITY TASK"))
    return {
        "fastest_acceptable": winners[keys[0]],
        "cheapest_acceptable": winners[keys[1]],
        "best_quality": winners[keys[2]],
        "best_local": winners["BEST OVERALL LOCAL"],
        "best_value": winners["BEST CHEAP TASK"],
        "best_overall": winners[keys[2]],
    }
