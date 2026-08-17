"""Small, UTF-8-safe Codex benchmark runner.

The runner keeps the fixture as Codex's working directory, records event
arrival times, and kills only its own process tree after the bounded timeout.
It does not interpret model quality.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _reader(pipe: Any, name: str, output: queue.Queue[tuple[str, float, bytes]]) -> None:
    try:
        for line in iter(pipe.readline, b""):
            output.put((name, time.perf_counter(), line))
    finally:
        pipe.close()


def _stop_tree(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    # Codex can start a child runtime.  The PID is ours, so tree termination
    # cannot touch an unrelated Codex session.
    subprocess.run(
        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_codex(
    *,
    fixture: Path,
    model: str,
    effort: str,
    prompt: str,
    timeout_seconds: float,
    output_path: Path | None = None,
) -> dict[str, Any]:
    fixture = fixture.resolve()
    command = [
        "codex",
        "exec",
        "--ephemeral",
        "--json",
        "--skip-git-repo-check",
        # The installed Windows sandbox helper is missing on this machine.
        # Fixtures are disposable copies, so use Codex's supported full-access
        # mode rather than reporting a false model failure.
        "--sandbox",
        "danger-full-access",
        "--model",
        model,
        "-c",
        f"model_reasoning_effort={effort}",
        "-c",
        "approval_policy=never",
        "-C",
        str(fixture),
        prompt,
    ]
    started = time.perf_counter()
    process_started_at = _utc_now()
    events: list[dict[str, Any]] = []
    stderr_lines: list[str] = []
    stdout_lines: list[str] = []
    stderr_raw_lines: list[str] = []
    first_event_ms: float | None = None
    first_useful_ms: float | None = None
    q: queue.Queue[tuple[str, float, bytes]] = queue.Queue()
    process = subprocess.Popen(
        command,
        cwd=str(fixture),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )
    threads = [
        threading.Thread(target=_reader, args=(process.stdout, "stdout", q), daemon=True),
        threading.Thread(target=_reader, args=(process.stderr, "stderr", q), daemon=True),
    ]
    for thread in threads:
        thread.start()

    deadline = started + timeout_seconds
    while time.perf_counter() < deadline:
        try:
            stream, observed, raw = q.get(timeout=0.1)
        except queue.Empty:
            if process.poll() is not None and q.empty():
                break
            continue
        text = raw.decode("utf-8", errors="replace")
        if stream == "stderr":
            stderr_raw_lines.append(text)
            stderr_lines.append(text.rstrip("\r\n"))
            continue
        stdout_lines.append(text)
        if first_event_ms is None:
            first_event_ms = round((observed - started) * 1000, 1)
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            event = {"type": "non_json_stdout", "text": text.rstrip("\r\n")}
        event = dict(event)
        event.setdefault("observedMs", round((observed - started) * 1000, 1))
        events.append(event)
        event_type = event.get("type")
        if first_useful_ms is None and event_type in {
            "item.started",
            "item.completed",
            "item.updated",
            "turn.started",
            "turn.completed",
            "agent_message",
        }:
            first_useful_ms = round((observed - started) * 1000, 1)

    timed_out = process.poll() is None
    if timed_out:
        _stop_tree(process)
    else:
        process.wait(timeout=5)
    for thread in threads:
        thread.join(timeout=1)
    while not q.empty():
        stream, observed, raw = q.get_nowait()
        text = raw.decode("utf-8", errors="replace")
        if stream == "stderr":
            stderr_raw_lines.append(text)
            stderr_lines.append(text.rstrip("\r\n"))
        else:
            stdout_lines.append(text)
            try:
                event = dict(json.loads(text))
            except json.JSONDecodeError:
                event = {"type": "non_json_stdout", "text": text.rstrip("\r\n")}
            event.setdefault("observedMs", round((observed - started) * 1000, 1))
            events.append(event)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
    process_completed_at = _utc_now()
    result: dict[str, Any] = {
        "model": model,
        "reasoningEffort": effort,
        "fixture": str(fixture),
        "cwd": str(fixture),
        "command": command[:-1] + ["<prompt>"],
        "processStartedAt": process_started_at,
        "processCompletedAt": process_completed_at,
        "status": "TIMEOUT" if timed_out else "COMPLETED",
        "exitCode": process.returncode,
        "elapsedMs": elapsed_ms,
        "firstEventMs": first_event_ms,
        "firstUsefulEventMs": first_useful_ms,
        "eventsObserved": len(events),
        "events": events,
        "stdoutLines": stdout_lines,
        "stderr": stderr_lines,
        "stderrRawLines": stderr_raw_lines,
    }
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run_codex(
        fixture=args.fixture,
        model=args.model,
        effort=args.effort,
        prompt=args.prompt,
        timeout_seconds=args.timeout,
        output_path=args.output,
    )
    print(json.dumps({k: result[k] for k in ("status", "exitCode", "elapsedMs", "firstEventMs", "firstUsefulEventMs", "eventsObserved")}, ensure_ascii=False))
    return 0 if result["status"] == "COMPLETED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
