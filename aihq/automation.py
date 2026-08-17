from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from aihq.paths import AUTOMATIONS_PATH
from aihq.types import ApprovalPolicy, MemoryRecord
from aihq.yamlutil import load_yaml_file


@dataclass
class Automation:
    id: str
    trigger: str
    condition: str
    action: str
    approval: ApprovalPolicy
    retry: str
    rollback: str


def load_automations() -> list[Automation]:
    if not AUTOMATIONS_PATH.exists():
        return []
    data = load_yaml_file(AUTOMATIONS_PATH)
    rows = []
    for item in data.get("automations", []):
        rows.append(
            Automation(
                id=str(item.get("id")),
                trigger=str(item.get("trigger")),
                condition=str(item.get("condition")),
                action=str(item.get("action")),
                approval=ApprovalPolicy(item.get("approval", "suggest")),
                retry=str(item.get("retry", "none")),
                rollback=str(item.get("rollback", "none")),
            )
        )
    return rows


def project_health_suggestions(projects: list[MemoryRecord]) -> list[dict[str, Any]]:
    suggestions = []
    now = datetime.now(timezone.utc)
    for record in projects:
        blocker = record.extra.get("blocker") or ""
        if "blocker" in record.content.lower() or blocker:
            suggestions.append(
                {
                    "project": record.project_id or record.key,
                    "kind": "stale_blocker",
                    "approval": ApprovalPolicy.SUGGEST.value,
                    "message": f"Possible lingering blocker on {record.project_id or record.key}. Surface it; do not auto-change the repo.",
                    "asOf": now.isoformat(),
                }
            )
    return suggestions
