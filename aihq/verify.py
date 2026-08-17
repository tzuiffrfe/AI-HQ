"""Deterministic verification. Prefer programs over another model call."""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from typing import Any

from aihq.types import TaskClass


@dataclass
class VerifyReport:
    ok: bool
    checks: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    repaired: str | None = None


def verify_output(text: str, user_text: str, task: TaskClass) -> VerifyReport:
    report = VerifyReport(ok=True)
    lower = user_text.lower()
    wants_json = "json" in lower or (task in {TaskClass.EXTRACTION, TaskClass.CLASSIFICATION} and "{" in text)
    if wants_json or _looks_json(text):
        _verify_json(text, report)
    if task in {TaskClass.CODING, TaskClass.DEBUGGING} or "```python" in text:
        _verify_python_fences(text, report)
    report.ok = not report.failures
    return report


def _looks_json(text: str) -> bool:
    stripped = text.strip()
    return (stripped.startswith("{") and stripped.endswith("}")) or (stripped.startswith("[") and stripped.endswith("]"))


def _verify_json(text: str, report: VerifyReport) -> None:
    blob = text.strip()
    match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", blob)
    if not match:
        report.failures.append("json: no object found")
        report.checks.append("json")
        return
    try:
        parsed = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        report.failures.append(f"json: {exc.msg}")
        report.checks.append("json")
        return
    report.checks.append("json")
    report.repaired = json.dumps(parsed, indent=2, ensure_ascii=False)


def _verify_python_fences(text: str, report: VerifyReport) -> None:
    blocks = re.findall(r"```python\n([\s\S]*?)```", text, flags=re.IGNORECASE)
    if not blocks and "def " in text:
        blocks = [text]
    for i, block in enumerate(blocks):
        report.checks.append(f"python_syntax:{i}")
        try:
            ast.parse(block)
        except SyntaxError as exc:
            report.failures.append(f"python_syntax:{i}:{exc.msg}")


def validate_schema(payload: Any, required: list[str]) -> list[str]:
    if not isinstance(payload, dict):
        return ["schema: expected object"]
    return [f"missing:{key}" for key in required if key not in payload]
