"""Task-scoped tool index. Do not dump the full catalog into every prompt."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from aihq.paths import TOOLS_CATALOG_PATH
from aihq.types import TaskClass
from aihq.yamlutil import load_yaml_file

TASK_TOOLS: dict[TaskClass, tuple[str, ...]] = {
    TaskClass.RESEARCH: ("research_note",),
    TaskClass.DEEP_RESEARCH: ("research_note",),
    TaskClass.CODING: ("project_health",),
    TaskClass.DEBUGGING: ("project_health",),
    TaskClass.ARCHITECTURE: ("project_health",),
    TaskClass.AGENTIC_EXECUTION: ("research_note", "project_health"),
    TaskClass.PLANNING: ("project_health",),
}


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    return load_yaml_file(TOOLS_CATALOG_PATH) if TOOLS_CATALOG_PATH.exists() else {"tools": []}


def select_tools(task: TaskClass, user_text: str = "", *, compact: bool = True) -> list[dict[str, Any]]:
    allowed = set(TASK_TOOLS.get(task, ()))
    lower = user_text.lower()
    if any(token in lower for token in ("remember", "project health", "what did we")):
        allowed.add("project_health")
    if any(token in lower for token in ("research", "sources", "cite")):
        allowed.add("research_note")
    rows = []
    for tool in catalog().get("tools") or []:
        name = str(tool.get("name") or "")
        if name not in allowed:
            continue
        if compact or tool.get("compact"):
            rows.append(
                {
                    "name": name,
                    "description": str(tool.get("description") or "")[:160],
                    "max_chars": tool.get("max_chars"),
                }
            )
        else:
            rows.append(dict(tool))
    return rows


def attach_model_tool_schemas(task: TaskClass) -> bool:
    """HQ has no server-side tool loop yet — schemas cost tokens without execution."""
    return False


def openai_tool_schemas(task: TaskClass, user_text: str = "") -> list[dict[str, Any]]:
    if not attach_model_tool_schemas(task):
        return []
    return [
        {
            "type": "function",
            "function": {
                "name": row["name"],
                "description": row.get("description") or row["name"],
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
            },
        }
        for row in select_tools(task, user_text)
    ]
