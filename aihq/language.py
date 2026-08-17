from __future__ import annotations

import re

from aihq.paths import PERSONALITY_DIR
from aihq.types import Emotion, FormatMode, PersonalityState, Stance, TaskClass
from aihq.yamlutil import load_yaml_file

_OPENERS = re.compile(
    r"^(certainly!|absolutely!|of course!|great question!|that's a fascinating question[^.]*\.|i'd be happy to help[^.]*\.)\s*",
    re.I,
)
_CLOSERS = re.compile(
    r"(\n+)?(let me know if you (want|need|would like).+|i hope this helps!?|feel free to (ask|reach out).+)$",
    re.I,
)
_FILLER = (
    "it's important to note that ",
    "it is important to note that ",
    "here are the key points",
    "in conclusion, ",
    "in conclusion,",
    "in conclusion",
    "to summarize, ",
    "as an ai, ",
    "as a language model, ",
    "in today's fast-paced ",
    "delve into ",
    "furthermore, ",
    "moreover, ",
    "additionally, ",
    "that said, it's worth noting ",
)
_PRAISE = re.compile(r"\b(that's (a )?great (question|idea)|you're (absolutely )?right|excellent point)\b", re.I)
_CONTRACTIONS = (
    (r"\bI am\b", "I'm"),
    (r"\bdo not\b", "don't"),
    (r"\bdoes not\b", "doesn't"),
    (r"\bcannot\b", "can't"),
    (r"\bit is\b", "it's"),
    (r"\byou are\b", "you're"),
    (r"\bwe are\b", "we're"),
    (r"\bthat is\b", "that's"),
    (r"\bI would\b", "I'd"),
    (r"\bI will\b", "I'll"),
)


def choose_format(task: TaskClass, text: str, emotion: Emotion) -> FormatMode:
    lower = text.lower()
    if emotion in {Emotion.SAD, Emotion.ANXIOUS, Emotion.FRUSTRATED} and task in {TaskClass.CASUAL, TaskClass.CONVERSATION}:
        return FormatMode.CONVERSATIONAL
    if task in {TaskClass.CASUAL, TaskClass.CONVERSATION}:
        return FormatMode.CONVERSATIONAL
    if task == TaskClass.BRAINSTORM or "ideas" in lower:
        return FormatMode.BRAINSTORM
    if any(token in lower for token in ("compare", "vs", "versus", "which laptop")):
        return FormatMode.COMPARISON_TABLE
    if any(token in lower for token in ("steps", "how do i", "procedure")):
        return FormatMode.NUMBERED_STEPS
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH}:
        return FormatMode.RESEARCH
    if task in {TaskClass.CODING, TaskClass.DEBUGGING, TaskClass.ARCHITECTURE}:
        return FormatMode.TECHNICAL
    if task == TaskClass.PLANNING:
        return FormatMode.MIXED
    return FormatMode.PARAGRAPHS


def naturalize(text: str, state: PersonalityState, language: str, format_mode: FormatMode) -> str:
    body = text.strip()
    for _ in range(6):
        nxt = _OPENERS.sub("", body).strip()
        nxt = _CLOSERS.sub("", nxt).strip()
        for filler in _FILLER:
            nxt = re.sub(re.escape(filler), "", nxt, flags=re.I)
        nxt = re.sub(r"(?i)\b(great question!|absolutely!|certainly!|of course!)\s*", "", nxt)
        nxt = re.sub(r"(?i)i'd be happy to help[^.]*\.\s*", "", nxt)
        nxt = re.sub(r"(?i)\bin conclusion,?\s*", "", nxt)
        nxt = nxt.strip(" \n,")
        if nxt == body:
            break
        body = nxt
    if state.formality < 0.55:
        for pattern, repl in _CONTRACTIONS:
            body = re.sub(pattern, repl, body)
    body = _PRAISE.sub("", body)
    body = re.sub(r" {2,}", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    body = re.sub(r"^\s*\.\s*", "", body)
    if format_mode == FormatMode.CONVERSATIONAL:
        body = _soften_heading_spam(body)
    body = _trim_em_dashes(body, budget=1)
    if language == "de":
        body = body.replace("At the end of the day", "Unterm Strich")
    return body.strip()


def _soften_heading_spam(text: str) -> str:
    lines = text.splitlines()
    heading_lines = [line for line in lines if line.startswith("## ") or line.startswith("### ")]
    if len(heading_lines) >= 3 and len(lines) < 24:
        return "\n".join(line.lstrip("#").strip() for line in lines if line.strip())
    return text


def _trim_em_dashes(text: str, budget: int) -> str:
    parts = text.split("—")
    if len(parts) - 1 <= budget:
        return text
    rebuilt = parts[0]
    for index, part in enumerate(parts[1:], start=1):
        rebuilt += ("—" if index <= budget else ",") + part
    return rebuilt


def empathy_prefix(emotion: Emotion, user_text: str) -> str:
    lower = user_text.lower()
    if emotion == Emotion.FRUSTRATED:
        if "config" in lower:
            return "Yeah, spending hours on something and then discovering the problem was one stupid config setting is brutal. "
        return "Yeah, I can see why that's annoying. "
    if emotion == Emotion.OVERWHELMED:
        return "That's a lot to hold at once. Let's shrink it. "
    if emotion == Emotion.SAD:
        return "That's a heavy one. I'll keep this straightforward. "
    if emotion == Emotion.ANXIOUS:
        return "Okay — one concrete next step, not a pile of options. "
    if emotion == Emotion.CONFUSED:
        return "Fair. This part is easy to mix up. "
    return ""


def stance_prefix(stance: Stance, state: PersonalityState) -> str:
    if state.directness < 0.4:
        return ""
    mapping = {
        Stance.AGREE: "",
        Stance.MOSTLY_AGREE: "Mostly yes, with one caveat. ",
        Stance.MIXED: "Mixed. The core can work; some of the surrounding plan doesn't. ",
        Stance.UNCERTAIN: "I'm not sure yet. ",
        Stance.DISAGREE: "I don't think that's the best approach. ",
        Stance.STRONGLY_DISAGREE: "No. That plan has a real failure mode. ",
    }
    return mapping[stance]


def humor_allowed(state: PersonalityState, emotion: Emotion) -> bool:
    if emotion in {Emotion.SAD, Emotion.ANXIOUS, Emotion.ANGRY, Emotion.OVERWHELMED}:
        return False
    return state.humor >= 0.25 and state.playfulness >= 0.15


def informal_ok(user_text: str, state: PersonalityState) -> bool:
    if state.formality >= 0.6:
        return False
    lower = user_text.lower()
    return any(token in lower for token in ("yeah", "gonna", "wanna", "lol", "kinda", "pretty much", "eh "))


def apply_communication_layer(
    draft: str,
    user_text: str,
    state: PersonalityState,
    emotion: Emotion,
    stance: Stance,
    format_mode: FormatMode,
    language: str,
) -> str:
    body = naturalize(draft, state, language, format_mode)
    prefix = ""
    if emotion in {Emotion.FRUSTRATED, Emotion.SAD, Emotion.ANXIOUS, Emotion.OVERWHELMED, Emotion.CONFUSED} or state.emotional_sensitivity >= 0.55:
        prefix += empathy_prefix(emotion, user_text)
    if stance in {Stance.DISAGREE, Stance.STRONGLY_DISAGREE, Stance.MIXED} and state.directness >= 0.5:
        if not body.lower().startswith(("no", "i don't", "mixed", "honestly")):
            prefix += stance_prefix(stance, state)
    combined = (prefix + body).strip()
    if format_mode == FormatMode.CONVERSATIONAL and combined.count("\n- ") >= 5:
        combined = re.sub(r"\n- ", " ", combined)
    return combined.strip()


def naturalness_flags(text: str) -> list[str]:
    flags: list[str] = []
    lower = text.lower()
    if _OPENERS.match(text):
        flags.append("canned_opener")
    if _CLOSERS.search(text):
        flags.append("canned_closer")
    if text.count("## ") >= 3:
        flags.append("excessive_headings")
    if text.count("\n- ") >= 8:
        flags.append("choppy_lists")
    if any(token in lower for token in ("certainly!", "absolutely!", "great question")):
        flags.append("fake_enthusiasm")
    if "as an ai" in lower:
        flags.append("awkward_ai_terminology")
    if text.count("—") > 3:
        flags.append("em_dash_overuse")
    if lower.count("it's important to note") or lower.count("in conclusion"):
        flags.append("formulaic_transitions")
    return flags


def load_anti_patterns() -> list[str]:
    path = PERSONALITY_DIR / "language.yaml"
    data = load_yaml_file(path)
    return list(data.get("anti_patterns", []))
