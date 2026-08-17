"""Iterative repair: targeted corrections from objective verification failures."""

from __future__ import annotations

from dataclasses import dataclass, field

from aihq.verifier import VerificationReport


@dataclass
class RepairLimits:
    max_repairs: int = 3
    max_tokens: int = 12000
    max_time_s: float = 300.0


@dataclass
class RepairRequest:
    goal: str
    output: str
    failures: list[str]
    context: str
    attempt: int = 1
    relevant_files: list[str] = field(default_factory=list)

    def to_prompt(self) -> str:
        files = ", ".join(self.relevant_files[:6]) if self.relevant_files else "unknown"
        failure_text = "\n".join(f"- {f}" for f in self.failures[:8])
        return (
            f"Original goal:\n{self.goal[:800]}\n\n"
            f"Current output:\n{self.output[:4000]}\n\n"
            f"Verification failures:\n{failure_text}\n\n"
            f"Relevant files: {files}\n\n"
            f"Context:\n{self.context[:3000]}\n\n"
            "Repair ONLY the cause of these failures. Do not regenerate unrelated content."
        )


def should_repair(report: VerificationReport, attempt: int, limits: RepairLimits | None = None) -> bool:
    lim = limits or RepairLimits()
    if report.ok:
        return False
    if attempt > lim.max_repairs:
        return False
    if not report.failures:
        return False
    return True


def build_repair_request(
    goal: str,
    output: str,
    report: VerificationReport,
    context: str,
    *,
    attempt: int = 1,
    relevant_files: list[str] | None = None,
) -> RepairRequest:
    return RepairRequest(
        goal=goal,
        output=output,
        failures=list(report.failures),
        context=context,
        attempt=attempt,
        relevant_files=list(relevant_files or []),
    )


def extract_failure_summary(report: VerificationReport) -> str:
    if not report.failures:
        return "unknown failure"
    return "; ".join(report.failures[:4])
