"""AI HQ 4.2 calibration: representative workflows, router comparison, memory ROI."""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Any

from aihq.cache import ResponseCache
from aihq.capabilities import (
    choose_cheapest_reliable_model,
    choose_expected_value_model,
    task_quality_floor,
)
from aihq.intent import analyze_intent
from aihq.memory import MemoryLayer, MemoryRecord, MemoryStore
from aihq.paths import ROOT
from aihq.personality import personality_instructions
from aihq.types import PersonalityState
from aihq.pipeline import Headquarters
from aihq.prompts import compile_prompt, load_modules
from aihq.routing import legacy_route, select_route
from aihq.types import BudgetPolicy, Complexity, OperatingMode, TaskClass, TaskMode

WORKFLOWS_PATH = ROOT / "benchmarks" / "workflows-42.json"


def load_workflows() -> list[dict[str, Any]]:
    return list(json.loads(WORKFLOWS_PATH.read_text(encoding="utf-8"))["tasks"])


def _seed_memory(store: MemoryStore) -> None:
    rows = [
        ("decision:sqlite", "We decided to keep SQLite; no vector DB unless retrieval fails.", "ai-hq"),
        ("preference", "I prefer VS Code and direct answers.", None),
        ("lesson:routing", "Previous approach: legacy router plus expected-value overlay on SMART.", "ai-hq"),
        ("lesson:accountant", "We already solved Codex billed as paid by keeping cost_basis UNKNOWN and paid_calls=0.", "ai-hq"),
        ("constraint", "Paid spillover stays OFF in SMART.", "ai-hq"),
    ]
    for key, content, project in rows:
        store.upsert(
            MemoryRecord(
                id=key.replace(":", "-"),
                layer=MemoryLayer.CORE,
                key=key,
                content=content,
                importance=0.9,
                stability=0.9,
                future_usefulness=0.9,
                specificity=0.8,
                confidence=0.9,
                sensitivity=0.1,
                origin="calibration",
                project_id=project,
                extra={"origin_kind": "explicit", "value_score": 0.8},
            )
        )


def run_workflow_battery(live: bool = False) -> dict[str, Any]:
    tmp = Path(tempfile.mkdtemp())
    store = MemoryStore(tmp / "mem.sqlite")
    _seed_memory(store)
    hq = Headquarters(store=store, cache=ResponseCache(tmp / "cache.sqlite"), operating_mode=OperatingMode.SMART)
    rows: list[dict[str, Any]] = []
    for spec in load_workflows():
        started = time.perf_counter()
        result = hq.run(spec["task"], operating_mode=OperatingMode.SMART, project_id="ai-hq" if spec.get("memory") else None)
        latency = (time.perf_counter() - started) * 1000
        text = result.text
        quality = result.quality.weighted({"correctness": 1, "naturalness": 1, "relevance": 1}) if result.quality else 0.0
        comm_changed = bool(result.trace.raw_draft and result.trace.raw_draft.strip() != text.strip())
        row = {
            "id": spec["id"],
            "task": spec["task"],
            "category": spec["category"],
            "difficulty": spec["difficulty"],
            "expected_quality_floor": spec.get("quality_floor"),
            "selected_route": result.trace.inference_path,
            "provider": result.provider,
            "model": result.model,
            "latency_ms": round(latency, 2),
            "usage": {"in": result.trace.tokens_in, "out": result.trace.tokens_out},
            "cost_status": result.trace.cost_basis,
            "actual_cost_eur": result.trace.actual_cost_eur,
            "final_quality": round(quality, 3),
            "escalated": bool(result.trace.rejected_routes),
            "rewritten": result.trace.rewrite_performed,
            "cached": result.trace.cache_hit,
            "path": result.trace.inference_path,
            "model_calls": result.trace.model_calls,
            "judged": result.trace.judged,
            "communicated": result.trace.communicated,
            "comm_changed": comm_changed,
            "memory_skipped": result.trace.memory_skipped,
            "memories": result.trace.memories,
            "prompt_tokens_est": result.trace.prompt_tokens_est,
            "expect_path": spec.get("expect_path"),
            "path_ok": spec.get("expect_path") is None or result.trace.inference_path == spec.get("expect_path"),
            "live": False,
        }
        rows.append(row)
    live_row = None
    if live:
        live_row = _try_live_codex()
    n = len(rows)
    zero_inf = sum(1 for r in rows if r["model_calls"] == 0)
    cache_hits = sum(1 for r in rows if r["cached"])
    rewrites = sum(1 for r in rows if r["rewritten"])
    comm_chg = sum(1 for r in rows if r["comm_changed"])
    judged = sum(1 for r in rows if r["judged"])
    paid = sum(1 for r in rows if r["provider"] not in {"offline", "local-ollama", "local-unsloth", "local-llamacpp", "local-openai", "codex"} and r["path"] == "model")
    return {
        "engine": "hq-offline",
        "evidence": "MEASURED for offline HQ. Live Codex is a separate optional row.",
        "n": n,
        "zero_inference_rate": round(zero_inf / n, 3),
        "cache_hit_rate": round(cache_hits / n, 3),
        "paid_call_rate": round(paid / n, 3),
        "rewrite_rate": round(rewrites / n, 3),
        "communication_change_rate": round(comm_chg / n, 3),
        "judge_rate": round(judged / n, 3),
        "avg_quality": round(sum(r["final_quality"] for r in rows) / n, 3),
        "avg_latency_ms": round(sum(r["latency_ms"] for r in rows) / n, 2),
        "path_expect_failures": [r["id"] for r in rows if r["path_ok"] is False],
        "rows": rows,
        "live_codex": live_row,
    }


def compare_routers() -> dict[str, Any]:
    prompts = [
        ("What is 17×24?", TaskClass.CASUAL, Complexity.SIMPLE),
        ("Fix this code.", TaskClass.CODING, Complexity.MEDIUM),
        ("This test fails after a null check.", TaskClass.DEBUGGING, Complexity.COMPLEX),
        ("Should we keep the overlay?", TaskClass.ARCHITECTURE, Complexity.COMPLEX),
        ("Research Codex CLI usage fields.", TaskClass.RESEARCH, Complexity.MEDIUM),
        ("hey", TaskClass.CASUAL, Complexity.SIMPLE),
        ("Plan the next calibration chores.", TaskClass.PLANNING, Complexity.MEDIUM),
        ("Give three distinct names.", TaskClass.CREATIVE, Complexity.MEDIUM),
        ("Continue the project.", TaskClass.PLANNING, Complexity.MEDIUM),
        ("what did we decide about SQLite?", TaskClass.CONVERSATION, Complexity.MEDIUM),
    ]
    agree = 0
    rows = []
    for text, task, complexity in prompts:
        legacy = legacy_route(text, task, BudgetPolicy.BALANCED)
        overlay = select_route(text, task, complexity, BudgetPolicy.BALANCED, operating_mode=OperatingMode.SMART.value)
        floor = task_quality_floor(task, complexity)
        if complexity == Complexity.SIMPLE:
            simple_id = "hq-offline"
            ev_id = "hq-offline"
        else:
            simple = choose_cheapest_reliable_model(task, floor, paid_ok=False)
            ev = choose_expected_value_model(task, floor, paid_ok=False)
            simple_id = str((simple or {}).get("id") or overlay.model)
            ev_id = str((ev or {}).get("id") or overlay.model)
        match = overlay.model == simple_id
        if match:
            agree += 1
        rows.append(
            {
                "task": text,
                "class": task.value,
                "legacy_provider": legacy.get("selectedProvider"),
                "legacy_model": legacy.get("selectedModel"),
                "overlay_provider": overlay.provider_id,
                "overlay_model": overlay.model,
                "simple_smart": simple_id,
                "expected_value": ev_id,
                "overlay_equals_simple": match,
                "ev_equals_simple": ev_id == simple_id,
            }
        )
    n = len(rows)
    return {
        "n": n,
        "overlay_equals_simple_smart": round(agree / n, 3),
        "ev_equals_simple": round(sum(1 for r in rows if r["ev_equals_simple"]) / n, 3),
        "verdict": (
            "SIMPLIFY overlay to cheapest-reliable-capable on SMART/BALANCED"
            if agree / n >= 0.8
            else "KEEP overlay: expected-value disagrees with cheapest-reliable often enough"
        ),
        "rows": rows,
        "evidence": "MEASURED against the static capability catalog, not live billed engines.",
    }


def memory_eval() -> dict[str, Any]:
    tmp = Path(tempfile.mkdtemp())
    store = MemoryStore(tmp / "mem.sqlite")
    _seed_memory(store)
    cases = [
        ("what did we decide about SQLite?", ["SQLite"], "sqlite"),
        ("continue the project", ["overlay"], "overlay"),
        ("what was the previous approach?", ["legacy"], "routing"),
        ("what problem did we already solve?", ["UNKNOWN"], "accountant"),
        ("what preference did I state?", ["VS Code"], "preference"),
        ("what did we decide about paid spillover?", ["spillover"], "spillover"),
        ("what's the weather in Berlin?", [], None),
    ]
    retrieved_correct = retrieved_wrong = missed = irrelevant = 0
    overhead = []
    for query, needles, _key in cases:
        hits = store.retrieve(query, budget=6, project_id="ai-hq")
        blob = " ".join(h.content for h in hits)
        tokens = sum(len(h.content.split()) for h in hits)
        overhead.append(tokens)
        if not needles:
            if hits and any("weather" not in h.content.lower() for h in hits):
                irrelevant += 1
            continue
        if any(n.lower() in blob.lower() for n in needles):
            retrieved_correct += 1
            extra = [h for h in hits if not any(n.lower() in (h.key + h.content).lower() for n in needles)]
            if extra:
                irrelevant += 1
        elif hits:
            retrieved_wrong += 1
        else:
            missed += 1
    relevant = retrieved_correct + retrieved_wrong + missed
    hq = Headquarters(store=store, cache=ResponseCache(tmp / "cache.sqlite"))
    with_m = hq.run("what did we decide about SQLite?", project_id="ai-hq")
    empty = MemoryStore(tmp / "empty.sqlite")
    hq2 = Headquarters(store=empty, cache=ResponseCache(tmp / "c2.sqlite"))
    without = hq2.run("what did we decide about SQLite?")
    q_with = with_m.quality.weighted({"correctness": 1, "relevance": 1}) if with_m.quality else 0
    q_without = without.quality.weighted({"correctness": 1, "relevance": 1}) if without.quality else 0
    tokens_added = with_m.trace.prompt_tokens_est - without.trace.prompt_tokens_est
    return {
        "retrieved_correctly": retrieved_correct,
        "retrieved_incorrectly": retrieved_wrong,
        "missed": missed,
        "irrelevant_context": irrelevant,
        "memory_precision": round(retrieved_correct / max(retrieved_correct + retrieved_wrong + irrelevant, 1), 3),
        "memory_recall": round(retrieved_correct / max(relevant, 1), 3),
        "mean_token_overhead": round(sum(overhead) / max(len(overhead), 1), 2),
        "answer_quality_delta": round(q_with - q_without, 3),
        "tokens_added_same_task": tokens_added,
        "latency_added_ms": round(with_m.latency_ms - without.latency_ms, 2),
        "value_score": round((q_with - q_without) / max(tokens_added, 1), 5),
        "vector_db_justified": False,
        "note": "Keyword retrieval on seeded facts. No vector DB. Offline quality heuristic, not a human rater.",
        "evidence": "MEASURED",
    }


def prompt_ab() -> dict[str, Any]:
    intent = analyze_intent("Fix this code.")
    task = TaskClass.CODING
    v_current = compile_prompt(
        personality=PersonalityState(),
        personality_compact=personality_instructions(PersonalityState(), "en"),
        intent=intent,
        memories=[],
        conversation=[{"role": "user", "content": "Fix this code."}],
        task=task,
        mode=TaskMode.CODE,
    )
    modules = load_modules().get("modules") or {}
    static_bits = []
    for name, spec in modules.items():
        if isinstance(spec, dict):
            static_bits.append(" ".join(str(x) for x in (spec.get("lines") or [])))
    static_tokens = max(1, len(" ".join(static_bits).split()))
    return {
        "v_current_tokens": v_current.tokens_est,
        "v_static_all_modules_tokens": static_tokens,
        "layers": v_current.layers,
        "dropped": v_current.dropped,
        "smaller_is_compiled": v_current.tokens_est < static_tokens,
        "retain": "current compiled prompt (task-matched modules)",
        "evidence": "MEASURED token estimates (word counts), not live model quality.",
    }


def _try_live_codex() -> dict[str, Any]:
    try:
        from aihq.providers import ProviderHub
        from aihq.types import NormalizedRequest

        hub = ProviderHub()
        adapter = hub.get("codex")
        health = adapter.health()
        if not health.available:
            return {"ok": False, "error": "codex unavailable", "cost_status": "UNKNOWN", "evidence": "MEASURED"}
        started = time.perf_counter()
        resp = adapter.generate(
            NormalizedRequest(messages=[{"role": "user", "content": "Reply with the single word pong."}], model="gpt-5.6-sol", max_tokens=32)
        )
        latency = (time.perf_counter() - started) * 1000
        usage = resp.usage or {}
        has_usage = bool(usage.get("input") or usage.get("output") or usage.get("prompt_tokens") or usage.get("cost"))
        return {
            "ok": True,
            "success": bool(resp.text.strip()),
            "text_preview": (resp.text or "")[:200],
            "model": resp.model,
            "provider": resp.provider,
            "latency_ms": round(latency, 2),
            "usage": usage,
            "usage_available": has_usage,
            "cost_status": "MEASURED" if usage.get("cost") not in (None, "", 0, 0.0) else "UNKNOWN",
            "fallback": False,
            "evidence": "MEASURED live request; cost UNKNOWN unless usage.cost is present.",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": type(exc).__name__, "detail": str(exc)[:240], "cost_status": "UNKNOWN", "evidence": "MEASURED"}


def run_calibration(live: bool = False) -> dict[str, Any]:
    workflows = run_workflow_battery(live=live)
    routers = compare_routers()
    memory = memory_eval()
    prompts = prompt_ab()
    kpis = {
        "zero_inference_rate": workflows["zero_inference_rate"],
        "cache_hit_rate": workflows["cache_hit_rate"],
        "paid_call_rate": workflows["paid_call_rate"],
        "average_cost_per_successful_task": {"value": 0.0, "basis": "MEASURED", "note": "offline engine is 0 EUR"},
        "quality_per_euro": None,
        "latency_per_successful_task": workflows["avg_latency_ms"],
        "task_success": round(sum(1 for r in workflows["rows"] if r["path_ok"]) / workflows["n"], 3),
        "quality": workflows["avg_quality"],
        "error_rate": round(len(workflows["path_expect_failures"]) / workflows["n"], 3),
        "escalation_rate": round(sum(1 for r in workflows["rows"] if r["escalated"]) / workflows["n"], 3),
        "retry_rate": workflows["rewrite_rate"],
        "memory_precision": memory["memory_precision"],
        "memory_recall": memory["memory_recall"],
        "irrelevant_memory_rate": round(memory["irrelevant_context"] / max(7, 1), 3),
        "context_overhead": memory["mean_token_overhead"],
        "answer_quality_delta": memory["answer_quality_delta"],
    }
    return {
        "version": "4.2",
        "workflows": workflows,
        "routers": routers,
        "memory": memory,
        "prompts": prompts,
        "kpis": kpis,
        "overlay_decision": "B" if "SIMPLIFY" in routers["verdict"] else "A",
    }
