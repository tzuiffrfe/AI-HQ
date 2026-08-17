"""Cheap local repository index: files, names, config. No embeddings required."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aihq.paths import DATA, ROOT

INDEX_PATH = DATA / "repo-index.json"
SKIP_DIRS = {".git", "node_modules", "dist", "build", "__pycache__", ".venv", "venv", ".cursor", "benchmarks"}
CODE_SUFFIX = {".py", ".ts", ".tsx", ".js", ".gd", ".cs", ".rs", ".go", ".md", ".yaml", ".yml", ".toml", ".json"}


def build_index(root: Path | None = None, *, max_files: int = 800) -> dict[str, Any]:
    root = (root or ROOT).resolve()
    files: list[dict[str, Any]] = []
    configs: list[str] = []
    tests: list[str] = []
    for path in root.rglob("*"):
        if len(files) >= max_files:
            break
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue
        rel = str(path.relative_to(root))
        suffix = path.suffix.lower()
        if suffix not in CODE_SUFFIX and path.name.lower() not in {"agents.md", "makefile"}:
            continue
        row = {"path": rel, "name": path.name, "suffix": suffix, "size": path.stat().st_size}
        files.append(row)
        lower = rel.lower()
        if "test" in lower:
            tests.append(rel)
        if path.name.lower() in {"pyproject.toml", "package.json", "project.godot", "agents.md"}:
            configs.append(rel)
    payload = {"root": str(root), "files": files, "tests": tests[:80], "config": configs, "count": len(files)}
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(payload), encoding="utf-8")
    return payload


def load_index(*, rebuild: bool = False) -> dict[str, Any]:
    if rebuild or not INDEX_PATH.exists():
        return build_index()
    try:
        return json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return build_index()


def search(query: str, *, kind: str = "filename") -> list[str]:
    index = load_index()
    needle = query.lower()
    hits: list[str] = []
    for row in index.get("files") or []:
        path = str(row.get("path") or "")
        name = str(row.get("name") or "")
        if kind == "filename" and needle in name.lower():
            hits.append(path)
        elif kind == "exact" and needle == name.lower():
            hits.append(path)
        elif kind == "path" and needle in path.lower():
            hits.append(path)
        if len(hits) >= 40:
            break
    return hits
