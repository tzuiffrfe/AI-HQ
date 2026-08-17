"""Lightweight local project profile. Cached; no provider calls."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aihq.paths import DATA, ROOT

PROFILE_DIR = DATA / "project-profiles"
IGNORE = {".git", "node_modules", "dist", "build", "__pycache__", ".venv", "venv", "data"}


def _read(path: Path, limit: int = 4000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except OSError:
        return ""


def discover(root: Path | None = None) -> dict[str, Any]:
    root = (root or ROOT).resolve()
    files = {path.name.lower() for path in root.iterdir() if path.is_file()} if root.exists() else set()
    language = "unknown"
    framework = "unknown"
    package_manager = "unknown"
    if "pyproject.toml" in files or "requirements.txt" in files:
        language = "python"
        package_manager = "pip"
    if "package.json" in files:
        language = "typescript" if (root / "tsconfig.json").exists() else "javascript"
        package_manager = "npm"
        pkg = _read(root / "package.json")
        if "godot" in pkg.lower():
            framework = "godot"
        if "react" in pkg.lower():
            framework = "react"
        if "tauri" in pkg.lower():
            framework = "tauri"
    if "project.godot" in files:
        language = "gdscript"
        framework = "godot"
    if "cargo.toml" in files:
        language = "rust"
        package_manager = "cargo"
    tests = []
    if language == "python":
        tests.append("python -m unittest discover -s tests -q")
    if (root / "package.json").exists():
        tests.append("npm test")
    docs = [name for name in ("README.md", "AGENTS.md", "CONTRIBUTING.md") if (root / name).exists()]
    important = [name for name in ("src", "aihq", "tests", "config", "docs") if (root / name).exists()]
    git = {}
    git_dir = root / ".git"
    if git_dir.exists():
        head = _read(root / ".git" / "HEAD", 200)
        git["head"] = head.strip()
    return {
        "root": str(root),
        "language": language,
        "framework": framework,
        "package_manager": package_manager,
        "test_commands": tests,
        "docs": docs,
        "important_directories": important,
        "has_agents_md": (root / "AGENTS.md").exists(),
        "git": git,
        "note": "Local filesystem snapshot. Not a semantic understanding of the whole tree.",
    }


def load_or_create(root: Path | None = None, *, force: bool = False) -> dict[str, Any]:
    root = (root or ROOT).resolve()
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = root.as_posix().replace(":", "").replace("/", "_").replace("\\", "_")
    path = PROFILE_DIR / f"{stamp}.json"
    if path.exists() and not force:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    profile = discover(root)
    path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    return profile


def format_profile(profile: dict[str, Any] | None = None) -> str:
    profile = profile or load_or_create()
    lines = [
        "PROJECT",
        f"root: {profile.get('root')}",
        f"language: {profile.get('language')}  framework: {profile.get('framework')}  pkg: {profile.get('package_manager')}",
        f"tests: {', '.join(profile.get('test_commands') or []) or '-'}",
        f"docs: {', '.join(profile.get('docs') or []) or '-'}",
    ]
    return "\n".join(lines)


def inspect_project(root: Path | None = None, *, name: str | None = None) -> dict[str, Any]:
    from aihq.product import load_product_settings
    from aihq.scorecard import load_snapshots
    from aihq.sessions import format_sessions
    from aihq.skills import load_skill_catalog

    target = root or ROOT
    if name:
        candidate = ROOT / name
        if candidate.exists():
            target = candidate
    profile = discover(target)
    settings = load_product_settings()
    snapshots = load_snapshots()
    skills = [str(row.get("id")) for row in (load_skill_catalog().get("skills") or [])][:12]
    return {
        "name": name or Path(profile.get("root") or target).name,
        "stack": f"{profile.get('language')} / {profile.get('framework')} / {profile.get('package_manager')}",
        "language": profile.get("language"),
        "tests": profile.get("test_commands") or [],
        "build": profile.get("package_manager"),
        "agents_md": profile.get("has_agents_md"),
        "skills": skills,
        "preferred_model_class": "cheapest_sufficient",
        "budget": settings.get("premium_escalation") or "cautious",
        "local_capability": "unknown until aihq local status (not probed here)",
        "recent_sessions": format_sessions(),
        "benchmark_history": len(snapshots),
        "profile": profile,
        "note": "Local filesystem snapshot. Private paths stay on this machine.",
    }


def format_inspect(payload: dict[str, Any] | None = None) -> str:
    data = payload or inspect_project()
    profile = data.get("profile") or {}
    lines = [
        "AI PROFILE",
        "",
        f"Stack                  {data.get('stack')}",
        f"Language               {data.get('language')}",
        f"Tests                  {', '.join(data.get('tests') or []) or '—'}",
        f"Build                  {data.get('build') or '—'}",
        f"AGENTS.md              {'yes' if data.get('agents_md') else 'no'}",
        f"Skills                 {', '.join((data.get('skills') or [])[:8]) or '—'}",
        f"Preferred model class  {data.get('preferred_model_class')}",
        f"Budget                 {data.get('budget')}",
        f"Local capability       {data.get('local_capability')}",
        f"Benchmark history      {data.get('benchmark_history')} snapshots",
        "",
        "Recent sessions",
        str(data.get("recent_sessions") or "—"),
        "",
        f"docs: {', '.join(profile.get('docs') or []) or '—'}",
        str(data.get("note") or ""),
    ]
    return "\n".join(lines)


def project_doctor(root: Path | None = None) -> dict[str, Any]:
    from datetime import datetime, timezone

    from aihq.cache import ResponseCache
    from aihq.paths import DATA, tests_offline
    from aihq.sessions import list_sessions

    target = (root or ROOT).resolve()
    profile_dir = PROFILE_DIR
    stamp = target.as_posix().replace(":", "").replace("/", "_").replace("\\", "_")
    cached = profile_dir / f"{stamp}.json"
    freshness = "missing"
    if cached.exists():
        age = (datetime.now(timezone.utc).timestamp() - cached.stat().st_mtime) / 3600
        freshness = "fresh" if age < 24 else f"stale ({round(age, 1)}h)"
    if tests_offline():
        git = {"branch": "test", "dirty": False}
    else:
        from aihq.gitctx import snapshot

        git = snapshot(target)
    try:
        cache_stats = ResponseCache().stats()
    except Exception:  # noqa: BLE001
        cache_stats = {}
    sessions = []
    try:
        sessions = list_sessions() if callable(list_sessions) else []
    except Exception:  # noqa: BLE001
        sessions = []
    instructions = [name for name in ("AGENTS.md", "README.md", "CONTRIBUTING.md") if (target / name).exists()]
    tests = discover(target).get("test_commands") or []
    return {
        "index_freshness": freshness,
        "instructions_found": instructions,
        "test_command": tests[0] if tests else None,
        "git_state": {"branch": git.get("branch"), "dirty": git.get("dirty")},
        "cached_context": bool(cache_stats),
        "stale_context": freshness.startswith("stale") or freshness == "missing",
        "active_sessions": len(sessions) if isinstance(sessions, list) else "UNKNOWN",
        "data_root": str(DATA.name),
        "note": "Doctor does not walk the whole tree or start models.",
    }


def format_project_doctor(payload: dict[str, Any] | None = None) -> str:
    data = payload or project_doctor()
    git = data.get("git_state") or {}
    tests = data.get("test_command") or "—"
    sessions = data.get("active_sessions")
    session_txt = "—" if sessions in (None, "UNKNOWN") else str(sessions)
    return "\n".join(
        [
            "PROJECT HEALTH",
            f"index freshness     {data.get('index_freshness')}",
            f"instructions found  {', '.join(data.get('instructions_found') or []) or '—'}",
            f"test command        {tests}",
            f"git state           branch={git.get('branch')} dirty={git.get('dirty')}",
            f"cached context      {'yes' if data.get('cached_context') else 'no'}",
            f"stale context       {'yes' if data.get('stale_context') else 'no'}",
            f"active sessions     {session_txt}",
            str(data.get("note") or ""),
        ]
    )
