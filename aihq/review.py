"""Daily and weekly reviews from recorded logs. Honest about missing data."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from aihq.cost_report import parse_event_ts
from aihq.paths import ECONOMY_LOG, OUTCOMES_PATH
from aihq.usage_engine import usage_efficiency


def _rows(path, limit: int = 800) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    import json

    rows = []
    for line in path.read_text(encoding="utf-8").splitlines()[-limit:]:
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _in_window(row: dict[str, Any], start: datetime) -> bool:
    stamp = parse_event_ts(row.get("ts") or row.get("at") or row.get("time"))
    return stamp is not None and stamp >= start


def daily_review() -> dict[str, Any]:
    start = datetime.now(timezone.utc) - timedelta(days=1)
    return _review(start, "AI HQ DAILY REVIEW")


def weekly_review() -> dict[str, Any]:
    start = datetime.now(timezone.utc) - timedelta(days=7)
    return _review(start, "AI HQ WEEKLY REVIEW")


def _review(start: datetime, title: str) -> dict[str, Any]:
    economy = [row for row in _rows(ECONOMY_LOG) if _in_window(row, start)]
    outcomes = [row for row in _rows(OUTCOMES_PATH) if _in_window(row, start)]
    usage = usage_efficiency()
    classes = Counter(str(row.get("task") or row.get("task_class") or "unknown") for row in economy + outcomes)
    models = Counter(str(row.get("model") or "unknown") for row in economy)
    paid_simple = sum(1 for row in economy if int(row.get("paid_calls") or 0) > 0 and str(row.get("complexity") or "").lower() == "simple")
    return {
        "title": title,
        "tasks": len(economy) or len(outcomes),
        "by_class": dict(classes),
        "models": dict(models),
        "paid_on_simple": paid_simple,
        "efficiency_score": usage.get("efficiency_score") if usage.get("events") else None,
        "recommendation": "Enable cheap-first auto-escalation." if paid_simple else "Not enough waste signal to recommend a policy change.",
        "note": "Window uses timestamps on economy/outcome rows. Undated history is excluded.",
    }


def format_review(payload: dict[str, Any]) -> str:
    lines = [str(payload.get("title") or "REVIEW"), "", f"{payload.get('tasks')} recorded rows in window"]
    by_class = payload.get("by_class") or {}
    if by_class:
        lines.append("Classes: " + ", ".join(f"{k}={v}" for k, v in list(by_class.items())[:8]))
    models = payload.get("models") or {}
    if models:
        strongest = max(models.items(), key=lambda item: item[1])[0]
        lines.append("Models: " + ", ".join(f"{k}={v}" for k, v in list(models.items())[:8]))
        lines.append(f"Strongest recorded route: {strongest}")
    if payload.get("efficiency_score") is not None:
        lines.append(f"Efficiency (all-log derived): {payload.get('efficiency_score')}/100")
    paid = payload.get("paid_on_simple") or 0
    lines.append(f"Premium-on-simple rows: {paid}")
    if paid:
        lines.append("Largest inefficiency: paid reasoning on routine/simple tasks")
    lines.append(f"Recommendation: {payload.get('recommendation')}")
    lines.append(str(payload.get("note")))
    return "\n".join(lines)
