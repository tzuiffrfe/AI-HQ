"""Controlled route experiments. Plan-only unless the caller already executes."""

from __future__ import annotations

from typing import Any

from aihq.plan import plan_task
from aihq.types import OperatingMode


def compare_modes(text: str) -> dict[str, Any]:
    """Same prompt, same planner, four modes. No model call."""
    modes = (
        ("local", OperatingMode.LOCAL),
        ("cheap", OperatingMode.CHEAP),
        ("balanced", OperatingMode.SMART),
        ("premium", OperatingMode.QUALITY),
    )
    rows: list[dict[str, Any]] = []
    for name, mode in modes:
        plan = plan_task(text, operating_mode=mode)
        cost = plan.cost
        ctx = plan.context or {}
        det = plan.route.get("model") == "hq-offline" or plan.route.get("provider") == "offline"
        rows.append(
            {
                "mode": name,
                "provider": plan.route.get("provider"),
                "model": plan.route.get("model"),
                "skills": list(plan.skills[:6]),
                "task_class": (plan.spec or {}).get("task_class"),
                "cost_basis": cost.get("basis") or "UNKNOWN",
                "estimated_eur": cost.get("estimated_eur"),
                "deterministic": det,
                "capability": "tool" if det else ("local-or-catalog" if name == "local" else "catalog"),
                "complexity_fit": (plan.spec or {}).get("quality") or "UNKNOWN",
                "complexity_fit_basis": "HEURISTIC",
                "context_budget": ctx.get("budget"),
                "risk": "low" if det else ("higher-spend" if name == "premium" else "sufficient-unknown"),
                "fallback": (plan.route or {}).get("alternative", {}).get("model") or "hq-offline",
                "quality_number": None,
            }
        )
    winner = _winner(rows)
    return {
        "prompt": text,
        "executed": False,
        "routes": rows,
        "winner": winner,
        "note": "Plan comparison only. Heuristic quality numbers are omitted — they are not factual scores.",
    }


def _winner(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if any(row.get("deterministic") for row in rows):
        det = next(row for row in rows if row.get("deterministic"))
        return {"mode": det["mode"], "model": det["model"], "basis": "deterministic_path", "label": "measured_path"}
    priced = [row for row in rows if row.get("estimated_eur") is not None and row.get("cost_basis") == "ESTIMATED"]
    if priced:
        cheap = min(priced, key=lambda row: float(row["estimated_eur"]))
        return {"mode": cheap["mode"], "model": cheap["model"], "basis": "catalog_estimate", "label": "heuristic"}
    balanced = next((row for row in rows if row.get("mode") == "balanced"), rows[-1] if rows else {})
    return {"mode": "balanced", "model": balanced.get("model"), "basis": "unknown_pricing", "label": "heuristic"}


def format_experiment(payload: dict[str, Any]) -> str:
    lines = [
        "COMPARE ROUTES  (plan only — nothing executed)",
        f"Prompt: {payload.get('prompt')}",
        "",
        f"{'ROUTE':<10} {'MODEL':<22} {'FIT':<10} {'COST':<14} RISK",
    ]
    for row in payload.get("routes") or []:
        eur = row.get("estimated_eur")
        money = f"€{eur}" if eur is not None else "UNKNOWN"
        lines.append(
            f"{str(row.get('mode') or '').upper():<10} {str(row.get('model') or '-'):<22} "
            f"{str(row.get('complexity_fit') or 'UNKNOWN'):<10} {money} {row.get('cost_basis')}  {row.get('risk')}"
        )
        lines.append(
            f"           capability={row.get('capability')}  context={row.get('context_budget') or 'UNKNOWN'}  "
            f"fallback={row.get('fallback')}"
        )
    winner = payload.get("winner") or {}
    lines.extend(
        [
            "",
            f"Sufficient winner: {winner.get('mode')} / {winner.get('model')}  ({winner.get('label')}, {winner.get('basis')})",
            "Quality percentages are not shown — HQ will not pretend heuristic scores are factual.",
            str(payload.get("note") or ""),
        ]
    )
    return "\n".join(lines)
