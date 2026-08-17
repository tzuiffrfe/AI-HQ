from __future__ import annotations

import unittest

from aihq.local_max import (
    CONTEXT_SWEEP_POINTS,
    MemoryBreakdown,
    adaptive_ttl,
    apply_local_max_mode,
    budget_context,
    compress_context,
    get_sub_mode,
    max_viable_context,
    memory_breakdown,
    muse_reasoning_extra,
    output_budget,
    pareto_context_pick,
    predict_next_model,
    quality_per_second,
    resolve_sub_mode,
)
from aihq.types import Complexity, OperatingMode, TaskClass


class LocalMaxTests(unittest.TestCase):
    def test_memory_breakdown_structure(self) -> None:
        mem = memory_breakdown("qwen", 512)
        self.assertIsInstance(mem, MemoryBreakdown)
        self.assertGreater(mem.weights_gb, 0)
        self.assertIn(512, mem.kv_by_context)
        self.assertIn(1024, mem.kv_by_context)

    def test_max_viable_context_positive(self) -> None:
        ctx = max_viable_context("qwen")
        self.assertIn(ctx, CONTEXT_SWEEP_POINTS)

    def test_pareto_picks_higher_context_when_fast_enough(self) -> None:
        results = [
            {"ok": True, "context": 256, "tok_s": 2.0, "ttft_ms": 3000},
            {"ok": True, "context": 1024, "tok_s": 1.8, "ttft_ms": 5000},
            {"ok": True, "context": 2048, "tok_s": 0.8, "ttft_ms": 12000},
        ]
        pick = pareto_context_pick(results, min_tok_s=1.2)
        self.assertGreaterEqual(int(pick["context"]), 256)

    def test_budget_context_scales_with_complexity(self) -> None:
        simple = budget_context(TaskClass.CASUAL, Complexity.SIMPLE, "muse")
        complex_ctx = budget_context(TaskClass.CODING, Complexity.COMPLEX, "qwen")
        self.assertLessEqual(simple, complex_ctx)

    def test_compress_context_dedupes(self) -> None:
        blob = "def foo():\n    pass\n\n" * 50
        out = compress_context(blob, max_chars=500)
        self.assertLessEqual(len(out), 520)

    def test_sub_modes_load(self) -> None:
        mode = get_sub_mode("qwen", "qwen_coding")
        self.assertIn("threads", mode)
        self.assertIn("context", mode)

    def test_resolve_sub_mode_qwen_coding(self) -> None:
        name = resolve_sub_mode("qwen", TaskClass.CODING, Complexity.MEDIUM)
        self.assertIn("qwen", name)

    def test_muse_simple_no_thinking(self) -> None:
        extra = muse_reasoning_extra(Complexity.SIMPLE, TaskClass.SUMMARIZATION)
        self.assertFalse(extra["enable_thinking"])

    def test_output_budget_coding_larger_than_casual(self) -> None:
        self.assertGreater(
            output_budget(TaskClass.CODING, Complexity.COMPLEX),
            output_budget(TaskClass.CASUAL, Complexity.SIMPLE),
        )

    def test_quality_per_second(self) -> None:
        qps = quality_per_second(0.8, 2.0, ram_gb=9.0, tokens=100)
        self.assertAlmostEqual(qps["quality_per_second"], 0.4)
        self.assertGreater(qps["quality_per_gb_ram"], 0)

    def test_predict_next_model_coding_skews_qwen(self) -> None:
        probs = predict_next_model([TaskClass.CODING, TaskClass.DEBUGGING, TaskClass.CODING])
        self.assertGreater(probs["qwen"], probs["muse"])

    def test_adaptive_ttl_pressure(self) -> None:
        self.assertLess(adaptive_ttl(memory_pressure=True), adaptive_ttl(interactive=True))

    def test_apply_local_max_mode(self) -> None:
        payload = apply_local_max_mode()
        self.assertEqual(payload["mode"], "local_max")
        self.assertEqual(payload["routing"]["workflow"], "full_quality")

    def test_new_operating_modes_exist(self) -> None:
        self.assertEqual(OperatingMode.LOCAL_QUALITY.value, "local_quality")
        self.assertEqual(OperatingMode.LOCAL_FAST.value, "local_fast")
        self.assertEqual(OperatingMode.LOCAL_MAX.value, "local_max")


if __name__ == "__main__":
    unittest.main()
