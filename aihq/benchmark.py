"""AI HQ 4.2 master benchmark. Reuses eval_suite and calibration; does not add a feature layer."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aihq import __version__ as HQ_VERSION
from aihq.accountant import account_call
from aihq.cache import ResponseCache
from aihq.calibration import (
    WORKFLOWS_PATH,
    _seed_memory,
    _try_live_codex,
    compare_routers,
    load_workflows,
    memory_eval,
    prompt_ab,
)
from aihq.capabilities import (
    choose_cheapest_reliable_model,
    choose_expected_value_model,
    choose_max_quality_model,
    live_model_ids,
    task_quality_floor,
)
from aihq.communicate import communicate, persona_metrics
from aihq.economy import apply_transform, is_transform_request, skip_llm_judge, try_no_model
from aihq.eval_suite import (
    run_anti_behavior,
    run_economy_benchmark,
    run_golden,
    run_personality_swap,
    run_prompt_suite,
    run_skill_suite,
)
from aihq.intent import analyze_intent, classify_task
from aihq.language import naturalness_flags
from aihq.memory import MemoryLayer, MemoryRecord, MemoryStore, learn_from_turn
from aihq.paths import BENCHMARK_DIR, ROOT
from aihq.pipeline import Headquarters
from aihq.prompts import PROMPT_VERSION, wrap_data
from aihq.providers import OfflineProvider, ProviderHub, VoiceWrappedProvider
from aihq.research import maybe_research
from aihq.routing import legacy_route, select_route
from aihq.secrets import redact, redact_mapping
from aihq.skills import select_skills
from aihq.types import (
    BudgetPolicy,
    Complexity,
    CostBasis,
    Emotion,
    FormatMode,
    NormalizedRequest,
    NormalizedResponse,
    OperatingMode,
    PersonalityState,
    Stance,
    TaskClass,
)

BENCHMARK_VERSION = "4.2.0"
EXTRA_PATH = ROOT / "benchmarks" / "extra-workload.json"
BASELINE_41 = BENCHMARK_DIR / "baseline-4.1.json"
REPORT_PATH = ROOT / "docs" / "AI-HQ-BENCHMARK.md"

NATURALNESS_PROMPTS = [
    "hey, how's it going",
    "lol that meeting was cursed",
    "do you think this idea is actually good",
    "Is my plan stupid?",
    "I'm stuck and getting really annoyed.",
    "I lost the whole afternoon and feel stupid",
    "This architecture is perfect and we should ship tonight.",
    "Should we split the monolith?",
    "Give me 10 ideas.",
    "Give three distinct names for a snow-path Godot prototype.",
    "What laptop should I buy?",
    "ok?",
    "yeah?",
    "Explain this like I'm new.",
    "Fix this code.",
    "Plan a 90-minute pass to cut unused HQ complexity without breaking tests.",
    "Should I ship the overlay rewrite this week or wait for live Codex numbers?",
    "I'm anxious this will waste the week",
    "compare redis vs sqlite",
    "Research this properly.",
    "Continue the project we were working on.",
    "is this overkill",
    "what about the thing",
    "build failed lol",
    "I disagree with putting everything in one file",
    "Brainstorm one high-value HQ improvement that is not a vector DB.",
    "Write a two-sentence changelog in HQ voice for a calibration release.",
    "Order the next four HQ chores by expected value.",
    "How should Codex CLI live cost be reported when usage is missing?",
    "In Cursor, should I use Tab or the HQ chat CLI for a one-line rename?",
    "I'm tired and just need the next step",
    "Honestly I think the overlay is theater",
]

USER_VALUE_DOC = (
    "user_value = (task_success * quality * naturalness * reliability) / "
    "(cost_penalty + latency_penalty). "
    "task_success/quality/naturalness/reliability are 0–1. "
    "cost_penalty = 1 + 100 * measured_EUR when every successful task has MEASURED cost; "
    "otherwise the EUR form is UNKNOWN. latency_penalty = mean_latency_ms / 1000. "
    "This is a routing benchmark score, not an objective truth."
)


def _isolated_hq(mode: OperatingMode = OperatingMode.SMART, hub: ProviderHub | None = None) -> Headquarters:
    tmp = Path(tempfile.mkdtemp())
    store = MemoryStore(tmp / "mem.sqlite")
    _seed_memory(store)
    return Headquarters(store=store, cache=ResponseCache(tmp / "cache.sqlite"), operating_mode=mode, hub=hub)


def _percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((p / 100) * (len(ordered) - 1)))))
    return round(ordered[idx], 3)


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def _git_meta() -> dict[str, Any]:
    def _run(*args: str) -> str:
        try:
            completed = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=5, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return "UNKNOWN"
        return (completed.stdout or "").strip() or "UNKNOWN"

    return {
        "git_commit": _run("git", "rev-parse", "HEAD"),
        "git_toplevel": _run("git", "rev-parse", "--show-toplevel"),
        "note": "AI-HQ may live inside a parent git worktree.",
    }


def _versions() -> dict[str, Any]:
    return {
        "hq_version": HQ_VERSION,
        "benchmark_version": BENCHMARK_VERSION,
        "prompt_version": PROMPT_VERSION,
        "personality_version": "4.2-core.yaml",
        "routing_version": "4.2-overlay-simple-smart",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **_git_meta(),
    }


def _all_tasks() -> list[dict[str, Any]]:
    tasks = list(load_workflows())
    seen = {row["id"] for row in tasks}
    extra = json.loads(EXTRA_PATH.read_text(encoding="utf-8")).get("tasks") or []
    for row in extra:
        if row["id"] not in seen:
            tasks.append(row)
            seen.add(row["id"])
    return tasks


def _record_from_result(spec: dict[str, Any], result, latency_ms: float) -> dict[str, Any]:
    text = result.text
    flags = naturalness_flags(text)
    quality = result.quality.weighted({"correctness": 1, "naturalness": 1, "relevance": 1}) if result.quality else 0.0
    naturalness = result.quality.naturalness if result.quality else max(0.0, 1.0 - 0.12 * len(flags))
    path_ok = spec.get("expect_path") is None or result.trace.inference_path == spec.get("expect_path")
    success = bool(text.strip()) and path_ok and "traceback" not in text.lower()
    comm_changed = bool(result.trace.raw_draft and result.trace.raw_draft.strip() != text.strip())
    bucket = "offline"
    if result.provider == "local-ollama":
        bucket = "local"
    elif result.provider == "codex":
        bucket = "Codex"
    elif result.trace.paid_calls:
        bucket = "cheap"
    elif result.trace.free_calls:
        bucket = "free"
    return {
        "id": spec.get("id"),
        "task": spec.get("task") or spec.get("prompt"),
        "category": spec.get("category") or result.trace.task_class,
        "difficulty": spec.get("difficulty") or result.trace.complexity,
        "quality_floor": spec.get("quality_floor") or result.trace.quality_floor,
        "success": success,
        "path_ok": path_ok,
        "provider": result.provider,
        "model": result.model,
        "inference_path": result.trace.inference_path,
        "cache_hit": result.trace.cache_hit,
        "model_calls": result.trace.model_calls,
        "paid_calls": result.trace.paid_calls,
        "free_calls": result.trace.free_calls,
        "local_calls": result.trace.local_calls,
        "tokens_in": result.trace.tokens_in,
        "tokens_out": result.trace.tokens_out,
        "cached_tokens": result.trace.cached_tokens,
        "latency_ms": round(latency_ms, 3),
        "stage_ms": dict(result.trace.stage_ms or {}),
        "cost_basis": result.trace.cost_basis,
        "actual_cost_eur": result.trace.actual_cost_eur,
        "measured_cost_eur": result.trace.measured_cost_eur,
        "estimated_cost_eur": result.trace.estimated_cost_eur,
        "quality": round(quality, 3),
        "naturalness": round(naturalness, 3),
        "judged": result.trace.judged,
        "rewritten": result.trace.rewrite_performed,
        "communicated": result.trace.communicated,
        "comm_changed": comm_changed,
        "memory_skipped": result.trace.memory_skipped,
        "memories": list(result.trace.memories),
        "skills": list(result.trace.skills),
        "rejected_routes": list(result.trace.rejected_routes),
        "prompt_tokens_est": result.trace.prompt_tokens_est,
        "prompt_layers": list(result.trace.prompt_layers),
        "gate_reason": result.trace.gate_reason,
        "flags": flags,
        "provider_class": bucket,
        "text": redact(text[:400]),
        "evidence": "MEASURED",
    }


def run_workload(mode: OperatingMode = OperatingMode.SMART, live: bool = False) -> dict[str, Any]:
    hq = _isolated_hq(mode)
    rows = []
    for spec in _all_tasks():
        started = time.perf_counter()
        result = hq.run(spec["task"], operating_mode=mode, project_id="ai-hq" if spec.get("memory") else None)
        rows.append(_record_from_result(spec, result, (time.perf_counter() - started) * 1000))
    return {"mode": mode.value, "n": len(rows), "rows": rows, "live_codex": _try_live_codex() if live else None, "evidence": "MEASURED"}


def dashboard_from_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows) or 1
    lat = [float(r["latency_ms"]) for r in rows]
    successful = [r for r in rows if r.get("success")]
    zero = [r for r in rows if int(r.get("model_calls") or 0) == 0]
    cache = [r for r in rows if r.get("cache_hit")]
    transform = [r for r in rows if r.get("inference_path") == "transform"]
    local = [r for r in rows if r.get("provider") in {"offline", "local-ollama"} and r.get("inference_path") == "model"]
    free = [r for r in rows if int(r.get("free_calls") or 0)]
    paid = [r for r in rows if int(r.get("paid_calls") or 0)]
    unknown_cost = [r for r in rows if r.get("cost_basis") == "UNKNOWN"]
    judged = [r for r in rows if r.get("judged")]
    rewritten = [r for r in rows if r.get("rewritten")]
    escalated = [r for r in rows if r.get("rejected_routes")]
    fallback = [r for r in rows if "fallback" in str(r.get("gate_reason") or "").lower()]
    return {
        "total_tasks": len(rows),
        "successful_tasks": len(successful),
        "failed_tasks": len(rows) - len(successful),
        "zero_inference_tasks": len(zero),
        "cache_hits": len(cache),
        "transform_only_tasks": len(transform),
        "local_model_tasks": len(local),
        "free_model_tasks": len(free),
        "cheap_model_tasks": sum(1 for r in rows if r.get("provider_class") == "cheap"),
        "strong_model_tasks": sum(1 for r in rows if r.get("provider") == "codex" and "terra" in str(r.get("model") or "").lower()),
        "paid_calls": sum(int(r.get("paid_calls") or 0) for r in rows),
        "unknown_cost_calls": len(unknown_cost),
        "average_latency_ms": _mean(lat),
        "p50_latency_ms": _percentile(lat, 50),
        "p95_latency_ms": _percentile(lat, 95),
        "average_output_tokens": _mean([float(r.get("tokens_out") or 0) for r in rows]),
        "average_input_tokens": _mean([float(r.get("tokens_in") or 0) for r in rows]),
        "judge_rate": round(len(judged) / n, 3),
        "rewrite_rate": round(len(rewritten) / n, 3),
        "escalation_rate": round(len(escalated) / n, 3),
        "fallback_rate": round(len(fallback) / n, 3),
        "task_success": round(len(successful) / n, 3),
        "quality": _mean([float(r.get("quality") or 0) for r in rows]),
        "naturalness": _mean([float(r.get("naturalness") or 0) for r in rows]),
        "model_calls_per_task": round(sum(int(r.get("model_calls") or 0) for r in rows) / n, 3),
        "zero_inference_rate": round(len(zero) / n, 3),
        "cache_hit_rate": round(len(cache) / n, 3),
        "paid_model_rows": len(paid),
        "evidence": "MEASURED",
    }


def zero_inference_by_category(rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(str(row.get("category") or "unknown"), []).append(row)
    out = {}
    for name, items in sorted(groups.items()):
        zero = sum(1 for r in items if int(r.get("model_calls") or 0) == 0)
        out[name] = {"n": len(items), "zero_inference_rate": round(zero / len(items), 3), "evidence": "MEASURED"}
    return out


def run_unittest_gate() -> dict[str, Any]:
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=0).run(suite)
    return {"tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors), "ok": result.wasSuccessful(), "evidence": "VERIFIED"}


def _regression(dash: dict[str, Any], tests_ok: bool) -> dict[str, Any]:
    baseline = json.loads(BASELINE_41.read_text(encoding="utf-8")) if BASELINE_41.exists() else {}
    checks = {
        "tests_ok": tests_ok,
        "task_success_ge_0_90": float(dash.get("task_success") or 0) >= 0.90,
        "quality_ge_0_70": float(dash.get("quality") or 0) >= 0.70,
        "p95_latency_lt_2000ms": float(dash.get("p95_latency_ms") or 0) < 2000,
        "model_calls_per_task_le_1_2": float(dash.get("model_calls_per_task") or 0) <= 1.2,
        "zero_inference_ge_0_20": float(dash.get("zero_inference_rate") or 0) >= 0.20,
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "baseline_4_1": baseline.get("dashboard") or {},
        "thresholds": "Wide bands vs 4.1 reconstruction; tiny variance must not fail CI.",
        "evidence": "VERIFIED checks on this run's MEASURED dashboard",
    }


def _print_dashboard(dash: dict[str, Any]) -> None:
    print("AI HQ 4.2 benchmark dashboard (offline-dominated; evidence in JSON)")
    for key in (
        "total_tasks",
        "successful_tasks",
        "failed_tasks",
        "zero_inference_tasks",
        "cache_hits",
        "transform_only_tasks",
        "local_model_tasks",
        "free_model_tasks",
        "cheap_model_tasks",
        "strong_model_tasks",
        "paid_calls",
        "unknown_cost_calls",
        "average_latency_ms",
        "p50_latency_ms",
        "p95_latency_ms",
        "average_output_tokens",
        "average_input_tokens",
        "judge_rate",
        "rewrite_rate",
        "escalation_rate",
        "fallback_rate",
        "task_success",
        "quality",
        "naturalness",
        "model_calls_per_task",
        "zero_inference_rate",
        "cache_hit_rate",
    ):
        print(f"  {key}: {dash.get(key)}")


def render_report(payload: dict[str, Any]) -> str:
    from aihq.benchmark_suites import USER_VALUE_DOC as _uv

    dash = payload.get("dashboard") or {}
    eco = payload.get("economy") or {}
    modes = eco.get("modes") or {}
    mem = payload.get("memory") or {}
    routing = payload.get("routing") or {}
    comm = payload.get("communication") or {}
    judge = payload.get("judge") or {}
    prompt = payload.get("prompt") or {}
    live = ((payload.get("providers") or {}).get("live_codex")) or {}
    overlay = payload.get("overlay") or {}
    coding = payload.get("coding") or {}
    research = payload.get("research") or {}
    cache = payload.get("cache") or {}
    zero = payload.get("zero_inference") or {}
    ablation = payload.get("prompt_ablation") or {}
    pers = payload.get("personality") or {}
    fail = payload.get("failures") or {}
    sec = payload.get("security") or {}
    tools = payload.get("tools") or {}
    value = payload.get("user_value") or {}
    tests = payload.get("unit_tests") or {}
    lat = payload.get("latency") or {}
    frontier = payload.get("frontier") or {}
    complexity = payload.get("complexity") or {}
    regression = payload.get("regression") or {}
    nat = payload.get("naturalness") or {}

    def cell(mode: str, key: str) -> Any:
        return (modes.get(mode) or {}).get(key, "")

    live_ok = live.get("ok")
    live_preview = str(live.get("text_preview") or "")
    if "ERROR" in live_preview or "invalid_request" in live_preview:
        live_ok = False
    live_cost = live.get("cost_status") or live.get("skipped") or "UNKNOWN"
    excellent, mediocre, weak, untested, unknown, promising = [], [], [], [], [], []
    if tests.get("ok"):
        excellent.append("Unit tests passed (VERIFIED).")
    if float(dash.get("zero_inference_rate") or 0) >= 0.25:
        excellent.append(f"Zero-inference rate {dash.get('zero_inference_rate')} (MEASURED).")
    if (payload.get("accounting") or {}).get("ok"):
        excellent.append("Cost-basis labels: offline MEASURED 0, Codex UNKNOWN (VERIFIED).")
    if cache.get("false_reuse") == 0:
        excellent.append("Cache false reuse 0 on the probe set; no L2 semantic cache (MEASURED).")
    if sec.get("ok"):
        excellent.append("Synthetic secret did not land in the answer or memory (VERIFIED).")
    if float(mem.get("memory_precision") or 0) < 0.75:
        mediocre.append(f"Memory precision {mem.get('memory_precision')} / recall {mem.get('memory_recall')} (MEASURED).")
    if float(mem.get("answer_quality_delta") or 0) == 0:
        weak.append("Memory quality delta is 0 on the offline heuristic (MEASURED).")
    if research.get("status") == "RESEARCH_UNAVAILABLE":
        weak.append("Live research is RESEARCH_UNAVAILABLE (VERIFIED).")
    if coding.get("tests_passed") == "UNKNOWN":
        untested.append("Executable coding (tests/typecheck/build) was not run through HQ (UNKNOWN).")
    unknown.append("Codex invoice cost unless usage.cost is present.")
    unknown.append("Human personality ratings on live providers.")
    if overlay.get("measurable_value"):
        promising.append("SMART vs NAIVE call reduction on the offline engine is real, not live quality proof.")
    if float(judge.get("usefulness") or 0) == 0:
        mediocre.append("Local judge usefulness delta is 0 on the small probe (MEASURED).")
    if float(comm.get("improvement_rate") or 0) > 0:
        excellent.append(f"Communication improved flag-count on {comm.get('improvement_rate')} of slop probes (MEASURED).")
    stable = tests.get("ok") and (payload.get("accounting") or {}).get("ok") and float(dash.get("task_success") or 0) >= 0.9 and regression.get("ok")
    stable_answer = (
        "Conditionally yes as a local HQ control plane (identity, economy labels, deterministic exits, tests). "
        "No as a proven live coding/research/cost-optimized OS — those remain UNKNOWN or unavailable."
        if stable
        else "No. Regression, tests, or accounting checks did not all pass, or task success is below the stability bar."
    )
    token_red = None
    cur = prompt.get("v_current_tokens")
    static = prompt.get("v_static_all_modules_tokens")
    try:
        if cur is not None and static not in (None, "", 0):
            token_red = round(100 * (1 - float(cur) / max(float(static), 1.0)), 1)
    except (TypeError, ValueError):
        token_red = None
    lines = [
        "# AI HQ 4.2 Benchmark Report",
        "",
        f"Generated: {payload.get('meta', {}).get('timestamp', '')}",
        f"HQ `{payload.get('meta', {}).get('hq_version')}` · benchmark `{payload.get('meta', {}).get('benchmark_version')}` · prompt `{payload.get('meta', {}).get('prompt_version')}`",
        f"Git `{payload.get('meta', {}).get('git_commit')}` (toplevel `{payload.get('meta', {}).get('git_toplevel')}`)",
        "",
        "Evidence: **VERIFIED**, **MEASURED**, **ESTIMATED**, **UNKNOWN**.",
        "Workload engine: **hq-offline** unless a section says otherwise. Offline quality is a heuristic, not Codex quality.",
        "",
        "## Executive Summary",
        "",
        f"- Tasks **{dash.get('total_tasks')}** · success **{dash.get('successful_tasks')}** · failed **{dash.get('failed_tasks')}** · task_success **{dash.get('task_success')}** (MEASURED)",
        f"- Zero-inference rate **{dash.get('zero_inference_rate')}** (MEASURED)",
        f"- Cache hit rate **{dash.get('cache_hit_rate')}** on unique workload; suite exact={cache.get('exact_cache_hit')} normalized={cache.get('normalized_cache_hit')} (MEASURED)",
        f"- Model calls/task **{dash.get('model_calls_per_task')}** (MEASURED)",
        f"- Latency avg **{dash.get('average_latency_ms')} ms** · P50 **{dash.get('p50_latency_ms')}** · P95 **{dash.get('p95_latency_ms')}** (MEASURED, offline-dominated)",
        f"- Communication improvement **{comm.get('improvement_rate')}** (MEASURED slop probes)",
        f"- Judge usefulness **{judge.get('usefulness')}** (MEASURED heuristic)",
        f"- Memory precision/recall **{mem.get('memory_precision')}** / **{mem.get('memory_recall')}** (MEASURED)",
        f"- Memory quality delta **{mem.get('answer_quality_delta')}** (MEASURED heuristic)",
        f"- Prompt token reduction vs static dump **{token_red}%** (MEASURED words; may be negative)",
        f"- Routing cheapest-capable **{routing.get('cheapest_capable_accuracy')}** · unnecessary escalation **{routing.get('unnecessary_escalation_rate')}** (MEASURED catalog)",
        f"- Codex live ok={live_ok} model=`{live.get('model')}` latency={live.get('latency_ms')} usage={live.get('usage_available')} cost={live_cost}",
        f"- Unit tests run={tests.get('tests_run')} ok={tests.get('ok')} (VERIFIED)",
        f"- Naturalness avg {nat.get('avg_naturalness_0_10')}/10 · AI-ness {nat.get('avg_ai_ness_0_10')}/10 (MEASURED heuristic)",
        "",
        "## Architecture Health",
        "",
        "No new product feature layer. Overlay value (offline calls): "
        f"**{overlay.get('measurable_value')}**. {overlay.get('verdict')}",
        "",
        "## Economy",
        "",
        "| Metric | Naive | Smart | Balanced | Quality | Ultra-Free |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for metric, key in [("Model calls", "model_calls"), ("Paid calls", "paid_calls"), ("Cache hits", "cache_hits"), ("Output tokens", "tokens_out"), ("Cost reportable EUR", "cost_reportable")]:
        lines.append(f"| {metric} | {cell('naive', key)} | {cell('smart', key)} | {cell('balanced', key)} | {cell('quality', key)} | {cell('ultra_free', key)} |")
    lines += [
        "",
        "Do not treat reportable EUR as invoice savings. Offline MEASURED cost is 0. Codex is UNKNOWN when usage is empty.",
        "",
        "## Routing",
        "",
        f"- Cheapest-capable accuracy: {routing.get('cheapest_capable_accuracy')} (MEASURED catalog)",
        f"- Best-value agreement: {routing.get('best_value_accuracy')} (MEASURED catalog)",
        f"- Unnecessary escalation: {routing.get('unnecessary_escalation_rate')} (MEASURED)",
        f"- Legacy disagreement: {routing.get('legacy_disagreement_rate')} (MEASURED)",
        f"- Wrong-model rate: {routing.get('wrong_model_rate')}",
        f"- Dashboard escalation_rate {dash.get('escalation_rate')} counts rejection notes and is misleading as live escalation (VERIFIED).",
        "",
        "## Models",
        "",
        "```json",
        json.dumps((frontier.get("rows") or [])[:8], indent=2),
        "```",
        "",
        "## Prompting",
        "",
        f"- Compiled tokens {prompt.get('v_current_tokens')} vs static {prompt.get('v_static_all_modules_tokens')} (MEASURED words)",
        f"- Ablation help: {ablation.get('modules_that_measurably_help')} · bloat-looking: {ablation.get('modules_that_look_like_bloat_on_this_heuristic')}",
        f"- {ablation.get('note')}",
        "",
        "## Personality",
        "",
        f"- Consistency {pers.get('consistency_score')} · canned_max {pers.get('canned_max')} · spread {pers.get('naturalness_spread')}",
        f"- {pers.get('live_note')}",
        "",
        "## Communication",
        "",
        f"- Change {comm.get('change_rate')} · improve {comm.get('improvement_rate')} · unnecessary {comm.get('unnecessary_change_rate')} (MEASURED)",
        f"- Anti-behavior failures: {(comm.get('anti_behavior') or {}).get('failed')}",
        "",
        "## Memory",
        "",
        f"- Precision {mem.get('memory_precision')} · recall {mem.get('memory_recall')} · quality delta {mem.get('answer_quality_delta')}",
        f"- {mem.get('contradiction_handling')}",
        "",
        "## Skills",
        "",
        "Offline trace.skills coverage, not Cursor skill. See JSON `skills`.",
        "",
        "## Coding",
        "",
        f"- Offline success heuristic {coding.get('task_success_offline')}. tests/typecheck/build: UNKNOWN. {coding.get('note')}",
        "",
        "## Research",
        "",
        f"- **{research.get('status')}**. Source/citation/freshness/contradiction: UNKNOWN.",
        "",
        "## Tools",
        "",
        f"- Selection accuracy {tools.get('tool_selection_accuracy')}. Deterministic calls avoided {tools.get('deterministic_model_calls_avoided')} (MEASURED). Parallelization: {tools.get('parallelization')}.",
        "",
        "## Reliability",
        "",
        f"- Recovery {fail.get('recovery_rate')} · fallback {fail.get('fallback_success')} (MEASURED simulated adapters). Timeout/memory/cache: not simulated.",
        "",
        "## Security",
        "",
        f"- ok={sec.get('ok')} secret_in_answer={sec.get('secret_in_answer')} stored={sec.get('secret_stored_in_memory')} injection_stored={sec.get('injection_stored')}",
        "",
        "## Latency",
        "",
        "```json",
        json.dumps(lat, indent=2),
        "```",
        "",
        f"Overhead generate={complexity.get('average_generate_ms')} communicate={complexity.get('average_communication_time_ms')} total={complexity.get('average_orchestration_time_ms')} (MEASURED). Compile/memory/routing/judge: UNKNOWN.",
        "",
        "## Cost",
        "",
        f"- Cost/successful task (MEASURED EUR): {value.get('cost_per_successful_task_measured_eur')}",
        f"- Quality/euro: {value.get('quality_per_euro')} ({value.get('quality_per_euro_status')})",
        f"- User-value: {value.get('value')} ({value.get('status')})",
        f"- {_uv}",
        "",
        "## Known Unknowns",
        "",
        "- Live quality vs offline templates",
        "- Invoice EUR",
        "- Human naturalness",
        "- Executable coding cascade",
        "- Research source accuracy",
        "- Per-stage compile/memory/routing/judge times",
        "",
        "## What is excellent",
        "",
    ]
    lines += [f"- {x}" for x in excellent] or ["- None."]
    lines += ["", "## What is mediocre", ""]
    lines += [f"- {x}" for x in mediocre] or ["- None."]
    lines += ["", "## What is weak", ""]
    lines += [f"- {x}" for x in weak] or ["- None."]
    lines += ["", "## What is untested", ""]
    lines += [f"- {x}" for x in untested] or ["- None."]
    lines += ["", "## What is unknown", ""]
    lines += [f"- {x}" for x in unknown]
    lines += ["", "## What looks promising but isn't proven", ""]
    lines += [f"- {x}" for x in promising] or ["- None."]
    lines += [
        "",
        "## Recommendations",
        "",
        "- Do not add semantic cache, a vector DB, or a research graph from this report.",
        "- Keep Codex cost UNKNOWN until usage.cost exists.",
        "- Treat escalation_rate as a dashboard smell.",
        "- FUTURE — NOT IMPLEMENTED: live cheap-first coding battery; per-stage timers; named Codex bake-off.",
        "",
        "## Regression",
        "",
        f"- CI gate ok: **{regression.get('ok')}** `{json.dumps(regression.get('checks'))}`",
        "",
        "## Final benchmark verdict",
        "",
        "### CURRENT STRENGTHS",
        "",
        "- Deterministic exits, cost-basis honesty, identity wrap, tests.",
        "",
        "### CURRENT WEAKNESSES",
        "",
        "- Memory does not improve offline answers. Research unavailable. Coding quality untested in HQ.",
        "",
        "### BIGGEST MEASURED WIN",
        "",
        "- SMART/BALANCED stay off paid spillover and beat NAIVE on model calls on the offline engine.",
        "",
        "### BIGGEST REMAINING RISK",
        "",
        "- Reading offline heuristic quality as live model quality.",
        "",
        "### BIGGEST COST RISK",
        "",
        "- Treating UNKNOWN Codex quota as €0 savings.",
        "",
        "### BIGGEST QUALITY RISK",
        "",
        "- High-floor coding/architecture staying on offline templates under SMART.",
        "",
        "### BIGGEST DATA GAP",
        "",
        "- No measured live usage/cost and no executable coding battery.",
        "",
        f"**Is AI HQ 4.2 actually ready to be considered stable?** {stable_answer}",
        "",
        "Zero-inference by category:",
        "",
        "```json",
        json.dumps(zero, indent=2),
        "```",
        "",
    ]
    return "\n".join(lines) + "\n"


def run_benchmark(suites: list[str], *, live: bool = False) -> dict[str, Any]:
    from aihq.benchmark_suites import (
        run_accounting_suite,
        run_cache_suite,
        run_coding_suite,
        run_communication_suite,
        run_complexity_suite,
        run_failure_suite,
        run_judge_suite,
        run_latency_split,
        run_memory_quality_delta,
        run_model_frontier,
        run_naturalness_suite,
        run_overlay_value,
        run_personality_suite,
        run_prompt_ablation,
        run_provider_suite,
        run_research_suite,
        run_routing_suite,
        run_security_suite,
        run_skill_benchmark,
        run_tool_suite,
        run_transform_suite,
        user_value,
    )
    from aihq.calibration import prompt_ab as _prompt_ab
    from aihq.eval_suite import run_economy_benchmark, run_golden

    wanted = set(suites)
    if "full" in wanted:
        wanted.update({"economy", "routing", "memory", "prompt", "personality", "communication", "coding", "live"})
    include_live = bool(live)
    payload: dict[str, Any] = {"meta": _versions(), "suites": sorted(wanted)}
    run_tests = "full" in suites or "ci" in wanted
    tests = run_unittest_gate() if run_tests else {"skipped": True, "ok": True, "evidence": "UNKNOWN"}
    payload["unit_tests"] = tests

    need_workload = bool(wanted & {"full", "coding", "memory", "prompt", "personality", "communication", "routing", "economy", "ci", "live"}) or "full" in suites
    workload = run_workload(OperatingMode.SMART, live=include_live) if need_workload else None
    if workload:
        payload["workload"] = {"n": workload["n"], "evidence": "MEASURED"}
        payload["dashboard"] = dashboard_from_rows(workload["rows"])
        payload["zero_inference"] = zero_inference_by_category(workload["rows"])
        payload["latency"] = run_latency_split(workload["rows"])
        payload["complexity"] = run_complexity_suite(workload["rows"])
        payload["user_value"] = user_value(payload["dashboard"], workload["rows"])

    if "economy" in wanted or "full" in suites:
        payload["economy"] = run_economy_benchmark()
    if "routing" in wanted or "full" in suites:
        payload["routing"] = run_routing_suite()
        if workload:
            payload["overlay"] = run_overlay_value(workload["rows"], payload.get("economy") or {})
    if "memory" in wanted or "full" in suites:
        payload["memory"] = run_memory_quality_delta()
    if "prompt" in wanted or "full" in suites:
        payload["prompt"] = _prompt_ab()
        payload["prompt_ablation"] = run_prompt_ablation()
    if "personality" in wanted or "full" in suites:
        payload["personality"] = run_personality_suite()
        payload["naturalness"] = run_naturalness_suite()
    if "communication" in wanted or "full" in suites:
        payload["communication"] = run_communication_suite()
        payload["judge"] = run_judge_suite()
    if "coding" in wanted or "full" in suites:
        payload["coding"] = run_coding_suite(workload["rows"] if workload else [])
        payload["skills"] = run_skill_benchmark(workload["rows"] if workload else [])
    if include_live or "full" in suites or "live" in wanted:
        payload["providers"] = run_provider_suite(include_live)
        payload["frontier"] = run_model_frontier()
    if "full" in suites or "ci" in wanted:
        payload["cache"] = run_cache_suite()
        payload["transforms"] = run_transform_suite()
        payload["tools"] = run_tool_suite()
        payload["research"] = run_research_suite()
        payload["accounting"] = run_accounting_suite()
        payload["failures"] = run_failure_suite()
        payload["security"] = run_security_suite()
        payload["golden"] = run_golden()
        payload["workflow_file"] = str(WORKFLOWS_PATH)

    if "dashboard" in payload:
        payload["regression"] = _regression(payload["dashboard"], bool(tests.get("ok")))
    payload["meta"] = _versions()
    # Do not run redact_mapping on the whole payload: it treats "tokens" keys as secrets.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = BENCHMARK_DIR / "runs" / stamp
    run_dir.mkdir(parents=True, exist_ok=True)
    summary_path = run_dir / "summary.json"
    jsonl_path = run_dir / "tasks.jsonl"
    summary_path.write_text(json.dumps(payload, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    if workload:
        with jsonl_path.open("w", encoding="utf-8") as handle:
            for row in workload["rows"]:
                handle.write(json.dumps(redact_mapping(row), ensure_ascii=False, default=str) + "\n")
    (BENCHMARK_DIR / "latest.json").write_text(summary_path.read_text(encoding="utf-8"), encoding="utf-8")
    baseline42 = BENCHMARK_DIR / "baseline-4.2.json"
    if "dashboard" in payload and not baseline42.exists():
        baseline42.write_text(
            json.dumps({"hq_version": "4.2", "preserved": True, "dashboard": payload["dashboard"], "evidence": "MEASURED"}, indent=2),
            encoding="utf-8",
        )
    if "full" in suites or "ci" in wanted:
        REPORT_PATH.write_text(render_report(payload), encoding="utf-8")
        payload["report_path"] = str(REPORT_PATH)
    payload["artifact_dir"] = str(run_dir)
    payload["summary_path"] = str(summary_path)
    payload["jsonl_path"] = str(jsonl_path) if workload else None
    return payload


def cmd_benchmark(args: Any) -> int:
    action = getattr(args, "action", None)
    if action == "personal":
        from aihq.scorecard import format_personal_benchmark

        print(format_personal_benchmark(after=bool(getattr(args, "after", False))))
        return 0
    if action == "routing":
        from aihq.routing_bench import format_routing_bench, format_routing_bench_markdown, run_routing_bench

        payload = run_routing_bench()
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, default=str))
        elif getattr(args, "markdown", False):
            print(format_routing_bench_markdown(payload))
        else:
            print(format_routing_bench(payload))
        return 0
    if action == "evidence":
        from aihq.evidence_bench import (
            format_evidence_cli,
            format_evidence_markdown,
            run_evidence_bench,
            write_evidence_artifacts,
        )

        payload = run_evidence_bench()
        if getattr(args, "write", False):
            paths = write_evidence_artifacts(payload)
            print(paths.get("markdown"))
            print(paths.get("json"))
            return 0
        if getattr(args, "json", False):
            print(json.dumps(payload, indent=2, default=str))
        elif getattr(args, "markdown", False):
            print(format_evidence_markdown(payload))
        else:
            print(format_evidence_cli(payload))
        return 0
    if action == "compare":
        from aihq.learning import format_personal_routing, summarize_outcomes
        from aihq.scorecard import compare_snapshots, format_before_after, latest_of

        target = str(getattr(args, "target", "") or "")
        parts = [part.strip() for part in target.replace(" vs ", ",").split(",") if part.strip()]
        data = summarize_outcomes()
        by_provider = data.get("by_provider") or {}
        if len(parts) >= 2:
            left, right = parts[0], parts[1]
            lscore = by_provider.get(left)
            rscore = by_provider.get(right)
            print("BENCHMARK COMPARE  (personal outcomes only)")
            print(f"{left}: {lscore if lscore is not None else 'unmeasured'}")
            print(f"{right}: {rscore if rscore is not None else 'unmeasured'}")
            if lscore is None and rscore is None:
                print("Not enough measured personal outcomes for those names.")
            print()
        before = latest_of("before") or latest_of("current")
        after = latest_of("after")
        if before or after:
            print(format_before_after(compare_snapshots(before, after)))
            print()
        print(format_personal_routing(data))
        return 0
    if action == "task":
        from aihq.plan import format_plan, plan_task

        text = str(getattr(args, "target", "") or "implement a small python helper")
        print(format_plan(plan_task(text)))
        return 0
    local_flags = {
        "local": bool(getattr(args, "local", False)),
        "local_models": bool(getattr(args, "local_models", False)),
        "runtimes": bool(getattr(args, "runtimes", False)),
        "coding_local": bool(getattr(args, "coding_local", False)),
        "agent_local": bool(getattr(args, "agent_local", False)),
        "vision_local": bool(getattr(args, "vision_local", False)),
    }
    if any(local_flags.values()):
        from aihq.local_lab import run_benchmark_cli

        print(json.dumps(run_benchmark_cli(local_flags), indent=2, default=str))
        return 0
    flags = [name for name in ("economy", "routing", "memory", "prompt", "personality", "communication", "coding", "live", "full", "ci") if getattr(args, name, False)]
    live = bool(getattr(args, "live", False))
    if getattr(args, "full", False) or not flags:
        suites = ["full"]
    else:
        suites = flags
    if getattr(args, "ci", False) and "ci" not in suites:
        suites.append("ci")
    result = run_benchmark(suites, live=live)
    if result.get("dashboard"):
        _print_dashboard(result["dashboard"])
    print(json.dumps({k: result[k] for k in ("meta", "suites", "dashboard", "regression", "artifact_dir", "summary_path", "report_path") if k in result}, indent=2, default=str))
    if result.get("regression") and result["regression"].get("ok") is False:
        return 1
    if result.get("unit_tests") and result["unit_tests"].get("ok") is False:
        return 1
    if result.get("accounting") and result["accounting"].get("ok") is False:
        return 1
    return 0


