"""Usage efficiency from recorded economy/traces. Never invent EUR."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from aihq.efficiency import load_economy_scorecard
from aihq.paths import ECONOMY_LOG, OUTCOMES_PATH, TRACE_DIR


def _load_jsonl(path, limit: int = 400) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines()[-limit:]:
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def usage_efficiency(limit: int = 400) -> dict[str, Any]:
    rows = _load_jsonl(ECONOMY_LOG, limit)
    outcomes = _load_jsonl(OUTCOMES_PATH, limit)
    if not rows:
        return {
            "events": 0,
            "note": "No economy log yet. Efficiency scores are derived from recorded events only.",
        }
    cheap = sum(1 for row in rows if row.get("path") in {"deterministic", "cache", "transform"})
    paid = sum(int(row.get("paid_calls") or 0) for row in rows)
    retries = sum(1 for row in rows if "retry" in str(row.get("error_attribution") or "").lower())
    waste = []
    for row in rows:
        waste.extend(list((row.get("waste_flags") or row.get("efficiency", {}).get("waste_flags") or [])))
    paid_simple = sum(
        1
        for row in rows
        if int(row.get("paid_calls") or 0) > 0 and str(row.get("complexity") or "").lower() == "simple"
    )
    measured = [float(row.get("measured_cost_eur") or 0) for row in rows if row.get("cost_basis") == "MEASURED"]
    estimated = [float(row.get("estimated_cost_eur") or row.get("actual_cost_eur") or 0) for row in rows if row.get("cost_basis") == "ESTIMATED"]
    good_routes = 0
    route_n = 0
    for row in outcomes:
        success = row.get("success")
        result = str(row.get("result") or "")
        if success is True or result in {"ok", "success"}:
            route_n += 1
            good_routes += 1
        elif success is False or result in {"fail", "failed", "error"}:
            route_n += 1
    cheap_rate = cheap / len(rows)
    waste_penalty = min(0.4, 0.05 * len(waste) + 0.1 * paid_simple)
    score = max(0, min(100, round((0.55 + 0.45 * cheap_rate - waste_penalty) * 100)))
    return {
        "events": len(rows),
        "efficiency_score": score,
        "efficiency_score_basis": "derived from cheap-path rate and recorded waste flags; not a vendor benchmark",
        "cheap_path_rate": round(cheap_rate, 4),
        "paid_calls": paid,
        "avoidable_retries": retries,
        "paid_on_simple": paid_simple,
        "waste_flag_counts": dict(Counter(waste)),
        "good_routing_decisions_pct": round(100 * good_routes / route_n, 1) if route_n else None,
        "good_routing_basis": "routing-outcomes.jsonl success flags when present",
        "measured_cost_eur": round(sum(measured), 6) if measured else 0.0,
        "estimated_cost_eur": round(sum(estimated), 6) if estimated else 0.0,
        "premium_model_waste_eur": None,
        "potential_monthly_saving_eur": None,
        "note": "EUR totals are MEASURED or clearly ESTIMATED. Premium waste and monthly saving stay blank unless both the actual route and a priced premium alternative were recorded.",
        "scorecard": load_economy_scorecard(limit),
        "latest_trace": (TRACE_DIR / "latest.json").exists(),
    }


def format_usage(payload: dict[str, Any] | None = None) -> str:
    data = payload or usage_efficiency()
    if not data.get("events"):
        return "USAGE EFFICIENCY\nNo recorded events yet."
    lines = [
        "USAGE EFFICIENCY",
        f"Efficiency {data.get('efficiency_score')}/100 ({data.get('efficiency_score_basis')})",
        f"Cheap-path rate {data.get('cheap_path_rate')}",
        f"Paid calls {data.get('paid_calls')}",
        f"Paid-on-simple {data.get('paid_on_simple')}",
        f"Avoidable retries {data.get('avoidable_retries')} (from recorded attribution text)",
        f"MEASURED EUR {data.get('measured_cost_eur')}",
        f"ESTIMATED EUR {data.get('estimated_cost_eur')}",
    ]
    pct = data.get("good_routing_decisions_pct")
    if pct is not None:
        lines.append(f"Good routing decisions {pct}% ({data.get('good_routing_basis')})")
    else:
        lines.append("Good routing decisions: not enough outcome labels")
    lines.append(str(data.get("note") or ""))
    return "\n".join(lines)
