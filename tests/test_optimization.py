from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from aihq.accountant import account_call, normalize_usage
from aihq.capabilities import expected_value, expected_value_linear, task_quality_floor
from aihq.economy import apply_transform, try_deterministic_solution
from aihq.intent import classify_coding_work
from aihq.memory import MemoryStore, learn_from_turn
from aihq.observe import format_why
from aihq.personality import personality_instructions
from aihq.pipeline import Headquarters
from aihq.providers import _parse_codex_banner
from aihq.types import BudgetPolicy, Complexity, CostBasis, PersonalityState, TaskClass


class AccountantTests(unittest.TestCase):
    def test_offline_is_measured_zero(self) -> None:
        ledger = account_call(
            inference_path="model",
            provider="offline",
            model="hq-offline",
            usage={"output": 12},
            latency_ms=1,
            cache_hit=None,
        )
        self.assertEqual(ledger.cost_basis, CostBasis.MEASURED)
        self.assertEqual(ledger.measured_cost_eur, 0.0)
        self.assertEqual(ledger.paid_calls, 0)
        self.assertEqual(ledger.local_calls, 1)

    def test_codex_is_unknown_not_paid(self) -> None:
        ledger = account_call(
            inference_path="model",
            provider="codex",
            model="gpt-5.6-sol",
            usage={},
            latency_ms=10,
            cache_hit=None,
        )
        self.assertEqual(ledger.cost_basis, CostBasis.UNKNOWN)
        self.assertEqual(ledger.paid_calls, 0)
        self.assertEqual(ledger.free_calls, 1)

    def test_usage_normalization(self) -> None:
        usage = normalize_usage(
            {
                "prompt_tokens": 10,
                "completion_tokens": 4,
                "prompt_tokens_details": {"cached_tokens": 3},
                "completion_tokens_details": {"reasoning_tokens": 2},
            }
        )
        self.assertEqual(usage.tokens_in, 10)
        self.assertEqual(usage.cached_tokens, 3)
        self.assertEqual(usage.reasoning_tokens, 2)


class DeterministicTests(unittest.TestCase):
    def test_percent_and_conversion(self) -> None:
        self.assertEqual(try_deterministic_solution("what is 15% of 80").text, "12")
        self.assertEqual(try_deterministic_solution("32 f to c").text, "0")
        hashed = try_deterministic_solution("sha256 of hi")
        self.assertIsNotNone(hashed)
        self.assertEqual(len(hashed.text), 64)

    def test_translate_does_not_fake_transform(self) -> None:
        self.assertIsNone(apply_transform("translate-de", "The core idea is good."))

    def test_pipeline_percent(self) -> None:
        hq = Headquarters(store=MemoryStore(Path(tempfile.mkdtemp()) / "m.sqlite"))
        result = hq.run("what is 15% of 80", budget=BudgetPolicy.CHEAP)
        self.assertEqual(result.text, "12")
        self.assertEqual(result.trace.inference_path, "deterministic")
        self.assertEqual(result.trace.cost_basis, "MEASURED")
        self.assertEqual(result.trace.actual_cost_eur, 0.0)


class PersonalityPromptTests(unittest.TestCase):
    def test_instructions_are_principles_not_knobs(self) -> None:
        text = personality_instructions(PersonalityState(), "en")
        self.assertNotIn("HQ knobs", text)
        self.assertIn("HQ", text)


class RoutingHeuristicTests(unittest.TestCase):
    def test_ratio_beats_linear_when_costs_are_zero(self) -> None:
        free = {"quality_floor": 0.6, "provider": "offline", "free": True, "cost_input_per_m": 0, "tasks": ["conversation"]}
        paid = {"quality_floor": 0.61, "provider": "openai", "free": False, "cost_input_per_m": 3, "tasks": ["conversation"]}
        ratio_gap = expected_value(free, TaskClass.CONVERSATION) - expected_value(paid, TaskClass.CONVERSATION)
        linear_gap = expected_value_linear(free, TaskClass.CONVERSATION) - expected_value_linear(paid, TaskClass.CONVERSATION)
        self.assertGreater(ratio_gap, linear_gap)

    def test_coding_floor_higher_than_casual(self) -> None:
        self.assertGreater(task_quality_floor(TaskClass.CODING, Complexity.MEDIUM), task_quality_floor(TaskClass.CASUAL, Complexity.SIMPLE))

    def test_coding_work_lookup(self) -> None:
        self.assertEqual(classify_coding_work("where is the router defined"), "lookup")


class MemoryContinuityTests(unittest.TestCase):
    def test_decision_and_correction(self) -> None:
        store = MemoryStore(Path(tempfile.mkdtemp()) / "m.sqlite")
        learn_from_turn(store, "We decided to keep SQLite.", "ok", "ai-hq")
        ids = learn_from_turn(store, "Actually I prefer VS Code now", "noted")
        self.assertTrue(ids)
        hits = store.retrieve("what editor do I prefer", budget=5)
        self.assertTrue(any("VS Code" in row.content for row in hits))


class CodexBannerTests(unittest.TestCase):
    def test_strips_cli_chrome(self) -> None:
        blob = "OpenAI Codex v0.147.0\n--------\nmodel: gpt-5.6-sol\nprovider: openai\n\npong\n"
        text, model = _parse_codex_banner(blob)
        self.assertEqual(text, "pong")
        self.assertEqual(model, "gpt-5.6-sol")

    def test_strips_warning_lines(self) -> None:
        blob = "warning: Configured service tier `priority` is not advertised\nmodel: gpt-5.6-sol\n\npong\n"
        text, model = _parse_codex_banner(blob)
        self.assertEqual(text, "pong")
        self.assertEqual(model, "gpt-5.6-sol")

    def test_why_mentions_cost_basis(self) -> None:
        text = format_why({"task_class": "casual", "cost_basis": "ESTIMATED", "actual_cost_eur": 0.01, "intent": {}})
        self.assertIn("not an invoice", text)
        self.assertIn("basis=ESTIMATED", text)


if __name__ == "__main__":
    unittest.main()
