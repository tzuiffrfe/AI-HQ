"""Model Control Center payload. No secrets."""

from __future__ import annotations

from typing import Any

from aihq.budgetctl import budget_pressure
from aihq.economy import load_mode, summarize_economy
from aihq.local_lab import load_candidates, training_status
from aihq.paths import AGENTS_PATH, ROUTING_PROFILES_PATH, TOOLS_CATALOG_PATH
from aihq.telemetry import summarize
from aihq.yamlutil import load_yaml_file


def routing_matrix() -> list[dict[str, str]]:
    return [
        {"category": "trivial / arithmetic / transform", "preferred": "no model (deterministic, cache, reuse)", "fallback": "hq-offline"},
        {"category": "simple chat / classify / summarize", "preferred": "hq-offline or measured local (Glimmer/Qwen if promoted)", "fallback": "hq-offline"},
        {"category": "lightweight coding", "preferred": "measured local coding model via Unsloth/Ollama/llama.cpp", "fallback": "hq-offline; Codex only if QUALITY + paid allowed"},
        {"category": "difficult coding / architecture", "preferred": "Codex Terra Medium when paid/quality modes allow", "fallback": "Codex Sol Medium, then offline"},
        {"category": "agent loops / background", "preferred": "cheap local (Glimmer or Qwen after measurement)", "fallback": "hq-offline; never silent paid spillover"},
        {"category": "vision", "preferred": "vision-capable local Qwen/Glimmer if measured and loaded", "fallback": "reject vision locally; do not fake pixels"},
        {"category": "private / local / cheap / fast modes", "preferred": "local backends only", "fallback": "hq-offline"},
        {"category": "BEST mode", "preferred": "highest quality per second among policy-allowed engines", "fallback": "hq-offline; paid only if spillover is on"},
        {"category": "Qwen 3.8 cloud", "preferred": "manual or QUALITY after auth; not SMART default", "fallback": "local Qwen if promoted, else offline"},
    ]


def control_center(snapshot: dict[str, Any]) -> dict[str, Any]:
    from aihq.local_lab import concurrency_limit, lab_snapshot, thermal_state
    from aihq.optimize import task_winners

    profiles = load_yaml_file(ROUTING_PROFILES_PATH) if ROUTING_PROFILES_PATH.exists() else {}
    agents = load_yaml_file(AGENTS_PATH) if AGENTS_PATH.exists() else {}
    tools = load_yaml_file(TOOLS_CATALOG_PATH) if TOOLS_CATALOG_PATH.exists() else {}
    candidates = load_candidates()
    lab = lab_snapshot()
    payload = {
        "version": "5.0",
        "operating_mode": snapshot.get("operating_mode") or load_mode().value,
        "active_router": "SMART overlay + BEST evidence overlay",
        "providers": snapshot.get("providers") or {},
        "models": (snapshot.get("capabilities") or {}).get("models") if isinstance(snapshot.get("capabilities"), dict) else None,
        "health": snapshot.get("providers") or {},
        "costs": summarize_economy(),
        "budget": budget_pressure(),
        "latency": {key: (val.get("latency_ms") if isinstance(val, dict) else None) for key, val in (snapshot.get("providers") or {}).items()},
        "routing_profiles": list((profiles.get("profiles") or {}).keys()),
        "routing_matrix": routing_matrix(),
        "local_backends": [row.get("id") for row in (candidates.get("runtimes") or [])],
        "local_candidates": [row.get("id") for row in (candidates.get("candidates") or [])],
        "local_lab": {
            "runtimes": lab.get("runtimes"),
            "warming": lab.get("warming"),
            "concurrency_limit": concurrency_limit(),
            "thermal": thermal_state(),
        },
        "winners": task_winners(),
        "training": training_status(),
        "active_agents": list((agents.get("agents") or {}).keys()),
        "tools": [row.get("name") for row in (tools.get("tools") or [])],
        "telemetry": summarize(),
        "cache": snapshot.get("cache"),
        "latest_failures": (snapshot.get("latest_trace") or {}).get("rejected_routes"),
        "latest_route": {
            "task": (snapshot.get("latest_trace") or {}).get("task_class"),
            "model": (snapshot.get("latest_trace") or {}).get("model"),
            "provider": (snapshot.get("latest_trace") or {}).get("provider"),
            "why": (snapshot.get("latest_trace") or {}).get("gate_reason"),
            "cost": (snapshot.get("latest_trace") or {}).get("actual_cost_eur"),
            "basis": (snapshot.get("latest_trace") or {}).get("cost_basis"),
            "explanation": (snapshot.get("latest_trace") or {}).get("explanation"),
        },
    }
    return payload
