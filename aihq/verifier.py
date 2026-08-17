"""Extended verification engine — objective feedback over model self-critique."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from aihq.local_max import verify_code_deterministic
from aihq.paths import ROOT
from aihq.types import TaskClass
from aihq.verify import VerifyReport, validate_schema, verify_output


@dataclass
class VerificationReport:
    ok: bool
    task: str
    checks: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.5
    repaired: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _confidence_from_evidence(ok: bool, checks: list[str], failures: list[str]) -> float:
    if not checks:
        return 0.4
    passed = len(checks) - len(failures)
    base = passed / max(len(checks), 1)
    if ok:
        return min(0.95, 0.55 + base * 0.4)
    return max(0.15, base * 0.5)


def verify_structured(text: str, required_fields: list[str] | None = None) -> VerificationReport:
    report = VerificationReport(ok=True, task="structured")
    base = verify_output(text, "", TaskClass.EXTRACTION)
    report.checks.extend(base.checks)
    report.failures.extend(base.failures)
    if base.repaired:
        report.repaired = base.repaired
    if required_fields:
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
        if match:
            try:
                parsed = json.loads(match.group(1))
                missing = validate_schema(parsed, required_fields)
                report.checks.append("schema")
                report.failures.extend(missing)
            except json.JSONDecodeError as exc:
                report.failures.append(f"schema: {exc.msg}")
        else:
            report.failures.append("schema: no JSON object found")
    report.ok = not report.failures
    report.confidence = _confidence_from_evidence(report.ok, report.checks, report.failures)
    return report


def verify_coding(text: str, user_text: str, *, project_root: Path | None = None) -> VerificationReport:
    report = VerificationReport(ok=True, task="coding")
    syntax = verify_output(text, user_text, TaskClass.CODING)
    report.checks.extend(syntax.checks)
    report.failures.extend(syntax.failures)
    if syntax.repaired:
        report.repaired = syntax.repaired

    code_blocks = re.findall(r"```(?:python|typescript|ts|javascript|js)?\n([\s\S]*?)```", text, flags=re.I)
    combined = "\n".join(code_blocks) if code_blocks else text
    det = verify_code_deterministic(combined, project_root or ROOT)
    report.evidence["deterministic"] = det
    for step in det.get("steps") or []:
        name = str(step.get("name") or "step")
        report.checks.append(f"det:{name}")
        if not step.get("ok"):
            err = step.get("stderr") or step.get("error") or f"exit {step.get('code')}"
            report.failures.append(f"det:{name}: {str(err)[:200]}")
    report.ok = not report.failures
    report.confidence = _confidence_from_evidence(report.ok, report.checks, report.failures)
    if report.ok and det.get("steps"):
        report.confidence = min(0.92, report.confidence + 0.15)
    return report


def verify_plan(plan_text: str, *, required_steps: int = 2) -> VerificationReport:
    report = VerificationReport(ok=True, task="planning")
    lines = [ln.strip() for ln in plan_text.splitlines() if ln.strip()]
    numbered = [ln for ln in lines if re.match(r"^(\d+[\).\]]|[-*])", ln)]
    report.checks.append("plan_steps")
    if len(numbered) < required_steps:
        report.failures.append(f"plan: expected >= {required_steps} steps, found {len(numbered)}")
    if not plan_text.strip():
        report.failures.append("plan: empty")
    report.ok = not report.failures
    report.confidence = _confidence_from_evidence(report.ok, report.checks, report.failures)
    return report


def verify_file_ops(expected_files: list[str], actual_changed: list[str]) -> VerificationReport:
    report = VerificationReport(ok=True, task="file_ops")
    report.checks.append("expected_files")
    missing = [f for f in expected_files if f not in actual_changed]
    if missing:
        report.failures.append(f"missing expected changes: {', '.join(missing[:5])}")
    unexpected = [f for f in actual_changed if f not in expected_files and not any(f.endswith(x) for x in (".pyc", ".log"))]
    if len(unexpected) > 3:
        report.failures.append(f"unexpected files changed: {', '.join(unexpected[:5])}")
    report.ok = not report.failures
    report.confidence = _confidence_from_evidence(report.ok, report.checks, report.failures)
    return report


def verify_research(text: str) -> VerificationReport:
    report = VerificationReport(ok=True, task="research")
    report.checks.append("sources")
    has_source = bool(re.search(r"https?://|source:|citation|\[[\d]+\]", text, re.I))
    has_unverified = "unverified" in text.lower()
    if not has_source and not has_unverified:
        report.failures.append("research: no sources or unverified disclaimer")
    report.checks.append("claims")
    if len(text.split()) < 20:
        report.failures.append("research: answer too thin")
    report.ok = not report.failures
    report.confidence = _confidence_from_evidence(report.ok, report.checks, report.failures)
    return report


def run_verification(
    text: str,
    user_text: str,
    task: TaskClass,
    *,
    project_root: Path | None = None,
) -> VerificationReport:
    """Task-specific verification entry point."""
    if task in {TaskClass.CODING, TaskClass.DEBUGGING, TaskClass.AGENTIC_EXECUTION}:
        return verify_coding(text, user_text, project_root=project_root)
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH}:
        return verify_research(text)
    if task == TaskClass.PLANNING:
        return verify_plan(text)
    if task in {TaskClass.EXTRACTION, TaskClass.CLASSIFICATION}:
        return verify_structured(text)
    base: VerifyReport = verify_output(text, user_text, task)
    return VerificationReport(
        ok=base.ok,
        task=task.value,
        checks=list(base.checks),
        failures=list(base.failures),
        repaired=base.repaired,
        confidence=_confidence_from_evidence(base.ok, base.checks, base.failures),
    )


def quality_gate(
    text: str,
    user_text: str,
    task: TaskClass,
    *,
    min_confidence: float = 0.55,
    project_root: Path | None = None,
) -> tuple[bool, VerificationReport]:
    """Final answer quality gate before returning to user."""
    report = run_verification(text, user_text, task, project_root=project_root)
    if not report.ok:
        return False, report
    if report.confidence < min_confidence:
        report.failures.append(f"confidence {report.confidence:.2f} below {min_confidence:.2f}")
        report.ok = False
    lower = user_text.lower()
    if "json" in lower and "json" not in report.checks:
        struct = verify_structured(text)
        if not struct.ok:
            report.failures.extend(struct.failures)
            report.ok = False
    return report.ok, report
