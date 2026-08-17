from __future__ import annotations

from aihq.types import QualityScores, TaskClass


def attribute_failure(
    scores: QualityScores | None,
    *,
    inference_path: str,
    rewrite: bool,
    task: TaskClass,
    tool_failed: bool = False,
    provider_failed: bool = False,
    prompt_invalid: bool = False,
    malformed: bool = False,
) -> str:
    if provider_failed:
        return "provider"
    if prompt_invalid:
        return "prompt"
    if malformed:
        return "model"
    if scores is None:
        return "unknown"
    if inference_path in {"deterministic", "cache", "transform"} and scores.naturalness >= 0.7:
        return "none"
    if tool_failed:
        return "tool"
    if scores.user_goal_alignment < 0.45:
        return "prompt"
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH} and scores.evidence_quality < 0.45:
        return "research"
    if scores.naturalness < 0.5 or scores.personality_fit < 0.45:
        return "communication"
    if rewrite and scores.correctness < 0.5:
        return "model"
    if scores.context_usage < 0.4:
        return "memory"
    if scores.correctness < 0.5:
        return "model"
    return "none"
