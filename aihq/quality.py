from __future__ import annotations

from functools import lru_cache

from aihq.language import naturalness_flags
from aihq.paths import COMMUNICATION_DIR
from aihq.types import QualityScores, TaskClass
from aihq.yamlutil import load_yaml_file

WEIGHTS = {
    TaskClass.CODING: {"correctness": 35, "user_goal_alignment": 25, "clarity": 15, "context_usage": 10, "naturalness": 10, "personality_fit": 5},
    TaskClass.DEBUGGING: {"correctness": 35, "user_goal_alignment": 25, "clarity": 15, "context_usage": 10, "naturalness": 10, "personality_fit": 5},
    TaskClass.CONVERSATION: {"naturalness": 25, "context_usage": 20, "personality_fit": 20, "relevance": 20, "clarity": 10, "verbosity": 5},
    TaskClass.CASUAL: {"naturalness": 25, "context_usage": 20, "personality_fit": 20, "relevance": 20, "clarity": 10, "verbosity": 5},
    TaskClass.RESEARCH: {"evidence_quality": 30, "correctness": 25, "clarity": 10, "relevance": 15, "user_goal_alignment": 20},
    TaskClass.DEEP_RESEARCH: {"evidence_quality": 30, "correctness": 25, "clarity": 10, "relevance": 15, "user_goal_alignment": 20},
}


@lru_cache(maxsize=1)
def _judge_cfg() -> dict:
    path = COMMUNICATION_DIR / "judge.yaml"
    return load_yaml_file(path) if path.exists() else {}


def judge(text: str, user_text: str, task: TaskClass, used_memories: int) -> QualityScores:
    flags = naturalness_flags(text)
    naturalness = max(0.15, 1.0 - 0.12 * len(flags))
    verbosity = 0.9 if len(text) < 900 else 0.55 if len(text) < 1800 else 0.3
    if task in {TaskClass.CASUAL, TaskClass.CONVERSATION} and len(text) > 700:
        verbosity -= 0.25
    structure = 0.85
    if task in {TaskClass.CASUAL, TaskClass.CONVERSATION} and text.count("## ") >= 2:
        structure = 0.4
    if task in {TaskClass.CODING, TaskClass.DEBUGGING} and text.count("\n") < 1:
        structure = 0.5
    relevance = 0.8 if any(token in text.lower() for token in user_text.lower().split()[:6]) or len(user_text) < 40 else 0.65
    evidence = 0.7 if "http" in text or "unverified" in text.lower() or task not in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH} else 0.35
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH} and "unverified" in text.lower():
        evidence = 0.6
    personality = 0.85 if not flags else max(0.3, 0.85 - 0.1 * len(flags))
    correctness = 0.7
    if "i don't know" in text.lower() or "unverified" in text.lower():
        correctness = 0.75
    context_usage = 0.8 if used_memories else 0.55
    clarity = 0.8 if len(text.split()) > 8 else 0.5
    goal = 0.8 if text.strip() and not text.lower().startswith("certainly") else 0.2
    empathy = 0.75 if any(w in text.lower() for w in ("annoying", "yeah", "that's a lot", "fair")) else 0.45
    directness = 0.8 if any(w in text.lower() for w in ("i don't", "the main problem", "i'd change", "no.")) else 0.5
    return QualityScores(
        correctness=correctness,
        relevance=relevance,
        naturalness=naturalness,
        clarity=clarity,
        context_usage=context_usage,
        personality_fit=personality,
        structure=structure,
        verbosity=max(0.1, verbosity),
        evidence_quality=evidence,
        user_goal_alignment=goal,
        task_success=goal,
        factuality=correctness,
        empathy=empathy,
        directness=directness,
    )


def score_total(scores: QualityScores, task: TaskClass) -> float:
    weights = WEIGHTS.get(task, WEIGHTS[TaskClass.CONVERSATION])
    return scores.weighted(weights)


def rewrite_decision(scores: QualityScores, task: TaskClass) -> tuple[str, list[str]]:
    cfg = _judge_cfg().get("thresholds") or {}
    already = float(cfg.get("already_good", 0.90))
    targeted = float(cfg.get("targeted", 0.80))
    rewrite_at = float(cfg.get("rewrite", 0.65))
    total = score_total(scores, task)
    reasons = []
    if scores.naturalness < 0.6:
        reasons.append("too formal / canned")
    if scores.structure < 0.5:
        reasons.append("wrong structure for the task")
    if scores.verbosity < 0.45:
        reasons.append("too long")
    if scores.personality_fit < 0.5:
        reasons.append("personality drift")
    if scores.user_goal_alignment < 0.5:
        reasons.append("missed the actual goal")
    if total >= already and not reasons:
        return "already_good", []
    if total >= targeted:
        high = [r for r in reasons if any(token in r for token in ("canned", "goal", "personality", "formal"))]
        return ("targeted" if high else "already_good"), high
    if total >= rewrite_at:
        return "rewrite", reasons
    return "regenerate", reasons


def should_rewrite(scores: QualityScores, task: TaskClass, threshold: float = 0.62) -> tuple[bool, list[str]]:
    decision, reasons = rewrite_decision(scores, task)
    if decision == "already_good":
        return False, []
    total = score_total(scores, task)
    if total >= threshold and decision == "targeted" and not reasons:
        return False, []
    return True, reasons


def rewrite_instructions(reasons: list[str]) -> str:
    return "Rewrite only what failed. Problems: " + "; ".join(reasons) + ". Keep the same facts and code. Lead with the answer. No canned openers or closers."
