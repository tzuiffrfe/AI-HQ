"""Privacy report. Telemetry stays off. No phone-home channel."""

from __future__ import annotations

from typing import Any

from aihq.paths import DATA, MEMORY_DB, TELEMETRY_PATH
from aihq.plugins import discover_plugins
from aihq.product import load_product_settings
from aihq.theme import IDENTITY


def privacy_payload() -> dict[str, Any]:
    settings = load_product_settings()
    plugins = discover_plugins()
    return {
        "telemetry": "OFF" if not settings.get("telemetry") else "ON",
        "telemetry_default": "OFF",
        "telemetry_meaning": "Local model-health file in data/, not a network phone-home channel.",
        "cloud_calls": "Never at HOME, demo, showcase, plan, or audit. Only after you confirm a non-offline plan.",
        "local_storage": [
            str(DATA.name) + "/  (economy, traces, sessions, cache — local)",
            str(MEMORY_DB.name) + "  (memory store)",
            str(TELEMETRY_PATH.name) + "  (per-model health; not uploaded)",
        ],
        "credentials": "Live in .env or the OS store. Never in YAML. Reports redact keys.",
        "plugin_permissions": [
            {
                "id": row.id,
                "name": row.name,
                "enabled": row.enabled,
                "filesystem": "READ" if row.filesystem else "NONE",
                "network": "YES" if row.network else "NONE",
                "shell": "declared" if row.shell else "NONE",
                "credentials": ",".join(row.credentials) if row.credentials else "NONE",
            }
            for row in plugins
        ],
        "repository_data_policy": "Project profiles stay on this machine. Public reports strip home paths, repo names that look private, and secrets.",
        "note": "Growth comes from usefulness. HQ does not add tracking to go viral.",
    }


def format_privacy(payload: dict[str, Any] | None = None) -> str:
    data = payload or privacy_payload()
    lines = [
        f"{IDENTITY}  PRIVACY",
        "",
        f"Telemetry              {data.get('telemetry')}  (default {data.get('telemetry_default')})",
        str(data.get("telemetry_meaning") or ""),
        "",
        "Cloud calls",
        f"  {data.get('cloud_calls')}",
        "",
        "Local storage",
    ]
    for item in data.get("local_storage") or []:
        lines.append(f"  • {item}")
    lines.extend(["", "Credentials", f"  {data.get('credentials')}", "", "Plugin permissions"])
    perms = data.get("plugin_permissions") or []
    if not perms:
        lines.append("  (no plugins discovered)")
    for row in perms:
        mark = "ON" if row.get("enabled") else "off"
        lines.append(
            f"  {row.get('name')} [{mark}]  fs={row.get('filesystem')}  net={row.get('network')}  "
            f"shell={row.get('shell')}  creds={row.get('credentials')}"
        )
    lines.extend(
        [
            "",
            "Repository data",
            f"  {data.get('repository_data_policy')}",
            "",
            str(data.get("note") or ""),
        ]
    )
    return "\n".join(lines)
