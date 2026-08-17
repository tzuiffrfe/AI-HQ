"""Create user skills as YAML. No code change required."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from aihq.paths import SKILLS_DIR
from aihq.skills import load_skill_catalog


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "custom-skill"


def create_skill(
    *,
    name: str,
    goal: str,
    trigger: str = "coding",
    tools: str = "none",
    models: str = "",
    verification: str = "named check",
    cost: str = "cheap",
) -> dict[str, Any]:
    skill_id = _slug(name)
    triggers = [item.strip() for item in re.split(r"[,/|]", trigger) if item.strip()] or ["coding"]
    when = []
    tokens = []
    known = {
        "coding",
        "debugging",
        "refactoring",
        "testing",
        "architecture",
        "research",
        "learning",
        "creative",
        "planning",
        "security",
        "documentation",
    }
    for item in triggers:
        if item.lower() in known:
            when.append(item.lower())
        else:
            tokens.append(item.lower())
    if not when:
        when = ["coding"]
    def _q(text: str) -> str:
        return '"' + str(text).replace('"', "'") + '"'

    default_model = models.strip() or "-"
    lines = [
        'version: "5.0"',
        "skills:",
        f"  - id: {skill_id}",
        f"    purpose: {_q(goal.strip() or 'User-defined skill')}",
        "    when_to_use:",
        *[f"      - {item}" for item in when],
    ]
    if tokens:
        lines.append("    trigger_tokens:")
        lines.extend(f"      - {_q(item)}" for item in tokens)
    lines.extend(
        [
            f"    required_tools: {_q(tools.strip() or 'none')}",
            f"    prompt_policy: {_q(goal.strip() or 'Follow the user goal. Do not invent extra scope.')}",
            f"    validation: {_q(verification.strip() or 'named check')}",
            '    fallback: "offline sketch"',
            f"    cost_profile: {_q(cost.strip() or 'cheap')}",
            "    strategy:",
            f"      default_model: {_q(default_model)}",
            '      escalation_model: "premium"',
            "    cost_strategy: cheapest_sufficient",
            "",
        ]
    )
    body = "\n".join(lines)
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    path = SKILLS_DIR / f"user-{skill_id}.yaml"
    path.write_text(body, encoding="utf-8")
    load_skill_catalog.cache_clear()
    validated = path.exists() and skill_id in path.read_text(encoding="utf-8")
    return {
        "id": skill_id,
        "path": str(path),
        "when_to_use": when,
        "trigger_tokens": tokens,
        "validated": validated,
        "available_locally": validated,
        "errors": [] if validated else ["YAML write failed"],
    }


def format_created(payload: dict[str, Any]) -> str:
    errors = payload.get("errors") or []
    if errors:
        return "SKILL CREATE FAILED\n" + "\n".join(str(item) for item in errors)
    return "\n".join(
        [
            "✓ Skill created",
            "✓ Validated",
            "✓ Available locally",
            "",
            f"id    {payload.get('id')}",
            f"file  {payload.get('path')}",
            "HQ merges extra YAML with config/skills/index.yaml on the next catalog load.",
            "Not uploaded. No marketplace.",
            "python -m aihq skills",
        ]
    )
