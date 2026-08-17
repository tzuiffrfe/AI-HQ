"""Pre-execution waste alerts from recorded outcomes. No invented EUR."""

from __future__ import annotations

from collections import Counter
from typing import Any

from aihq.accountant import billing_class
from aihq.learning import summarize_outcomes
from aihq.types import TaskClass
from aihq.usage_engine import usage_efficiency


def pre_execution_alert(task: TaskClass, provider: str, model: str, cost: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if billing_class(provider) == "local":
        return None
    learned = summarize_outcomes()
    by_task = learned.get("by_task") or {}
    samples = (by_task.get(task.value) or {}) if isinstance(by_task.get(task.value), dict) else {}
    # summarize_outcomes stores lists of scores, not dicts — handle both
    if isinstance(by_task.get(task.value), list):
        return None
    multipliers = learned.get("multipliers") or {}
    offline = float(multipliers.get("offline") or 1.0)
    current = float(multipliers.get(provider) or 1.0)
    if current > 0 and offline >= current and learned.get("samples", 0) >= 8:
        saving = None
        if cost and cost.get("estimated_eur") is not None and cost.get("basis") == "ESTIMATED":
            saving = cost.get("estimated_eur")
        return {
            "warning": f"You are about to use {model} for a {task.value} task that historically succeeds on a cheaper route.",
            "suggested": "hq-offline or measured local",
            "potential_saving_eur": saving,
            "basis": "learned provider multipliers; EUR only if catalog ESTIMATED",
            "samples": learned.get("samples"),
        }
    return None


def format_alert(alert: dict[str, Any] | None) -> str:
    if not alert:
        return ""
    lines = ["⚠ " + str(alert.get("warning"))]
    lines.append(f"Suggested: {alert.get('suggested')}")
    if alert.get("potential_saving_eur") is not None:
        lines.append(f"Potential saving: ~€{alert.get('potential_saving_eur')} (catalog estimate, not an invoice)")
    return "\n".join(lines)


def efficiency_report(limit: int = 400) -> dict[str, Any]:
    usage = usage_efficiency(limit)
    if not usage.get("events"):
        return {"events": 0, "note": "No recorded usage yet. Efficiency reports need economy log rows."}
    flags = usage.get("waste_flag_counts") or {}
    main = None
    if flags:
        main = Counter(flags).most_common(1)[0][0]
    cheap_rate = float(usage.get("cheap_path_rate") or 0)
    avoidable_pct = None if usage.get("events") == 0 else round(max(0.0, (1 - cheap_rate) * 100 * min(1.0, (usage.get("paid_on_simple") or 0) / max(usage["events"], 1))), 1)
    return {
        "events": usage.get("events"),
        "efficiency_score": usage.get("efficiency_score"),
        "main_waste_source": main,
        "paid_on_simple": usage.get("paid_on_simple"),
        "potential_saving_pct": avoidable_pct,
        "recommendation": "Prefer cache, deterministic tools, and cheap-first escalation." if main else "Keep recording outcomes.",
        "basis": usage.get("efficiency_score_basis"),
        "note": usage.get("note"),
    }


def format_efficiency_report(payload: dict[str, Any] | None = None) -> str:
    payload = payload or efficiency_report()
    if not payload.get("events"):
        return "EFFICIENCY REPORT\n" + str(payload.get("note") or "unmeasured")
    lines = [
        "EFFICIENCY REPORT",
        f"Recorded events: {payload.get('events')}",
        f"Efficiency score: {payload.get('efficiency_score')}/100",
        f"Main waste source: {payload.get('main_waste_source') or 'none recorded'}",
    ]
    if payload.get("potential_saving_pct") is not None:
        lines.append(f"Potential saving (heuristic): {payload.get('potential_saving_pct')}%")
    lines.append(f"Recommendation: {payload.get('recommendation')}")
    lines.append(str(payload.get("basis") or ""))
    return "\n".join(lines)
