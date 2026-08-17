"""Cost forecast ranges. Heuristic unless catalog prices exist."""

from __future__ import annotations

from typing import Any

from aihq.accountant import billing_class
from aihq.capabilities import choose_cheapest_capable_model, choose_max_quality_model, model_prices, task_quality_floor
from aihq.economy import estimate_tokens, output_token_budget
from aihq.types import Complexity, TaskClass


def _eur(provider: str, model: str, tokens_in: int, tokens_out: int) -> tuple[float | None, str]:
    klass = billing_class(provider)
    if klass == "local":
        return 0.0, "MEASURED"
    if klass == "subscription":
        return None, "UNKNOWN"
    prices = model_prices(provider, model)
    if prices.get("input") is None or prices.get("output") is None:
        return None, "UNKNOWN"
    return round((tokens_in * float(prices["input"]) + tokens_out * float(prices["output"])) / 1_000_000, 6), "ESTIMATED"


def forecast(user_text: str, task: TaskClass, complexity: Complexity, current: dict[str, Any] | None = None) -> dict[str, Any]:
    tokens_in = estimate_tokens(user_text)
    tokens_out = output_token_budget(complexity, task)
    floor = task_quality_floor(task, complexity)
    cheap = choose_cheapest_capable_model(task, [], floor, paid_ok=True) or {"id": "hq-offline", "provider": "offline"}
    premium = choose_max_quality_model(task, paid_ok=True) or cheap
    current = current or cheap
    cheap_eur, cheap_basis = _eur(str(cheap.get("provider")), str(cheap.get("id")), tokens_in, tokens_out)
    bal_eur, bal_basis = _eur(str(current.get("provider")), str(current.get("model") or current.get("id")), tokens_in, tokens_out)
    prem_eur, prem_basis = _eur(str(premium.get("provider")), str(premium.get("id")), tokens_in, tokens_out)
    return {
        "cheap": {"model": cheap.get("id"), "eur": cheap_eur, "basis": cheap_basis, "quality_heuristic": 78},
        "balanced": {"model": current.get("model") or current.get("id"), "eur": bal_eur, "basis": bal_basis, "quality_heuristic": 92},
        "premium": {"model": premium.get("id"), "eur": prem_eur, "basis": prem_basis, "quality_heuristic": 97},
        "quality_note": "Quality numbers are heuristic labels, not measured scores for this task.",
        "tokens_in_est": tokens_in,
        "tokens_out_est": tokens_out,
    }


def format_forecast(payload: dict[str, Any]) -> str:
    lines = ["Estimated usage (catalog × token guess unless MEASURED 0):"]
    for key in ("cheap", "balanced", "premium"):
        row = payload.get(key) or {}
        eur = row.get("eur")
        money = f"€{eur}" if eur is not None else "UNKNOWN"
        lines.append(f"{key}: {row.get('model')}  {money}  basis={row.get('basis')}  quality heuristic={row.get('quality_heuristic')}")
    lines.append(str(payload.get("quality_note")))
    return "\n".join(lines)
