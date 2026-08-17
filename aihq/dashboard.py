"""Local dashboard snapshot. No cloud calls, no secret values."""

from __future__ import annotations

import json
from typing import Any

from aihq.budgetctl import budget_pressure, spend_windows
from aihq.cost_report import costs_today
from aihq.economy import load_mode, summarize_economy
from aihq.local_setup import load_fleet
from aihq.paths import ACCOUNTS_PATH, ACCOUNTS_EXAMPLE_PATH, TRACE_DIR
from aihq.provider_health import format_provider_row, load_last_probe, provider_snapshot
from aihq.providers import load_accounts
from aihq.routing import registry_health
from aihq.secrets import env_present
from aihq.usage_engine import usage_efficiency
from aihq.yamlutil import load_yaml_file

BUDGET_LABELS = {
    "ultra_free": "SAVE",
    "free": "SAVE",
    "cheap": "SAVE",
    "fast": "SAVE",
    "smart": "AUTO",
    "balanced": "BALANCED",
    "quality": "QUALITY",
    "max_quality": "QUALITY",
    "best": "QUALITY",
    "local": "LOCAL",
    "private": "LOCAL",
    "unlimited_local": "LOCAL",
    "local_quality": "LOCAL",
    "local_fast": "LOCAL",
    "local_max": "LOCAL",
    "qwen": "LOCAL",
    "muse": "LOCAL",
    "unsloth": "LOCAL",
    "build": "BUILD",
    "research": "RESEARCH",
    "learn": "LEARN",
    "experiment": "EXPERIMENT",
    "debug": "DEBUG",
}

MODE_ALIASES = {
    "save": "cheap",
    "auto": "smart",
    "build": "build",
    "learn": "learn",
    "research": "research",
    "experiment": "experiment",
    "debug": "debug",
}


def budget_label(mode: str) -> str:
    return BUDGET_LABELS.get(mode, mode.upper())


def resolve_mode_alias(name: str) -> str:
    return MODE_ALIASES.get(name.lower(), name.lower())


def _accounts_status() -> list[dict[str, Any]]:
    path = ACCOUNTS_PATH if ACCOUNTS_PATH.exists() else ACCOUNTS_EXAMPLE_PATH
    payload = load_yaml_file(path) if path.exists() else {}
    accounts = payload.get("accounts") or load_accounts()
    rows = []
    for account in accounts:
        env_name = account.get("env")
        env_names = [env_name] if isinstance(env_name, str) and env_name else []
        rows.append(
            {
                "id": account.get("id"),
                "provider": account.get("provider"),
                "enabled": bool(account.get("enabled")),
                "auth": account.get("auth"),
                "env": env_name,
                "configured": env_present(env_names) if env_names else account.get("auth") in {"none", "codex"},
            }
        )
    return rows


def _local_status() -> dict[str, Any]:
    fleet = load_fleet()
    members = fleet.get("members") or {}
    rows = []
    ready = 0
    for key in ("qwen", "muse"):
        row = members.get(key) or {}
        status = str(row.get("status") or "ABSENT")
        if status == "READY":
            ready += 1
        rows.append({"name": key, "status": status, "runtime": row.get("runtime")})
    unsloth = fleet.get("unsloth") or {}
    ustatus = "READY" if unsloth.get("running") else "INSTALLED" if unsloth.get("installed") else "ABSENT"
    if ustatus == "READY":
        ready += 1
    rows.append({"name": "unsloth", "status": ustatus})
    ollama = next((item for item in rows if item.get("runtime") == "ollama"), None)
    return {"ready": ready, "total": len(rows), "members": rows, "ollama": bool(ollama), "updated_at": fleet.get("updated_at")}


def dashboard_state() -> dict[str, Any]:
    mode = load_mode().value
    economy = summarize_economy()
    spend = spend_windows()
    today = costs_today()
    pressure = budget_pressure()
    providers = provider_status()
    configured = sum(1 for row in providers if row.get("configured"))
    latest = TRACE_DIR / "latest.json"
    trace = None
    if latest.exists():
        try:
            trace = json.loads(latest.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            trace = None
    usage = usage_efficiency()
    return {
        "mode": mode,
        "budget_mode": budget_label(mode),
        "profile": (trace or {}).get("explanation", {}).get("profile") or "smart",
        "economy": economy,
        "spend": spend,
        "today": today,
        "budget": pressure,
        "registry": registry_health(),
        "providers": providers,
        "health_ok": configured,
        "health_total": len(providers),
        "health_note": "configured count from local files; live status unknown until an explicit probe",
        "accounts": _accounts_status(),
        "local": _local_status(),
        "usage": usage,
        "hq_score": {"quality": usage.get("good_routing_decisions_pct") if usage.get("events") else None},
        "latest": {
            "task": (trace or {}).get("task_class"),
            "model": (trace or {}).get("model"),
            "provider": (trace or {}).get("provider"),
            "path": (trace or {}).get("inference_path"),
            "cost_basis": (trace or {}).get("cost_basis"),
            "actual_cost_eur": (trace or {}).get("actual_cost_eur"),
        }
        if trace
        else None,
        "recent": recent_tasks(),
        "suggested": suggested_action_from(
            pressure=pressure,
            usage=usage,
            latest=trace,
        ),
    }


def provider_status() -> list[dict[str, Any]]:
    registry = {row.get("id"): row for row in registry_health()}
    accounts = {row.get("provider"): row for row in _accounts_status()}
    probes = (load_last_probe().get("providers") or {})
    ids = list(dict.fromkeys([*registry.keys(), *accounts.keys(), "offline"]))
    rows = []
    for pid in ids:
        if not pid:
            continue
        rows.append(provider_snapshot(registry.get(pid) or {"id": pid}, accounts.get(pid), probes.get(str(pid))))
    return rows


def format_providers(rows: list[dict[str, Any]] | None = None) -> str:
    rows = rows or provider_status()
    lines = ["PROVIDERS  (local snapshot; configured ≠ live reachable ≠ healthy)"]
    for row in rows:
        lines.append("")
        lines.append(format_provider_row(row))
    return "\n".join(lines)


def recent_tasks(limit: int = 4) -> list[dict[str, Any]]:
    from aihq.usage_engine import _load_jsonl
    from aihq.paths import ECONOMY_LOG

    rows = _load_jsonl(ECONOMY_LOG, 80)
    out: list[dict[str, Any]] = []
    for row in reversed(rows):
        basis = str(row.get("cost_basis") or "UNKNOWN")
        eur = None
        if basis == "MEASURED":
            eur = row.get("measured_cost_eur")
            if eur in (None, ""):
                eur = row.get("actual_cost_eur")
        elif basis == "ESTIMATED":
            eur = row.get("estimated_cost_eur")
        out.append(
            {
                "task": row.get("task") or row.get("task_class") or "task",
                "model": row.get("model") or "-",
                "path": row.get("path") or row.get("inference_path") or "-",
                "basis": basis,
                "eur": eur,
                "ok": row.get("ok", True),
            }
        )
        if len(out) >= limit:
            break
    return out


def suggested_action_from(*, pressure: dict[str, Any], usage: dict[str, Any], latest: dict[str, Any] | None) -> str:
    if pressure.get("local_only") or pressure.get("paid_ok") is False:
        return "Budget pressure: prefer local/free. Type o to inspect waste."
    actions = pressure.get("actions") or []
    if actions:
        return "Budget pressure recorded. Type o to inspect waste."
    if int(usage.get("paid_on_simple") or 0) > 0:
        return "Paid calls on simple tasks were recorded. Type o to optimize."
    if not latest:
        return "Type a task. HQ plans first — nothing billed until you confirm."
    return "Type a new task, or k for the command palette."


def suggested_action(state: dict[str, Any] | None = None) -> str:
    state = state or {}
    if state.get("suggested"):
        return str(state["suggested"])
    return suggested_action_from(
        pressure=state.get("budget") or {},
        usage=state.get("usage") or {},
        latest=state.get("latest"),
    )


def format_local(state: dict[str, Any] | None = None) -> str:
    local = (state or dashboard_state())["local"]
    lines = ["LOCAL AVAILABLE  (from last fleet.json; not a live probe)"]
    for row in local.get("members") or []:
        lines.append(f"{row.get('name'):<12} {row.get('status')}")
    if local.get("updated_at"):
        lines.append(f"updated {local.get('updated_at')}")
    else:
        lines.append("No fleet.json yet. Run `python -m aihq local status` after setup.")
    return "\n".join(lines)
