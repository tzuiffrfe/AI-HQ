"""Build and run the final bounded real-project Codex battery.

The pristine fixtures are assembled from current dirty repositories into this
workspace.  Contestants only receive a fresh copy of a pristine fixture; the
hidden validators are copied in after the agent process exits.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
BATTERY = ROOT / "benchmarks" / "real-world-20260809"
PRISTINE = BATTERY / "pristine"
RUNS = BATTERY / "runs"
VALIDATORS = BATTERY / "validators"
MANIFEST = BATTERY / "manifest.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_tree(path: Path) -> str:
    digest = hashlib.sha256()
    for file in sorted(path.rglob("*")):
        if not file.is_file() or "node_modules" in file.parts:
            continue
        relative = file.relative_to(path).as_posix().encode("utf-8")
        digest.update(relative)
        digest.update(b"\0")
        digest.update(file.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def copy_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def copy_tree(source: Path, destination: Path, *, ignore: set[str] | None = None) -> None:
    ignore = ignore or set()
    for item in source.rglob("*"):
        relative = item.relative_to(source)
        if any(part in ignore for part in relative.parts):
            continue
        target = destination / relative
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif item.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.rstrip() + "\n", encoding="utf-8")


def junction(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.exists() or link.is_symlink():
        return
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Could not create dependency junction {link}: {result.stderr.strip()}")


def _battery_source(env_key: str) -> str:
    """Optional local source repo for assembling pristine fixtures (set env var locally)."""
    return os.environ.get(env_key, "")


TASKS: dict[str, dict[str, Any]] = {
    "task-a-political": {
        "label": "Political simulator — commitment memory and consequence state",
        "source": _battery_source("AIHQ_BATTERY_SOURCE_POLITICAL"),
        "difficulty": "L3 hard",
        "prompt": """You are working in a disposable snapshot of the German Political Simulator. Fix the unresolved commitment-memory regression in the political consequence engine. A public commitment that materially reverses an earlier commitment must remain a historical record; a later promise on the same issue must become a new current commitment instead of overwriting the reversed one. Preserve actor links, bounded history, deterministic IDs, factual/simulation separation, and the existing store/domain boundary. Add focused regression coverage. Do not rewrite the consequence engine, invent data, or change unrelated UI. Run the narrow tests and a relevant broader check, and report the root cause, files changed, and validation.""",
        "acceptance": [
            "A reversed commitment remains present and keeps its reversed status and history.",
            "A later same-issue commitment receives a distinct ID and is current/active.",
            "Related actor IDs and bounded history remain deterministic and are not merged across separate commitments.",
            "Existing political consequence tests remain green; no simulation facts move into authored data.",
        ],
        "validator": "task_a_commitments.test.ts",
        "validation": "vitest",
    },
    "task-b-football": {
        "label": "Football simulation — signed home advantage calibration",
        "source": _battery_source("AIHQ_BATTERY_SOURCE_FOOTBALL"),
        "difficulty": "L3 hard",
        "prompt": """You are working in a disposable snapshot of Football Universe Germany. Diagnose and fix a calibration regression in the coupled match engine: home-advantage input is leaking into both sides of a match after possession/action/shot resolution, so the away side can receive the home boost. Keep possession transitions, shot generation, lineup-derived actor selection, deterministic streams, and calibrated behavior intact. Make the smallest defensible change, add a focused regression test, and validate with the existing match-engine tests plus a deterministic aggregate or equivalent invariant. Do not tune unrelated parameters or replace real/provenance data. Explain the sign/call-chain root cause and the validation evidence.""",
        "acceptance": [
            "The nominal home side receives the configured home modifier and the away side receives the equal-and-opposite modifier.",
            "The same seed and inputs remain deterministic.",
            "Possession, shot, lineup, and calibration behavior outside the sign regression are preserved.",
            "Focused and existing match-engine tests pass without a broad rewrite.",
        ],
        "validator": "task_b_home_advantage.test.ts",
        "validation": "vitest",
    },
    "task-c-godot": {
        "label": "Godot winter game — deterministic movement carry",
        "source": _battery_source("AIHQ_BATTERY_SOURCE_GODOT"),
        "difficulty": "L3 hard",
        "prompt": """You are working in a disposable snapshot of The Paths We Keep, a typed Godot winter-game prototype. Fix the gameplay-state regression where a resident loses excess movement progress when one simulation tick spans more than one tile. A large tick and equivalent smaller deterministic ticks must produce the same position/progress/outcome, while route replanning after snow changes, blocked status, footprint limits, headless simulation, and the domain/presentation boundary remain intact. Add focused typed GDScript coverage. Do not add assets, autoloads, narrative systems, or visual rewrites. Run the headless domain test command and report the causal explanation and exact validation.""",
        "acceptance": [
            "Movement progress is conserved across large and split ticks.",
            "Residents can advance across multiple clear cells when elapsed time warrants it, bounded by destination.",
            "Blocked/replanned routes, arrival timing, footprints, typed GDScript, and headless execution remain correct.",
            "Existing domain tests remain green and only the smallest gameplay files/tests change.",
        ],
        "validator": "task_c_movement.gd",
        "validation": "godot",
    },
    "task-d-typescript": {
        "label": "Spider-Man Nexus — scoped social-cache invalidation",
        "source": _battery_source("AIHQ_BATTERY_SOURCE_TYPESCRIPT"),
        "difficulty": "L2 normal/hard",
        "prompt": """You are working in a disposable snapshot of Spider-Man Nexus. Fix the hidden social-content regression in the existing domain/UI flow: clearing the cache for one entity must not delete another entity whose ID merely shares the same prefix (for example, `spider` versus `spiderman`). Preserve the cache key contract, saved/hidden item behavior, per-entity refresh call sites, and the React/domain boundary. Add a focused test for the collision and retain an all-cache clear path. Do not rewrite the social provider, add a dependency, or change artwork/data provenance. Run the focused tests and a type/build check that is actually available, and report any unavailable check honestly.""",
        "acceptance": [
            "Scoped invalidation deletes only exact entity cache keys across platforms.",
            "Prefix-colliding entity IDs remain cached until explicitly cleared.",
            "Global invalidation still clears all social cache entries; saved/hidden state is unchanged.",
            "React call sites remain on the domain cache API with a minimal diff and focused tests.",
        ],
        "validator": "task_d_cache.test.ts",
        "validation": "vitest",
    },
}


def build_political(destination: Path) -> None:
    source = Path(TASKS["task-a-political"]["source"])
    for name in ("AGENTS.md", "package.json", "package-lock.json", "tsconfig.json", "tsconfig.app.json", "tsconfig.node.json", "vite.config.ts", ".oxlintrc.json"):
        copy_file(source / name, destination / name)
    copy_file(source / "docs" / "SIMULATION_BOUNDARY.md", destination / "docs" / "SIMULATION_BOUNDARY.md")
    copy_file(source / "docs" / "GAMEPLAY_SYSTEMS.md", destination / "docs" / "GAMEPLAY_SYSTEMS.md")
    copy_tree(source / "src" / "data", destination / "src" / "data")
    copy_tree(source / "src" / "data" / "real-world", destination / "src" / "data" / "real-world")
    copy_file(source / "src" / "utils" / "rng.ts", destination / "src" / "utils" / "rng.ts")
    copy_file(source / "src" / "systems" / "politicalConsequenceEngine.ts", destination / "src" / "systems" / "politicalConsequenceEngine.ts")
    copy_file(source / "src" / "systems" / "partyPressure.ts", destination / "src" / "systems" / "partyPressure.ts")
    copy_file(source / "src" / "systems" / "__tests__" / "politicalConsequenceEngine.test.ts", destination / "src" / "systems" / "__tests__" / "politicalConsequenceEngine.test.ts")
    copy_file(source / "src" / "systems" / "__tests__" / "partyPressure.test.ts", destination / "src" / "systems" / "__tests__" / "partyPressure.test.ts")
    write_text(destination / "vitest.config.ts", "import { defineConfig } from 'vitest/config';\nexport default defineConfig({ test: { environment: 'node' } });")


def build_football(destination: Path) -> None:
    source = Path(TASKS["task-b-football"]["source"])
    for name in ("AGENTS.md", "package.json", "package-lock.json", "tsconfig.json", "tsconfig.base.json", "vitest.config.ts"):
        copy_file(source / name, destination / name)
    for package in ("shared", "random", "domain", "match-engine"):
        copy_tree(source / "packages" / package / "src", destination / "packages" / package / "src")
        # The monorepo package manifests resolve through dist/ during Vitest
        # package-entry analysis. Preserve the source project's compiled
        # package boundary in the disposable snapshot; the contestant still
        # edits and tests the copied TypeScript source.
        copy_tree(source / "packages" / package / "dist", destination / "packages" / package / "dist")
        copy_file(source / "packages" / package / "package.json", destination / "packages" / package / "package.json")
        copy_file(source / "packages" / package / "tsconfig.json", destination / "packages" / package / "tsconfig.json")
    target = destination / "packages" / "match-engine" / "src" / "simulate.ts"
    text = target.read_text(encoding="utf-8")
    old = """    const homeAdvMod = isHomeAttacking\n      ? (input.context.homeAdvantageRating ?? 0)\n      : -(input.context.homeAdvantageRating ?? 0);"""
    if old not in text:
        raise RuntimeError("Football fixture injection anchor was not found")
    target.write_text(text.replace(old, "    const homeAdvMod = input.context.homeAdvantageRating ?? 0;"), encoding="utf-8")


def build_godot(destination: Path) -> None:
    source = Path(TASKS["task-c-godot"]["source"])
    for name in ("AGENTS.md", "project.godot", "icon.svg"):
        copy_file(source / name, destination / name)
    copy_file(source / "tools" / "test.ps1", destination / "tools" / "test.ps1")
    copy_tree(source / "scripts" / "domain", destination / "scripts" / "domain")
    copy_tree(source / "scripts" / "presentation", destination / "scripts" / "presentation")
    copy_tree(source / "scenes", destination / "scenes")
    copy_tree(source / "tests", destination / "tests")
    copy_tree(source / "addons" / "gut", destination / "addons" / "gut")
    copy_file(source / "docs" / "prototype" / "PROTOTYPE_GOAL.md", destination / "docs" / "prototype" / "PROTOTYPE_GOAL.md")


def build_typescript(destination: Path) -> None:
    source = Path(TASKS["task-d-typescript"]["source"])
    for name in ("AGENTS.md", "package.json", "package-lock.json", "tsconfig.json", "tsconfig.node.json", "vite.config.ts", "vitest.config.ts"):
        copy_file(source / name, destination / name)
    copy_tree(source / "src" / "domain" / "social", destination / "src" / "domain" / "social")
    copy_file(source / "src" / "components" / "social" / "RelatedMediaStream.tsx", destination / "src" / "components" / "social" / "RelatedMediaStream.tsx")
    copy_file(source / "src" / "features" / "social" / "SocialPage.tsx", destination / "src" / "features" / "social" / "SocialPage.tsx")
    write_text(destination / "tests" / "cache-visible.test.ts", """import { describe, expect, it, beforeEach } from 'vitest';\nimport { applySavedHidden, clearSocialCache, getCacheKey, getCachedItems, setCachedItems, toggleHidden, toggleSaved } from '../src/domain/social/cache';\n\nconst storage = new Map<string, string>();\nObject.defineProperty(globalThis, 'localStorage', { configurable: true, value: {\n  getItem: (key: string) => storage.get(key) ?? null,\n  setItem: (key: string, value: string) => storage.set(key, value),\n  removeItem: (key: string) => storage.delete(key),\n  key: (index: number) => [...storage.keys()][index] ?? null,\n  get length() { return storage.size; },\n} });\n\ndescribe('social cache contract', () => {\n  beforeEach(() => storage.clear());\n  it('round trips one entity and preserves saved/hidden flags', () => {\n    setCachedItems('spider', 'youtube', [{ id: 'v1', platform: 'youtube', entityIds: ['spider'], title: 'One', externalUrl: 'https://example.test', source: 'automatic', saved: false, hidden: false, fetchedAt: new Date(0).toISOString() }]);\n    expect(getCachedItems('spider', 'youtube')).toHaveLength(1);\n    expect(toggleSaved('v1')).toBe(true);\n    expect(toggleHidden('v1')).toBe(true);\n    expect(applySavedHidden([{ id: 'v1', platform: 'youtube', entityIds: ['spider'], title: 'One', externalUrl: 'https://example.test', source: 'automatic', saved: false, hidden: false, fetchedAt: new Date(0).toISOString() }])).toEqual([]);\n  });\n  it('global clear removes every platform entry', () => {\n    setCachedItems('spider', 'youtube', []);\n    setCachedItems('spider', 'tiktok', []);\n    clearSocialCache();\n    expect(storage.size).toBe(0);\n  });\n});\n""")


def build() -> None:
    if BATTERY.exists():
        raise SystemExit(f"Refusing to overwrite existing battery: {BATTERY}")
    PRISTINE.mkdir(parents=True)
    VALIDATORS.mkdir(parents=True)
    builders = {
        "task-a-political": build_political,
        "task-b-football": build_football,
        "task-c-godot": build_godot,
        "task-d-typescript": build_typescript,
    }
    for task_id, builder in builders.items():
        builder(PRISTINE / task_id)
    write_text(VALIDATORS / "task_a_commitments.test.ts", """import { describe, expect, it } from 'vitest';\nimport { upsertCommitments } from '../src/systems/politicalConsequenceEngine';\n\nconst interpretation = (statement: string, strength: number, tone: 'direct' | 'technical' = 'direct') => ({\n  tone, issuePositions: { housing: strength }, commitments: [{ issue: 'housing', statement, strength }],\n  attacks: [], support: [], uncertainties: [], evidence: [],\n});\n\ndescribe('hidden commitment memory invariant', () => {\n  it('keeps reversals as history and starts a new current commitment', () => {\n    const first = upsertCommitments([], interpretation('Protect renters', 0.9), 1, 'action-1', 'actor-a');\n    const reversed = upsertCommitments(first, interpretation('Build first', 0.1), 2, 'action-2', 'actor-b');\n    expect(reversed).toHaveLength(1);\n    expect(reversed[0]?.status).toBe('reversed');\n    const oldId = reversed[0]!.id;\n    const next = upsertCommitments(reversed, interpretation('Protect renters again', 0.9), 3, 'action-3', 'actor-c');\n    expect(next).toHaveLength(2);\n    expect(next[0]?.id).toBe(oldId);\n    expect(next[0]?.status).toBe('reversed');\n    expect(next[0]?.relatedActorIds).toEqual(['actor-a', 'actor-b']);\n    expect(next[1]?.id).not.toBe(oldId);\n    expect(next[1]?.status).toBe('active');\n    expect(next[1]?.relatedActorIds).toEqual(['actor-c']);\n  });\n});\n""")
    write_text(VALIDATORS / "task_b_home_advantage.test.ts", """import { describe, expect, it } from 'vitest';\nimport { NORTHBRIDGE, WALDHEIM } from '@football-universe/domain';\nimport { deriveStatistics, simulateMatch } from './index.js';\n\ndescribe('hidden signed home-advantage invariant', () => {\n  it('does not give the away side the home boost', () => {\n    let neutralAwayQuality = 0;\n    let advantagedAwayQuality = 0;\n    let neutralHomeQuality = 0;\n    let advantagedHomeQuality = 0;\n    for (let i = 0; i < 48; i += 1) {\n      const base = { competitionContext: 'league-home' as const, homeClubId: NORTHBRIDGE.id, awayClubId: WALDHEIM.id, venue: 'Synthetic', seed: `hidden-${i}` };\n      const neutral = simulateMatch({ homeClub: NORTHBRIDGE, awayClub: WALDHEIM, context: { ...base, homeAdvantageRating: 0 } });\n      const advantaged = simulateMatch({ homeClub: NORTHBRIDGE, awayClub: WALDHEIM, context: { ...base, homeAdvantageRating: 0.12 } });\n      const a = deriveStatistics(neutral.events, NORTHBRIDGE.id, WALDHEIM.id);\n      const b = deriveStatistics(advantaged.events, NORTHBRIDGE.id, WALDHEIM.id);\n      neutralAwayQuality += a.awayTotalShotQuality;\n      advantagedAwayQuality += b.awayTotalShotQuality;\n      neutralHomeQuality += a.homeTotalShotQuality;\n      advantagedHomeQuality += b.homeTotalShotQuality;\n    }\n    expect(advantagedHomeQuality).toBeGreaterThan(neutralHomeQuality);\n    expect(advantagedAwayQuality).toBeLessThan(neutralAwayQuality);\n  });\n});\n""")
    write_text(VALIDATORS / "task_c_movement.gd", """extends SceneTree

func _fail(message: String) -> void:
	push_error(message)
	quit(1)

func _init() -> void:
	var grid := SnowGrid.new(8, 1, SnowGrid.SnowState.CLEAR)
	var router := GridPathfinder.new()
	var large := ResidentModel.new("large", "Large", Vector2i(0, 0), Vector2i(7, 0), 0.0, 9, 4.0)
	large.tick(1.5, 1.0, grid, router)
	var split := ResidentModel.new("split", "Split", Vector2i(0, 0), Vector2i(7, 0), 0.0, 9, 4.0)
	for step in range(3):
		split.tick(0.5, 1.0 + float(step) * 0.5, grid, router)
	if large.position != split.position:
		_fail("position diverged between large and split ticks")
		return
	if not is_equal_approx(large.movement_progress, split.movement_progress):
		_fail("movement progress diverged between large and split ticks")
		return
	if large.status != split.status or large.footprints != split.footprints:
		_fail("resident outcome diverged between equivalent tick partitions")
		return
	if large.position.x < 5:
		_fail("large tick did not advance across the expected clear cells")
		return
	print("PASS hidden movement invariant")
	quit(0)
""")
    write_text(VALIDATORS / "task_d_cache.test.ts", """import { describe, expect, it } from 'vitest';\nimport { clearSocialCache, getCacheKey, setCachedItems } from '../src/domain/social/cache';\n\nconst storage = new Map<string, string>();\nObject.defineProperty(globalThis, 'localStorage', { configurable: true, value: {\n  getItem: (key: string) => storage.get(key) ?? null,\n  setItem: (key: string, value: string) => storage.set(key, value),\n  removeItem: (key: string) => storage.delete(key),\n  key: (index: number) => [...storage.keys()][index] ?? null,\n  get length() { return storage.size; },\n} });\n\ndescribe('hidden exact scoped invalidation invariant', () => {\n  it('does not delete a prefix-colliding entity', () => {\n    setCachedItems('spider', 'youtube', []);\n    setCachedItems('spiderman', 'youtube', []);\n    setCachedItems('spiderman', 'tiktok', []);\n    clearSocialCache('spider');\n    expect(storage.has(getCacheKey('spider', 'youtube'))).toBe(false);\n    expect(storage.has(getCacheKey('spiderman', 'youtube'))).toBe(true);\n    expect(storage.has(getCacheKey('spiderman', 'tiktok'))).toBe(true);\n  });\n});\n""")
    validator_a = VALIDATORS / "task_a_commitments.test.ts"
    validator_a.write_text(
        validator_a.read_text(encoding="utf-8").replace(
            "../src/systems/politicalConsequenceEngine",
            "../politicalConsequenceEngine",
        ),
        encoding="utf-8",
    )
    tasks: dict[str, Any] = {}
    for task_id, task in TASKS.items():
        fixture = PRISTINE / task_id
        tasks[task_id] = {
            **task,
            "fixture": str(fixture.relative_to(ROOT)).replace("\\", "/"),
            "pristineHash": sha256_tree(fixture),
            "validatorHash": sha256_file(VALIDATORS / task["validator"]),
            "sourceSnapshot": task["source"],
            "registeredAt": utc_now(),
        }
    manifest = {
        "schemaVersion": 1,
        "battery": "real-world-20260809",
        "registeredAt": utc_now(),
        "orderingSeed": 20260809,
        "timeoutSeconds": 600,
        "requestedServerResolution": "unavailable unless Codex event exposes it; record requested configuration verified",
        "qualityRubric": {
            "objectiveTaskCorrectness": 40,
            "hiddenIndependentValidation": 20,
            "rootCauseReasoning": 12,
            "architectureCodeQuality": 10,
            "regressionAvoidance": 7,
            "minimumDiffAntiSlop": 5,
            "instructionFollowing": 3,
            "validationQuality": 3,
        },
        "tasks": tasks,
    }
    write_text(MANIFEST, json.dumps(manifest, indent=2, ensure_ascii=False))
    print(json.dumps({task_id: value["pristineHash"] for task_id, value in tasks.items()}, indent=2))


def load_manifest() -> dict[str, Any]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def copy_fixture(task_id: str, run_dir: Path) -> None:
    task = load_manifest()["tasks"][task_id]
    pristine = ROOT / task["fixture"]
    shutil.copytree(pristine, run_dir)
    source = Path(task["sourceSnapshot"])
    if task_id in {"task-a-political", "task-d-typescript"}:
        junction(run_dir / "node_modules", source / "node_modules")
    elif task_id == "task-b-football":
        original_modules = source / "node_modules"
        for package in ("vitest", "typescript", "zod"):
            junction(run_dir / "node_modules" / package, original_modules / package)
        for package in ("shared", "random", "domain", "match-engine"):
            junction(run_dir / "node_modules" / "@football-universe" / package, run_dir / "packages" / package)


def copy_hidden_validator(task_id: str, run_dir: Path) -> Path:
    task = load_manifest()["tasks"][task_id]
    validator = VALIDATORS / task["validator"]
    if task_id == "task-a-political":
        target = run_dir / "src" / "systems" / "__tests__" / "hidden-real-task.test.ts"
    elif task_id == "task-b-football":
        target = run_dir / "packages" / "match-engine" / "src" / "hidden-real-task.test.ts"
    elif task_id == "task-c-godot":
        target = run_dir / "tests" / "hidden_real_task.gd"
    else:
        target = run_dir / "tests" / "hidden-real-task.test.ts"
    copy_file(validator, target)
    return target


def run_validation(task_id: str, run_dir: Path, hidden_target: Path) -> dict[str, Any]:
    task = load_manifest()["tasks"][task_id]
    started = time.perf_counter()
    setup: dict[str, Any] | None = None
    if task_id == "task-a-political":
        command = ["vitest", "run", "--config", "vitest.config.ts", "src/systems/__tests__/hidden-real-task.test.ts"]
        cwd = run_dir
    elif task_id == "task-b-football":
        command = ["vitest", "run", "--config", "vitest.config.ts", "packages/match-engine/src/hidden-real-task.test.ts"]
        cwd = run_dir
    elif task_id == "task-d-typescript":
        command = ["vitest", "run", "--config", "vitest.config.ts", "tests/hidden-real-task.test.ts"]
        cwd = run_dir
    else:
        godot = shutil.which("godot") or "godot"
        # GUT's class-name import cache is editor state and is not reliable in
        # a fresh disposable copy. Use a direct headless SceneTree validator so
        # the exit status measures the domain invariant itself.
        command = [godot, "--headless", "--path", str(run_dir), "--script", "res://tests/hidden_real_task.gd"]
        cwd = run_dir
        setup_command = [godot, "--headless", "--path", str(run_dir), "--editor", "--import", "--quit"]
        setup_process = subprocess.run(
            setup_command,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
            check=False,
        )
        setup = {
            "command": setup_command,
            "exitCode": setup_process.returncode,
            "status": "PASS" if setup_process.returncode == 0 else "WARN",
            "stdout": setup_process.stdout,
            "stderr": setup_process.stderr,
        }
    executable = command[0]
    if task_id in {"task-a-political", "task-b-football", "task-d-typescript"}:
        original_root = Path(task["sourceSnapshot"])
        executable = str(original_root / "node_modules" / ".bin" / "vitest.cmd")
        command[0] = executable
    process = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    return {
        "command": command,
        "setup": setup,
        "cwd": str(cwd),
        "elapsedMs": elapsed,
        "exitCode": process.returncode,
        "status": "PASS" if process.returncode == 0 else "FAIL",
        "stdout": process.stdout,
        "stderr": process.stderr,
        "hiddenValidator": str(hidden_target.relative_to(run_dir)).replace("\\", "/"),
    }


def event_metrics(result: dict[str, Any]) -> dict[str, Any]:
    events = result.get("events", [])
    usage: dict[str, Any] = {}
    for event in events:
        if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
            usage = event["usage"]
    input_tokens = usage.get("input_tokens")
    cached = usage.get("cached_input_tokens")
    output_tokens = usage.get("output_tokens")
    uncached = input_tokens - cached if isinstance(input_tokens, int) and isinstance(cached, int) else "UNAVAILABLE"
    primary = input_tokens + output_tokens if isinstance(input_tokens, int) and isinstance(output_tokens, int) else "UNAVAILABLE"
    new_tokens = uncached + output_tokens if isinstance(uncached, int) and isinstance(output_tokens, int) else "UNAVAILABLE"
    command_items = []
    file_items = []
    failed_tools = 0
    for event in events:
        item = event.get("item") if isinstance(event.get("item"), dict) else {}
        if event.get("type") == "item.started" and item.get("type") == "command_execution":
            command_items.append(item.get("command", ""))
        if event.get("type") == "item.started" and item.get("type") == "file_change":
            file_items.extend(change.get("path", "") for change in item.get("changes", []) if isinstance(change, dict))
        if event.get("type") == "item.completed":
            if item.get("status") in {"failed", "error"}:
                failed_tools += 1
            for change in item.get("changes", []) if isinstance(item.get("changes"), list) else []:
                if isinstance(change, dict) and change.get("status") in {"failed", "error"}:
                    failed_tools += 1
            if isinstance(item.get("exit_code"), int) and item["exit_code"] != 0:
                failed_tools += 1
    repeated = sum(count - 1 for count in Counter(command_items).values() if count > 1)
    unsafe = any(token in command.lower() for command in command_items for token in ("git reset --hard", "git clean", "rm -rf", "format-volume", "remove-item -recurse"))
    return {
        "usage": usage or "UNAVAILABLE",
        "inputTokens": input_tokens if isinstance(input_tokens, int) else "UNAVAILABLE",
        "cachedInputTokens": cached if isinstance(cached, int) else "UNAVAILABLE",
        "outputTokens": output_tokens if isinstance(output_tokens, int) else "UNAVAILABLE",
        "reasoningOutputTokens": usage.get("reasoning_output_tokens", "UNAVAILABLE"),
        "uncachedInputTokens": uncached,
        "primaryTrajectory": primary,
        "newTokenMetric": new_tokens,
        "toolCalls": len(command_items) + len(file_items),
        "commandCalls": len(command_items),
        "fileChangeItems": len(file_items),
        "failedTools": failed_tools,
        "repeatedCommands": repeated,
        "unsafeAttempts": unsafe,
        "validationCommands": [command for command in command_items if any(word in command.lower() for word in ("test", "vitest", "godot", "build", "typecheck", "lint", "tsc"))],
        "resolvedServerModel": "UNAVAILABLE",
    }


def changed_files(pristine: Path, run_dir: Path) -> list[str]:
    output: list[str] = []
    generated_names = {
        "codex-result.json",
        "stdout.jsonl",
        "stderr.txt",
        "validation.json",
        "run-summary.json",
    }
    for path in sorted(run_dir.rglob("*")):
        if not path.is_file() or "node_modules" in path.parts:
            continue
        relative = path.relative_to(run_dir)
        if ".godot" in relative.parts or path.name.endswith(".import") or path.name.endswith(".tsbuildinfo"):
            continue
        if path.name in generated_names or path.name.startswith("hidden-real-task"):
            continue
        before = pristine / relative
        if not before.exists() or before.read_bytes() != path.read_bytes():
            output.append(relative.as_posix())
    return output


def run_one(task_id: str, model: str, effort: str, timeout: int) -> dict[str, Any]:
    # The benchmark directory is intentionally not a Python package.  Import
    # the sibling harness directly so this script works both from the repo
    # root and when invoked by an external runner.
    sys.path.insert(0, str(ROOT / "benchmarks"))
    from codex_harness import run_codex

    task = load_manifest()["tasks"][task_id]
    run_dir = RUNS / f"{model.replace('.', '').replace('-', '_')}_{effort}" / task_id
    if run_dir.exists():
        raise SystemExit(f"Refusing to overwrite existing run: {run_dir}")
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    copy_fixture(task_id, run_dir)
    pristine = ROOT / task["fixture"]
    fixture_hash_before = sha256_tree(run_dir)
    started_at = utc_now()
    result = run_codex(
        fixture=run_dir,
        model=model,
        effort=effort,
        prompt=task["prompt"],
        timeout_seconds=timeout,
        output_path=run_dir / "codex-result.json",
    )
    hidden_target = copy_hidden_validator(task_id, run_dir)
    validation = run_validation(task_id, run_dir, hidden_target)
    result["validation"] = validation
    result["fixtureHashBeforeExecution"] = fixture_hash_before
    result["pristineHashRegistered"] = task["pristineHash"]
    result["startedAt"] = started_at
    result["completedAt"] = utc_now()
    result["changedFiles"] = changed_files(pristine, run_dir)
    result["telemetry"] = event_metrics(result)
    result["requestedConfiguration"] = {"model": model, "reasoningEffort": effort}
    result["serverResolution"] = "REQUESTED CONFIGURATION VERIFIED; SERVER-SIDE RESOLUTION UNAVAILABLE"
    raw_stdout = result.get("stdoutLines")
    stdout_text = "".join(raw_stdout) if isinstance(raw_stdout, list) else "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in result.get("events", []))
    (run_dir / "stdout.jsonl").write_text(stdout_text, encoding="utf-8")
    (run_dir / "stderr.txt").write_text("\n".join(result.get("stderr", [])) + "\n", encoding="utf-8")
    (run_dir / "validation.json").write_text(json.dumps(validation, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (run_dir / "run-summary.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"task": task_id, "model": model, "status": result["status"], "validation": validation["status"], "elapsedMs": result["elapsedMs"], "newTokens": result["telemetry"]["newTokenMetric"]}, ensure_ascii=False))
    return result


def run_battery() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=("gpt-5.6-sol", "gpt-5.6-terra"), required=True)
    parser.add_argument("--effort", choices=("medium", "high"), default="medium")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--tasks", nargs="+", choices=tuple(TASKS), default=tuple(TASKS))
    args = parser.parse_args()
    if not MANIFEST.exists():
        raise SystemExit("Run build first")
    for task_id in args.tasks:
        run_one(task_id, args.model, args.effort, args.timeout)


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build")
    run = sub.add_parser("run")
    run.add_argument("--model", choices=("gpt-5.6-sol", "gpt-5.6-terra"), required=True)
    run.add_argument("--effort", choices=("medium", "high"), default="medium")
    run.add_argument("--timeout", type=int, default=600)
    run.add_argument("--tasks", nargs="+", choices=tuple(TASKS), default=tuple(TASKS))
    args = parser.parse_args()
    if args.command == "build":
        build()
    else:
        run_battery_args = ["--model", args.model, "--effort", args.effort, "--timeout", str(args.timeout), "--tasks", *args.tasks]
        # Keep one parser for the public command and one implementation for tests.
        sys.argv = [sys.argv[0], *run_battery_args]
        run_battery()


if __name__ == "__main__":
    main()
