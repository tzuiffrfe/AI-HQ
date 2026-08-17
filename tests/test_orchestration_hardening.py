"""Regression tests for the orchestration hardening pass.

Covers: quality-amplification honesty (no canned offline text labeled as
amplified), no per-generate health probes, research cache dedup + state model,
response-cache eviction and SQL-side semantic lookup, learning tail reads,
router/telemetry/capability caching, and the codex prompt flattening.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aihq.cache import ResponseCache
from aihq.capabilities import capability_table
from aihq.learning import summarize_outcomes
from aihq.memory import MemoryStore
from aihq.pipeline import Headquarters
from aihq.providers import ProviderHub, _codex_prompt
from aihq.types import BudgetPolicy, Complexity, NormalizedRequest, OperatingMode, TaskClass
from aihq.quality_engine import amplify_if_local


def _tmp() -> Path:
    return Path(tempfile.mkdtemp())


class AmplificationHonestyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = _tmp()
        (self.tmp / "traces").mkdir()
        (self.tmp / "working-memory").mkdir()
        (self.tmp / "task-scratch").mkdir()
        import aihq.memory_engine as memory_engine_mod
        import aihq.quality_engine as quality_engine_mod

        self.patches = [
            mock.patch.object(memory_engine_mod, "WORKING_MEMORY_DIR", self.tmp / "working-memory"),
            mock.patch.object(memory_engine_mod, "TASK_SCRATCH_DIR", self.tmp / "task-scratch"),
            mock.patch.object(quality_engine_mod, "QUALITY_TRACE_PATH", self.tmp / "traces" / "quality-latest.json"),
        ]
        for patch in self.patches:
            patch.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])
        self.hq = Headquarters(
            store=MemoryStore(self.tmp / "mem.sqlite"),
            cache=ResponseCache(self.tmp / "cache.sqlite"),
            operating_mode=OperatingMode.SMART,
        )

    def test_no_local_engine_means_no_amplification(self) -> None:
        dead = {"ok": False, "text": "", "error": "URLError", "latency_ms": 1.0, "family": "qwen"}
        with mock.patch("aihq.quality_engine._call_role", return_value=dead):
            result = amplify_if_local(self.hq, "Fix this failing test.", TaskClass.DEBUGGING, Complexity.COMPLEX, OperatingMode.SMART)
        self.assertIsNone(result)

    def test_live_local_engine_still_amplifies(self) -> None:
        live = {"ok": True, "text": "draft answer from the local engine", "latency_ms": 12.0, "family": "qwen"}
        with mock.patch("aihq.quality_engine._call_role", return_value=live):
            result = amplify_if_local(self.hq, "Fix this failing test.", TaskClass.DEBUGGING, Complexity.COMPLEX, OperatingMode.SMART)
        self.assertIsNotNone(result)
        self.assertTrue(result.used)
        self.assertGreater(result.model_calls, 0)
        self.assertIn("draft answer", result.final_text)

    def test_pipeline_routes_normally_when_amplification_unavailable(self) -> None:
        dead = {"ok": False, "text": "", "error": "URLError", "latency_ms": 1.0, "family": "qwen"}
        with mock.patch("aihq.quality_engine._call_role", return_value=dead):
            result = self.hq.run("Fix this failing test.", budget=BudgetPolicy.CHEAP)
        self.assertNotEqual(result.trace.inference_path, "quality_amplify")
        self.assertGreaterEqual(result.trace.model_calls, 1)


class ProviderFallbackTests(unittest.TestCase):
    def _hub_with_failing_stub(self) -> tuple[ProviderHub, list]:
        hub = ProviderHub()
        calls: list[str] = []

        class Stub:
            id = "stub"

            def health(self):
                calls.append("health")
                from aihq.types import ProviderHealth

                return ProviderHealth(True, None, 0.0, False, "UNKNOWN", "UNKNOWN", True, "stub")

            def generate(self, request):
                calls.append("generate")
                raise RuntimeError("stub engine exploded")

            def stream(self, request):
                yield from ()

        hub.adapters["stub"] = Stub()
        return hub, calls

    def test_generate_does_not_probe_health_first(self) -> None:
        hub, calls = self._hub_with_failing_stub()
        result = hub.generate_with_fallback("stub", NormalizedRequest(messages=[{"role": "user", "content": "hi"}], model="hq-offline", max_tokens=32), "offline")
        self.assertEqual(result.provider, "offline")
        self.assertIn("generate", calls)
        self.assertNotIn("health", calls)

    def test_failed_engine_cascades_to_offline_answer(self) -> None:
        hub, _ = self._hub_with_failing_stub()
        result = hub.generate_with_fallback("stub", NormalizedRequest(messages=[{"role": "user", "content": "what about the thing"}], model="hq-offline", max_tokens=32), "offline")
        self.assertTrue(result.text.strip())


class ResearchCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = _tmp()
        self.path = self.tmp / "research-cache.jsonl"
        patcher = mock.patch("aihq.research.CACHE_PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_repeated_query_writes_one_row(self) -> None:
        from aihq.research import maybe_research

        for _ in range(5):
            note = maybe_research(TaskClass.RESEARCH, 2, "Research this properly.", for_prompt=False)
        self.assertEqual(note, "")
        rows = [line for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(len(rows), 1)

    def test_honesty_note_still_available(self) -> None:
        from aihq.research import maybe_research

        note = maybe_research(TaskClass.RESEARCH, 2, "brand new query", for_prompt=True)
        self.assertIn("RESEARCH_UNAVAILABLE", note)

    def test_usable_prior_note_is_returned(self) -> None:
        from aihq.research import lookup_research_cache, maybe_research

        self.path.write_text(
            json.dumps(
                {
                    "query": "cached economics question",
                    "note": "Real retrieved summary with sources.",
                    "confidence": 0.8,
                    "date": "2026-01-01T00:00:00+00:00",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        note = maybe_research(TaskClass.RESEARCH, 2, "cached economics question", for_prompt=False)
        self.assertIn("Real retrieved summary", note)
        prior = lookup_research_cache("cached economics question")
        self.assertIsNotNone(prior)

    def test_state_model(self) -> None:
        from aihq.research import ResearchState, maybe_research, research_status

        self.assertIs(research_status(0, "anything"), ResearchState.NOT_NEEDED)
        maybe_research(TaskClass.RESEARCH, 1, "state probe query", for_prompt=False)
        self.assertIs(research_status(1, "state probe query"), ResearchState.UNAVAILABLE)

    def test_compaction_keeps_recent_rows(self) -> None:
        from aihq.research import COMPACT_AT, maybe_research

        for i in range(COMPACT_AT + 10):
            maybe_research(TaskClass.RESEARCH, 1, f"query number {i}", for_prompt=False)
        rows = [line for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertLessEqual(len(rows), 410)


class ResponseCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = _tmp()
        self.cache = ResponseCache(self.tmp / "cache.sqlite")

    def _store(self, text: str, ttl: float = 3600) -> None:
        self.cache.store(
            text,
            task=TaskClass.CONVERSATION,
            context_fp="ctx",
            versions="v",
            project=None,
            provider="offline",
            model="hq-offline",
            response=f"answer to {text}",
            quality=0.8,
            ttl=ttl,
        )

    def test_semantic_hit_survives_punctuation_changes(self) -> None:
        self._store("Hello there friend")
        hit = self.cache.lookup(
            "Hello there friend!",
            task=TaskClass.CONVERSATION,
            context_fp="ctx",
            versions="v",
            project=None,
            allow_semantic=True,
        )
        self.assertIsNotNone(hit)
        self.assertEqual(hit.level, "L1")
        self.assertEqual(hit.text, "answer to Hello there friend")

    def test_expired_entries_are_evicted(self) -> None:
        for i in range(25):
            self._store(f"stale question {i}", ttl=-1.0)
        self._store("fresh question")  # triggers the sweep
        self.assertLess(self.cache.stats()["entries"], 26)

    def test_ttl_is_respected_on_lookup(self) -> None:
        self._store("short lived", ttl=-1.0)
        hit = self.cache.lookup(
            "short lived",
            task=TaskClass.CONVERSATION,
            context_fp="ctx",
            versions="v",
            project=None,
            allow_semantic=True,
        )
        self.assertIsNone(hit)


class LearningTailReadTests(unittest.TestCase):
    def test_only_recent_window_is_used(self) -> None:
        tmp = _tmp()
        path = tmp / "outcomes.jsonl"
        with path.open("w", encoding="utf-8") as handle:
            for _ in range(300):
                handle.write(json.dumps({"task": "casual", "provider": "oldengine", "model": "m0", "quality": 0.1, "latency_ms": 100}) + "\n")
            for _ in range(200):
                handle.write(json.dumps({"task": "coding", "provider": "newengine", "model": "m1", "quality": 0.9, "latency_ms": 200}) + "\n")
        summary = summarize_outcomes(path)
        self.assertEqual(summary["samples"], 200)
        self.assertIn("newengine", summary["by_provider"])
        self.assertNotIn("oldengine", summary["by_provider"])


class RoutingStateCacheTests(unittest.TestCase):
    def test_state_loaded_once_until_files_change(self) -> None:
        from aihq import routing as routing_mod

        routing_mod._STATE_CACHE["stamp"] = None
        routing_mod._STATE_CACHE["state"] = None
        calls: list[int] = []
        real = routing_mod.load_state

        def counting():
            calls.append(1)
            return real()

        with mock.patch.object(routing_mod, "load_state", side_effect=counting):
            routing_mod.legacy_route("hello", TaskClass.CASUAL, BudgetPolicy.CHEAP)
            routing_mod.legacy_route("hello again", TaskClass.CONVERSATION, BudgetPolicy.BALANCED)
            self.assertEqual(len(calls), 1)
            import os

            os.utime(routing_mod.PROVIDER_REGISTRY, None)
            routing_mod.legacy_route("once more", TaskClass.CODING, BudgetPolicy.BALANCED)
            self.assertEqual(len(calls), 2)


class CapabilityTableCacheTests(unittest.TestCase):
    def test_table_is_cached_until_overlay_changes(self) -> None:
        from aihq import capabilities as caps

        tmp = _tmp()
        overlay = tmp / "promoted-overlay.json"
        overlay.write_text(json.dumps({"models": [{"id": "promoted-local-1", "provider": "local-llamacpp", "free": True}]}), encoding="utf-8")
        with mock.patch.object(caps, "PROMOTED_LOCAL_PATH", overlay):
            first = caps.capability_table()
            second = caps.capability_table()
            self.assertIs(first, second)
            ids = {row.get("id") for row in first.get("models") or []}
            self.assertIn("promoted-local-1", ids)
            overlay.write_text(
                json.dumps({"models": [{"id": "promoted-local-2", "provider": "local-llamacpp", "free": True}]}),
                encoding="utf-8",
            )
            third = caps.capability_table()
            ids3 = {row.get("id") for row in third.get("models") or []}
            self.assertIn("promoted-local-2", ids3)
            self.assertNotIn("promoted-local-1", ids3)


class TelemetryCacheTests(unittest.TestCase):
    def test_reload_after_write(self) -> None:
        from aihq import telemetry as telemetry_mod

        tmp = _tmp()
        path = tmp / "model-telemetry.json"
        with mock.patch.object(telemetry_mod, "TELEMETRY_PATH", path):
            path.write_text(json.dumps({"models": {"offline:hq-offline": {"calls": 3, "ok": 3}}}), encoding="utf-8")
            first = telemetry_mod.load_telemetry()
            self.assertEqual(first["models"]["offline:hq-offline"]["calls"], 3)
            path.write_text(json.dumps({"models": {"offline:hq-offline": {"calls": 9, "ok": 9}}}), encoding="utf-8")
            second = telemetry_mod.load_telemetry()
            self.assertEqual(second["models"]["offline:hq-offline"]["calls"], 9)
            row = telemetry_mod.record_outcome(provider="offline", model="hq-offline", ok=True, latency_ms=5.0)
            self.assertEqual(row["calls"], 10)


class CodexPromptTests(unittest.TestCase):
    def test_single_message_passes_through(self) -> None:
        self.assertEqual(_codex_prompt([{"role": "user", "content": "just this"}]), "just this")

    def test_context_and_history_are_kept(self) -> None:
        prompt = _codex_prompt(
            [
                {"role": "system", "content": "memory: user prefers sqlite"},
                {"role": "user", "content": "earlier question"},
                {"role": "assistant", "content": "earlier answer"},
                {"role": "user", "content": "the real task"},
            ]
        )
        self.assertIn("sqlite", prompt)
        self.assertIn("earlier question", prompt)
        self.assertTrue(prompt.endswith("the real task"))

    def test_long_context_is_capped_but_task_survives(self) -> None:
        messages = [
            {"role": "system", "content": "x" * 40000},
            {"role": "user", "content": "do the important task now"},
        ]
        prompt = _codex_prompt(messages)
        self.assertLessEqual(len(prompt), 16000)
        self.assertTrue(prompt.endswith("do the important task now"))


class PipelineEfficiencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = _tmp()
        self.hq = Headquarters(
            store=MemoryStore(self.tmp / "mem.sqlite"),
            cache=ResponseCache(self.tmp / "cache.sqlite"),
            operating_mode=OperatingMode.SMART,
        )

    def test_task_state_loaded_once_per_request(self) -> None:
        import aihq.pipeline as pipeline_mod

        dead = {"ok": False, "text": "", "error": "URLError", "latency_ms": 1.0, "family": "qwen"}
        with mock.patch("aihq.quality_engine._call_role", return_value=dead):
            with mock.patch.object(pipeline_mod, "load_or_create", wraps=pipeline_mod.load_or_create) as loader:
                self.hq.run("Fix this failing test.", budget=BudgetPolicy.CHEAP)
        self.assertEqual(loader.call_count, 1)

    def test_judged_flag_present_on_cheap_paths(self) -> None:
        result = self.hq.run("What is 17×24?", budget=BudgetPolicy.CHEAP)
        self.assertEqual(result.trace.inference_path, "deterministic")
        self.assertFalse(result.trace.judged)


if __name__ == "__main__":
    unittest.main()
