"""Request-path efficiency benchmark.

Measures the AI-HQ request pipeline with a FIXED, deterministic backend so
before/after comparisons isolate orchestration overhead from generation speed:

- local llama.cpp scheduler stubbed to a no-op and LLAMACPP_BASE_URL pointed
  at a dead port (quality amplification degrades exactly like "no local
  server running" instead of doing real inference)
- codex adapter replaced by a stub that reports healthy but fails generate
  instantly (no subprocess, no network, no paid calls)
- all persistence (traces, outcomes, economy log, working memory, research
  cache, response cache, memory store) redirected into a temp directory

Usage: py -3 benchmarks/request_path_benchmark.py --label before
Writes data/benchmarks/request-path-<label>.json and prints a summary.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

PROMPTS = [
    "What is 17×24?",
    "do you think this idea is actually good",
    "Fix this code.",
    "Research this properly.",
    "summarize the repo state again",
    "make that shorter",
]
MODES = ("smart", "naive", "ultra_free", "quality")


class _FailingCodexStub:
    """Healthy-looking adapter that fails generation instantly (like codex CLI missing)."""

    id = "codex"
    capabilities = ["chat", "code", "tools", "subscription"]
    catalog_source = "fallback"

    def models(self) -> list:
        return []

    def health(self):
        from aihq.types import ProviderHealth

        probe_calls.append("codex-health")
        return ProviderHealth(True, None, 0.0, False, "ACCOUNT_POLICY", "SUBSCRIPTION_INCLUDED", True, "stub")

    def generate(self, request):
        raise RuntimeError("codex CLI is not installed (stub)")

    def stream(self, request):
        yield from ()


probe_calls: list[str] = []


@contextmanager
def isolated_env(tmp: Path):
    """Redirect every request-path write into tmp and pin the generation backend."""
    import aihq.economy as economy_mod
    import aihq.local_optimizer as local_optimizer_mod
    import aihq.memory_engine as memory_engine_mod
    import aihq.pipeline as pipeline_mod
    import aihq.paths as paths_mod
    import aihq.research as research_mod

    (tmp / "traces").mkdir(parents=True, exist_ok=True)
    (tmp / "working-memory").mkdir(parents=True, exist_ok=True)
    (tmp / "task-scratch").mkdir(parents=True, exist_ok=True)
    saved = {
        "pipeline_outcomes": pipeline_mod.OUTCOMES_PATH,
        "pipeline_trace_dir": pipeline_mod.TRACE_DIR,
        "economy_log": paths_mod.ECONOMY_LOG,
        "research_cache": research_mod.CACHE_PATH,
        "working_memory_dir": memory_engine_mod.WORKING_MEMORY_DIR,
        "task_scratch_dir": memory_engine_mod.TASK_SCRATCH_DIR,
        "llamacpp_url": os.environ.get("LLAMACPP_BASE_URL"),
        "schedule_model": local_optimizer_mod.schedule_model,
    }
    pipeline_mod.OUTCOMES_PATH = tmp / "routing-outcomes.jsonl"
    pipeline_mod.TRACE_DIR = tmp / "traces"
    paths_mod.ECONOMY_LOG = tmp / "economy.jsonl"
    research_mod.CACHE_PATH = tmp / "research-cache.jsonl"
    memory_engine_mod.WORKING_MEMORY_DIR = tmp / "working-memory"
    memory_engine_mod.TASK_SCRATCH_DIR = tmp / "task-scratch"
    os.environ["LLAMACPP_BASE_URL"] = "http://127.0.0.1:9"  # dead port: instant refusal

    def _no_schedule(*args, **kwargs):
        return {"action": "run", "provider": "local-llamacpp", "model": "hq-offline", "reason": "benchmark stub"}

    local_optimizer_mod.schedule_model = _no_schedule
    try:
        yield
    finally:
        pipeline_mod.OUTCOMES_PATH = saved["pipeline_outcomes"]
        pipeline_mod.TRACE_DIR = saved["pipeline_trace_dir"]
        paths_mod.ECONOMY_LOG = saved["economy_log"]
        research_mod.CACHE_PATH = saved["research_cache"]
        memory_engine_mod.WORKING_MEMORY_DIR = saved["working_memory_dir"]
        memory_engine_mod.TASK_SCRATCH_DIR = saved["task_scratch_dir"]
        local_optimizer_mod.schedule_model = saved["schedule_model"]
        if saved["llamacpp_url"] is None:
            os.environ.pop("LLAMACPP_BASE_URL", None)
        else:
            os.environ["LLAMACPP_BASE_URL"] = saved["llamacpp_url"]


def _new_hq(tmp: Path, mode: str):
    from aihq.cache import ResponseCache
    from aihq.memory import MemoryStore
    from aihq.pipeline import Headquarters
    from aihq.types import BudgetPolicy, OperatingMode

    hq = Headquarters(
        store=MemoryStore(tmp / f"mem-{mode}.sqlite"),
        cache=ResponseCache(tmp / f"cache-{mode}.sqlite"),
        operating_mode=OperatingMode(mode),
    )
    hq.hub.adapters["codex"] = _FailingCodexStub()
    return hq, BudgetPolicy.CHEAP


def bench_request_matrix(tmp: Path) -> dict[str, Any]:
    from aihq.types import OperatingMode

    report: dict[str, Any] = {"per_mode": {}, "runs": []}
    for mode in MODES:
        hq, budget = _new_hq(tmp, mode)
        wall: list[float] = []
        model_calls = 0
        paid_calls = 0
        paths: dict[str, int] = {}
        for repeat in range(2):
            for prompt in PROMPTS:
                t0 = time.perf_counter()
                result = hq.run(prompt, operating_mode=OperatingMode(mode), budget=budget)
                wall.append((time.perf_counter() - t0) * 1000)
                model_calls += result.trace.model_calls
                paid_calls += result.trace.paid_calls
                paths[result.trace.inference_path] = paths.get(result.trace.inference_path, 0) + 1
                report["runs"].append(
                    {
                        "mode": mode,
                        "prompt": prompt[:32],
                        "path": result.trace.inference_path,
                        "model_calls": result.trace.model_calls,
                        "paid_calls": result.trace.paid_calls,
                        "provider": result.provider,
                        "ms": round(wall[-1], 1),
                    }
                )
        report["per_mode"][mode] = {
            "requests": len(wall),
            "median_ms": round(statistics.median(wall), 2),
            "mean_ms": round(statistics.fmean(wall), 2),
            "p90_ms": round(sorted(wall)[int(len(wall) * 0.9) - 1], 2),
            "model_calls_total": model_calls,
            "model_calls_per_request": round(model_calls / len(wall), 3),
            "paid_calls_total": paid_calls,
            "paths": paths,
        }
    return report


def bench_routing(tmp: Path) -> dict[str, Any]:
    from aihq.learning import summarize_outcomes
    from aihq.capabilities import capability_table
    from aihq.routing import select_route
    from aihq.types import BudgetPolicy, Complexity, OperatingMode, TaskClass

    out: dict[str, Any] = {}
    select_route("compare redis vs sqlite for a cache", TaskClass.CODING, Complexity.MEDIUM, BudgetPolicy.BALANCED, operating_mode=OperatingMode.SMART.value)  # warm caches once
    t0 = time.perf_counter()
    for _ in range(100):
        select_route("compare redis vs sqlite for a cache", TaskClass.CODING, Complexity.MEDIUM, BudgetPolicy.BALANCED, operating_mode=OperatingMode.SMART.value)
    out["select_route_100_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    capability_table()  # warm
    t0 = time.perf_counter()
    for _ in range(200):
        capability_table()
    out["capability_table_200_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    synth = tmp / "synthetic-outcomes.jsonl"
    with synth.open("w", encoding="utf-8") as handle:
        for i in range(2000):
            handle.write(
                json.dumps(
                    {
                        "task": "coding",
                        "provider": "offline" if i % 2 else "codex",
                        "model": "hq-offline" if i % 2 else "gpt-5.6-sol",
                        "quality": 0.6 + (i % 10) / 100,
                        "quality_score": 0.6 + (i % 10) / 100,
                        "latency_ms": 400 + (i % 7) * 50,
                        "actual_cost_eur": 0.0,
                    }
                )
                + "\n"
            )
    t0 = time.perf_counter()
    for _ in range(10):
        summarize_outcomes(synth)
    out["summarize_outcomes_2000rows_x10_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return out


def bench_cache(tmp: Path) -> dict[str, Any]:
    from aihq.cache import ResponseCache
    from aihq.types import TaskClass

    out: dict[str, Any] = {}
    cache = ResponseCache(tmp / "bench-cache.sqlite")
    for i in range(3000):
        cache.store(
            f"question number {i} about caching behavior",
            task=TaskClass.CONVERSATION,
            context_fp=f"ctx{i % 50}",
            versions="v",
            project=None,
            provider="offline",
            model="hq-offline",
            response=f"answer {i}",
            quality=0.8,
            ttl=3600,
        )
    needle_task = TaskClass.CONVERSATION
    t0 = time.perf_counter()
    hits = 0
    for i in range(50):
        hit = cache.lookup(
            f"Question number {i} about caching behavior?",  # normalized != stored exact text
            task=needle_task,
            context_fp=f"ctx{i % 50}",
            versions="v",
            project=None,
            allow_semantic=True,
        )
        if hit:
            hits += 1
    out["semantic_lookup_3000rows_x50_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    out["semantic_hits_of_50"] = hits
    out["entries_after"] = cache.stats()["entries"]
    return out


def bench_research(tmp: Path) -> dict[str, Any]:
    import aihq.research as research_mod
    from aihq.types import TaskClass

    out: dict[str, Any] = {}
    research_mod.CACHE_PATH = tmp / "research-bench.jsonl"
    t0 = time.perf_counter()
    for _ in range(20):
        research_mod.maybe_research(TaskClass.RESEARCH, 2, "Research this properly.", for_prompt=False)
    out["same_query_x20_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    rows = [line for line in research_mod.CACHE_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    out["rows_after_20_identical_queries"] = len(rows)
    return out


def bench_codex_health() -> dict[str, Any]:
    from aihq.providers import CodexProvider

    adapter = CodexProvider()
    t0 = time.perf_counter()
    adapter.health()
    once = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    for _ in range(3):
        adapter.health()
    return {
        "health_first_call_ms": round(once, 1),
        "health_next_3_ms": round((time.perf_counter() - t0) * 1000, 1),
        "note": "generate_with_fallback called health() before every generate before the fix",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="run", help="before|after label for the report file")
    args = parser.parse_args()

    import sys

    sys.path.insert(0, str(ROOT))
    report_path = ROOT / "data" / "benchmarks" / f"request-path-{args.label}.json"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as raw_tmp:  # sqlite handles release late on Windows
        tmp = Path(raw_tmp)
        with isolated_env(tmp):
            report: dict[str, Any] = {"label": args.label, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
            report["matrix"] = bench_request_matrix(tmp)
            report["routing_micro"] = bench_routing(tmp)
            report["cache_micro"] = bench_cache(tmp)
            report["research_micro"] = bench_research(tmp)
            report["codex_probe_calls_during_matrix"] = len(probe_calls)
    report["codex_health_micro"] = bench_codex_health()

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"== request-path benchmark ({args.label}) ==")
    for mode, row in report["matrix"]["per_mode"].items():
        print(
            f"  {mode:11s} median {row['median_ms']:8.1f} ms | mean {row['mean_ms']:8.1f} ms | "
            f"model_calls/req {row['model_calls_per_request']:.2f} | paid {row['paid_calls_total']} | paths {row['paths']}"
        )
    print("  routing micro:", report["routing_micro"])
    print("  cache micro:", report["cache_micro"])
    print("  research micro:", report["research_micro"])
    print("  codex health micro:", report["codex_health_micro"])
    print(f"  codex health probes during matrix: {report['codex_probe_calls_during_matrix']}")
    print(f"  written: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
