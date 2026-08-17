from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from aihq.cache import ResponseCache
from aihq.capabilities import choose_cheapest_capable_model
from aihq.economy import apply_transform, is_transform_request, try_deterministic_solution
from aihq.eval_suite import run_economy_benchmark
from aihq.memory import MemoryStore
from aihq.pipeline import Headquarters
from aihq.types import BudgetPolicy, OperatingMode, TaskClass


class EconomyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmpdir.name)
        self.hq = Headquarters(
            store=MemoryStore(root / "mem.sqlite"),
            cache=ResponseCache(root / "cache.sqlite"),
            operating_mode=OperatingMode.SMART,
        )

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_arithmetic_uses_no_model(self) -> None:
        result = self.hq.run("What is 17×24?")
        self.assertEqual(result.text, "408")
        self.assertEqual(result.trace.model_calls, 0)
        self.assertEqual(result.trace.inference_path, "deterministic")
        self.assertEqual(result.trace.paid_calls, 0)

    def test_exact_and_normalized_cache(self) -> None:
        first = self.hq.run("do you think this idea is actually good")
        self.assertEqual(first.trace.inference_path, "model")
        second = self.hq.run("do you think this idea is actually good")
        self.assertEqual(second.trace.inference_path, "cache")
        self.assertEqual(second.trace.cache_hit, "L0")
        self.assertEqual(second.trace.model_calls, 0)
        third = self.hq.run("Do you think this idea is actually good?")
        self.assertEqual(third.trace.inference_path, "cache")
        self.assertIn(third.trace.cache_hit, {"L0", "L1"})

    def test_transform_reuses_last_answer(self) -> None:
        self.hq.run("do you think this idea is actually good")
        result = self.hq.run("make that shorter")
        self.assertEqual(result.trace.inference_path, "transform")
        self.assertEqual(result.trace.model_calls, 0)
        self.assertTrue(result.text)

    def test_ultra_free_does_not_select_paid_catalog(self) -> None:
        row = choose_cheapest_capable_model(TaskClass.CONVERSATION, [], 0.0, paid_ok=False)
        self.assertTrue(row)
        self.assertTrue(row.get("free"))
        result = self.hq.run("Fix this code.", operating_mode=OperatingMode.ULTRA_FREE, budget=BudgetPolicy.CHEAP)
        self.assertIn(result.provider, {"offline", "local-ollama"})
        self.assertEqual(result.trace.paid_calls, 0)

    def test_naive_skips_deterministic(self) -> None:
        result = self.hq.run("What is 17×24?", operating_mode=OperatingMode.NAIVE, budget=BudgetPolicy.CHEAP)
        self.assertEqual(result.trace.inference_path, "model")
        self.assertGreaterEqual(result.trace.model_calls, 1)

    def test_transform_helpers(self) -> None:
        self.assertEqual(try_deterministic_solution("What's 17x24?").text, "408")
        self.assertEqual(is_transform_request("can you say that more simply"), "shorten")
        self.assertIn("core", apply_transform("shorten", "The core idea is good. Extra. More."))

    def test_economy_benchmark_smart_uses_fewer_calls(self) -> None:
        report = run_economy_benchmark()
        naive = report["modes"]["naive"]["model_calls"]
        smart = report["modes"]["smart"]["model_calls"]
        self.assertGreater(naive, smart)
        self.assertEqual(report["modes"]["smart"]["paid_calls"], 0)
        self.assertGreaterEqual(report["modes"]["smart"]["cache_hits"], 1)


if __name__ == "__main__":
    unittest.main()
