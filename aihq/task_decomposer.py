"""Task decomposition: break difficult work into focused subtasks before generation."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from enum import Enum

from aihq.intent import classify_coding_work
from aihq.types import Complexity, TaskClass


class TaskDifficulty(str, Enum):
    TRIVIAL = "trivial"
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    VERY_HARD = "very_hard"


@dataclass
class SubTask:
    id: str
    description: str
    requires_llm: bool
    model: str | None  # qwen | muse | deterministic
    role: str
    depends_on: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DecompositionResult:
    goal: str
    output_required: str
    missing_info: list[str]
    subtasks: list[SubTask]
    difficulty: TaskDifficulty

    def to_dict(self) -> dict:
        return {
            "goal": self.goal,
            "output_required": self.output_required,
            "missing_info": self.missing_info,
            "subtasks": [s.to_dict() for s in self.subtasks],
            "difficulty": self.difficulty.value,
        }


_CODING_VERBS = re.compile(
    r"\b(fix|debug|implement|refactor|add|remove|update|migrate|write|create|patch|repair)\b",
    re.I,
)
_FILE_HINT = re.compile(r"[\w./\\-]+\.(py|ts|tsx|js|jsx|go|rs|md|yaml|yml|json|gd)\b", re.I)


def estimate_difficulty(
    user_text: str,
    task: TaskClass,
    complexity: Complexity,
    *,
    file_count: int = 0,
) -> TaskDifficulty:
    """Heuristic task difficulty from task class, complexity, and surface signals."""
    words = len(user_text.split())
    has_files = bool(_FILE_HINT.search(user_text))
    coding_work = classify_coding_work(user_text) if task.value in {"coding", "debugging", "architecture"} else ""

    score = 0
    if complexity == Complexity.SIMPLE:
        score += 0
    elif complexity == Complexity.MEDIUM:
        score += 2
    else:
        score += 4

    if task in {TaskClass.ARCHITECTURE, TaskClass.AGENTIC_EXECUTION, TaskClass.DEEP_RESEARCH}:
        score += 3
    elif task in {TaskClass.CODING, TaskClass.DEBUGGING, TaskClass.PLANNING}:
        score += 2
    elif task in {TaskClass.RESEARCH, TaskClass.DATA_ANALYSIS}:
        score += 1

    if coding_work in {"multi_file_feature", "refactor", "architecture", "agentic_project_work"}:
        score += 3
    elif coding_work in {"feature", "debug", "small_bug"}:
        score += 1

    if words > 120:
        score += 2
    elif words > 50:
        score += 1
    if has_files or file_count > 2:
        score += 1
    if file_count > 5:
        score += 2
    if _CODING_VERBS.search(user_text) and has_files:
        score += 1

    if score <= 1:
        return TaskDifficulty.TRIVIAL
    if score <= 3:
        return TaskDifficulty.EASY
    if score <= 5:
        return TaskDifficulty.MEDIUM
    if score <= 7:
        return TaskDifficulty.HARD
    return TaskDifficulty.VERY_HARD


def _output_required(task: TaskClass, user_text: str) -> str:
    lower = user_text.lower()
    if task in {TaskClass.CODING, TaskClass.DEBUGGING}:
        return "working code or minimal fix with explanation"
    if task == TaskClass.SUMMARIZATION:
        return "concise summary at requested length"
    if task == TaskClass.CLASSIFICATION:
        return "single label or short JSON classification"
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH}:
        return "synthesized answer with source awareness"
    if task == TaskClass.PLANNING:
        return "ordered actionable plan"
    if task == TaskClass.ARCHITECTURE:
        return "architecture decision with tradeoffs"
    if "json" in lower:
        return "valid JSON matching request"
    return "direct answer to the user request"


def _missing_info(user_text: str, task: TaskClass) -> list[str]:
    missing: list[str] = []
    lower = user_text.lower()
    if task in {TaskClass.CODING, TaskClass.DEBUGGING}:
        if not _FILE_HINT.search(user_text):
            missing.append("target file or module not specified")
        if "error" not in lower and "fail" not in lower and "bug" not in lower:
            if task == TaskClass.DEBUGGING:
                missing.append("failure symptom or stack trace not provided")
    if task == TaskClass.ARCHITECTURE and len(user_text.split()) < 15:
        missing.append("constraints and scale not specified")
    return missing


def _coding_subtasks(user_text: str, difficulty: TaskDifficulty) -> list[SubTask]:
    steps: list[SubTask] = [
        SubTask("inspect", "Inspect authentication and related configuration", True, "muse", "muse_retriever"),
        SubTask("identify", "Identify root cause from code and errors", True, "qwen", "qwen_debugger", ["inspect"]),
        SubTask("plan", "Formulate minimal fix plan", True, "qwen", "qwen_architect", ["identify"]),
        SubTask("implement", "Apply targeted code changes", True, "qwen", "qwen_coder", ["plan"]),
        SubTask("verify", "Run tests/typecheck/lint", False, "deterministic", "verifier", ["implement"]),
        SubTask("repair", "Repair failures from verification", True, "qwen", "qwen_debugger", ["verify"]),
        SubTask("summarize", "Summarize changes for user", True, "muse", "muse_summarizer", ["repair"]),
    ]
    if difficulty in {TaskDifficulty.EASY, TaskDifficulty.TRIVIAL}:
        return [
            SubTask("solve", "Solve the coding task directly", True, "qwen", "qwen_coder"),
            SubTask("verify", "Syntax check output", False, "deterministic", "verifier", ["solve"]),
        ]
    if difficulty == TaskDifficulty.MEDIUM:
        return [
            SubTask("prepare", "Retrieve and compress relevant context", True, "muse", "muse_context_compressor"),
            SubTask("implement", "Implement fix", True, "qwen", "qwen_coder", ["prepare"]),
            SubTask("verify", "Run deterministic checks", False, "deterministic", "verifier", ["implement"]),
        ]
    return steps


def _generic_subtasks(task: TaskClass, difficulty: TaskDifficulty) -> list[SubTask]:
    if difficulty == TaskDifficulty.TRIVIAL:
        return [SubTask("answer", "Answer directly", True, "muse", "muse_summarizer")]
    if difficulty == TaskDifficulty.EASY:
        return [SubTask("answer", "Answer with light reasoning", True, "muse", "muse_summarizer")]
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH}:
        return [
            SubTask("retrieve", "Gather relevant sources and facts", False, "deterministic", "retriever"),
            SubTask("extract", "Extract key facts from sources", True, "muse", "muse_summarizer", ["retrieve"]),
            SubTask("synthesize", "Synthesize answer with citations", True, "qwen", "qwen_reasoner", ["extract"]),
            SubTask("verify", "Check claim/source alignment", False, "deterministic", "verifier", ["synthesize"]),
        ]
    if task == TaskClass.PLANNING:
        return [
            SubTask("draft", "Draft plan outline", True, "muse", "muse_planner"),
            SubTask("refine", "Refine plan with dependencies", True, "qwen", "qwen_architect", ["draft"]),
        ]
    return [
        SubTask("prepare", "Prepare compact context", True, "muse", "muse_context_compressor"),
        SubTask("solve", "Solve the task", True, "qwen", "qwen_reasoner", ["prepare"]),
        SubTask("verify", "Verify output structure", False, "deterministic", "verifier", ["solve"]),
    ]


def decompose_task(user_text: str, task: TaskClass, complexity: Complexity, *, file_count: int = 0) -> DecompositionResult:
    """Break a user task into executable subtasks with model/role assignments."""
    difficulty = estimate_difficulty(user_text, task, complexity, file_count=file_count)
    if task in {TaskClass.CODING, TaskClass.DEBUGGING} or (
        task == TaskClass.AGENTIC_EXECUTION and _CODING_VERBS.search(user_text)
    ):
        subtasks = _coding_subtasks(user_text, difficulty)
    else:
        subtasks = _generic_subtasks(task, difficulty)
    return DecompositionResult(
        goal=user_text.strip()[:500],
        output_required=_output_required(task, user_text),
        missing_info=_missing_info(user_text, task),
        subtasks=subtasks,
        difficulty=difficulty,
    )
