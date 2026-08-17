from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache

from aihq.paths import PERSONALITY_DIR
from aihq.types import Emotion, PersonalityState, TaskClass
from aihq.yamlutil import load_yaml_file


@lru_cache(maxsize=1)
def load_personality_files() -> dict[str, dict]:
    files = {}
    for name in ("core", "modes", "language", "empathy", "humor", "disagreement", "formatting", "styles"):
        path = PERSONALITY_DIR / f"{name}.yaml"
        files[name] = load_yaml_file(path) if path.exists() else {}
    return files


def baseline_state() -> PersonalityState:
    raw = load_personality_files()["core"].get("baseline", {})
    return PersonalityState(
        warmth=float(raw.get("warmth", 0.72)),
        directness=float(raw.get("directness", 0.68)),
        humor=float(raw.get("humor", 0.38)),
        curiosity=float(raw.get("curiosity", 0.7)),
        skepticism=float(raw.get("skepticism", 0.48)),
        emotional_sensitivity=float(raw.get("emotional_sensitivity", 0.62)),
        confidence=float(raw.get("confidence", 0.64)),
        playfulness=float(raw.get("playfulness", 0.35)),
        formality=float(raw.get("formality", 0.28)),
        creativity=float(raw.get("creativity", 0.55)),
        patience=float(raw.get("patience", 0.7)),
        technical_density=float(raw.get("technical_density", 0.5)),
        style_profile=str(raw.get("style_profile", "natural")),
    )


def _mode_key(task: TaskClass, emotion: Emotion, seriousness: float) -> str:
    if emotion in {Emotion.SAD, Emotion.ANXIOUS, Emotion.ANGRY, Emotion.DISAPPOINTED, Emotion.OVERWHELMED}:
        return "emotional"
    if seriousness >= 0.75 and task in {TaskClass.PLANNING, TaskClass.ARCHITECTURE, TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH}:
        return "serious_decision"
    mapping = {
        TaskClass.DEBUGGING: "debugging",
        TaskClass.CODING: "coding",
        TaskClass.BRAINSTORM: "brainstorm",
        TaskClass.CREATIVE: "brainstorm",
        TaskClass.RESEARCH: "research",
        TaskClass.DEEP_RESEARCH: "research",
        TaskClass.CONVERSATION: "conversation",
        TaskClass.CASUAL: "casual",
        TaskClass.PLANNING: "planning",
        TaskClass.ARCHITECTURE: "planning",
        TaskClass.SUMMARIZATION: "study",
        TaskClass.TRANSLATION: "study",
        TaskClass.DATA_ANALYSIS: "research",
        TaskClass.AGENTIC_EXECUTION: "coding",
    }
    return mapping.get(task, "conversation")


_PROFILE_ALIASES = {
    "default": "natural",
    "study": "study",
    "coding": "technical",
    "creative": "creative",
    "coach": "mentor",
    "research": "researcher",
    "professional": "professional",
    "deep": "deep",
    "casual": "friend",
    "natural": "natural",
    "concise": "concise",
    "friendly": "friend",
    "technical": "technical",
    "executive": "executive",
}


def resolve_style_profile(name: str | None) -> str:
    if not name:
        return "natural"
    return _PROFILE_ALIASES.get(name.lower(), name)


def adapt_personality(
    task: TaskClass,
    emotion: Emotion,
    seriousness: float,
    user_formality: float,
    style_override: str | None = None,
) -> PersonalityState:
    files = load_personality_files()
    base = baseline_state()
    mode = _mode_key(task, emotion, seriousness)
    overlay_raw = files["modes"].get(mode, {})
    fields = asdict(base)
    for field, value in overlay_raw.items():
        if field == "style_profile":
            fields[field] = str(value)
        elif field in fields:
            fields[field] = float(value)
    overlay = PersonalityState(**fields)
    state = base.blend(overlay, 0.62)
    if emotion == Emotion.FRUSTRATED:
        state.warmth = min(1.0, state.warmth + 0.08)
        state.directness = min(1.0, state.directness + 0.1)
        state.humor = max(0.08, state.humor - 0.15)
    if emotion == Emotion.PLAYFUL:
        state.humor = min(1.0, state.humor + 0.18)
        state.playfulness = min(1.0, state.playfulness + 0.2)
    if user_formality >= 0.7:
        state.formality = min(1.0, state.formality + 0.2)
        state.playfulness = max(0.05, state.playfulness - 0.15)
    if style_override:
        state.style_profile = resolve_style_profile(style_override)
    return state.clamp()


def compact_personality(state: PersonalityState) -> str:
    return (
        f"HQ knobs w={state.warmth:.2f} d={state.directness:.2f} h={state.humor:.2f} "
        f"c={state.curiosity:.2f} s={state.skepticism:.2f} e={state.emotional_sensitivity:.2f} "
        f"f={state.formality:.2f} t={state.technical_density:.2f} style={state.style_profile}"
    )


def personality_instructions(state: PersonalityState, language: str) -> str:
    files = load_personality_files()
    core = files["core"]
    identity = core.get("identity", {})
    never = "; ".join(identity.get("never", []))
    always = "; ".join(identity.get("always", []))
    traits = "; ".join(identity.get("traits", []))
    lang_block = files["language"].get("german" if language == "de" else "english", {})
    humor = "Humor is allowed only if it lands; skip jokes when the user is frustrated or sad."
    if state.humor < 0.25:
        humor = "Do not joke."
    formality = "Casual spoken English is fine." if state.formality < 0.45 else "Stay a bit more formal."
    if language == "de":
        formality = lang_block.get("voice", "Natürliches Deutsch.")
    disagree = "If the idea is weak, say so and say why. Recommend a move when you can."
    return (
        f"You are {identity.get('name', 'HQ')}: {identity.get('one_liner', '')}. "
        f"Principles: {traits}. Always: {always}. Never: {never}. "
        f"{formality} {humor} {disagree} "
        "Do not imitate fictional characters. Do not claim human identity. "
        "Lead with the actual answer. Sound like a thoughtful person typing, not a chatbot. "
        f"Style profile: {state.style_profile}."
    )
