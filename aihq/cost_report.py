"""Spend explanation from the economy log. No invented EUR.

Calendar windows use the local timezone. Naive timestamps are treated as local.
Undated rows are never counted as today. Future timestamps are recorded as invalid
and excluded from today.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from aihq.economy import summarize_economy
from aihq.paths import ECONOMY_LOG
from aihq.usage_engine import _load_jsonl


def local_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now().astimezone()
    if now.tzinfo is None:
        return now.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return now.astimezone()


def parse_event_ts(raw: Any) -> datetime | None:
    if not raw:
        return None
    try:
        stamp = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return stamp.astimezone()


def _event_amount(row: dict[str, Any]) -> tuple[str, float]:
    basis = str(row.get("cost_basis") or "UNKNOWN")
    amount = row.get("actual_cost_eur")
    if amount in (None, ""):
        amount = row.get("measured_cost_eur") if basis == "MEASURED" else row.get("estimated_cost_eur")
    try:
        value = float(amount or 0)
    except (TypeError, ValueError):
        value = 0.0
    return basis, value


def costs_today(now: datetime | None = None) -> dict[str, Any]:
    now = local_now(now)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    rows = _load_jsonl(ECONOMY_LOG, 2000)
    measured = 0.0
    estimated = 0.0
    unknown = 0
    undated_measured = 0.0
    undated_estimated = 0.0
    undated_events = 0
    invalid_future = 0
    by_task: dict[str, float] = defaultdict(float)
    avoidable: list[dict[str, Any]] = []
    counted = 0
    for row in rows:
        stamp = parse_event_ts(row.get("ts") or row.get("at") or row.get("time"))
        basis, value = _event_amount(row)
        if stamp is None:
            undated_events += 1
            if basis == "MEASURED":
                undated_measured += value
            elif basis == "ESTIMATED":
                undated_estimated += value
            continue
        if stamp >= end:
            invalid_future += 1
            continue
        if stamp < start:
            continue
        counted += 1
        task = str(row.get("task_class") or row.get("task") or "miscellaneous")
        if basis == "MEASURED":
            measured += value
            by_task[task] += value
        elif basis == "ESTIMATED":
            estimated += value
            by_task[task] += value
        else:
            unknown += 1
        if int(row.get("paid_calls") or 0) > 0 and str(row.get("complexity") or "").lower() == "simple":
            avoidable.append(
                {
                    "eur": value,
                    "basis": basis,
                    "task": task,
                    "model": row.get("model"),
                    "note": "paid call on a simple task",
                }
            )
    return {
        "events": counted,
        "measured_eur": round(measured, 6),
        "estimated_eur": round(estimated, 6),
        "unknown_events": unknown,
        "undated_events": undated_events,
        "undated_measured_eur": round(undated_measured, 6),
        "undated_estimated_eur": round(undated_estimated, 6),
        "invalid_future_events": invalid_future,
        "timezone": now.tzname() or str(now.tzinfo or timezone.utc),
        "day_start": start.isoformat(timespec="seconds"),
        "by_task": dict(sorted(by_task.items(), key=lambda item: item[1], reverse=True)),
        "largest_avoidable": max(avoidable, key=lambda item: item["eur"], default=None),
        "all": summarize_economy(),
        "note": (
            "Today is the local calendar day. MEASURED is local/cache/deterministic or a provider cost field. "
            "ESTIMATED uses catalog rates. UNKNOWN (typical Codex quota) is excluded from EUR totals. "
            "Undated historical rows are listed separately and are never treated as today."
        ),
    }


def format_costs(payload: dict[str, Any] | None = None) -> str:
    data = payload or costs_today()
    all_rows = _load_jsonl(ECONOMY_LOG, 2000)
    buckets = {"deterministic": 0, "local": 0, "cheap": 0, "balanced": 0, "premium": 0, "unknown": 0}
    for row in all_rows:
        path = str(row.get("path") or "").lower()
        provider = str(row.get("provider") or "").lower()
        model = str(row.get("model") or "").lower()
        if path in {"deterministic", "cache", "transform"}:
            buckets["deterministic"] += 1
        elif provider in {"offline", "local", "local-ollama"} or path == "offline":
            buckets["local"] += 1
        elif "premium" in model or "opus" in model or "sol" in model or "gpt-5" in model:
            buckets["premium"] += 1
        elif str(row.get("budget") or row.get("mode") or "").lower() in {"cheap", "free"}:
            buckets["cheap"] += 1
        elif str(row.get("budget") or row.get("mode") or "").lower() in {"balanced", "smart", ""}:
            if int(row.get("paid_calls") or 0) > 0:
                buckets["balanced"] += 1
            else:
                buckets["unknown"] += 1
        else:
            buckets["unknown"] += 1
    lines = [
        "WHERE DID MY AI EFFORT GO?",
        "",
        "COSTS TODAY  (local calendar day)",
        f"MEASURED €{data.get('measured_eur')}  ESTIMATED €{data.get('estimated_eur')}  unknown events {data.get('unknown_events')}",
        f"€{data.get('measured_eur')} measured today",
        f"events {data.get('events')}  timezone {data.get('timezone')}",
        "",
        "RECORDED ROUTES (all logged events, not euros)",
        f"  deterministic     {buckets['deterministic'] if all_rows else '—'}",
        f"  local             {buckets['local'] if all_rows else '—'}",
        f"  cheap             {buckets['cheap'] if all_rows else '—'}",
        f"  balanced          {buckets['balanced'] if all_rows else '—'}",
        f"  premium           {buckets['premium'] if all_rows else '—'}",
        f"  unknown           {buckets['unknown'] if all_rows else '—'}",
        "",
    ]
    if not all_rows:
        lines.append("No economy log yet. Buckets stay — instead of fake zeros.")
        lines.append("")
    undated_total = float(data.get("undated_measured_eur") or 0) + float(data.get("undated_estimated_eur") or 0)
    if data.get("undated_events"):
        lines.append(
            f"+ €{undated_total:.2f} undated historical usage "
            f"({data.get('undated_events')} rows; MEASURED €{data.get('undated_measured_eur')} / ESTIMATED €{data.get('undated_estimated_eur')})"
        )
        lines.append("")
    if data.get("invalid_future_events"):
        lines.append(f"Ignored {data.get('invalid_future_events')} future-dated rows.")
        lines.append("")
    by_task = data.get("by_task") or {}
    if by_task:
        lines.append("By task (MEASURED + ESTIMATED only):")
        for task, amount in by_task.items():
            lines.append(f"  €{amount:.4f}  {task}")
    else:
        lines.append("No dated spend rows for today.")
    avoid = data.get("largest_avoidable")
    if avoid and avoid.get("basis") in {"MEASURED", "ESTIMATED"} and avoid.get("eur"):
        lines.extend(
            [
                "",
                "Largest avoidable usage (heuristic: paid on simple):",
                f"  estimated €{avoid.get('eur')} {avoid.get('task')} {avoid.get('model')} basis={avoid.get('basis')}",
            ]
        )
    lines.extend(["", str(data.get("note") or "")])
    return "\n".join(lines)
