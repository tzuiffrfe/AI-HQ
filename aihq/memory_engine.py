"""Working memory, scratchpad, and normalized project facts — not chat logs."""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from aihq.local_max import load_project_memory, save_project_memory
from aihq.paths import DATA

TASK_SCRATCH_DIR = DATA / "task-scratch"
WORKING_MEMORY_DIR = DATA / "working-memory"


@dataclass
class WorkingMemory:
    goal: str = ""
    current_plan: str = ""
    done: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    relevant_files: list[str] = field(default_factory=list)
    current_errors: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    next_action: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> WorkingMemory:
        return cls(
            goal=str(payload.get("goal") or ""),
            current_plan=str(payload.get("current_plan") or ""),
            done=list(payload.get("done") or []),
            failed=list(payload.get("failed") or []),
            open_questions=list(payload.get("open_questions") or []),
            relevant_files=list(payload.get("relevant_files") or []),
            current_errors=list(payload.get("current_errors") or []),
            decisions=list(payload.get("decisions") or []),
            next_action=str(payload.get("next_action") or ""),
        )

    def compact(self) -> str:
        lines = [
            f"GOAL: {self.goal[:300]}",
            f"PLAN: {self.current_plan[:400]}",
        ]
        if self.done:
            lines.append(f"DONE: {'; '.join(self.done[:8])}")
        if self.failed:
            lines.append(f"FAILED: {'; '.join(self.failed[:5])}")
        if self.open_questions:
            lines.append(f"OPEN: {'; '.join(self.open_questions[:5])}")
        if self.relevant_files:
            lines.append(f"FILES: {', '.join(self.relevant_files[:10])}")
        if self.current_errors:
            lines.append(f"ERRORS: {'; '.join(self.current_errors[:5])}")
        if self.decisions:
            lines.append(f"DECISIONS: {'; '.join(self.decisions[:5])}")
        if self.next_action:
            lines.append(f"NEXT: {self.next_action[:200]}")
        return "\n".join(lines)


def _safe_id(task_id: str) -> str:
    return re.sub(r"[^\w\-]+", "_", task_id)[:80]


def working_memory_path(task_id: str) -> Path:
    WORKING_MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    return WORKING_MEMORY_DIR / f"{_safe_id(task_id)}.json"


def load_working_memory(task_id: str) -> WorkingMemory:
    path = working_memory_path(task_id)
    if not path.exists():
        return WorkingMemory()
    try:
        return WorkingMemory.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return WorkingMemory()


def save_working_memory(task_id: str, memory: WorkingMemory) -> Path:
    path = working_memory_path(task_id)
    payload = memory.to_dict()
    payload["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def scratchpad_dir(task_id: str) -> Path:
    path = TASK_SCRATCH_DIR / _safe_id(task_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_scratchpad(task_id: str, name: str, payload: dict[str, Any]) -> Path:
    path = scratchpad_dir(task_id) / f"{name}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def read_scratchpad(task_id: str, name: str) -> dict[str, Any]:
    path = scratchpad_dir(task_id) / f"{name}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


_FACT_PATTERNS = [
    (re.compile(r"\buses?\s+([\w./-]+)\b", re.I), "stack"),
    (re.compile(r"\btests?\s+run\s+with\s+(.+)", re.I), "test_command"),
    (re.compile(r"\bauth(?:entication)?\s+lives?\s+in\s+([\w./-]+)", re.I), "auth_path"),
]


def compress_to_facts(text: str, *, project_id: str | None = None) -> list[str]:
    """Extract durable normalized facts from noisy text."""
    facts: list[str] = []
    for line in text.splitlines():
        clean = line.strip(" -*•\t")
        if not clean or len(clean) < 8:
            continue
        if clean.lower().startswith(("user:", "assistant:", "system:")):
            continue
        if any(clean.lower().startswith(p) for p in ("project uses", "tests run", "database", "auth lives")):
            facts.append(clean[:240])
            continue
        for pattern, kind in _FACT_PATTERNS:
            m = pattern.search(clean)
            if m:
                facts.append(f"{kind}: {m.group(1).strip()[:120]}")
    seen: set[str] = set()
    out: list[str] = []
    for f in facts:
        key = f.lower()
        if key not in seen:
            seen.add(key)
            out.append(f)
    if project_id and out:
        mem = load_project_memory(project_id)
        mem.setdefault("facts", [])
        existing = {str(x).lower() for x in mem["facts"]}
        for fact in out:
            if fact.lower() not in existing:
                mem["facts"].append(fact)
        save_project_memory(project_id, mem)
    return out


def update_working_memory_from_step(memory: WorkingMemory, *, step: str, status: str, detail: str = "") -> WorkingMemory:
    if status == "done":
        memory.done.append(step)
        if detail and detail not in memory.decisions:
            memory.decisions.append(detail[:200])
    elif status == "failed":
        memory.failed.append(f"{step}: {detail[:160]}")
        if detail:
            memory.current_errors.append(detail[:200])
    elif status == "plan":
        memory.current_plan = detail[:600]
    elif status == "next":
        memory.next_action = detail[:200]
    return memory
