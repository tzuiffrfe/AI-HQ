"""Normalize provider registry strings. Registry text is not a live probe."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from aihq.paths import HEALTH_PROBE_PATH
from aihq.secrets import env_present

NORMALIZED = ("healthy", "degraded", "unknown", "unconfigured", "offline", "error")


def normalize_registry_status(raw: str | None) -> str:
    text = str(raw or "").strip().upper()
    if not text:
        return "unknown"
    if any(token in text for token in ("ERROR", "FAIL", "EXCEPTION")):
        return "error"
    if any(token in text for token in ("DEGRADED", "CIRCUIT", "OVERFLOW", "HTTP_403", "UNRELIABLE")):
        return "degraded"
    if any(token in text for token in ("UNAVAILABLE", "DOWN", "OFFLINE", "CATALOG_404")):
        return "offline"
    if any(token in text for token in ("AUTH_REQUIRED", "NO_EXECUTION", "CATALOG_ONLY", "MISSING")):
        return "unconfigured"
    if text in {"HEALTHY", "OK", "READY", "UP"} or "HEALTHY" in text:
        return "healthy"
    if text in {"UNVERIFIED", "UNKNOWN", "CLIENT_INSTALLED", "CATALOG_REACHABLE"}:
        return "unknown"
    return "unknown"


def load_last_probe() -> dict[str, Any]:
    if not HEALTH_PROBE_PATH.exists():
        return {}
    try:
        payload = json.loads(HEALTH_PROBE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def save_probe(provider_id: str, *, live_status: str, latency_ms: float | None, detail: str = "") -> dict[str, Any]:
    blob = load_last_probe()
    providers = dict(blob.get("providers") or {})
    providers[provider_id] = {
        "live_status": live_status,
        "latency_ms": latency_ms,
        "detail": detail,
        "probed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    blob = {"providers": providers, "updated_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    HEALTH_PROBE_PATH.parent.mkdir(parents=True, exist_ok=True)
    HEALTH_PROBE_PATH.write_text(json.dumps(blob, indent=2) + "\n", encoding="utf-8")
    return providers[provider_id]


def run_live_probes(ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Explicit live probes only. Never call this from dashboard startup."""
    from aihq.paths import tests_offline
    from aihq.providers import ProviderHub

    if tests_offline():
        return []
    hub = ProviderHub()
    wanted = set(ids) if ids else set(hub.adapters)
    rows = []
    import time

    for pid, adapter in hub.adapters.items():
        if pid not in wanted:
            continue
        start = time.perf_counter()
        try:
            health = adapter.health()
            latency = (time.perf_counter() - start) * 1000
            live = "healthy" if health.available else "offline"
            if health.error_rate and health.error_rate >= 1 and not health.available:
                live = "error" if "error" in str(health.detail or "").lower() else "offline"
            if not health.available and "missing" in str(health.detail or "").lower():
                live = "unconfigured"
            save_probe(pid, live_status=live, latency_ms=latency, detail=str(health.detail or ""))
            rows.append({"id": pid, "live_status": live, "latency_ms": round(latency, 1), "detail": health.detail})
        except Exception as exc:  # noqa: BLE001
            save_probe(pid, live_status="error", latency_ms=None, detail=type(exc).__name__)
            rows.append({"id": pid, "live_status": "error", "detail": type(exc).__name__})
    return rows


def format_probe_clock(iso_stamp: str | None) -> str:
    if not iso_stamp:
        return "never"
    try:
        stamp = datetime.fromisoformat(str(iso_stamp).replace("Z", "+00:00"))
    except ValueError:
        return "never"
    local = stamp.astimezone()
    return local.strftime("%H:%M")


def provider_snapshot(registry_row: dict[str, Any], account: dict[str, Any] | None = None, probe: dict[str, Any] | None = None) -> dict[str, Any]:
    account = account or {}
    probe = probe or {}
    env_name = account.get("env")
    env_names = [env_name] if isinstance(env_name, str) and env_name else list(account.get("authEnv") or [])
    auth = account.get("auth") or registry_row.get("authStatus")
    configured = account.get("configured")
    if configured is None:
        if env_names:
            configured = env_present(env_names)
        else:
            configured = auth in {"none", "codex"} or str(registry_row.get("id")) in {"offline"}
    registry_status = str(registry_row.get("health") or "")
    normalized = normalize_registry_status(registry_status)
    live_status = str(probe.get("live_status") or "unknown")
    if live_status not in NORMALIZED:
        live_status = "unknown"
    return {
        "id": registry_row.get("id"),
        "configured": bool(configured),
        "enabled": account.get("enabled"),
        "registry_status": registry_status or "unspecified",
        "registry_normalized": normalized,
        "live_status": live_status,
        "last_probe": probe.get("probed_at"),
        "last_probe_clock": format_probe_clock(probe.get("probed_at")),
        "latency_ms": probe.get("latency_ms"),
        "auth_status": registry_row.get("authStatus") or auth,
        "billing": registry_row.get("billingMode"),
        "auto_route": registry_row.get("autoRoute"),
        "note": "configured ≠ live reachable ≠ healthy. Live status is unknown until an explicit probe.",
    }


def format_provider_row(row: dict[str, Any]) -> str:
    live = row.get("live_status") or "unknown"
    configured = "configured" if row.get("configured") else "unconfigured"
    mark = "●" if row.get("configured") else "○"
    lines = [
        f"{str(row.get('id') or '').upper()}",
        f"{mark} {configured}",
        f"Last probe: {row.get('last_probe_clock') or 'never'}",
    ]
    if row.get("latency_ms") is not None and live != "unknown":
        lines.append(f"Latency: {int(row['latency_ms'])} ms")
    lines.append(f"Live status: {live}")
    lines.append(f"Registry: {row.get('registry_normalized')} ({row.get('registry_status')})")
    return "\n".join(lines)
