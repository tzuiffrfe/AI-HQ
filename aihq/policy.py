"""Declarative routing policies. No hidden magic; effects are explainable."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aihq.paths import CONFIG
from aihq.yamlutil import load_yaml_file

POLICY_PATH = CONFIG / "policies" / "default.yaml"


@dataclass
class PolicyHit:
    id: str
    reason: str
    prefer: str
    effect: str


def load_policies() -> list[dict[str, Any]]:
    if not POLICY_PATH.exists():
        return []
    payload = load_yaml_file(POLICY_PATH)
    return list(payload.get("policies") or [])


def _num(facts: dict[str, Any], path: str) -> float | None:
    cur: Any = facts
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    try:
        return float(cur)
    except (TypeError, ValueError):
        return None


def _str(facts: dict[str, Any], path: str) -> str | None:
    cur: Any = facts
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return None if cur is None else str(cur)


def _match(when: dict[str, Any], facts: dict[str, Any]) -> bool:
    if "task.type" in when:
        wanted = {str(item) for item in when["task.type"]} if isinstance(when["task.type"], list) else {str(when["task.type"])}
        if _str(facts, "task.type") not in wanted:
            return False
    if "budget.remaining_ratio_lt" in when:
        value = _num(facts, "budget.remaining_ratio")
        if value is None or value >= float(when["budget.remaining_ratio_lt"]):
            return False
    if "provider.status" in when:
        if _str(facts, "provider.status") != str(when["provider.status"]):
            return False
    if "task.simple" in when:
        simple = _str(facts, "task.complexity") == "simple"
        if bool(when["task.simple"]) != simple:
            return False
    return True


def evaluate(facts: dict[str, Any], *, policies: list[dict[str, Any]] | None = None) -> list[PolicyHit]:
    hits: list[PolicyHit] = []
    for row in policies if policies is not None else load_policies():
        when = row.get("when") or {}
        if not isinstance(when, dict):
            continue
        if not _match(when, facts):
            continue
        prefer = str(row.get("prefer") or "unchanged")
        hits.append(
            PolicyHit(
                id=str(row.get("id") or "policy"),
                reason=str(row.get("reason") or row.get("id") or "policy matched"),
                prefer=prefer,
                effect=str(row.get("effect") or f"prefer {prefer}"),
            )
        )
    return hits


def format_hits(hits: list[PolicyHit]) -> str:
    if not hits:
        return "No routing policy overrode the default plan."
    lines = ["POLICY"]
    for hit in hits:
        lines.append(f"{hit.id}: {hit.reason}")
        lines.append(f"Effect: {hit.effect}")
    return "\n".join(lines)
