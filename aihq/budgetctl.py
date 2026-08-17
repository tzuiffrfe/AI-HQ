"""Spend ceilings. Null budgets mean unlimited."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from aihq.economy import policy
from aihq.paths import ECONOMY_LOG


def _parse_ts(raw: Any) -> datetime | None:
    from aihq.cost_report import parse_event_ts

    return parse_event_ts(raw)


def spend_windows(limit: int = 2000) -> dict[str, float]:
    now = datetime.now(timezone.utc)
    day = now - timedelta(days=1)
    week = now - timedelta(days=7)
    month = now - timedelta(days=30)
    totals = {"day": 0.0, "week": 0.0, "month": 0.0, "events": 0.0}
    if not ECONOMY_LOG.exists():
        return totals
    for line in ECONOMY_LOG.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            import json

            row = json.loads(line)
        except Exception:  # noqa: BLE001
            continue
        basis = str(row.get("cost_basis") or "")
        if basis not in {"MEASURED", "ESTIMATED"}:
            continue
        amount = row.get("actual_cost_eur")
        if amount in (None, ""):
            amount = row.get("measured_cost_eur") if basis == "MEASURED" else row.get("estimated_cost_eur")
        try:
            value = float(amount or 0)
        except (TypeError, ValueError):
            continue
        stamp = _parse_ts(row.get("ts") or row.get("at") or row.get("time"))
        if stamp is None:
            continue
        totals["events"] += 1
        if stamp >= month:
            totals["month"] += value
        if stamp >= week:
            totals["week"] += value
        if stamp >= day:
            totals["day"] += value
    return totals


def budget_pressure(*, complexity: str | None = None) -> dict[str, Any]:
    limits = (policy().get("budgets") or {}) if policy() else {}
    spend = spend_windows()
    actions: list[str] = []
    paid_ok = True
    local_only = False
    remaining_ratio = 1.0
    hard = complexity in {"complex"}
    for key, window in (("daily_eur", "day"), ("weekly_eur", "week"), ("monthly_eur", "month")):
        cap = limits.get(key)
        if cap in (None, "", 0, "null"):
            continue
        try:
            cap_n = float(cap)
        except (TypeError, ValueError):
            continue
        if cap_n <= 0:
            continue
        used = spend.get(window, 0.0)
        ratio = used / cap_n
        if ratio >= 1.0:
            paid_ok = False
            local_only = True
            actions.append(f"{key} exhausted ({used:.4f}/{cap_n:.4f}) → local only")
            remaining_ratio = min(remaining_ratio, 0.0)
        elif ratio >= 0.8:
            remaining_ratio = min(remaining_ratio, 1.0 - ratio)
            if hard:
                actions.append(f"{key} at {ratio:.0%} → simple/medium stay local; complex may still escalate")
            else:
                paid_ok = False
                actions.append(f"{key} at {ratio:.0%} → paid blocked")
        else:
            remaining_ratio = min(remaining_ratio, 1.0 - ratio)
    return {
        "spend": spend,
        "limits": limits,
        "paid_ok": paid_ok,
        "local_only": local_only,
        "remaining_ratio": remaining_ratio,
        "actions": actions,
        "complexity": complexity,
    }
