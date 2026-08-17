from __future__ import annotations

from functools import lru_cache
from typing import Any

from aihq.paths import CAPABILITIES_PATH, DATA, PROVIDER_REGISTRY
from aihq.types import Complexity, TaskClass
from aihq.yamlutil import load_yaml_file
import json

LIVE_CATALOG_PATH = DATA / "live-catalog.json"
PROMOTED_LOCAL_PATH = DATA / "local-lab" / "promoted-overlay.json"

# Calibrated to this catalog, not a 0–100 marketing scale.
# Offline templates sit near 0.55. Conversation must still be answerable locally.
TASK_QUALITY_FLOOR = {
    TaskClass.CASUAL: 0.55,
    TaskClass.CONVERSATION: 0.60,
    TaskClass.TRANSLATION: 0.55,
    TaskClass.CLASSIFICATION: 0.55,
    TaskClass.EXTRACTION: 0.58,
    TaskClass.SUMMARIZATION: 0.60,
    TaskClass.BRAINSTORM: 0.62,
    TaskClass.CREATIVE: 0.62,
    TaskClass.PLANNING: 0.70,
    TaskClass.CODING: 0.70,
    TaskClass.DEBUGGING: 0.75,
    TaskClass.DATA_ANALYSIS: 0.72,
    TaskClass.RESEARCH: 0.78,
    TaskClass.DEEP_RESEARCH: 0.82,
    TaskClass.ARCHITECTURE: 0.82,
    TaskClass.AGENTIC_EXECUTION: 0.85,
    TaskClass.TRIVIAL: 0.50,
    TaskClass.EXPLANATION: 0.58,
    TaskClass.CALCULATION: 0.50,
    TaskClass.LOOKUP: 0.52,
    TaskClass.TRANSFORMATION: 0.55,
    TaskClass.WRITING: 0.62,
    TaskClass.REFACTORING: 0.72,
    TaskClass.TESTING: 0.70,
    TaskClass.SECURITY: 0.84,
    TaskClass.DEPENDENCY_ANALYSIS: 0.68,
    TaskClass.DOCUMENTATION: 0.60,
    TaskClass.SYNTHESIS: 0.76,
    TaskClass.COMPARISON: 0.72,
    TaskClass.LEARNING: 0.62,
    TaskClass.HARDWARE: 0.78,
    TaskClass.ELECTRONICS: 0.78,
    TaskClass.ROBOTICS: 0.78,
    TaskClass.GAME_DEVELOPMENT: 0.70,
    TaskClass.UI_UX: 0.66,
    TaskClass.IMAGE_ANALYSIS: 0.70,
    TaskClass.DOCUMENT_ANALYSIS: 0.68,
    TaskClass.REPOSITORY_ANALYSIS: 0.70,
    TaskClass.AUTOMATION: 0.68,
    TaskClass.LOCAL_OFFLINE: 0.50,
}


def task_quality_floor(task: TaskClass, complexity: Complexity | None = None) -> float:
    floor = TASK_QUALITY_FLOOR.get(task, 0.60)
    if complexity == Complexity.SIMPLE:
        return min(floor, 0.55)
    if complexity == Complexity.COMPLEX:
        return min(0.92, floor + 0.05)
    return floor


def model_prices(provider: str, model: str) -> dict[str, float | None]:
    for row in capability_table().get("models") or []:
        if str(row.get("id")) == model or (str(row.get("provider")) == provider and str(row.get("id")) == model):
            return {
                "input": _price(row.get("cost_input_per_m")),
                "output": _price(row.get("cost_output_per_m")),
                "cached_input": _price(row.get("cost_cached_input_per_m")),
            }
    return {"input": None, "output": None, "cached_input": None}


def _price(value: Any) -> float | None:
    if value in (None, "", "UNKNOWN"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def _capability_yaml() -> dict[str, Any]:
    return load_yaml_file(CAPABILITIES_PATH) if CAPABILITIES_PATH.exists() else {"models": []}


_TABLE_CACHE: dict[str, Any] = {"stamp": None, "table": None}


def _overlay_stamp() -> tuple[int, int] | None:
    try:
        stat = PROMOTED_LOCAL_PATH.stat()
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size)


def capability_table() -> dict[str, Any]:
    """Merged catalog (capabilities.yaml + promoted overlay), cached per overlay
    mtime. Routing consults this several times per request; callers only read."""
    stamp = _overlay_stamp()
    if _TABLE_CACHE["table"] is not None and _TABLE_CACHE["stamp"] == stamp:
        return _TABLE_CACHE["table"]
    table = dict(_capability_yaml())
    models = list(table.get("models") or [])
    if stamp is not None:
        try:
            overlay = json.loads(PROMOTED_LOCAL_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            overlay = {}
        models.extend(overlay.get("models") or [])
    table["models"] = models
    _TABLE_CACHE["stamp"] = stamp
    _TABLE_CACHE["table"] = table
    return table


def _auto_route_ok(row: dict[str, Any]) -> bool:
    if row.get("auto_route") is False:
        return False
    lifecycle = str(row.get("lifecycle") or "promoted").lower()
    return lifecycle in {"promoted", ""}


def catalog_free_ids() -> list[str]:
    if not PROVIDER_REGISTRY.exists():
        return []
    data = json.loads(PROVIDER_REGISTRY.read_text(encoding="utf-8"))
    ids: list[str] = []
    for provider in data.get("providers", []):
        for mid in provider.get("discoveredFreeModels") or []:
            ids.append(str(mid))
    return ids[:80]


def choose_cheapest_capable_model(
    task: TaskClass,
    required_capabilities: list[str],
    quality_floor: float,
    *,
    paid_ok: bool,
) -> dict[str, Any] | None:
    candidates = []
    for row in capability_table().get("models") or []:
        if not _auto_route_ok(row):
            continue
        caps = set(row.get("capabilities") or [])
        if required_capabilities and not set(required_capabilities).issubset(caps) and row.get("tasks") and task.value not in (row.get("tasks") or []):
            continue
        if float(row.get("quality_floor") or 0) < quality_floor:
            continue
        if not paid_ok and not row.get("free"):
            continue
        cost = row.get("cost_input_per_m") or 0
        try:
            cost_n = float(cost)
        except (TypeError, ValueError):
            cost_n = 0.0 if row.get("free") else 50.0
        candidates.append((cost_n, float(row.get("quality_floor") or 0), row))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], -item[1]))
    return candidates[0][2]


def _cost(row: dict[str, Any]) -> float:
    cost = row.get("cost_input_per_m") or 0
    try:
        return float(cost)
    except (TypeError, ValueError):
        return 0.0 if row.get("free") else 50.0


def _latency_penalty(row: dict[str, Any], latency_budget: str) -> float:
    klass = str(row.get("latency_class") or "MEDIUM").upper()
    if latency_budget == "FAST" and klass not in {"FAST", "UNKNOWN"}:
        return 1.4
    if latency_budget == "MEDIUM" and klass == "SLOW":
        return 1.25
    return 1.0


def choose_best_value_model(
    task: TaskClass,
    quality_floor: float,
    latency_budget: str,
    cost_budget: float,
    *,
    paid_ok: bool,
) -> dict[str, Any] | None:
    scored: list[tuple[float, dict[str, Any]]] = []
    for row in capability_table().get("models") or []:
        if not _auto_route_ok(row):
            continue
        quality = float(row.get("quality_floor") or 0)
        if quality < quality_floor:
            continue
        if not paid_ok and not row.get("free"):
            continue
        cost_n = _cost(row)
        if cost_budget < 1.0 and cost_n > 20:
            continue
        value = expected_value(row, task) / max(_latency_penalty(row, latency_budget), 0.5)
        scored.append((value, row))
    if not scored:
        return choose_cheapest_capable_model(task, [], quality_floor, paid_ok=paid_ok)
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1]


def choose_cheapest_reliable_model(
    task: TaskClass,
    quality_floor: float,
    *,
    paid_ok: bool,
    multipliers: dict[str, float] | None = None,
) -> dict[str, Any] | None:
    multipliers = multipliers or {}
    scored: list[tuple[tuple[float, float], dict[str, Any]]] = []
    for row in capability_table().get("models") or []:
        if not _auto_route_ok(row):
            continue
        quality = float(row.get("quality_floor") or 0)
        if quality < quality_floor:
            continue
        if not paid_ok and not row.get("free"):
            continue
        provider = str(row.get("provider") or "")
        reliability = float(multipliers.get(provider, 1.0))
        if reliability < 0.9 and not row.get("free"):
            continue
        scored.append(((_cost(row), -quality * reliability), row))
    if not scored:
        return None
    scored.sort(key=lambda item: item[0])
    return scored[0][1]


def choose_max_quality_model(
    task: TaskClass,
    *,
    paid_ok: bool,
) -> dict[str, Any] | None:
    scored: list[tuple[tuple[float, float], dict[str, Any]]] = []
    for row in capability_table().get("models") or []:
        if not _auto_route_ok(row):
            continue
        if not paid_ok and not row.get("free"):
            continue
        quality = float(row.get("quality_floor") or 0)
        task_boost = 0.05 if task.value in (row.get("tasks") or []) else 0.0
        scored.append(((-(quality + task_boost), _cost(row)), row))
    if not scored:
        return None
    scored.sort(key=lambda item: item[0])
    return scored[0][1]


def expected_value(row: dict[str, Any], task: TaskClass, multipliers: dict[str, float] | None = None) -> float:
    """Quality × reliability × task-fit / (cost + latency). Free engines get a small bonus, not a monopoly."""
    multipliers = multipliers or {}
    quality = float(row.get("quality_floor") or 0)
    reliability = float(multipliers.get(str(row.get("provider") or ""), 1.0))
    fit = 1.12 if task.value in (row.get("tasks") or []) else 1.0
    cost_n = max(_cost(row), 0.02)
    latency = _latency_penalty(row, "MEDIUM")
    value = (quality * reliability * fit) / (cost_n * latency)
    if row.get("free"):
        value *= 1.15
    return value


def expected_value_linear(row: dict[str, Any], task: TaskClass, multipliers: dict[str, float] | None = None) -> float:
    """Alternative: quality - λ·cost. Worse when costs are 0 (everything ties). Kept for tests."""
    multipliers = multipliers or {}
    quality = float(row.get("quality_floor") or 0)
    reliability = float(multipliers.get(str(row.get("provider") or ""), 1.0))
    fit = 0.04 if task.value in (row.get("tasks") or []) else 0.0
    return quality * reliability + fit - 0.01 * _cost(row)


def choose_expected_value_model(
    task: TaskClass,
    quality_floor: float,
    *,
    paid_ok: bool,
    multipliers: dict[str, float] | None = None,
) -> dict[str, Any] | None:
    scored: list[tuple[float, dict[str, Any]]] = []
    for row in capability_table().get("models") or []:
        if not _auto_route_ok(row):
            continue
        if float(row.get("quality_floor") or 0) < quality_floor:
            continue
        if not paid_ok and not row.get("free"):
            continue
        scored.append((expected_value(row, task, multipliers), row))
    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1]


def frontier_picks(task: TaskClass, quality_floor: float, *, paid_ok: bool) -> dict[str, Any]:
    cheapest = choose_cheapest_reliable_model(task, quality_floor, paid_ok=paid_ok)
    value = choose_expected_value_model(task, quality_floor, paid_ok=paid_ok)
    best = choose_max_quality_model(task, paid_ok=paid_ok)
    return {"cheapest_clearing_floor": cheapest, "best_value": value, "best_quality": best}


def catalog_age_hours() -> float | None:
    from datetime import datetime, timezone

    raw = capability_table().get("catalog_updated_at") or capability_table().get("as_of")
    if not raw:
        return None
    try:
        stamp = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - stamp).total_seconds() / 3600
    except ValueError:
        return None


def catalog_is_stale() -> bool:
    age = catalog_age_hours()
    limit = float(capability_table().get("stale_after_hours") or 24)
    if age is None:
        return True
    return age > limit


def refresh_market_overlay(hub: Any | None = None) -> dict[str, Any]:
    from datetime import datetime, timezone

    live = discover_live_catalog(hub) if hub is not None else {}
    overlay = {
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
        "source": str(PROVIDER_REGISTRY),
        "free_ids": catalog_free_ids(),
        "stale_after_hours": capability_table().get("stale_after_hours", 24),
        "as_of_overlay": capability_table().get("as_of"),
        "catalog_age_hours": catalog_age_hours(),
        "catalog_stale": catalog_is_stale(),
        "live_providers": live.get("providers") if live else {},
        "note": "Static overlay is capabilities.yaml. Live ids come from adapter.models() when a hub is passed.",
    }
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "market-overlay.json").write_text(json.dumps(overlay, indent=2, default=str) + "\n", encoding="utf-8")
    return overlay


def discover_live_catalog(hub: Any | None = None) -> dict[str, Any]:
    from datetime import datetime, timezone

    if hub is None:
        from aihq.providers import ProviderHub

        hub = ProviderHub()
    providers: dict[str, Any] = {}
    for pid, adapter in hub.adapters.items():
        try:
            rows = adapter.models()
            providers[pid] = {
                "source": getattr(adapter, "catalog_source", "adapter"),
                "models": [
                    {
                        "id": row.id,
                        "display_name": row.display_name,
                        "capabilities": list(row.capabilities),
                        "context": row.context,
                        "free": row.free,
                        "latency_class": row.latency_class,
                    }
                    for row in rows
                ],
            }
        except Exception as exc:  # noqa: BLE001
            providers[pid] = {"source": "error", "error": type(exc).__name__, "models": []}
    payload = {"refreshed_at": datetime.now(timezone.utc).isoformat(), "providers": providers}
    DATA.mkdir(parents=True, exist_ok=True)
    LIVE_CATALOG_PATH.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    return payload


def live_model_ids(hub: Any, provider_id: str) -> list[str]:
    adapter = hub.get(provider_id)
    try:
        return [row.id for row in adapter.models()]
    except Exception:  # noqa: BLE001
        return []


def provider_capabilities(provider_id: str) -> dict[str, Any]:
    for row in capability_table().get("models") or []:
        if row.get("provider") == provider_id:
            return {
                "supports_prompt_cache": bool(row.get("supports_prompt_cache")),
                "supports_response_cache": bool(row.get("supports_response_cache")),
                "supports_sticky_sessions": bool(row.get("supports_sticky_sessions")),
                "supports_batch": bool(row.get("supports_batch")),
                "supports_reasoning_control": bool(row.get("supports_reasoning_control")),
                "supports_tools": bool(row.get("supports_tools")),
            }
    return {
        "supports_prompt_cache": provider_id in {"openrouter", "openai"},
        "supports_response_cache": provider_id == "openrouter",
        "supports_sticky_sessions": provider_id in {"openrouter", "openai"},
        "supports_batch": False,
        "supports_reasoning_control": provider_id == "codex",
        "supports_tools": provider_id in {"codex", "openai", "openrouter"},
    }
