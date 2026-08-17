from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from aihq.paths import CONVERSATION_STATE
from aihq.types import Emotion, Intent


@dataclass
class ConversationState:
    topic: str = ""
    current_goal: str = ""
    open_threads: list[str] = field(default_factory=list)
    unfinished_questions: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    emotional_tone: str = "neutral"
    execution_state: str = "idle"


def load_state(path: Path | None = None) -> ConversationState:
    target = path or CONVERSATION_STATE
    if not target.exists():
        return ConversationState()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ConversationState()
    allowed = {key: raw[key] for key in ConversationState.__dataclass_fields__ if key in raw}
    return ConversationState(**allowed)


def save_state(state: ConversationState, path: Path | None = None) -> None:
    target = path or CONVERSATION_STATE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(asdict(state), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def update_state(state: ConversationState, user_text: str, intent: Intent, emotion: Emotion) -> ConversationState:
    text = user_text.strip()
    state.current_goal = intent.actual_goal[:240]
    state.emotional_tone = emotion.value
    if len(text) >= 12:
        state.topic = text[:80]
    lower = text.lower()
    if "?" in text and len(text) < 180:
        if text not in state.unfinished_questions:
            state.unfinished_questions = (state.unfinished_questions + [text])[-4:]
    if any(token in lower for token in ("we decided", "decision:", "ship", "won't do")):
        state.decisions = (state.decisions + [text[:160]])[-6:]
        state.execution_state = "decided"
    if any(token in lower for token in ("continue", "next", "blocker", "stuck")):
        state.open_threads = (state.open_threads + [text[:120]])[-5:]
        state.execution_state = "in_progress"
    return state


def compact(state: ConversationState) -> str:
    if not state.topic and not state.current_goal:
        return ""
    parts = [
        f"topic={state.topic}" if state.topic else "",
        f"goal={state.current_goal}" if state.current_goal else "",
        f"tone={state.emotional_tone}",
        f"exec={state.execution_state}",
    ]
    if state.open_threads:
        parts.append("open: " + " | ".join(state.open_threads[-3:]))
    if state.decisions:
        parts.append("decided: " + " | ".join(state.decisions[-2:]))
    return "Conversation state: " + "; ".join(p for p in parts if p)
