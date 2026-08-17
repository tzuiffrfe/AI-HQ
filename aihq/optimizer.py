"""AI HQ Optimizer — cheapest valid plan for a task."""

from __future__ import annotations

from typing import Any

from aihq.capabilities import choose_cheapest_capable_model, task_quality_floor
from aihq.economy import try_no_model
from aihq.interpreter import understand
from aihq.types import Complexity, OperatingMode, TaskClass


def cheapest_sufficient(
    user_text: str,
    task: TaskClass,
    complexity: Complexity,
    *,
    current: dict[str, Any] | None = None,
    operating_mode: str | None = None,
) -> dict[str, Any]:
    det = try_no_model(user_text)
    understanding = understand(user_text, complexity=complexity)
    if det is not None or understanding.deterministic:
        return {
            "provider": "offline",
            "model": "hq-offline",
            "reason": f"Deterministic path ({det.kind if det else 'classified deterministic'}). Model unnecessary.",
            "heuristic_quality_pct_of_current": 100 if (current or {}).get("provider") == "offline" else 98,
            "usage_delta_pct": None,
            "label": "heuristic" if current and current.get("provider") != "offline" else "measured_path",
        }
    floor = task_quality_floor(task, complexity)
    paid_ok = True
    try:
        mode = OperatingMode(operating_mode) if operating_mode else OperatingMode.SMART
        from aihq.economy import paid_allowed

        paid_ok = paid_allowed(mode)
    except ValueError:
        paid_ok = True
    cheap = choose_cheapest_capable_model(task, [], floor, paid_ok=paid_ok)
    model = str((cheap or {}).get("id") or "hq-offline")
    provider = str((cheap or {}).get("provider") or "offline")
    current_model = str((current or {}).get("model") or "")
    same = current_model == model
    return {
        "provider": provider,
        "model": model,
        "reason": f"Cheapest catalog row that meets quality floor {floor:.2f}.",
        "heuristic_quality_pct_of_current": 100 if same else 92,
        "usage_delta_pct": 0 if same else -40,
        "label": "heuristic estimate",
        "floor": floor,
    }


def compare_routes(current: dict[str, Any], optimized: dict[str, Any]) -> dict[str, Any]:
    same = current.get("model") == optimized.get("model") and current.get("provider") == optimized.get("provider")
    usage = optimized.get("usage_delta_pct")
    quality = optimized.get("heuristic_quality_pct_of_current")
    recommendation = "keep current" if same else "optimized route"
    return {
        "current": {"provider": current.get("provider"), "model": current.get("model")},
        "optimized": {"provider": optimized.get("provider"), "model": optimized.get("model")},
        "estimated_quality_pct_of_current": quality,
        "estimated_usage_delta_pct": usage,
        "recommendation": recommendation,
        "reason": optimized.get("reason"),
        "quality_label": optimized.get("label") or "heuristic estimate",
        "same": same,
    }


def expected_effect(payload: dict[str, Any]) -> str:
    if (payload.get("optimized") or {}).get("provider") == "offline":
        return "cheaper / faster / safer"
    if payload.get("same"):
        return "already sufficient"
    if payload.get("estimated_usage_delta_pct") is not None and payload["estimated_usage_delta_pct"] < 0:
        return "cheaper  (HEURISTIC)"
    return "higher confidence on a cheaper sufficient route  (HEURISTIC)"


def format_optimize(payload: dict[str, Any]) -> str:
    if payload.get("kind") == "usage":
        return format_usage_optimize(payload)
    current = payload.get("current") or {}
    optimized = payload.get("optimized") or {}
    lines = [
        "OPTIMIZE THIS TASK",
        "",
        "CURRENT ROUTE",
        f"{current.get('model')} ({current.get('provider')})",
        "",
        "OPTIMIZED ROUTE",
        f"{optimized.get('model')} ({optimized.get('provider')})",
        "",
        "Reason:",
        str(payload.get("reason") or optimized.get("reason") or "Cheapest sufficient catalog row."),
        "",
        f"Expected effect: {expected_effect(payload)}",
        f"Quality/usage deltas: {payload.get('quality_label') or 'HEURISTIC'} — not an invoice.",
    ]
    if payload.get("estimated_quality_pct_of_current") is not None:
        lines.append(f"Heuristic quality vs current: {payload['estimated_quality_pct_of_current']}%  (HEURISTIC)")
    if payload.get("estimated_usage_delta_pct") is not None:
        lines.append(f"Heuristic usage delta: {payload['estimated_usage_delta_pct']}%  (HEURISTIC)")
    lines.extend(
        [
            f"Recommendation: {payload.get('recommendation')}",
            "",
            "[ENTER] use optimized route   [N] keep current   [W] why",
        ]
    )
    return "\n".join(lines)


def usage_optimize(limit: int = 400) -> dict[str, Any]:
    from aihq.usage_engine import usage_efficiency
    from aihq.waste import efficiency_report

    usage = usage_efficiency(limit)
    report = efficiency_report(limit)
    events = int(usage.get("events") or 0)
    if not events:
        return {
            "kind": "usage",
            "events": 0,
            "note": "No recorded usage yet. Efficiency coaching needs economy log rows.",
            "confidence": "unknown",
        }
    flags = usage.get("waste_flag_counts") or {}
    paid_simple = int(usage.get("paid_on_simple") or 0)
    retries = int(usage.get("avoidable_retries") or 0)
    cheap_rate = float(usage.get("cheap_path_rate") or 0)
    waste: list[dict[str, Any]] = []
    if paid_simple:
        waste.append(
            {
                "label": "premium/paid usage on simple tasks",
                "count": paid_simple,
                "share_pct": round(100 * paid_simple / events, 1),
                "basis": "recorded paid_calls on complexity=simple",
            }
        )
    if retries:
        waste.append(
            {
                "label": "repeated retries",
                "count": retries,
                "share_pct": round(100 * retries / events, 1),
                "basis": "recorded retry attribution",
            }
        )
    for name, count in list(flags.items())[:6]:
        waste.append(
            {
                "label": str(name),
                "count": count,
                "share_pct": round(100 * int(count) / events, 1),
                "basis": "recorded waste_flags",
            }
        )
    rec = report.get("recommendation") or "Keep recording outcomes."
    if paid_simple:
        rec = "Prefer cheap-first auto-escalation for routine implementation."
    improvement = report.get("potential_saving_pct")
    confidence = "medium" if events >= 12 else "low"
    return {
        "kind": "usage",
        "events": events,
        "efficiency_score": usage.get("efficiency_score"),
        "cheap_path_rate": cheap_rate,
        "waste": waste,
        "recommendation": rec,
        "estimated_efficiency_improvement_pct": improvement,
        "confidence": confidence,
        "measured_cost_eur": usage.get("measured_cost_eur"),
        "estimated_cost_eur": usage.get("estimated_cost_eur"),
        "note": usage.get("note"),
        "quality_label": "heuristic unless a path is measured local/offline",
    }


def format_usage_optimize(payload: dict[str, Any] | None = None) -> str:
    data = payload or usage_optimize()
    if not data.get("events"):
        return "AI HQ OPTIMIZATION\n" + str(data.get("note") or "No recorded usage yet.")
    lines = [
        "AI HQ OPTIMIZATION",
        f"You used {data.get('events')} recorded tasks.",
        f"Efficiency {data.get('efficiency_score')}/100  ({data.get('quality_label')})",
        "",
        "Potential waste detected:",
    ]
    waste = data.get("waste") or []
    if waste:
        for item in waste[:8]:
            lines.append(f"{item.get('share_pct')}% {item.get('label')}  ({item.get('basis')})")
    else:
        lines.append("None recorded.")
    lines.extend(
        [
            "",
            f"Top recommendation: {data.get('recommendation')}",
        ]
    )
    if data.get("estimated_efficiency_improvement_pct") is not None:
        lines.append(f"Estimated efficiency improvement: ~{data.get('estimated_efficiency_improvement_pct')}%  ({data.get('confidence')} confidence)")
    else:
        lines.append("Estimated efficiency improvement: unknown (not enough priced alternatives)")
    lines.append(f"Confidence: {data.get('confidence')}")
    lines.append("EUR totals stay MEASURED or ESTIMATED. No invented savings.")
    if data.get("note"):
        lines.append(str(data["note"]))
    return "\n".join(lines)


def agent_count_policy(task: TaskClass, complexity: Complexity, user_text: str) -> dict[str, Any]:
    lower = user_text.lower()
    if complexity != Complexity.COMPLEX:
        return {"agents": 1, "reason": "Single agent is the default; parallel work is not justified."}
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH} and "compare" in lower:
        return {"agents": 2, "reason": "Independent source extraction can run in parallel; synthesis stays serial."}
    if "parallel" in lower or "two independent" in lower:
        return {"agents": 2, "reason": "Task structure names independent workstreams."}
    return {"agents": 1, "reason": "No evidence that extra agents reduce total work."}


def value_of_information(*, confidence: float, quality: str) -> dict[str, Any]:
    if confidence >= 0.88 and quality != "critical":
        return {"another_call": False, "reason": "Further inference is unlikely to materially change the answer."}
    return {"another_call": True, "reason": "Confidence is below the stop threshold for this quality target."}


__all__ = [
    "agent_count_policy",
    "cheapest_sufficient",
    "compare_routes",
    "expected_effect",
    "format_optimize",
    "format_usage_optimize",
    "usage_optimize",
    "value_of_information",
]
