from __future__ import annotations

import unittest

from aihq.assumptions import AssumptionState, infer_assumptions, should_ask_clarification
from aihq.honesty import ClaimStatus, apply_honesty_gate, derive_confidence, extract_claims
from aihq.model_discovery import benchmark_matrix, compare_models, discover_candidates
from aihq.model_team import plan_model_team
from aihq.output_polish import polish_pass, should_polish
from aihq.response_object import build_response_object
from aihq.thinking import ThinkingBudget, select_thinker, thinking_budget
from aihq.types import Complexity, OperatingMode, TaskClass


class HonestyLayerTests(unittest.TestCase):
    def test_catches_unverified_tool_claim(self) -> None:
        report = apply_honesty_gate("I ran the tests and they passed.", inference_path="model")
        self.assertFalse(report.ok)
        self.assertTrue(any("test_claim" in v or "tool_claim" in v for v in report.violations))
        self.assertIsNotNone(report.rewritten)

    def test_verified_when_tools_used(self) -> None:
        report = apply_honesty_gate("I used the research tool.", tools_used=["research_note"], inference_path="model")
        self.assertTrue(report.ok)

    def test_extract_claims(self) -> None:
        claims = extract_claims("I benchmarked this at 42 tok/s. The latest version is out.")
        self.assertGreaterEqual(len(claims), 1)

    def test_derive_confidence_with_tests(self) -> None:
        score = derive_confidence(verification_ok=True, test_passed=True, base=0.4)
        self.assertGreater(score, 0.6)


class ThinkingLayerTests(unittest.TestCase):
    def test_trivial_task_minimal_thinking(self) -> None:
        budget = thinking_budget(TaskClass.CASUAL, Complexity.SIMPLE)
        self.assertIn(budget, {ThinkingBudget.NONE, ThinkingBudget.MINIMAL})

    def test_hard_debug_deep_thinking(self) -> None:
        budget = thinking_budget(TaskClass.DEBUGGING, Complexity.COMPLEX, difficulty="very_hard")
        self.assertIn(budget, {ThinkingBudget.DEEP, ThinkingBudget.MAXIMUM})

    def test_thinker_plan_has_reason(self) -> None:
        plan = select_thinker(TaskClass.ARCHITECTURE, Complexity.COMPLEX)
        self.assertTrue(plan.reason)


class AssumptionEngineTests(unittest.TestCase):
    def test_dev_task_assumes_inspect_first(self) -> None:
        assumptions = infer_assumptions("Fix the auth bug in login.ts")
        states = {a.key: a.state for a in assumptions.items}
        self.assertEqual(states.get("repository"), AssumptionState.ASSUMED)

    def test_no_blocking_by_default(self) -> None:
        assumptions = infer_assumptions("What is a mutex?")
        ask, _ = should_ask_clarification(assumptions)
        self.assertFalse(ask)


class OutputPolishTests(unittest.TestCase):
    def test_removes_robotic_phrasing(self) -> None:
        report = polish_pass("Certainly! I'd be delighted to assist you with that.")
        self.assertTrue(report.changed)
        self.assertNotIn("Certainly", report.polished)

    def test_skip_polish_for_cache(self) -> None:
        self.assertFalse(should_polish(TaskClass.CODING, inference_path="cache"))


class ModelTeamTests(unittest.TestCase):
    def test_coding_pipeline_roles(self) -> None:
        plan = plan_model_team(TaskClass.CODING, Complexity.MEDIUM, OperatingMode.LOCAL_QUALITY)
        roles = [r.role for r in plan.roles]
        self.assertIn("implement", roles)
        self.assertIn("verify", roles)

    def test_simple_chat_skips_thinker(self) -> None:
        plan = plan_model_team(TaskClass.CASUAL, Complexity.SIMPLE, OperatingMode.SMART)
        self.assertIn("thinker", plan.skipped)


class ModelDiscoveryTests(unittest.TestCase):
    def test_discover_without_hf(self) -> None:
        result = discover_candidates(hf_probe=False)
        self.assertGreater(result.get("count", 0), 0)
        ids = [c["id"] for c in result.get("candidates") or []]
        self.assertTrue(any("gemma" in i or "qwen" in i for i in ids))

    def test_benchmark_matrix(self) -> None:
        discover_candidates(hf_probe=False)
        matrix = benchmark_matrix(live=False)
        self.assertTrue(matrix.get("matrix"))

    def test_compare_requires_both(self) -> None:
        discover_candidates(hf_probe=False)
        benchmark_matrix(live=False)
        result = compare_models("qwen3.8-27b", "gemma-4-e4b")
        self.assertIn("winner", result)


class ResponseObjectTests(unittest.TestCase):
    def test_build_and_render(self) -> None:
        honesty = apply_honesty_gate("Simple answer.", inference_path="deterministic")
        obj = build_response_object("Simple answer.", honesty=honesty, style_target="natural")
        self.assertEqual(obj.render(), "Simple answer.")
        self.assertIn("answer", obj.to_dict())


if __name__ == "__main__":
    unittest.main()
