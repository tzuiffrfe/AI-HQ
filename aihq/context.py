from __future__ import annotations

from aihq.prompts import CompiledPrompt, compile_prompt
from aihq.types import (
    Complexity,
    Intent,
    MemoryRecord,
    PersonalityState,
    TaskClass,
    TaskMode,
)


def complexity_budget(task: TaskClass, intent: Intent, user_text: str) -> Complexity:
    if task in {TaskClass.CASUAL, TaskClass.CONVERSATION, TaskClass.TRIVIAL, TaskClass.CALCULATION} and len(user_text) < 180 and intent.desired_depth < 0.5:
        return Complexity.SIMPLE
    if task in {TaskClass.DEEP_RESEARCH, TaskClass.ARCHITECTURE, TaskClass.AGENTIC_EXECUTION, TaskClass.DEBUGGING, TaskClass.SECURITY}:
        return Complexity.COMPLEX
    if intent.desired_depth >= 0.75 or len(user_text) > 400:
        return Complexity.COMPLEX
    return Complexity.MEDIUM


def task_mode_for(task: TaskClass) -> TaskMode:
    mapping = {
        TaskClass.CASUAL: TaskMode.CHAT,
        TaskClass.CONVERSATION: TaskMode.CHAT,
        TaskClass.BRAINSTORM: TaskMode.THINK,
        TaskClass.CREATIVE: TaskMode.THINK,
        TaskClass.RESEARCH: TaskMode.RESEARCH,
        TaskClass.DEEP_RESEARCH: TaskMode.RESEARCH,
        TaskClass.CODING: TaskMode.CODE,
        TaskClass.REFACTORING: TaskMode.CODE,
        TaskClass.TESTING: TaskMode.CODE,
        TaskClass.GAME_DEVELOPMENT: TaskMode.CODE,
        TaskClass.DEBUGGING: TaskMode.DEBUG,
        TaskClass.ARCHITECTURE: TaskMode.PLAN,
        TaskClass.PLANNING: TaskMode.PLAN,
        TaskClass.AGENTIC_EXECUTION: TaskMode.EXECUTE,
        TaskClass.SUMMARIZATION: TaskMode.REVIEW,
        TaskClass.DATA_ANALYSIS: TaskMode.THINK,
        TaskClass.LEARNING: TaskMode.THINK,
        TaskClass.EXPLANATION: TaskMode.CHAT,
        TaskClass.CALCULATION: TaskMode.CHAT,
        TaskClass.HARDWARE: TaskMode.PLAN,
        TaskClass.SECURITY: TaskMode.REVIEW,
    }
    return mapping.get(task, TaskMode.CHAT)


def context_token_budget(complexity: Complexity, task: TaskClass, *, model_context: int | None = None) -> int:
    if complexity == Complexity.SIMPLE or task in {TaskClass.CLASSIFICATION, TaskClass.TRANSLATION, TaskClass.CASUAL}:
        return 400
    if task in {TaskClass.ARCHITECTURE, TaskClass.DEEP_RESEARCH, TaskClass.AGENTIC_EXECUTION}:
        base = 1800 if complexity == Complexity.COMPLEX else 1200
    elif complexity == Complexity.COMPLEX:
        base = 1400
    else:
        base = 900
    if model_context and model_context < 2048:
        return min(base, 600)
    return base


def compact_tool_results(tool_results: str, *, max_chars: int = 800) -> str:
    text = (tool_results or "").strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 24].rstrip() + "\n[tool output truncated]"


def compress_history(conversation: list[dict[str, str]], keep: int = 6) -> list[dict[str, str]]:
    if len(conversation) <= keep:
        return conversation
    older = conversation[:-keep]
    digest = " | ".join((m.get("content") or "")[:80] for m in older if m.get("role") == "user")
    return [{"role": "system", "content": f"Earlier (compressed): {digest[:400]}"}] + conversation[-keep:]


def assemble(
    *,
    personality: PersonalityState,
    personality_text: str,
    intent: Intent,
    memories: list[MemoryRecord],
    conversation: list[dict[str, str]],
    task: TaskClass,
    mode: TaskMode,
    tool_results: str = "",
    token_budget: int = 900,
    skills: list[str] | None = None,
    skill_policy: str = "",
    conversation_state: str = "",
) -> list[dict[str, str]]:
    compiled = compile_assembly(
        personality=personality,
        personality_text=personality_text,
        intent=intent,
        memories=memories,
        conversation=conversation,
        task=task,
        mode=mode,
        tool_results=tool_results,
        token_budget=token_budget,
        skills=skills,
        skill_policy=skill_policy,
        conversation_state=conversation_state,
    )
    return compiled.messages


def compile_assembly(
    *,
    personality: PersonalityState,
    personality_text: str,
    intent: Intent,
    memories: list[MemoryRecord],
    conversation: list[dict[str, str]],
    task: TaskClass,
    mode: TaskMode,
    tool_results: str = "",
    token_budget: int = 900,
    skills: list[str] | None = None,
    skill_policy: str = "",
    conversation_state: str = "",
) -> CompiledPrompt:
    return compile_prompt(
        personality=personality,
        personality_compact=personality_text,
        intent=intent,
        memories=memories,
        conversation=conversation,
        task=task,
        mode=mode,
        tool_results=tool_results,
        skills=skills,
        skill_policy=skill_policy,
        conversation_state=conversation_state,
        token_budget=token_budget,
    )
