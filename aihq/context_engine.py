"""Context engine: hierarchical context assembly and semantic file retrieval."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from aihq.local_max import compress_context, context_pack_for, project_context_block
from aihq.paths import ROOT
from aihq.types import Complexity, TaskClass

CODE_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".gd", ".sql", ".yaml", ".yml", ".json", ".md"}


class ContextLevel(str, Enum):
    L0_TASK = "L0"
    L1_IMMEDIATE = "L1"
    L2_RELATED = "L2"
    L3_PROJECT = "L3"
    L4_HISTORY = "L4"


@dataclass
class ContextBlock:
    level: ContextLevel
    source: str
    content: str
    score: float = 0.0

    def to_dict(self) -> dict:
        return {"level": self.level.value, "source": self.source, "score": self.score, "chars": len(self.content)}


@dataclass
class ContextBundle:
    task: str
    blocks: list[ContextBlock] = field(default_factory=list)
    token_budget: int = 2048
    pack_name: str = ""

    def to_text(self, *, max_chars: int | None = None) -> str:
        parts: list[str] = []
        total = 0
        limit = max_chars or (self.token_budget * 4)
        for block in sorted(self.blocks, key=lambda b: (b.level.value, -b.score)):
            chunk = f"## [{block.level.value}] {block.source}\n{block.content.strip()}"
            if total + len(chunk) > limit:
                remain = limit - total
                if remain > 200:
                    parts.append(chunk[:remain] + "\n…")
                break
            parts.append(chunk)
            total += len(chunk)
        return "\n\n".join(parts)

    def to_dict(self) -> dict:
        return {
            "task": self.task[:200],
            "pack": self.pack_name,
            "token_budget": self.token_budget,
            "blocks": [b.to_dict() for b in self.blocks],
        }


_SYMBOL_RE = re.compile(r"\b([A-Z][a-zA-Z0-9_]{2,}|[a-z_][a-z0-9_]{2,})\b")
_FILE_RE = re.compile(r"[\w./\\-]+\.(py|ts|tsx|js|jsx|go|rs|gd|md|yaml|yml|json)\b", re.I)


def _likely_symbols(user_text: str) -> list[str]:
    stop = {"the", "and", "for", "with", "this", "that", "from", "into", "fix", "add", "make", "help"}
    symbols: list[str] = []
    for match in _FILE_RE.finditer(user_text):
        symbols.append(Path(match.group(0)).stem)
    for token in _SYMBOL_RE.findall(user_text):
        if token.lower() not in stop and len(token) > 2:
            symbols.append(token)
    seen: set[str] = set()
    out: list[str] = []
    for s in symbols:
        key = s.lower()
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out[:12]


def _rg_search(root: Path, pattern: str, *, glob: str = "*") -> list[tuple[str, str, float]]:
    """Deterministic repository search via ripgrep if available."""
    try:
        proc = subprocess.run(
            ["rg", "-n", "--max-count", "3", "-i", pattern, str(root), "-g", glob],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=False,
        )
        if proc.returncode not in {0, 1}:
            return []
        hits: list[tuple[str, str, float]] = []
        for line in (proc.stdout or "").splitlines()[:20]:
            if ":" not in line:
                continue
            path, rest = line.split(":", 1)
            hits.append((path, rest.strip()[:240], 1.0))
        return hits
    except (OSError, subprocess.TimeoutExpired):
        return []


def _walk_rank_files(root: Path, symbols: list[str], *, limit: int = 8) -> list[tuple[Path, float]]:
    scores: dict[Path, float] = {}
    if not root.exists():
        return []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in CODE_EXTS:
            continue
        if any(part in {".git", "node_modules", "__pycache__", ".venv", "dist", "build"} for part in path.parts):
            continue
        rel = str(path.relative_to(root)).lower()
        score = 0.0
        for sym in symbols:
            s = sym.lower()
            if s in rel:
                score += 2.5
            if s in path.stem.lower():
                score += 1.5
        if score > 0:
            scores[path] = score
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return ranked[:limit]


def retrieve_relevant_files(user_text: str, project_root: Path | None = None, *, max_files: int = 6) -> list[dict[str, str]]:
    """Rank and return relevant file snippets for a coding task."""
    root = project_root or ROOT
    symbols = _likely_symbols(user_text)
    results: list[dict[str, str]] = []
    seen: set[str] = set()

    for sym in symbols[:6]:
        for path, line, score in _rg_search(root, re.escape(sym)):
            if path in seen:
                continue
            seen.add(path)
            results.append({"path": path, "snippet": line, "score": str(score)})
            if len(results) >= max_files:
                return results

    for path, score in _walk_rank_files(root, symbols, limit=max_files):
        rel = str(path.relative_to(root))
        if rel in seen:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        snippet = "\n".join(text.splitlines()[:40])
        results.append({"path": rel, "snippet": snippet[:2000], "score": str(round(score, 2))})
        seen.add(rel)
        if len(results) >= max_files:
            break
    return results


def assemble_context(
    user_text: str,
    task: TaskClass,
    complexity: Complexity,
    *,
    project_id: str | None = None,
    tool_results: str = "",
    working_memory: dict | None = None,
    project_root: Path | None = None,
    token_budget: int = 2048,
) -> ContextBundle:
    """Build hierarchical context from smallest relevant level upward."""
    pack = context_pack_for(task)
    bundle = ContextBundle(task=user_text, token_budget=token_budget, pack_name=str(pack.get("include") or ""))
    bundle.blocks.append(ContextBlock(ContextLevel.L0_TASK, "task", user_text.strip()[:1500], score=10.0))

    if tool_results.strip():
        bundle.blocks.append(ContextBlock(ContextLevel.L1_IMMEDIATE, "tools", tool_results.strip()[:4000], score=8.0))

    if working_memory:
        wm_lines = [
            f"Goal: {working_memory.get('goal', '')}",
            f"Plan: {working_memory.get('current_plan', '')}",
            f"Done: {', '.join(working_memory.get('done') or [])}",
            f"Errors: {', '.join(working_memory.get('current_errors') or [])}",
            f"Files: {', '.join(working_memory.get('relevant_files') or [])}",
        ]
        bundle.blocks.append(ContextBlock(ContextLevel.L1_IMMEDIATE, "working_memory", "\n".join(wm_lines), score=7.5))

    if task.value in {"coding", "debugging", "architecture", "agentic_execution"}:
        for row in retrieve_relevant_files(user_text, project_root):
            content = f"{row['path']}\n{row.get('snippet', '')}"
            bundle.blocks.append(
                ContextBlock(ContextLevel.L2_RELATED, row["path"], content, score=float(row.get("score") or 1.0))
            )

    if project_id:
        bundle.blocks.append(
            ContextBlock(ContextLevel.L3_PROJECT, f"project:{project_id}", project_context_block(project_id), score=5.0)
        )

    max_chars = int(pack.get("max_chars") or token_budget * 4)
    compressed = compress_context(bundle.to_text(max_chars=max_chars * 2), max_chars=max_chars)
    bundle.blocks.append(ContextBlock(ContextLevel.L4_HISTORY, "compressed_context", compressed, score=4.0))
    return bundle
