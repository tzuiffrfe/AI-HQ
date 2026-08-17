"""Workflow selection and workflow-level optimization."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
from typing import Any

from aihq.paths import CONFIG
from aihq.task_decomposer import TaskDifficulty
from aihq.types import Complexity, OperatingMode, TaskClass
from aihq.yamlutil import load_yaml_file


class WorkflowLevel(IntEnum):
    INSTANT = 0
    FAST = 1
    ASSISTED = 2
    DEEP = 3
    MAXIMUM = 4


@dataclass
class WorkflowDefinition:
    name: str
    level: WorkflowLevel
    steps: list[str]
    models: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "level": int(self.level),
            "steps": self.steps,
            "models": self.models,
        }


@lru_cache(maxsize=1)
def _workflow_cfg() -> dict[str, Any]:
    path = CONFIG / "local" / "quality-workflows.yaml"
    return load_yaml_file(path) if path.exists() else {}


def _workflow_from_cfg(name: str) -> WorkflowDefinition | None:
    raw = (_workflow_cfg().get("workflows") or {}).get(name)
    if not raw:
        return None
    return WorkflowDefinition(
        name=name,
        level=WorkflowLevel(int(raw.get("level") or 1)),
        steps=list(raw.get("steps") or []),
        models=list(raw.get("models") or []),
    )


WORKFLOW_PRESETS: dict[str, WorkflowDefinition] = {
    "instant": WorkflowDefinition("instant", WorkflowLevel.INSTANT, ["deterministic", "cache"], []),
    "muse_direct": WorkflowDefinition("muse_direct", WorkflowLevel.FAST, ["muse_solve"], ["muse"]),
    "qwen_direct": WorkflowDefinition("qwen_direct", WorkflowLevel.ASSISTED, ["qwen_solve"], ["qwen"]),
    "muse_qwen": WorkflowDefinition("muse_qwen", WorkflowLevel.ASSISTED, ["muse_prepare", "qwen_solve"], ["muse", "qwen"]),
    "muse_qwen_verify": WorkflowDefinition(
        "muse_qwen_verify",
        WorkflowLevel.DEEP,
        ["muse_prepare", "qwen_solve", "verify", "repair"],
        ["muse", "qwen"],
    ),
    "full_quality": WorkflowDefinition(
        "full_quality",
        WorkflowLevel.MAXIMUM,
        ["retrieve", "muse_prepare", "qwen_plan", "qwen_solve", "verify", "muse_critique", "repair", "verify"],
        ["muse", "qwen"],
    ),
}


def get_workflow(name: str) -> WorkflowDefinition:
    cfg_wf = _workflow_from_cfg(name)
    if cfg_wf:
        return cfg_wf
    return WORKFLOW_PRESETS.get(name) or WORKFLOW_PRESETS["muse_direct"]


def _task_default_workflow(task: TaskClass) -> str:
    defaults = _workflow_cfg().get("task_defaults") or {}
    return str(defaults.get(task.value) or defaults.get("conversation") or "assisted")


def _difficulty_workflow(difficulty: TaskDifficulty) -> str:
    mapping = _workflow_cfg().get("difficulty_map") or {}
    return str(mapping.get(difficulty.value) or "assisted")


def select_workflow(
    task: TaskClass,
    complexity: Complexity,
    difficulty: TaskDifficulty,
    operating_mode: OperatingMode,
) -> WorkflowDefinition:
    """Choose the lowest workflow depth that meets quality requirements."""
    if operating_mode == OperatingMode.LOCAL_FAST:
        if difficulty in {TaskDifficulty.TRIVIAL, TaskDifficulty.EASY}:
            return get_workflow("muse_direct")
        return get_workflow("muse_qwen")

    if operating_mode == OperatingMode.LOCAL_MAX:
        if difficulty == TaskDifficulty.TRIVIAL:
            return get_workflow("muse_direct")
        if difficulty == TaskDifficulty.VERY_HARD:
            return get_workflow("full_quality")
        return get_workflow("muse_qwen_verify")

    if operating_mode == OperatingMode.LOCAL_QUALITY:
        if difficulty in {TaskDifficulty.TRIVIAL, TaskDifficulty.EASY}:
            return get_workflow("muse_direct")
        if difficulty in {TaskDifficulty.HARD, TaskDifficulty.VERY_HARD}:
            return get_workflow("full_quality")
        return get_workflow("muse_qwen_verify")

    if operating_mode in {OperatingMode.QWEN, OperatingMode.MUSE}:
        return get_workflow("qwen_direct" if operating_mode == OperatingMode.QWEN else "muse_direct")

    if operating_mode in {OperatingMode.UNLIMITED_LOCAL, OperatingMode.LOCAL, OperatingMode.PRIVATE}:
        wf_name = _difficulty_workflow(difficulty)
        return get_workflow(wf_name)

    # SMART and other modes: only amplify for local-heavy paths when difficulty warrants it
    if complexity == Complexity.SIMPLE and difficulty in {TaskDifficulty.TRIVIAL, TaskDifficulty.EASY}:
        return get_workflow("muse_direct")
    if task in {TaskClass.CODING, TaskClass.DEBUGGING} and difficulty >= TaskDifficulty.MEDIUM:
        return get_workflow("muse_qwen_verify")
    return get_workflow(_task_default_workflow(task))


def workflow_limits() -> dict[str, int | float]:
    return dict(_workflow_cfg().get("limits") or {"max_steps": 12, "max_repairs": 3, "max_tokens": 12000, "max_time_s": 300})


def score_workflow_result(*, quality: float, time_s: float, success: bool) -> float:
    """Effective intelligence: task success weighted by time."""
    if not success:
        return 0.0
    return round(quality / max(time_s, 0.1), 4)


def compare_workflows(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Pick workflow with best effective intelligence score."""
    ranked = sorted(
        results,
        key=lambda r: score_workflow_result(
            quality=float(r.get("quality") or 0),
            time_s=float(r.get("time_s") or 1),
            success=bool(r.get("success")),
        ),
        reverse=True,
    )
    return {"winner": ranked[0] if ranked else None, "ranked": ranked}
