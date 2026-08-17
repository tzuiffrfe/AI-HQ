"""Deterministic communication engine. Live drafts pass through here; models do not own voice."""

from __future__ import annotations

import json
import re
from functools import lru_cache

from aihq.language import (
    empathy_prefix,
    naturalize,
    naturalness_flags,
    stance_prefix,
)
from aihq.paths import COMMUNICATION_DIR
from aihq.types import (
    CommunicationResult,
    Emotion,
    FormatMode,
    MemoryRecord,
    PersonalityState,
    Stance,
    TaskClass,
)
from aihq.yamlutil import load_yaml_file

_FENCE = re.compile(r"(```[\s\S]*?```)")
_OFFER = re.compile(r"(?im)^(.*\b(would you like me to|let me know if you|i hope this helps).+)$")
_HEDGE = re.compile(r"\byou may want to consider\b", re.I)
_CORPORATE = re.compile(r"\b(leverage|synergy|going forward|at the end of the day|robust solution)\b", re.I)


@lru_cache(maxsize=1)
def _engine_cfg() -> dict:
    path = COMMUNICATION_DIR / "engine.yaml"
    return load_yaml_file(path) if path.exists() else {}


def conversation_mode(task: TaskClass, emotion: Emotion, intensity: int, user_text: str) -> str:
    lower = user_text.lower()
    if intensity >= 3 and emotion in {Emotion.SAD, Emotion.ANXIOUS, Emotion.OVERWHELMED, Emotion.ANGRY}:
        return "emotional"
    if "asap" in lower or "urgent" in lower or "right now" in lower:
        return "urgent"
    if task in {TaskClass.BRAINSTORM, TaskClass.CREATIVE}:
        return "brainstorming"
    if task in {TaskClass.CODING, TaskClass.DEBUGGING, TaskClass.ARCHITECTURE}:
        return "technical"
    if task in {TaskClass.PLANNING} or "should i" in lower:
        return "decision"
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH, TaskClass.DATA_ANALYSIS}:
        return "analytical"
    if emotion == Emotion.PLAYFUL or intensity <= 1 and "lol" in lower:
        return "playful" if emotion == Emotion.PLAYFUL else "casual"
    if intensity >= 2 and emotion == Emotion.FRUSTRATED:
        return "serious"
    if task in {TaskClass.CASUAL, TaskClass.CONVERSATION}:
        return "casual"
    return "serious"


def response_length(task: TaskClass, user_text: str, desired_depth: float) -> str:
    if len(user_text) < 24 and "?" in user_text:
        return "tiny"
    if task in {TaskClass.CASUAL, TaskClass.CONVERSATION} and desired_depth < 0.45:
        return "short"
    if task == TaskClass.DEEP_RESEARCH:
        return "research"
    if task in {TaskClass.ARCHITECTURE} or desired_depth >= 0.8:
        return "very_deep"
    if task in {TaskClass.CODING, TaskClass.DEBUGGING, TaskClass.PLANNING, TaskClass.RESEARCH}:
        return "deep"
    return "normal"


def _is_json_tool(text: str) -> bool:
    stripped = text.strip()
    if not stripped.startswith("{") and not stripped.startswith("["):
        return False
    try:
        json.loads(stripped)
        return True
    except json.JSONDecodeError:
        return False


def _code_only(text: str) -> bool:
    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```") and stripped.count("```") == 2:
        return True
    prose = _FENCE.sub("", stripped).strip()
    return bool(stripped.startswith("```")) and len(prose) < 12


def map_prose(text: str, transform) -> str:
    pieces = _FENCE.split(text)
    out = []
    for piece in pieces:
        if piece.startswith("```"):
            out.append(piece)
        else:
            out.append(transform(piece))
    return "".join(out)


def _prefers_direct(memories: list[MemoryRecord]) -> bool:
    blob = " ".join(f"{m.key} {m.content}" for m in memories).lower()
    return "direct" in blob or "prefers_directness" in blob


def _direct_transform(prose: str) -> str:
    prose = _HEDGE.sub("The main problem is", prose)
    prose = re.sub(r"\bone thing you may want to consider\b", "The main problem is", prose, flags=re.I)
    return prose


def targeted_rewrite(text: str, reasons: list[str], state: PersonalityState, language: str, format_mode: FormatMode) -> str:
    body = map_prose(text, lambda prose: naturalize(prose, state, language, format_mode))
    if any("formal" in r or "canned" in r for r in reasons):
        body = map_prose(body, lambda p: _CORPORATE.sub("", p))
    if any("verbose" in r or "too long" in r for r in reasons):
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        if len(paragraphs) > 4 and format_mode.value in {"conversational", "paragraphs"}:
            body = "\n\n".join(paragraphs[:3])
    if any("heading" in r or "structured" in r for r in reasons):
        body = re.sub(r"^#{1,3}\s+", "", body, flags=re.M)
    return re.sub(r" {2,}", " ", body).strip()


def should_skip_communicate(
    draft: str,
    task: TaskClass,
    *,
    intensity: int = 0,
    memories: list[MemoryRecord] | None = None,
) -> bool:
    if _is_json_tool(draft) or _code_only(draft):
        return True
    if naturalness_flags(draft) or _HEDGE.search(draft):
        return False
    if intensity >= 1:
        return False
    if memories and _prefers_direct(memories):
        return False
    return task in {
        TaskClass.CODING,
        TaskClass.ARCHITECTURE,
        TaskClass.CLASSIFICATION,
        TaskClass.EXTRACTION,
    }


def communicate(
    draft: str,
    *,
    user_text: str,
    personality: PersonalityState,
    task: TaskClass,
    emotion: Emotion,
    intensity: int,
    stance: Stance,
    format_mode: FormatMode,
    language: str,
    memories: list[MemoryRecord] | None = None,
    desired_depth: float = 0.45,
    already_good: bool = False,
) -> CommunicationResult:
    memories = memories or []
    raw = draft
    mode = conversation_mode(task, emotion, intensity, user_text)
    length = response_length(task, user_text, desired_depth)
    cfg = _engine_cfg()
    modes = cfg.get("conversation_modes") or {}
    mode_cfg = modes.get(mode) or {}
    humor = str(mode_cfg.get("humor") or "none")
    preserved_code = bool(_FENCE.search(raw))
    if _is_json_tool(raw) or _code_only(raw):
        return CommunicationResult(raw, raw, raw, mode, "none", True, [], True, preserved_code, False)
    if should_skip_communicate(raw, task, intensity=intensity, memories=memories):
        flags = naturalness_flags(raw)
        return CommunicationResult(raw, raw, raw, mode, humor, True, list(flags), not flags, preserved_code, False)

    def _prose(chunk: str) -> str:
        text = naturalize(chunk, personality, language, format_mode)
        if _prefers_direct(memories):
            text = _direct_transform(text)
        return text

    normalized = map_prose(raw, _prose)
    prefix = ""
    if intensity >= 2:
        prefix += empathy_prefix(emotion, user_text)
    elif intensity == 1 and emotion == Emotion.FRUSTRATED:
        prefix = "Yeah, that's annoying. "
    if stance in {Stance.DISAGREE, Stance.STRONGLY_DISAGREE, Stance.MIXED} and personality.directness >= 0.5:
        if not normalized.lower().lstrip().startswith(("no", "i don't", "mixed", "honestly")):
            prefix += stance_prefix(stance, personality)
    final = (prefix + normalized).strip() if prefix else normalized.strip()
    if mode in {"casual", "emotional", "playful"} and final.count("\n- ") >= 5:
        final = re.sub(r"\n- ", " ", final)
    final = _OFFER.sub("", final).strip()
    flags = naturalness_flags(final)
    reasons = list(flags)
    if length in {"tiny", "short"} and len(final) > 700:
        reasons.append("too verbose")
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", final) if p.strip()]
        final = "\n\n".join(paragraphs[:2]) if paragraphs else final
    skip = already_good or length == "tiny" or len(final) < 80 or not reasons
    asked = bool(re.search(r"\?\s*$", final)) and "would you like" in final.lower()
    return CommunicationResult(
        raw_draft=raw,
        normalized_draft=normalized,
        final_response=final.strip(),
        mode=mode,
        humor=humor,
        skipped_model_rewrite=skip,
        reasons=reasons,
        already_good=already_good or (not reasons and len(final) < 900),
        preserved_code=preserved_code,
        asked_question=asked,
    )


def persona_metrics(text: str) -> dict[str, float]:
    lower = text.lower()
    flags = naturalness_flags(text)
    return {
        "warmth": 0.7 if any(w in lower for w in ("yeah", "honestly", "that's a lot", "fair")) else 0.45,
        "directness": 0.8 if any(w in lower for w in ("i don't think", "the main problem", "no.", "i'd change")) else 0.5,
        "structure": 0.3 if text.count("## ") >= 3 else 0.75,
        "naturalness": max(0.2, 1.0 - 0.15 * len(flags)),
        "disagreement": 0.8 if any(w in lower for w in ("i don't think", "failure mode", "least convinced")) else 0.3,
        "humor": 0.6 if any(w in lower for w in ("honestly?", "the funny thing")) else 0.3,
        "empathy": 0.8 if any(w in lower for w in ("annoying", "brutal", "that's a lot")) else 0.35,
        "canned": 1.0 if flags else 0.0,
    }
