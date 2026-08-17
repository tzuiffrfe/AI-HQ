"""Local Intelligence Lab CLI. Discovery and promotion stay evidence-based."""

from __future__ import annotations

import json
from typing import Any


def run_lab(action: str, model: str | None = None, reason: str = "", *, quick: bool = False) -> dict[str, Any]:
    from aihq.local_lab import (
        compare_lab,
        demote_model,
        discover_runtimes,
        lab_snapshot,
        profile_hardware,
        promote_if_ready,
        run_live_if_loaded,
        set_lifecycle,
    )
    from aihq.optimize import compare_candidates, task_winners

    if action == "discover":
        from aihq.local_setup import discover_fit_plan, unsloth_status

        hw = profile_hardware()
        return {
            "hardware": {
                "cpu": hw.cpu_name,
                "cores": hw.cores,
                "threads": hw.threads,
                "ram_gb": round((hw.ram_bytes or 0) / 1024**3, 2) if hw.ram_bytes else None,
                "free_ram_gb": round((hw.ram_available_bytes or 0) / 1024**3, 2) if hw.ram_available_bytes else None,
                "gpus": hw.gpus,
                "acceleration": hw.acceleration,
            },
            "runtimes": discover_runtimes(),
            "unsloth": unsloth_status(),
            "fit": discover_fit_plan(hw),
            "snapshot": lab_snapshot(),
        }
    if action == "setup":
        from aihq.local_setup import setup_local

        return setup_local()
    if action == "benchmark":
        return run_live_if_loaded("local")
    if action == "compare":
        if model and "," in model:
            left, right = [part.strip() for part in model.split(",", 1)]
            return compare_candidates(left, right)
        return compare_lab()
    if action == "winners":
        return {"winners": task_winners()}
    if action == "promote":
        if not model:
            return {"error": "model id required"}
        return promote_if_ready(model, reason or "explicit lab promote")
    if action == "demote":
        if not model:
            return {"error": "model id required"}
        return demote_model(model, reason or "explicit lab demote")
    if action == "trusted":
        if not model:
            return {"error": "model id required"}
        try:
            return set_lifecycle(model, "TRUSTED", reason or "repeated measured wins")
        except ValueError as exc:
            return {"error": str(exc)}
    if action == "optimize":
        from aihq.local_optimizer import run_full_optimization

        return run_full_optimization(quick=quick)
    return {"error": f"unknown lab action {action}"}


def dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, default=str, ensure_ascii=False)
