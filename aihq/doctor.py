"""Self-diagnostics on top of health.py. Local only unless --live is used elsewhere."""

from __future__ import annotations

from typing import Any

from aihq.cache import ResponseCache
from aihq.capabilities import catalog_is_stale
from aihq.health import run_health
from aihq.paths import ECONOMY_POLICY, MODE_PATH, PROVIDER_REGISTRY, SKILLS_PATH


def doctor() -> dict[str, Any]:
    result = run_health()
    extra = []
    extra.append({"name": "economy_policy", "ok": ECONOMY_POLICY.exists(), "detail": str(ECONOMY_POLICY), "fix": "Restore config/economy/policy.yaml", "critical": True})
    extra.append({"name": "operating_mode_file", "ok": True, "detail": str(MODE_PATH) + (" missing→smart default" if not MODE_PATH.exists() else ""), "critical": False})
    extra.append({"name": "provider_registry", "ok": PROVIDER_REGISTRY.exists(), "detail": str(PROVIDER_REGISTRY), "fix": "Restore providers/provider-registry.json", "critical": True})
    extra.append({"name": "skills", "ok": SKILLS_PATH.exists(), "detail": str(SKILLS_PATH), "fix": "Restore config/skills/index.yaml", "critical": True})
    try:
        stale = catalog_is_stale()
        extra.append({"name": "model_catalog", "ok": True, "detail": "stale" if stale else "fresh enough", "warn": stale, "fix": "python -m aihq capabilities --refresh", "critical": False})
    except Exception as exc:  # noqa: BLE001
        extra.append({"name": "model_catalog", "ok": False, "detail": str(exc), "fix": "Check config/providers/capabilities.yaml", "critical": False})
    try:
        stats = ResponseCache().stats()
        extra.append({"name": "cache", "ok": True, "detail": str(stats), "critical": False})
    except Exception as exc:  # noqa: BLE001
        extra.append({"name": "cache", "ok": False, "detail": str(exc), "fix": "Recreate the cache sqlite file", "critical": False})
    from aihq.paths import DATA, ROOT

    env_example = ROOT / ".env.example"
    extra.append({"name": "env_example", "ok": env_example.exists(), "detail": str(env_example), "fix": "Restore .env.example", "critical": False})
    try:
        size = 0
        names: list[str] = []
        if DATA.exists():
            for child in DATA.iterdir():
                names.append(child.name + ("/" if child.is_dir() else ""))
                if child.is_file():
                    size += child.stat().st_size
        extra.append(
            {
                "name": "data_disk",
                "ok": True,
                "detail": f"top-level files {size} bytes; entries={names[:16]} (no recursive walk)",
                "fix": "python -m aihq cleanup --scan",
                "critical": False,
            }
        )
    except OSError as exc:
        extra.append({"name": "data_disk", "ok": False, "detail": str(exc), "fix": "Check data/ permissions", "critical": False})
    result.setdefault("checks", []).extend(extra)
    result["ok"] = all(item.get("ok") for item in result.get("checks") or [] if item.get("critical", True))
    return result


def format_doctor(payload: dict[str, Any] | None = None) -> str:
    payload = payload or doctor()
    lines = ["AI HQ DOCTOR"]
    recommended = 0
    for check in payload.get("checks") or []:
        if check.get("warn") and check.get("ok"):
            mark = "⚠"
            recommended += 1
        else:
            mark = "✓" if check.get("ok") else "✗"
            if not check.get("ok"):
                recommended += 1
        lines.append(f"{mark} {check.get('name')}: {check.get('detail')}")
    if not payload.get("ok"):
        failed = [c for c in payload.get("checks") or [] if not c.get("ok")]
        if failed:
            lines.append("Suggested: " + str(failed[0].get("fix") or failed[0].get("detail")))
    warns = [c for c in payload.get("checks") or [] if c.get("warn")]
    if warns:
        lines.append("Repair: " + str(warns[0].get("fix") or "python -m aihq capabilities --refresh"))
    lines.append(f"{recommended} recommended action" + ("" if recommended == 1 else "s"))
    return "\n".join(lines)
