"""CLI for model discovery, benchmark, compare, winners."""

from __future__ import annotations

import json
from typing import Any


def run_models(action: str, model: str | None = None, *, live: bool = False) -> dict[str, Any]:
    from aihq.model_discovery import benchmark_matrix, compare_models, compute_winners, discover_candidates

    if action == "discover":
        return discover_candidates(hf_probe=True)
    if action == "benchmark":
        return benchmark_matrix(live=live)
    if action == "compare":
        if not model or "," not in model:
            return {"error": "usage: models compare <left>,<right>"}
        left, right = [p.strip() for p in model.split(",", 1)]
        return compare_models(left, right)
    if action == "winners":
        return compute_winners()
    return {"error": f"unknown models action {action}"}


def dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, default=str, ensure_ascii=False)
