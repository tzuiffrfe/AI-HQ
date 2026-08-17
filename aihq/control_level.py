"""User control level: manual / smart / auto / strict."""

from __future__ import annotations

import json
from typing import Any

from aihq.paths import DATA
from aihq.types import ControlLevel

CONTROL_PATH = DATA / "control-level.json"


def load_control() -> ControlLevel:
    if not CONTROL_PATH.exists():
        return ControlLevel.SMART
    try:
        payload = json.loads(CONTROL_PATH.read_text(encoding="utf-8"))
        return ControlLevel(str(payload.get("level") or "smart"))
    except (OSError, json.JSONDecodeError, ValueError):
        return ControlLevel.SMART


def save_control(level: ControlLevel) -> ControlLevel:
    DATA.mkdir(parents=True, exist_ok=True)
    CONTROL_PATH.write_text(json.dumps({"level": level.value}), encoding="utf-8")
    return level


def needs_confirmation(level: ControlLevel, *, cost_unknown: bool, risk: str, paid: bool) -> bool:
    if level == ControlLevel.MANUAL:
        return True
    if level == ControlLevel.AUTO:
        return risk == "high"
    if level == ControlLevel.STRICT:
        return paid or cost_unknown or risk in {"medium", "high"}
    return True
