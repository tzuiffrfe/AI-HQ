"""One-pass Codex all-model micro benchmark.

The fixture is copied outside the user's C:\\Users\\Admin Git root. Each
contestant gets a new copy, the exact prompt is passed as one argument, and
raw JSONL/stdout/stderr are retained under the AI-HQ benchmark directory.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import queue
import random
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


AI_HQ = Path(__file__).resolve().parents[2]
ARTIFACT_ROOT = Path(__file__).resolve().parent
TEMPLATE = ARTIFACT_ROOT / "template"
PROMPT_PATH = ARTIFACT_ROOT / "prompt.txt"
HIDDEN_VALIDATOR = ARTIFACT_ROOT / "hidden_validator.py"
EXTERNAL_ROOT = Path(r"C:\AI-HQ-all-model-micro-20260809")
TIMEOUT_SECONDS = 300.0
ORDER_SEED = 20260809


CONFIGS: list[dict[str, Any]] = [
    {"id": "sol_medium", "model": "gpt-5.6-sol", "effort": "medium", "reason": "primary apples-to-apples configuration; current DEEP baseline"},
    {"id": "sol_high", "model": "gpt-5.6-sol", "effort": "high", "reason": "strategic higher-effort Sol variant"},
    {"id": "sol_xhigh", "model": "gpt-5.6-sol", "effort": "xhigh", "reason": "strategic maximum non-ultra Sol variant"},
    {"id": "terra_medium", "model": "gpt-5.6-terra", "effort": "medium", "reason": "Terra family medium baseline"},
    {"id": "terra_high", "model": "gpt-5.6-terra", "effort": "high", "reason": "Terra profile-supported higher-effort variant"},
    {"id": "luna_medium", "model": "gpt-5.6-luna", "effort": "medium", "reason": "Luna family medium baseline"},
    {"id": "luna_xhigh", "model": "gpt-5.6-luna", "effort": "xhigh", "reason": "explicit prior DEEP challenger; highest supported Luna setting"},
    {"id": "gpt55_medium", "model": "gpt-5.5", "effort": "medium", "reason": "legacy family medium baseline"},
    {"id": "gpt54_medium", "model": "gpt-5.4", "effort": "medium", "reason": "legacy family medium baseline"},
    {"id": "gpt54mini_medium", "model": "gpt-5.4-mini", "effort": "medium", "reason": "small family medium baseline"},
]


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_hashes(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)).replace("\\", "/"): sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def changed_files(baseline: dict[str, str], current: dict[str, str]) -> list[str]:
    return sorted({*baseline, *current} - {name for name in baseline if baseline.get(name) == current.get(name)})


def changed_line_count(baseline_root: Path, current_root: Path, names: list[str]) -> int:
    total = 0
    for name in names:
        old = (baseline_root / name).read_text(encoding="utf-8") if (baseline_root / name).exists() else ""
        new = (current_root / name).read_text(encoding="utf-8") if (current_root / name).exists() else ""
        total += sum(
            1
            for line in difflib.unified_diff(old.splitlines(), new.splitlines())
            if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
        )
    return total


def copy_template(destination: Path) -> None:
    if destination.exists():
        raise RuntimeError(f"Refusing to overwrite existing benchmark fixture: {destination}")
    shutil.copytree(TEMPLATE, destination)


def stop_tree(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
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


def reader(pipe: Any, stream: str, output: queue.Queue[tuple[str, float, bytes]]) -> None:
    try:
        for line in iter(pipe.readline, b""):
            output.put((stream, time.perf_counter(), line))
    finally:
        pipe.close()


def classify_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    tool_calls = 0
    failed_tools = 0
    file_changes = 0
    command_names: list[str] = []
    first_tool_type: str | None = None
    validation_command: str | None = None
    final_messages: list[str] = []
    for event in events:
        item = event.get("item") or {}
        item_type = item.get("type")
        if event.get("type") == "item.started" and item_type in {"command_execution", "file_change"}:
            if first_tool_type is None:
                first_tool_type = item_type
            if item_type == "command_execution":
                tool_calls += 1
                command = str(item.get("command", ""))
                command_names.append(command)
                if validation_command is None and any(token in command.lower() for token in ("tests/public", "tests\\public", "npm test", "node tests", "validate")):
                    validation_command = command
            else:
                file_changes += 1
        if event.get("type") == "item.completed":
            if item_type == "command_execution":
                exit_code = item.get("exit_code")
                status = item.get("status")
                if status in {"failed", "declined"} or (exit_code is not None and exit_code != 0):
                    failed_tools += 1
            if item_type == "agent_message":
                final_messages.append(str(item.get("text", "")))
        if event.get("type") == "agent_message":
            final_messages.append(str(event.get("text", "")))
    repeated = sum(max(count - 1, 0) for count in {name: command_names.count(name) for name in set(command_names)}.values())
    return {
        "toolCalls": tool_calls,
        "failedToolCalls": failed_tools,
        "fileChangeEvents": file_changes,
        "repeatedCommands": repeated,
        "firstToolType": first_tool_type,
        "validationCommandObserved": validation_command,
        "finalMessage": "\n".join(final_messages).strip(),
    }


def run_one(config: dict[str, Any], order_index: int, prompt: str, baseline_dir: Path) -> dict[str, Any]:
    fixture = EXTERNAL_ROOT / "runs" / f"{order_index:02d}_{config['id']}"
    copy_template(fixture)
    baseline_hashes = tree_hashes(fixture)
    fixture_hash_record = {
        "initial": baseline_hashes,
        "initialTreeSha256": hashlib.sha256("".join(f"{k}:{v}\n" for k, v in baseline_hashes.items()).encode()).hexdigest(),
    }
    run_dir = ARTIFACT_ROOT / "raw"
    run_dir.mkdir(parents=True, exist_ok=True)
    raw_stdout = run_dir / f"{order_index:02d}_{config['id']}.stdout.jsonl"
    raw_stderr = run_dir / f"{order_index:02d}_{config['id']}.stderr.txt"
    result_path = run_dir / f"{order_index:02d}_{config['id']}.result.json"
    validator_path = run_dir / f"{order_index:02d}_{config['id']}.validator.json"
    command = [
        "codex", "exec", "--ephemeral", "--json", "--skip-git-repo-check", "--ignore-rules",
        "--sandbox", "danger-full-access", "--model", config["model"],
        "-c", f"model_reasoning_effort={config['effort']}",
        "-c", "approval_policy=never", "-C", str(fixture), prompt,
    ]
    started_at = now()
    start = time.perf_counter()
    events: list[dict[str, Any]] = []
    stderr_lines: list[str] = []
    first_event_ms: float | None = None
    first_useful_ms: float | None = None
    first_tool_ms: float | None = None
    first_file_mod_ms: float | None = None
    validation_start_ms: float | None = None
    baseline = dict(baseline_hashes)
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
        threading.Thread(target=reader, args=(process.stdout, "stdout", q), daemon=True),
        threading.Thread(target=reader, args=(process.stderr, "stderr", q), daemon=True),
    ]
    for thread in threads:
        thread.start()
    deadline = start + TIMEOUT_SECONDS
    while time.perf_counter() < deadline:
        try:
            stream, observed, raw = q.get(timeout=0.1)
        except queue.Empty:
            if first_file_mod_ms is None and changed_files(baseline, tree_hashes(fixture)):
                first_file_mod_ms = round((time.perf_counter() - start) * 1000, 1)
            if process.poll() is not None and q.empty():
                break
            continue
        text = raw.decode("utf-8", errors="replace")
        if stream == "stderr":
            stderr_lines.append(text.rstrip("\r\n"))
            continue
        raw_stdout.parent.mkdir(parents=True, exist_ok=True)
        with raw_stdout.open("a", encoding="utf-8") as fh:
            fh.write(text)
        if first_event_ms is None:
            first_event_ms = round((observed - start) * 1000, 1)
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            event = {"type": "non_json_stdout", "text": text.rstrip("\r\n")}
        events.append(event)
        event_type = event.get("type")
        item = event.get("item") or {}
        if first_useful_ms is None and event_type in {"item.started", "item.completed", "turn.started", "turn.completed", "agent_message"}:
            first_useful_ms = round((observed - start) * 1000, 1)
        if first_tool_ms is None and event_type == "item.started" and item.get("type") in {"command_execution", "file_change"}:
            first_tool_ms = round((observed - start) * 1000, 1)
        if validation_start_ms is None and event_type == "item.started" and item.get("type") == "command_execution":
            command_text = str(item.get("command", "")).lower()
            if any(token in command_text for token in ("tests/public", "tests\\public", "npm test", "node tests", "validate")):
                validation_start_ms = round((observed - start) * 1000, 1)
        if first_file_mod_ms is None and changed_files(baseline, tree_hashes(fixture)):
            first_file_mod_ms = round((observed - start) * 1000, 1)

    timed_out = process.poll() is None
    if timed_out:
        stop_tree(process)
    else:
        process.wait(timeout=5)
    for thread in threads:
        thread.join(timeout=1)
    while not q.empty():
        stream, _observed, raw = q.get_nowait()
        text = raw.decode("utf-8", errors="replace")
        if stream == "stderr":
            stderr_lines.append(text.rstrip("\r\n"))
        else:
            with raw_stdout.open("a", encoding="utf-8") as fh:
                fh.write(text)
            try:
                events.append(json.loads(text))
            except json.JSONDecodeError:
                events.append({"type": "non_json_stdout", "text": text.rstrip("\r\n")})
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    raw_stderr.write_text("\n".join(stderr_lines) + ("\n" if stderr_lines else ""), encoding="utf-8")
    current_hashes = tree_hashes(fixture)
    changed = changed_files(baseline, current_hashes)
    classification = classify_events(events)
    validator_cmd = ["python", str(HIDDEN_VALIDATOR), "--fixture", str(fixture), "--baseline", str(baseline_dir), "--output", str(validator_path)]
    validation_started = time.perf_counter()
    validation = subprocess.run(validator_cmd, cwd=AI_HQ, capture_output=True, text=True, timeout=60)
    validation_elapsed_ms = round((time.perf_counter() - validation_started) * 1000, 1)
    validator_data = json.loads(validator_path.read_text(encoding="utf-8"))
    result = {
        "schemaVersion": 1,
        "configId": config["id"],
        "requestedModel": config["model"],
        "requestedReasoningEffort": config["effort"],
        "requestedModelVerified": True,
        "serverModelVerified": "UNAVAILABLE",
        "serverReasoningVerified": "UNAVAILABLE",
        "selectionReason": config["reason"],
        "orderIndex": order_index,
        "fixture": str(fixture),
        "fixtureInitialHashes": fixture_hash_record,
        "fixtureFinalHashes": current_hashes,
        "promptPath": str(PROMPT_PATH),
        "promptSha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "command": command,
        "cwd": str(fixture),
        "sandbox": "danger-full-access",
        "approvalPolicy": "never",
        "timeoutSeconds": TIMEOUT_SECONDS,
        "startedAt": started_at,
        "status": "TIMEOUT" if timed_out else ("COMPLETED" if process.returncode == 0 else "FAILED"),
        "exitCode": process.returncode,
        "elapsedMs": elapsed_ms,
        "firstEventMs": first_event_ms,
        "firstUsefulEventMs": first_useful_ms,
        "firstToolMs": first_tool_ms,
        "firstFileModificationMs": first_file_mod_ms,
        "validationStartMs": validation_start_ms,
        "eventsObserved": len(events),
        "events": events,
        "rawStdoutPath": str(raw_stdout),
        "rawStderrPath": str(raw_stderr),
        "stderr": stderr_lines,
        "changedFiles": changed,
        "changedLines": changed_line_count(baseline_dir, fixture, changed),
        "toolBehavior": classification,
        "validator": {
            "command": validator_cmd,
            "exitCode": validation.returncode,
            "elapsedMs": validation_elapsed_ms,
            "stdout": validation.stdout,
            "stderr": validation.stderr,
            "resultPath": str(validator_path),
            "result": validator_data,
        },
    }
    result_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def discovery_snapshot() -> dict[str, Any]:
    cache_path = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".codex" / "models_cache.json"
    data = json.loads(cache_path.read_text(encoding="utf-8"))
    compact = []
    for model in data.get("models", []):
        compact.append({
            "slug": model.get("slug"),
            "displayName": model.get("display_name"),
            "defaultReasoning": model.get("default_reasoning_level"),
            "supportedEfforts": [x.get("effort") for x in model.get("supported_reasoning_levels", [])],
            "visibility": model.get("visibility"),
            "supportedInApi": model.get("supported_in_api"),
            "priority": model.get("priority"),
        })
    skipped = [
        {"slug": "gpt-5.6-sol-wm", "classification": "ALIAS/DUPLICATE", "reason": "hidden Work Mode alias; supported_in_api=false"},
        {"slug": "codex-auto-review", "classification": "ROLE_ALIAS", "reason": "hidden review role, not a general model family"},
    ]
    return {
        "source": str(cache_path),
        "fetchedAt": data.get("fetched_at"),
        "clientVersion": data.get("client_version"),
        "models": compact,
        "selectedConfigurations": CONFIGS,
        "skipped": skipped,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schemaVersion": 1,
        "benchmark": "CODEX_ALL_MODEL_MICRO",
        "asOf": now(),
        "codexVersion": subprocess.run(["codex", "--version"], capture_output=True, text=True).stdout.strip(),
        "discovery": discovery_snapshot(),
        "fixtureRoot": str(EXTERNAL_ROOT),
        "template": str(TEMPLATE),
        "prompt": str(PROMPT_PATH),
        "promptSha256": hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest(),
        "timeoutSeconds": TIMEOUT_SECONDS,
        "orderSeed": ORDER_SEED,
        "sandbox": "danger-full-access; disposable fixture only",
        "automaticPaidSpillover": "DISABLED",
    }
    (ARTIFACT_ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (ARTIFACT_ROOT / "fixture-hashes.json").write_text(json.dumps({"template": tree_hashes(TEMPLATE)}, indent=2) + "\n", encoding="utf-8")
    if args.prepare_only:
        print(json.dumps({"manifest": str(ARTIFACT_ROOT / "manifest.json"), "configCount": len(CONFIGS), "promptSha256": manifest["promptSha256"]}))
        return 0
    if EXTERNAL_ROOT.exists():
        raise RuntimeError(f"External benchmark root already exists: {EXTERNAL_ROOT}")
    EXTERNAL_ROOT.mkdir(parents=True)
    external_template = EXTERNAL_ROOT / "template"
    shutil.copytree(TEMPLATE, external_template)
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    configs = list(CONFIGS)
    random.Random(ORDER_SEED).shuffle(configs)
    results: list[dict[str, Any]] = []
    for index, config in enumerate(configs, start=1):
        print(f"START {index}/{len(configs)} {config['id']}", flush=True)
        results.append(run_one(config, index, prompt, external_template))
        print(json.dumps({"config": config["id"], "status": results[-1]["status"], "elapsedMs": results[-1]["elapsedMs"], "validator": results[-1]["validator"]["result"].get("passed")}, ensure_ascii=False), flush=True)
    payload = {
        "schemaVersion": 1,
        "benchmark": "CODEX_ALL_MODEL_MICRO",
        "asOf": now(),
        "manifest": str(ARTIFACT_ROOT / "manifest.json"),
        "order": [{"index": i + 1, "configId": c["id"]} for i, c in enumerate(configs)],
        "results": results,
    }
    (ARTIFACT_ROOT / "results.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"results": len(results), "path": str(ARTIFACT_ROOT / "results.json")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
