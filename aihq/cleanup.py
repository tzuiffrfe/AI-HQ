from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Literal

from aihq.paths import BENCHMARK_DIR, DATA, ROOT

Category = Literal["SAFE", "LIKELY_SAFE", "REVIEW", "DO_NOT_TOUCH"]

USER_HOME = Path.home()
LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", USER_HOME / "AppData" / "Local"))
ROAMING_APPDATA = Path(os.environ.get("APPDATA", USER_HOME / "AppData" / "Roaming"))
USER_TEMP = LOCAL_APPDATA / "Temp"

PROTECTED_AI_HQ_FILES = {
    DATA / "memory.sqlite",
    DATA / "routing-outcomes.jsonl",
    BENCHMARK_DIR / "baseline-4.1.json",
    BENCHMARK_DIR / "baseline-4.2.json",
    BENCHMARK_DIR / "latest.json",
}

SAFE_TEMP_DIR_NAMES = frozenset(
    {
        "cursor-sandbox-cache",
    }
)

SAFE_TEMP_FILE_AGE_DAYS = 7


@dataclass
class Candidate:
    path: Path
    size_bytes: int
    category: Category
    kind: str
    reason: str
    last_modified: str | None = None

    @property
    def size_gb(self) -> float:
        return self.size_bytes / (1024 ** 3)


@dataclass
class ScanReport:
    free_bytes_before: int
    candidates: list[Candidate] = field(default_factory=list)
    top_directories: list[dict[str, Any]] = field(default_factory=list)
    top_files: list[dict[str, Any]] = field(default_factory=list)
    totals: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def by_category(self) -> dict[str, list[Candidate]]:
        grouped: dict[str, list[Candidate]] = {key: [] for key in ("SAFE", "LIKELY_SAFE", "REVIEW", "DO_NOT_TOUCH")}
        for item in self.candidates:
            grouped[item.category].append(item)
        return grouped

    def recoverable_gb(self, category: Category) -> float:
        return sum(item.size_gb for item in self.candidates if item.category == category)


def _disk_free_bytes(path: Path = Path("C:/")) -> int:
    usage = shutil.disk_usage(path)
    return int(usage.free)


def _dir_size(path: Path, max_depth: int = 99) -> int:
    if not path.exists():
        return 0
    total = 0
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    try:
        for root, dirs, files in os.walk(path, topdown=True, onerror=lambda _: None):
            rel = Path(root).relative_to(path)
            depth = len(rel.parts)
            if depth >= max_depth:
                dirs[:] = []
            for name in files:
                fp = Path(root) / name
                try:
                    total += fp.stat().st_size
                except OSError:
                    continue
    except ValueError:
        return 0
    return total


def _mtime_iso(path: Path) -> str | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()
    except OSError:
        return None


def _add_candidate(
    candidates: list[Candidate],
    path: Path,
    category: Category,
    kind: str,
    reason: str,
    size_bytes: int | None = None,
) -> None:
    if not path.exists():
        return
    size = size_bytes if size_bytes is not None else _dir_size(path)
    if size <= 0:
        return
    candidates.append(
        Candidate(
            path=path,
            size_bytes=size,
            category=category,
            kind=kind,
            reason=reason,
            last_modified=_mtime_iso(path),
        )
    )


def _scan_roots() -> list[Path]:
    roots = [
        USER_HOME,
        LOCAL_APPDATA,
        ROAMING_APPDATA,
        USER_TEMP,
        USER_HOME / "Projects",
        USER_HOME / ".cache",
        USER_HOME / ".ollama",
        USER_HOME / ".cache" / "huggingface",
        LOCAL_APPDATA / "pip",
        LOCAL_APPDATA / "npm-cache",
        LOCAL_APPDATA / "pnpm",
        LOCAL_APPDATA / "Yarn",
        USER_HOME / "Downloads",
        USER_HOME / "Desktop",
        USER_HOME / "Documents",
        ROOT,
        Path("C:/Windows/Temp"),
    ]
    return [path for path in roots if path.exists()]


def _top_level_dirs(root: Path, limit: int = 15) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not root.is_dir():
        return rows
    for child in root.iterdir():
        if not child.is_dir():
            continue
        size = _dir_size(child, max_depth=99)
        rows.append(
            {
                "path": str(child),
                "size_gb": round(size / (1024 ** 3), 3),
                "last_modified": _mtime_iso(child),
            }
        )
    rows.sort(key=lambda row: row["size_gb"], reverse=True)
    return rows[:limit]


def _large_files(root: Path, min_bytes: int, limit: int = 25) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        for dirpath, _, filenames in os.walk(root, onerror=lambda _: None):
            for name in filenames:
                fp = Path(dirpath) / name
                try:
                    size = fp.stat().st_size
                except OSError:
                    continue
                if size >= min_bytes:
                    rows.append(
                        {
                            "path": str(fp),
                            "size_gb": round(size / (1024 ** 3), 3),
                            "last_modified": _mtime_iso(fp),
                        }
                    )
    except OSError:
        return rows
    rows.sort(key=lambda row: row["size_gb"], reverse=True)
    return rows[:limit]


def _recycle_bin_size() -> int:
    if sys.platform != "win32":
        return 0
    script = (
        "$shell = New-Object -ComObject Shell.Application; "
        "$rb = $shell.Namespace(10); $size = 0; "
        "foreach ($item in $rb.Items()) { $size += $item.Size }; "
        "Write-Output $size"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        return int(result.stdout.strip() or "0")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0


def _scan_package_caches(candidates: list[Candidate]) -> None:
    npm_cache = LOCAL_APPDATA / "npm-cache"
    _add_candidate(
        candidates,
        npm_cache,
        "SAFE",
        "node-cache",
        "npm package cache; reconstructible via npm install",
    )
    pip_cache = LOCAL_APPDATA / "pip" / "cache"
    _add_candidate(
        candidates,
        pip_cache,
        "SAFE",
        "python-cache",
        "pip wheel/http cache; reconstructible via pip install",
    )
    uv_cache = LOCAL_APPDATA / "uv" / "cache"
    _add_candidate(
        candidates,
        uv_cache,
        "LIKELY_SAFE",
        "python-cache",
        "uv package cache; reconstructible but may slow next resolve",
    )


def _scan_temp(candidates: list[Candidate]) -> None:
    if not USER_TEMP.exists():
        return
    for child in USER_TEMP.iterdir():
        if child.is_dir() and child.name in SAFE_TEMP_DIR_NAMES:
            _add_candidate(
                candidates,
                child,
                "SAFE",
                "temp",
                "Cursor sandbox cache; disposable build artifact cache",
            )
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=SAFE_TEMP_FILE_AGE_DAYS)
    stale_bytes = 0
    for child in USER_TEMP.iterdir():
        if child.is_dir():
            continue
        try:
            mtime = datetime.fromtimestamp(child.stat().st_mtime, tz=timezone.utc)
            if mtime < cutoff:
                stale_bytes += child.stat().st_size
        except OSError:
            continue
    if stale_bytes > 0:
        candidates.append(
            Candidate(
                path=USER_TEMP,
                size_bytes=stale_bytes,
                category="SAFE",
                kind="temp",
                reason=f"temp files older than {SAFE_TEMP_FILE_AGE_DAYS} days in %LOCALAPPDATA%\\Temp",
                last_modified=None,
            )
        )


def _scan_ai_hq(candidates: list[Candidate], notes: list[str]) -> None:
    runs_dir = BENCHMARK_DIR / "runs"
    if not runs_dir.exists():
        return
    run_dirs = sorted([p for p in runs_dir.iterdir() if p.is_dir()], key=lambda p: p.name)
    if len(run_dirs) <= 1:
        notes.append("AI-HQ benchmark runs: only one run directory present; nothing redundant to prune.")
        return
    keep = run_dirs[-1]
    notes.append(f"AI-HQ benchmark runs: keep latest run {keep.name}; older runs are review-only.")
    for old in run_dirs[:-1]:
        _add_candidate(
            candidates,
            old,
            "LIKELY_SAFE",
            "ai-hq-benchmark-run",
            f"older benchmark run; latest kept at {keep.name}",
        )


def _scan_protected(candidates: list[Candidate]) -> None:
    for path in PROTECTED_AI_HQ_FILES:
        if path.exists():
            _add_candidate(
                candidates,
                path,
                "DO_NOT_TOUCH",
                "ai-hq-state",
                "protected AI HQ state or benchmark baseline",
            )


def scan(include_large_files: bool = True, include_directory_ranking: bool = False) -> ScanReport:
    from aihq.paths import tests_offline

    if tests_offline():
        candidates: list[Candidate] = []
        notes = ["AIHQ_TEST: skipped host disk walk"]
        _scan_protected(candidates)
        return ScanReport(
            free_bytes_before=_disk_free_bytes(),
            candidates=candidates,
            totals={
                "cache_gb": 0.0,
                "temp_gb": 0.0,
                "recycle_gb": 0.0,
                "safe_gb": round(sum(c.size_gb for c in candidates if c.category == "SAFE"), 3),
                "likely_safe_gb": 0.0,
                "review_gb": 0.0,
                "do_not_touch_gb": round(sum(c.size_gb for c in candidates if c.category == "DO_NOT_TOUCH"), 3),
            },
            notes=notes,
        )
    free_before = _disk_free_bytes()
    candidates: list[Candidate] = []
    notes: list[str] = []
    _scan_package_caches(candidates)
    _scan_temp(candidates)
    _scan_ai_hq(candidates, notes)
    _scan_protected(candidates)

    recycle_size = _recycle_bin_size()
    if recycle_size > 0:
        candidates.append(
            Candidate(
                path=Path("Recycle Bin"),
                size_bytes=recycle_size,
                category="SAFE",
                kind="recycle-bin",
                reason="Windows Recycle Bin contents",
                last_modified=None,
            )
        )

    top_directories: list[dict[str, Any]] = []
    if include_directory_ranking:
        for root in [LOCAL_APPDATA, USER_HOME / "Projects", USER_HOME / "Downloads"]:
            if root.exists():
                top_directories.extend(_top_level_dirs(root, limit=10))
        top_directories.sort(key=lambda row: row["size_gb"], reverse=True)
        top_directories = top_directories[:50]

    top_files: list[dict[str, Any]] = []
    if include_large_files:
        top_files = _large_files(USER_HOME, 500 * 1024 * 1024, limit=50)

    totals = {
        "cache_gb": round(
            sum(c.size_gb for c in candidates if c.kind.endswith("cache") or "cache" in c.kind),
            3,
        ),
        "temp_gb": round(sum(c.size_gb for c in candidates if c.kind == "temp"), 3),
        "recycle_gb": round(recycle_size / (1024 ** 3), 3),
        "safe_gb": round(sum(c.size_gb for c in candidates if c.category == "SAFE"), 3),
        "likely_safe_gb": round(sum(c.size_gb for c in candidates if c.category == "LIKELY_SAFE"), 3),
        "review_gb": round(sum(c.size_gb for c in candidates if c.category == "REVIEW"), 3),
        "do_not_touch_gb": round(sum(c.size_gb for c in candidates if c.category == "DO_NOT_TOUCH"), 3),
    }

    return ScanReport(
        free_bytes_before=free_before,
        candidates=candidates,
        top_directories=top_directories,
        top_files=top_files,
        totals=totals,
        notes=notes,
    )


def _empty_recycle_bin() -> None:
    if sys.platform != "win32":
        return
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"],
        check=False,
        timeout=300,
    )


def _clean_npm_cache() -> None:
    npm = shutil.which("npm")
    if not npm:
        return
    subprocess.run([npm, "cache", "clean", "--force"], check=False, timeout=300)


def _clean_pip_cache() -> None:
    pip = shutil.which("pip") or shutil.which("pip3")
    if not pip:
        return
    subprocess.run([pip, "cache", "purge"], check=False, timeout=300)


def _remove_path(path: Path) -> int:
    if not path.exists():
        return 0
    size = _dir_size(path)
    try:
        if path.is_file():
            path.unlink(missing_ok=True)
        else:
            shutil.rmtree(path, ignore_errors=True)
    except OSError:
        return 0
    return size


def _clean_stale_temp_files() -> int:
    if not USER_TEMP.exists():
        return 0
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=SAFE_TEMP_FILE_AGE_DAYS)
    removed = 0
    for child in USER_TEMP.iterdir():
        if child.is_dir():
            continue
        try:
            mtime = datetime.fromtimestamp(child.stat().st_mtime, tz=timezone.utc)
            if mtime < cutoff:
                removed += _remove_path(child)
        except OSError:
            continue
    return removed


def safe_clean(dry_run: bool = False) -> dict[str, Any]:
    report = scan(include_large_files=False)
    removed_bytes = 0
    actions: list[str] = []

    safe_items = [c for c in report.candidates if c.category == "SAFE"]
    free_before = _disk_free_bytes()

    if dry_run:
        return {
            "dry_run": True,
            "free_bytes_before": free_before,
            "would_remove_bytes": sum(item.size_bytes for item in safe_items),
            "actions": [f"would clean {item.path} ({item.size_gb:.3f} GB) — {item.reason}" for item in safe_items],
        }

    for item in safe_items:
        if item.path == Path("Recycle Bin"):
            _empty_recycle_bin()
            removed_bytes += item.size_bytes
            actions.append(f"emptied Recycle Bin (~{item.size_gb:.3f} GB)")
            continue
        if item.path == USER_TEMP and item.kind == "temp" and item.reason.startswith("temp files older"):
            nbytes = _clean_stale_temp_files()
            removed_bytes += nbytes
            actions.append(f"removed stale temp files (~{nbytes / (1024 ** 3):.3f} GB)")
            continue
        if item.path.is_dir() and item.path.parent == USER_TEMP and item.path.name in SAFE_TEMP_DIR_NAMES:
            nbytes = _remove_path(item.path)
            removed_bytes += nbytes
            actions.append(f"removed {item.path} (~{nbytes / (1024 ** 3):.3f} GB)")
            continue

    _clean_npm_cache()
    actions.append("ran npm cache clean --force")
    _clean_pip_cache()
    actions.append("ran pip cache purge")

    npm_cache = LOCAL_APPDATA / "npm-cache"
    pip_cache = LOCAL_APPDATA / "pip" / "cache"
    for cache_path in (npm_cache, pip_cache):
        if cache_path.exists():
            nbytes = _remove_path(cache_path)
            removed_bytes += nbytes
            actions.append(f"removed residual {cache_path} (~{nbytes / (1024 ** 3):.3f} GB)")

    free_after = _disk_free_bytes()
    return {
        "dry_run": False,
        "free_bytes_before": free_before,
        "free_bytes_after": free_after,
        "removed_bytes_estimate": removed_bytes,
        "space_recovered_bytes": max(0, free_after - free_before),
        "actions": actions,
    }


def write_report_markdown(path: Path, report: ScanReport, cleanup_result: dict[str, Any] | None = None) -> Path:
    grouped = report.by_category()
    lines = [
        "# Disk Cleanup Report",
        "",
        f"Generated: {datetime.now(tz=timezone.utc).isoformat()}",
        "",
        "## Disk space",
        "",
        f"- Free space at scan: **{report.free_bytes_before / (1024 ** 3):.2f} GB**",
    ]
    if cleanup_result:
        lines.extend(
            [
                f"- Free space after safe cleanup: **{cleanup_result.get('free_bytes_after', 0) / (1024 ** 3):.2f} GB**",
                f"- Space recovered: **{cleanup_result.get('space_recovered_bytes', 0) / (1024 ** 3):.2f} GB**",
            ]
        )
    lines.extend(
        [
            "",
            "## Totals (classified candidates)",
            "",
            f"- SAFE: {report.totals.get('safe_gb', 0):.3f} GB",
            f"- LIKELY_SAFE: {report.totals.get('likely_safe_gb', 0):.3f} GB",
            f"- TEMP (classified): {report.totals.get('temp_gb', 0):.3f} GB",
            f"- CACHE (classified): {report.totals.get('cache_gb', 0):.3f} GB",
            f"- Recycle Bin: {report.totals.get('recycle_gb', 0):.3f} GB",
            "",
            "## Recommended SAFE actions",
            "",
        ]
    )
    for item in grouped["SAFE"]:
        lines.append(
            f"- `{item.path}` — {item.size_gb:.3f} GB — {item.kind} — {item.reason}"
        )
    lines.extend(["", "## LIKELY_SAFE (manual review)", ""])
    for item in grouped["LIKELY_SAFE"]:
        lines.append(f"- `{item.path}` — {item.size_gb:.3f} GB — {item.reason}")
    lines.extend(["", "## DO NOT TOUCH", ""])
    for item in grouped["DO_NOT_TOUCH"]:
        lines.append(f"- `{item.path}` — {item.size_gb:.3f} GB — {item.reason}")
    if report.notes:
        lines.extend(["", "## Notes", ""])
        for note in report.notes:
            lines.append(f"- {note}")
    if report.top_directories:
        lines.extend(["", "## Top directories (sample)", "", "| GB | Path |", "| --- | --- |"])
        for row in report.top_directories[:20]:
            lines.append(f"| {row['size_gb']} | `{row['path']}` |")
    if report.top_files:
        lines.extend(["", "## Largest files (>= 500 MB)", "", "| GB | Path |", "| --- | --- |"])
        for row in report.top_files[:20]:
            lines.append(f"| {row['size_gb']} | `{row['path']}` |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def cmd_cleanup(args) -> int:
    if args.scan:
        report = scan(include_large_files=not args.fast, include_directory_ranking=bool(args.rank_dirs))
        out = Path(args.out) if args.out else ROOT / "cleanup-report.md"
        write_report_markdown(out, report)
        payload = {
            "free_gb": round(report.free_bytes_before / (1024 ** 3), 3),
            "totals": report.totals,
            "safe_candidates": len([c for c in report.candidates if c.category == "SAFE"]),
            "report_path": str(out),
        }
        print(json.dumps(payload, indent=2))
        return 0

    if args.safe:
        result = safe_clean(dry_run=bool(args.dry_run))
        report = scan(include_large_files=False)
        out = Path(args.out) if args.out else ROOT / "cleanup-report.md"
        write_report_markdown(out, report, cleanup_result=result if not args.dry_run else None)
        print(json.dumps(result, indent=2, default=str))
        return 0

    # Default: non-destructive scan
    report = scan(include_large_files=not args.fast, include_directory_ranking=bool(args.rank_dirs))
    out = Path(args.out) if args.out else ROOT / "cleanup-report.md"
    write_report_markdown(out, report)
    print(json.dumps({"free_gb": round(report.free_bytes_before / (1024 ** 3), 3), "totals": report.totals, "report_path": str(out)}, indent=2))
    return 0
