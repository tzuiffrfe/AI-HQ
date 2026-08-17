from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from aihq.paths import FEEDBACK_PATH, OUTCOMES_PATH, ROUTING_DIR
from aihq.yamlutil import load_yaml_file


def load_learning_cfg() -> dict[str, Any]:
    path = ROUTING_DIR / "learning.yaml"
    return load_yaml_file(path) if path.exists() else {}


def _tail_json_rows(path: Path, max_rows: int, max_bytes: int = 262_144) -> list[dict[str, Any]]:
    """Parse only the last max_rows JSONL entries. summarize_outcomes slices to
    the recent window anyway, so parsing the whole history is wasted work."""
    rows: list[dict[str, Any]] = []
    with path.open("rb") as handle:
        size = handle.seek(0, 2)
        if size > max_bytes:
            handle.seek(-max_bytes, 2)
            handle.readline()  # drop the partial line at the window edge
        else:
            handle.seek(0)
        blob = handle.read().decode("utf-8", errors="replace")
    lines = blob.splitlines()[-max_rows:]
    for line in lines:
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def summarize_outcomes(path: Path | None = None) -> dict[str, Any]:
    target = path or OUTCOMES_PATH
    if not target.exists():
        return {"samples": 0, "by_provider": {}, "by_task": {}}
    cfg = load_learning_cfg()
    recent_n = int(cfg.get("recent_window") or 200)
    rows = _tail_json_rows(target, recent_n)
    bounds = cfg.get("bounded_multiplier") or {"min": 0.85, "max": 1.18}
    min_samples = int(cfg.get("min_samples") or 8)
    by_provider: dict[str, list[float]] = defaultdict(list)
    by_task: dict[str, list[float]] = defaultdict(list)
    by_skill_model: dict[str, list[float]] = defaultdict(list)
    latencies: dict[str, list[float]] = defaultdict(list)
    costs: dict[str, list[float]] = defaultdict(list)
    rewrites = 0
    for row in rows:
        provider = str(row.get("provider") or "unknown")
        quality = float(row.get("quality") or row.get("quality_score") or 0)
        by_provider[provider].append(quality)
        by_task[str(row.get("task") or "unknown")].append(quality)
        for skill in row.get("skills") or []:
            by_skill_model[f"{skill}×{row.get('model') or row.get('provider')}"].append(quality)
        if row.get("latency_ms") not in (None, "UNKNOWN"):
            try:
                latencies[provider].append(float(row["latency_ms"]))
            except (TypeError, ValueError):
                pass
        if row.get("rewrite_performed") or row.get("rewrite_rate"):
            rewrites += 1
        try:
            costs[provider].append(float(row.get("actual_cost_eur") or 0))
        except (TypeError, ValueError):
            costs[provider].append(0.0)
    multipliers = {}
    rollback: dict[str, bool] = {}
    for provider, scores in by_provider.items():
        if len(scores) < min_samples:
            multipliers[provider] = 1.0
            continue
        split = min(20, max(len(scores) // 2, 1))
        older, newer = scores[:-split], scores[-split:]
        if older and newer and (sum(newer) / len(newer)) + 0.03 < (sum(older) / len(older)):
            multipliers[provider] = 1.0
            rollback[provider] = True
            continue
        avg_q = sum(scores) / len(scores)
        avg_lat = sum(latencies[provider]) / len(latencies[provider]) if latencies[provider] else 1.0
        raw = (avg_q * (0.85 + 0.15 * (len(scores) / (len(scores) + 2)))) / max(avg_lat / 1000.0, 0.05)
        multipliers[provider] = max(float(bounds["min"]), min(float(bounds["max"]), 0.9 + raw * 0.05))
    qpe: dict[str, float | None] = {}
    for provider, scores in by_provider.items():
        avg_q = sum(scores) / len(scores)
        avg_cost = sum(costs[provider]) / len(costs[provider]) if costs[provider] else 0.0
        qpe[provider] = round(avg_q / max(avg_cost, 0.0001), 3) if avg_cost else None
    return {
        "samples": len(rows),
        "by_provider": {k: round(sum(v) / len(v), 3) for k, v in by_provider.items()},
        "by_task": {k: round(sum(v) / len(v), 3) for k, v in by_task.items()},
        "skill_model": {k: round(sum(v) / len(v), 3) for k, v in by_skill_model.items() if len(v) >= min_samples},
        "multipliers": multipliers,
        "rollback": rollback,
        "min_samples": min_samples,
        "rewrite_rate": round(rewrites / len(rows), 3) if rows else 0.0,
        "quality_per_euro": qpe,
        "note": "quality_per_euro is omitted when cost_basis is not MEASURED with a non-zero EUR amount. Not an invoice.",
    }


def format_personal_routing(payload: dict[str, Any] | None = None) -> str:
    data = payload or summarize_outcomes()
    samples = int(data.get("samples") or 0)
    min_samples = int(data.get("min_samples") or 8)
    lines = ["PERSONAL ROUTING", f"samples={samples}  (routing-outcomes.jsonl, recent window)"]
    if samples < min_samples:
        lines.append(f"Not enough measured outcomes yet (need {min_samples}). No invented scores.")
        return "\n".join(lines)
    by_task = data.get("by_task") or {}
    by_provider = data.get("by_provider") or {}
    if by_task:
        lines.append("")
        lines.append("By task class (mean recorded quality, 0–1):")
        for name, score in sorted(by_task.items(), key=lambda item: item[1], reverse=True)[:12]:
            lines.append(f"  {name}: {score}")
    if by_provider:
        lines.append("")
        lines.append("By provider (mean recorded quality, 0–1):")
        for name, score in sorted(by_provider.items(), key=lambda item: item[1], reverse=True)[:12]:
            lines.append(f"  {name}: {score}")
    skill_model = data.get("skill_model") or {}
    if skill_model:
        lines.append("")
        lines.append("Skill × model (only pairs with enough samples):")
        for name, score in list(skill_model.items())[:12]:
            lines.append(f"  {name}: {score}")
    lines.append("")
    lines.append("These numbers are personal log averages, not vendor benchmarks.")
    return "\n".join(lines)


def record_feedback(signal: str, trace_id: str | None = None) -> dict[str, Any]:
    allowed = (load_learning_cfg().get("feedback_signals") or []) + [
        "good",
        "bad",
        "too_verbose",
        "too_formal",
        "not_helpful",
        "incorrect",
        "great",
        "too_long",
        "too_robotic",
    ]
    if signal not in allowed:
        raise ValueError(f"unknown feedback: {signal}")
    FEEDBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {"signal": signal, "trace_id": trace_id}
    with FEEDBACK_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload) + "\n")
    return payload
