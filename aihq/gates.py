"""Quality gates and cheapest sufficient review level."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from aihq.playbook import should_escalate
from aihq.types import Complexity, ReviewLevel, TaskClass
from aihq.verifier import quality_gate, run_verification

QUALITY_TO_THRESHOLD = {
    "low": 0.55,
    "normal": 0.70,
    "high": 0.85,
    "critical": 0.92,
}


@dataclass
class GateDecision:
    required: str
    threshold: float
    draft_score: float | None
    passed: bool
    escalate: bool
    review_level: str
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def threshold_for(quality: str) -> float:
    return QUALITY_TO_THRESHOLD.get(quality, 0.70)


def choose_review_level(
    *,
    quality: str,
    complexity: Complexity,
    deterministic_ok: bool,
    local_available: bool = False,
) -> ReviewLevel:
    if deterministic_ok:
        return ReviewLevel.DETERMINISTIC
    if quality in {"low", "normal"} and complexity == Complexity.SIMPLE:
        return ReviewLevel.LOCAL if local_available else ReviewLevel.DETERMINISTIC
    if quality == "normal":
        return ReviewLevel.CHEAP_CLOUD
    if quality == "high":
        return ReviewLevel.STRONG
    if quality == "critical":
        return ReviewLevel.PREMIUM
    return ReviewLevel.CHEAP_CLOUD


def evaluate_gate(
    text: str,
    user_text: str,
    task: TaskClass,
    *,
    quality: str,
    complexity: Complexity,
    tests_failed: bool = False,
) -> GateDecision:
    threshold = threshold_for(quality)
    report = run_verification(text, user_text, task)
    score = float(report.confidence)
    passed = report.ok and score >= threshold
    escalate = (not passed) or should_escalate(quality=quality, complexity=complexity, failed=not report.ok, tests_failed=tests_failed)
    review = choose_review_level(quality=quality, complexity=complexity, deterministic_ok=task in {TaskClass.CALCULATION, TaskClass.TRIVIAL})
    reason = "meets required quality" if passed else f"draft {score:.0%} below {threshold:.0%} threshold"
    return GateDecision(
        required=quality,
        threshold=threshold,
        draft_score=round(score, 4),
        passed=passed,
        escalate=escalate and not passed,
        review_level=review.value,
        reason=reason,
    )


def gate_from_plan(quality: str, complexity: Complexity, *, deterministic: bool) -> dict[str, Any]:
    threshold = threshold_for(quality)
    review = choose_review_level(quality=quality, complexity=complexity, deterministic_ok=deterministic)
    return {
        "required": quality,
        "threshold": threshold,
        "review_level": review.value,
        "escalate_if_below": threshold,
        "note": "Draft score is measured after execution; this is the planned gate.",
    }


# Keep the verifier helper imported for callers that already used quality_gate.
__all__ = ["GateDecision", "choose_review_level", "evaluate_gate", "gate_from_plan", "quality_gate", "threshold_for"]
