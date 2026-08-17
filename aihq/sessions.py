"""Resumable task sessions and checkpoints. Local JSON only."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from aihq.paths import DATA

SESSIONS_DIR = DATA / "sessions"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _path(session_id: str) -> Path:
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    return SESSIONS_DIR / f"{session_id}.json"


def create_session(task: str, *, plan: dict[str, Any] | None = None) -> dict[str, Any]:
    session = {
        "id": uuid4().hex[:12],
        "task": task,
        "status": "open",
        "created_at": _now(),
        "updated_at": _now(),
        "plan": plan or {},
        "files_touched": [],
        "decisions": [],
        "outputs": [],
        "pending": ["execute"],
        "checkpoints": [],
    }
    _path(session["id"]).write_text(json.dumps(session, indent=2), encoding="utf-8")
    (SESSIONS_DIR / "latest").write_text(session["id"], encoding="utf-8")
    return session


def load_session(session_id: str) -> dict[str, Any] | None:
    path = _path(session_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_session(session: dict[str, Any]) -> dict[str, Any]:
    session["updated_at"] = _now()
    _path(str(session["id"])).write_text(json.dumps(session, indent=2), encoding="utf-8")
    return session


def checkpoint(session_id: str, label: str, *, extra: dict[str, Any] | None = None) -> dict[str, Any] | None:
    session = load_session(session_id)
    if not session:
        return None
    row = {"at": _now(), "label": label, **(extra or {})}
    session.setdefault("checkpoints", []).append(row)
    return save_session(session)


def pause(session_id: str) -> dict[str, Any] | None:
    session = load_session(session_id)
    if not session:
        return None
    session["status"] = "paused"
    return save_session(session)


def resume(session_id: str) -> dict[str, Any] | None:
    session = load_session(session_id)
    if not session:
        latest = SESSIONS_DIR / "latest"
        if session_id in {"last", "latest"} and latest.exists():
            session = load_session(latest.read_text(encoding="utf-8").strip())
    if not session:
        return None
    session["status"] = "open"
    return save_session(session)


def list_sessions(limit: int = 20) -> list[dict[str, Any]]:
    if not SESSIONS_DIR.exists():
        return []
    rows = []
    for path in sorted(SESSIONS_DIR.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True)[:limit]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        rows.append({"id": payload.get("id"), "task": payload.get("task"), "status": payload.get("status"), "updated_at": payload.get("updated_at")})
    return rows


def format_sessions(rows: list[dict[str, Any]] | None = None) -> str:
    rows = rows if rows is not None else list_sessions()
    if not rows:
        return "SESSIONS\n(none)"
    lines = ["SESSIONS"]
    for row in rows:
        lines.append(f"{row.get('id')}\t{row.get('status')}\t{row.get('task')}")
    return "\n".join(lines)
