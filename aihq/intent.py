from __future__ import annotations

import re

from aihq.types import Emotion, Intent, Language, Stance, TaskClass, clamp

_DE_MARKERS = ("ä", "ö", "ü", "ß", " und ", " nicht ", " ich ", " das ", " eine ", " der ", " die ")
_FRUSTRATED = ("annoyed", "frustrating", "stuck", "pissed", "this is stupid", "hours on", "nervig", "genervt", "hängt", "feel stupid", "lost the whole afternoon")
_SAD = ("i'm sad", "depressed", "heartbroken", "traurig")
_ANXIOUS = ("anxious", "worried", "panic", "scared", "ängstlich", "sorge")
_OVERWHELMED = ("overwhelmed", "too much", "can't keep up", "überfordert")
_EXCITED = ("let's go", "this is awesome", "hyped", "so excited")
_PLAYFUL = ("lol", "lmao", "haha", "hehe")
_CONFUSED = ("i don't get", "confused", "wait what", "versteh nicht")
_TIRED = ("exhausted", "i'm tired", "no energy")
_ANGRY = ("furious", "outrageous", "wtf")
_CURIOUS = ("what if", "i wonder", "could we")
_FORMAL = ("kindly", "please advise", "regarding", "pursuant")
_TECH = ("typescript", "python", "function", "stack", "repo", "compile", "sql", "api")


def detect_language(text: str) -> Language:
    lower = text.lower()
    hits = sum(1 for token in _DE_MARKERS if token in lower)
    return Language.DE if hits >= 2 else Language.EN


def detect_emotion(text: str) -> Emotion:
    lower = text.lower()
    checks = (
        (Emotion.ANGRY, _ANGRY),
        (Emotion.FRUSTRATED, _FRUSTRATED),
        (Emotion.SAD, _SAD),
        (Emotion.ANXIOUS, _ANXIOUS),
        (Emotion.OVERWHELMED, _OVERWHELMED),
        (Emotion.TIRED, _TIRED),
        (Emotion.CONFUSED, _CONFUSED),
        (Emotion.EXCITED, _EXCITED),
        (Emotion.PLAYFUL, _PLAYFUL),
        (Emotion.CURIOUS, _CURIOUS),
    )
    for emotion, needles in checks:
        if any(needle in lower for needle in needles):
            return emotion
    if "?" in text and len(text) < 80:
        return Emotion.UNCERTAIN
    return Emotion.NEUTRAL


def emotion_intensity(text: str, emotion: Emotion) -> int:
    if emotion == Emotion.NEUTRAL:
        return 0
    lower = text.lower()
    if any(token in lower for token in ("lol", "lmao", "haha")) and emotion in {Emotion.PLAYFUL, Emotion.FRUSTRATED, Emotion.NEUTRAL}:
        return 1
    if any(token in lower for token in ("heartbroken", "panic", "feel stupid", "i lost")):
        return 4 if emotion in {Emotion.SAD, Emotion.ANXIOUS} else 3
    if any(token in lower for token in ("really", "hours on", "so annoyed", "getting really")):
        return 3
    if emotion in {Emotion.FRUSTRATED, Emotion.CONFUSED, Emotion.OVERWHELMED}:
        return 2
    return 1


def classify_task(text: str, mode: str | None = None) -> TaskClass:
    return classify_labels(text, mode)[0]


def classify_labels(text: str, mode: str | None = None) -> list[TaskClass]:
    """Primary class first, then extra tags. Never empty."""
    if mode:
        alias = {
            "CHAT": TaskClass.CONVERSATION,
            "THINK": TaskClass.PLANNING,
            "RESEARCH": TaskClass.RESEARCH,
            "BUILD": TaskClass.CODING,
            "CODE": TaskClass.CODING,
            "DEBUG": TaskClass.DEBUGGING,
            "PLAN": TaskClass.PLANNING,
            "EXECUTE": TaskClass.AGENTIC_EXECUTION,
            "MONITOR": TaskClass.CLASSIFICATION,
            "REVIEW": TaskClass.SUMMARIZATION,
            "LEARN": TaskClass.LEARNING,
        }
        if mode.upper() in alias:
            return [alias[mode.upper()]]
    lower = text.lower()
    rules = (
        (TaskClass.CALCULATION, ("percent of", "% of", "what is 15%", "calculate", "compute 15")),
        (TaskClass.SECURITY, ("security review", "cve", "xss", "sql injection", "rls")),
        (TaskClass.DEBUGGING, ("bug", "error", "stack trace", "fails", "broken", "regression", "stuck", "tests fail")),
        (TaskClass.TESTING, ("write tests", "unit test", "add coverage", "pytest", "npm test")),
        (TaskClass.REFACTORING, ("refactor",)),
        (TaskClass.ARCHITECTURE, ("architecture", "system design", "overhaul")),
        (TaskClass.REPOSITORY_ANALYSIS, ("onboard this repo", "how does this repository", "explain this project")),
        (TaskClass.CODING, ("fix this code", "implement", "typescript", "python", "function", "pr ")),
        (TaskClass.GAME_DEVELOPMENT, ("godot", "gdscript", "gameplay", "game design")),
        (TaskClass.HARDWARE, ("pcb", "datasheet", "firmware", "electronics", "circuit", "robotics")),
        (TaskClass.ELECTRONICS, ("circuit", "schematic", "component selection", "voltage divider")),
        (TaskClass.ROBOTICS, ("robot", "servo", "kinematics")),
        (TaskClass.UI_UX, ("ui/ux", "wireframe", "user flow", "accessibility")),
        (TaskClass.IMAGE_ANALYSIS, ("screenshot", "look at this image", "photo of the board")),
        (TaskClass.DOCUMENT_ANALYSIS, ("pdf", "this document", "datasheet pdf")),
        (TaskClass.LEARNING, ("teach me", "explain like", "quiz me", "socratic")),
        (TaskClass.EXPLANATION, ("explain", "how does", "what does this")),
        (TaskClass.DEEP_RESEARCH, ("research this properly", "multi-source", "adversarial")),
        (TaskClass.RESEARCH, ("research", "sources", "what's the evidence")),
        (TaskClass.COMPARISON, ("compare", "vs ", "versus")),
        (TaskClass.BRAINSTORM, ("ideas", "brainstorm", "what if we")),
        (TaskClass.CREATIVE, ("story", "name this", "write a scene", "worldbuild")),
        (TaskClass.PLANNING, ("plan", "roadmap", "what should i do next")),
        (TaskClass.DOCUMENTATION, ("write docs", "readme", "changelog")),
        (TaskClass.DEPENDENCY_ANALYSIS, ("outdated packages", "npm audit", "dependency")),
        (TaskClass.TRANSLATION, ("translate", "übersetz")),
        (TaskClass.DATA_ANALYSIS, ("csv", "dataset", "analyze these numbers")),
        (TaskClass.AUTOMATION, ("automate", "cron", "script this")),
        (TaskClass.AGENTIC_EXECUTION, ("run the tests", "do it", "execute")),
        (TaskClass.SUMMARIZATION, ("summarize", "tl;dr")),
        (TaskClass.EXTRACTION, ("extract", "pull out the fields")),
        (TaskClass.LOOKUP, ("where is", "which file", "find the symbol")),
        (TaskClass.TRANSFORMATION, ("rename this variable", "pretty print", "convert this json")),
        (TaskClass.WRITING, ("write a paragraph", "draft an email")),
        (TaskClass.SYNTHESIS, ("synthesize", "pull the findings together")),
        (TaskClass.CLASSIFICATION, ("classify", "is this spam")),
        (TaskClass.LOCAL_OFFLINE, ("offline only", "no cloud", "local only")),
    )
    hits: list[TaskClass] = []
    seen: set[TaskClass] = set()
    for task, needles in rules:
        if any(needle in lower for needle in needles) and task not in seen:
            seen.add(task)
            hits.append(task)
    if not hits:
        if len(text) < 140 and not any(token in lower for token in _TECH):
            hits.append(TaskClass.CASUAL if "?" in text or lower.startswith(("do you", "what do you", "is my")) else TaskClass.CONVERSATION)
        else:
            hits.append(TaskClass.CONVERSATION)
    return hits


def analyze_intent(text: str) -> Intent:
    language = detect_language(text)
    lower = text.lower()
    formality = 0.7 if any(token in lower for token in _FORMAL) else 0.25 if any(ch in text for ch in ("'", "lol")) else 0.4
    technical = 0.8 if any(token in lower for token in _TECH) else 0.3
    depth = 0.85 if any(token in lower for token in ("properly", "deep", "thorough", "why")) else 0.45
    if len(text) < 60:
        depth = min(depth, 0.4)
    energy = 0.8 if detect_emotion(text) == Emotion.EXCITED else 0.35 if detect_emotion(text) in {Emotion.TIRED, Emotion.SAD} else 0.55
    seriousness = 0.85 if any(token in lower for token in ("decision", "should i buy", "risk", "deadline", "stupid plan")) else 0.4
    goal = text.strip()
    concern = "avoid regret" if "buy" in lower or "laptop" in lower else "make progress without wasted effort"
    if "idea is actually good" in lower:
        concern = "wants an honest quality check, not cheerleading"
        goal = "independent evaluation of the idea"
    if "stuck" in lower or "annoyed" in lower:
        concern = "wants the blocker gone, not a lecture"
        goal = "find the likely cause and the next fix"
    if "don't know what to do next" in lower or "do next" in lower:
        concern = "decision paralysis"
        goal = "one recommended next action"
    constraints = []
    if "without" in lower:
        constraints.append("respect stated exclusions")
    return Intent(
        literal=text.strip(),
        actual_goal=goal,
        underlying_concern=concern,
        desired_outcome="a useful, honest next step",
        constraints=constraints,
        language=language,
        formality=clamp(formality),
        technical_level=clamp(technical),
        desired_depth=clamp(depth),
        energy=clamp(energy),
        seriousness=clamp(seriousness),
        emotion_intensity=emotion_intensity(text, detect_emotion(text)),
    )


def disagreement_stance(text: str) -> Stance:
    lower = text.lower()
    hype = sum(token in lower for token in ("always", "guaranteed", "no downside", "revolutionary", "everyone will", "just add ai"))
    asking = any(token in lower for token in ("is my plan stupid", "is this actually good", "do you think", "bad idea"))
    if hype >= 2:
        return Stance.STRONGLY_DISAGREE
    if hype == 1 or "overnight" in lower:
        return Stance.DISAGREE
    if asking:
        return Stance.MIXED
    if "i'm not sure" in lower:
        return Stance.UNCERTAIN
    return Stance.UNCERTAIN if "?" in text else Stance.MOSTLY_AGREE


def research_depth(task: TaskClass, text: str) -> int:
    lower = text.lower()
    if task == TaskClass.DEEP_RESEARCH or "adversarial" in lower:
        return 4
    if task == TaskClass.RESEARCH or "research this properly" in lower:
        return 3
    if any(token in lower for token in ("current", "latest", "today", "sources")):
        return 2
    if any(token in lower for token in ("is this true", "verify", "check")):
        return 1
    return 0


def classify_coding_work(text: str) -> str:
    from aihq.types import CodingWork

    lower = text.lower()
    if any(token in lower for token in ("where is", "find the", "which file")):
        return CodingWork.LOOKUP.value
    if any(token in lower for token in ("explain", "what does", "how does this")):
        return CodingWork.EXPLAIN.value
    if any(token in lower for token in ("typo", "rename this", "one-line", "tiny")):
        return CodingWork.TINY_EDIT.value
    if any(token in lower for token in ("architecture", "system design", "overhaul")):
        return CodingWork.ARCHITECTURE.value
    if any(token in lower for token in ("refactor", "extract module")):
        return CodingWork.REFACTOR.value
    if any(token in lower for token in ("multi-file", "across the repo", "several files")):
        return CodingWork.MULTI_FILE.value
    if any(token in lower for token in ("agent", "whole project", "end to end")):
        return CodingWork.AGENTIC.value
    if any(token in lower for token in ("bug", "stack trace", "fails", "regression")):
        return CodingWork.DEBUG.value if "reproduce" in lower or "debug" in lower else CodingWork.SMALL_BUG.value
    if any(token in lower for token in ("implement", "add a", "feature")):
        return CodingWork.FEATURE.value
    return CodingWork.EXPLAIN.value


def user_intent(text: str, task: TaskClass):
    from aihq.types import UserIntent

    lower = text.lower()
    if task in {TaskClass.DEBUGGING}:
        return UserIntent.DEBUGGING
    if task in {TaskClass.CODING, TaskClass.AGENTIC_EXECUTION, TaskClass.ARCHITECTURE}:
        return UserIntent.BUILDING
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH}:
        return UserIntent.RESEARCHING
    if task in {TaskClass.BRAINSTORM, TaskClass.CREATIVE}:
        return UserIntent.CREATING
    if task in {TaskClass.PLANNING}:
        return UserIntent.DECIDING
    if any(w in lower for w in ("learn", "explain", "how does", "what is")):
        return UserIntent.LEARNING
    if any(w in lower for w in ("annoyed", "frustrated", "stuck", "hate this")):
        return UserIntent.VENTING
    if "?" in text:
        return UserIntent.ASKING
    if any(w in lower for w in ("explore", "look at", "check out")):
        return UserIntent.EXPLORING
    return UserIntent.ASKING


_WORD = re.compile(r"[a-z0-9äöüß]+", re.I)
