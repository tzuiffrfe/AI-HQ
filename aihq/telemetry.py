"""Per-model health signals used to deprioritize degraded engines."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from aihq.paths import TELEMETRY_PATH

_CACHE: dict[str, Any] = {"stamp": None, "data": None}


def load_telemetry() -> dict[str, Any]:
    try:
        stat = TELEMETRY_PATH.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return {"models": {}}
    if _CACHE["data"] is not None and _CACHE["stamp"] == stamp:
        return _CACHE["data"]
    try:
        data = json.loads(TELEMETRY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"models": {}}
    _CACHE["stamp"] = stamp
    _CACHE["data"] = data
    return data


def record_outcome(
    *,
    provider: str,
    model: str,
    ok: bool,
    latency_ms: float,
    kind: str = "ok",
    tokens_in: int = 0,
    tokens_out: int = 0,
    cost_eur: float | None = None,
) -> dict[str, Any]:
    data = load_telemetry()
    models = data.setdefault("models", {})
    key = f"{provider}:{model}"
    row = models.get(key) or {
        "calls": 0,
        "ok": 0,
        "errors": 0,
        "timeouts": 0,
        "tool_failures": 0,
        "latency_ms_sum": 0.0,
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_eur": 0.0,
    }
    row["calls"] = int(row.get("calls") or 0) + 1
    if ok:
        row["ok"] = int(row.get("ok") or 0) + 1
    else:
        row["errors"] = int(row.get("errors") or 0) + 1
        if kind == "timeout":
            row["timeouts"] = int(row.get("timeouts") or 0) + 1
        if kind == "tool":
            row["tool_failures"] = int(row.get("tool_failures") or 0) + 1
    row["latency_ms_sum"] = float(row.get("latency_ms_sum") or 0) + float(latency_ms or 0)
    row["tokens_in"] = int(row.get("tokens_in") or 0) + tokens_in
    row["tokens_out"] = int(row.get("tokens_out") or 0) + tokens_out
    if cost_eur:
        row["cost_eur"] = float(row.get("cost_eur") or 0) + float(cost_eur)
    row["updated_at"] = datetime.now(timezone.utc).isoformat()
    models[key] = row
    data["updated_at"] = row["updated_at"]
    TELEMETRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    TELEMETRY_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    try:
        stat = TELEMETRY_PATH.stat()
        _CACHE["stamp"] = (stat.st_mtime_ns, stat.st_size)
        _CACHE["data"] = data  # keep cache in sync with what we just wrote
    except OSError:
        _CACHE["stamp"] = None
        _CACHE["data"] = None
    return row


def health_for(provider: str, model: str) -> dict[str, Any]:
    row = (load_telemetry().get("models") or {}).get(f"{provider}:{model}") or {}
    calls = int(row.get("calls") or 0)
    ok = int(row.get("ok") or 0)
    errors = int(row.get("errors") or 0)
    success = (ok / calls) if calls else 1.0
    error_rate = (errors / calls) if calls else 0.0
    avg_latency = (float(row.get("latency_ms_sum") or 0) / calls) if calls else None
    reliability = success
    if error_rate > 0.4:
        reliability = min(reliability, 0.45)
    disabled = calls >= 4 and success < 0.4
    return {
        "calls": calls,
        "success": round(success, 3),
        "error_rate": round(error_rate, 3),
        "avg_latency_ms": avg_latency,
        "reliability": reliability,
        "disabled": disabled,
        "timeouts": int(row.get("timeouts") or 0),
        "tool_failures": int(row.get("tool_failures") or 0),
    }


def summarize() -> dict[str, Any]:
    models = load_telemetry().get("models") or {}
    return {key: health_for(*key.split(":", 1)) for key in models}
