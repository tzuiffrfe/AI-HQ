"""Git snapshot helpers. Never commit."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from aihq.paths import ROOT


def _run(args: list[str], cwd: Path) -> str:
    try:
        proc = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=8, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (proc.stdout or "").strip()


def snapshot(root: Path | None = None) -> dict[str, Any]:
    root = root or ROOT
    branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], root)
    status = _run(["git", "status", "--short"], root)
    log = _run(["git", "log", "-5", "--oneline"], root)
    return {
        "branch": branch or "unknown",
        "status": status.splitlines()[:40],
        "recent": log.splitlines()[:5],
        "dirty": bool(status),
        "note": "Read-only git inspection. HQ never commits unless you ask in a dedicated command.",
    }


def format_snapshot(payload: dict[str, Any] | None = None) -> str:
    payload = payload or snapshot()
    lines = ["GIT", f"branch {payload.get('branch')}  dirty={payload.get('dirty')}"]
    for row in payload.get("recent") or []:
        lines.append(row)
    status = payload.get("status") or []
    if status:
        lines.append("status:")
        lines.extend(status[:12])
    return "\n".join(lines)
