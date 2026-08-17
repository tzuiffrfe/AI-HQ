"""Efficiency measurement — useful work per token, call, and context unit."""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from typing import Any

from aihq.types import Complexity, TaskClass


CHEAP_TASKS = {
    TaskClass.CASUAL,
    TaskClass.CONVERSATION,
    TaskClass.CLASSIFICATION,
    TaskClass.EXTRACTION,
    TaskClass.TRANSLATION,
    TaskClass.SUMMARIZATION,
    TaskClass.TRIVIAL,
    TaskClass.CALCULATION,
    TaskClass.LOOKUP,
    TaskClass.TRANSFORMATION,
    TaskClass.EXPLANATION,
    TaskClass.LOCAL_OFFLINE,
}
EXPENSIVE_TASKS = {
    TaskClass.ARCHITECTURE,
    TaskClass.DEBUGGING,
    TaskClass.AGENTIC_EXECUTION,
    TaskClass.DEEP_RESEARCH,
    TaskClass.SECURITY,
    TaskClass.HARDWARE,
    TaskClass.ELECTRONICS,
    TaskClass.ROBOTICS,
}


def estimate_task_tier(task: TaskClass, complexity: Complexity, user_text: str) -> str:
    """cheap | standard | expensive — routing budget hint, not a quality ceiling."""
    if complexity == Complexity.SIMPLE and task in CHEAP_TASKS:
        return "cheap"
    if task in EXPENSIVE_TASKS and complexity == Complexity.COMPLEX:
        return "expensive"
    if task in EXPENSIVE_TASKS or complexity == Complexity.COMPLEX:
        lower = user_text.lower()
        if len(user_text) > 500 or any(
            token in lower for token in ("root cause", "architecture", "multi-system", "integration", "monolith", "debug")
        ):
            return "expensive"
        return "standard"
    if complexity == Complexity.MEDIUM:
        return "standard"
    return "cheap"


def routing_waste_flags(trace: Any) -> list[str]:
    flags: list[str] = []
    path = str(getattr(trace, "inference_path", "") or "")
    explanation = getattr(trace, "explanation", None) or {}
    if path != "model" and not explanation.get("routing_skipped"):
        flags.append("routing_before_gate_resolution")
    if path == "model" and int(getattr(trace, "model_calls", 0) or 0) == 0:
        flags.append("model_path_without_calls")
    if int(getattr(trace, "prompt_tokens_est", 0) or 0) > 2500 and path in {"deterministic", "cache", "transform"}:
        flags.append("oversized_prompt_on_cheap_path")
    tools = list(getattr(trace, "tools_used", []) or [])
    if tools and path != "model":
        flags.append("tools_recorded_without_model_path")
    if path == "model" and int(getattr(trace, "paid_calls", 0) or 0) > 0 and str(getattr(trace, "complexity", "")) == "SIMPLE":
        flags.append("paid_on_simple_task")
    return flags


def scorecard_from_trace(trace: Any) -> dict[str, Any]:
    quality = getattr(trace, "quality", {}) or {}
    if is_dataclass(quality):
        quality = asdict(quality)
    weighted = 0.0
    if isinstance(quality, dict):
        vals = [float(quality.get(k) or 0) for k in ("correctness", "naturalness", "relevance")]
        if vals:
            weighted = sum(vals) / len(vals)
    tokens_in = int(getattr(trace, "tokens_in", 0) or 0)
    tokens_out = int(getattr(trace, "tokens_out", 0) or 0)
    model_calls = int(getattr(trace, "model_calls", 0) or 0)
    paid_calls = int(getattr(trace, "paid_calls", 0) or 0)
    latency = float((getattr(trace, "stage_ms", {}) or {}).get("total", 0) or 0)
    actual_cost = float(getattr(trace, "actual_cost_eur", 0) or 0)
    useful_tokens = max(tokens_out, 1)
    quality_per_token = round(weighted / max(tokens_in + tokens_out, 1), 6)
    quality_per_call = round(weighted / max(model_calls, 1), 4)
    return {
        "inference_path": getattr(trace, "inference_path", ""),
        "model_calls": model_calls,
        "paid_calls": paid_calls,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "prompt_tokens_est": int(getattr(trace, "prompt_tokens_est", 0) or 0),
        "latency_ms": latency,
        "actual_cost_eur": actual_cost,
        "quality_weighted": round(weighted, 4),
        "quality_per_token": quality_per_token,
        "quality_per_call": quality_per_call,
        "cache_hit": getattr(trace, "cache_hit", None),
        "routing_skipped": bool((getattr(trace, "explanation", {}) or {}).get("routing_skipped")),
        "waste_flags": routing_waste_flags(trace),
    }


def aggregate_scorecards(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"count": 0}
    count = len(rows)
    model_calls = sum(int(row.get("model_calls") or 0) for row in rows)
    paid_calls = sum(int(row.get("paid_calls") or 0) for row in rows)
    tokens = sum(int(row.get("tokens_in") or 0) + int(row.get("tokens_out") or 0) for row in rows)
    quality = sum(float(row.get("quality_weighted") or 0) for row in rows)
    cost = sum(float(row.get("actual_cost_eur") or 0) for row in rows)
    cheap_paths = sum(1 for row in rows if row.get("inference_path") in {"deterministic", "cache", "transform"})
    waste = []
    for row in rows:
        waste.extend(list(row.get("waste_flags") or []))
    return {
        "count": count,
        "model_calls_total": model_calls,
        "model_calls_avg": round(model_calls / count, 3),
        "paid_calls_total": paid_calls,
        "tokens_total": tokens,
        "tokens_avg": round(tokens / count, 1),
        "quality_avg": round(quality / count, 4),
        "cost_total_eur": round(cost, 6),
        "cheap_path_rate": round(cheap_paths / count, 4),
        "waste_flag_counts": {flag: waste.count(flag) for flag in sorted(set(waste))},
    }


def load_economy_scorecard(limit: int = 200) -> dict[str, Any]:
    from aihq.paths import ECONOMY_LOG

    if not ECONOMY_LOG.exists():
        return {"count": 0}
    rows: list[dict[str, Any]] = []
    for line in ECONOMY_LOG.read_text(encoding="utf-8").splitlines()[-limit:]:
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    if not rows:
        return {"count": 0}
    model_calls = sum(int(row.get("model_calls") or 0) for row in rows)
    paid = sum(int(row.get("paid_calls") or 0) for row in rows)
    tokens_in = sum(int(row.get("tokens_in") or 0) for row in rows)
    tokens_out = sum(int(row.get("tokens_out") or 0) for row in rows)
    cache_hits = sum(1 for row in rows if row.get("cache_hit"))
    return {
        "count": len(rows),
        "model_calls_total": model_calls,
        "paid_calls_total": paid,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cache_hits": cache_hits,
        "cheap_paths": sum(1 for row in rows if row.get("path") in {"deterministic", "cache", "transform", "quality_amplify"}),
    }
