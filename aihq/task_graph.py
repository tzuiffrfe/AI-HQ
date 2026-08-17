"""Small task graphs. Identify local / cheap / parallel nodes without spawning agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from aihq.types import TaskClass


@dataclass
class GraphNode:
    id: str
    kind: str
    local: bool = False
    cheap: bool = True
    parallel_ok: bool = False


@dataclass
class TaskGraph:
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[tuple[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "nodes": [node.__dict__ for node in self.nodes],
            "edges": [{"from": a, "to": b} for a, b in self.edges],
        }


def build_graph(task: TaskClass, user_text: str) -> TaskGraph:
    if task in {TaskClass.CALCULATION, TaskClass.TRIVIAL, TaskClass.TRANSFORMATION}:
        return TaskGraph([GraphNode("solve", "deterministic", local=True, cheap=True)])
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH, TaskClass.COMPARISON}:
        nodes = [
            GraphNode("search", "research", cheap=True, parallel_ok=True),
            GraphNode("extract", "research", cheap=True, parallel_ok=True),
            GraphNode("synthesize", "research", cheap=False),
        ]
        return TaskGraph(nodes, [("search", "extract"), ("extract", "synthesize")])
    if task in {TaskClass.CODING, TaskClass.REFACTORING, TaskClass.DEBUGGING}:
        nodes = [
            GraphNode("inspect", "local", local=True, cheap=True),
            GraphNode("implement", "coding", cheap=True),
            GraphNode("test", "local", local=True, cheap=True),
            GraphNode("review", "review", cheap=True),
        ]
        return TaskGraph(nodes, [("inspect", "implement"), ("implement", "test"), ("test", "review")])
    if task == TaskClass.LEARNING:
        nodes = [
            GraphNode("explain", "learn", cheap=True),
            GraphNode("example", "learn", cheap=True),
            GraphNode("exercise", "learn", cheap=True),
        ]
        return TaskGraph(nodes, [("explain", "example"), ("example", "exercise")])
    return TaskGraph([GraphNode("answer", "general", cheap=True)])


def format_graph(graph: TaskGraph) -> str:
    lines = ["TASK GRAPH"]
    ids = [node.id for node in graph.nodes]
    lines.append(" → ".join(ids))
    for node in graph.nodes:
        flags = []
        if node.local:
            flags.append("local")
        if node.cheap:
            flags.append("cheap")
        if node.parallel_ok:
            flags.append("parallel-ok")
        lines.append(f"- {node.id} ({node.kind}) {', '.join(flags)}")
    return "\n".join(lines)
