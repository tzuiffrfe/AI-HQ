from __future__ import annotations

import unittest

from aihq.economy import try_deterministic_solution
from aihq.optimize import blend_evidence, choose_best_available, execution_tier
from aihq.routing import select_route
from aihq.tools import select_tools
from aihq.types import BudgetPolicy, Complexity, OperatingMode, TaskClass
from aihq.verify import verify_output


class EvidenceTests(unittest.TestCase):
    def test_blend_moves_toward_measured(self) -> None:
        blended = blend_evidence(0.82, {"success": 0.91, "calls": 12}, {"tool_success": True, "quality": 0.91})
        self.assertGreater(blended["adjusted"], 0.82)
        self.assertLess(blended["adjusted"], 0.95)

    def test_execution_tier_simple_is_no_model(self) -> None:
        self.assertEqual(execution_tier(Complexity.SIMPLE, TaskClass.CASUAL, paid_ok=False), "NO_MODEL")


class BestModeTests(unittest.TestCase):
    def test_best_does_not_select_codex_when_spillover_off(self) -> None:
        route = select_route(
            "This test fails after a null check.",
            TaskClass.DEBUGGING,
            Complexity.COMPLEX,
            BudgetPolicy.BALANCED,
            operating_mode=OperatingMode.BEST.value,
        )
        self.assertNotEqual(route.provider_id, "codex")
        self.assertTrue(route.explanation.get("rejected"))

    def test_best_simple_stays_local(self) -> None:
        pick, rejected, tier = choose_best_available(
            TaskClass.CASUAL,
            Complexity.SIMPLE,
            "say hi",
            paid_ok=False,
            privacy=True,
            prefer_fast=True,
            floor=0.55,
        )
        self.assertTrue(pick)
        self.assertTrue(pick.get("free"))
        self.assertEqual(tier, "NO_MODEL")
        self.assertTrue(any("paid" in str(item.get("reason")) for item in rejected) or rejected)


class VerifyAndToolsTests(unittest.TestCase):
    def test_json_verify_repairs(self) -> None:
        report = verify_output('here {"b": 1, "a": 2}', "return json", TaskClass.EXTRACTION)
        self.assertTrue(report.ok)
        self.assertIn("a", report.repaired or "")

    def test_python_syntax_failure(self) -> None:
        report = verify_output("```python\ndef x(\n```", "fix code", TaskClass.CODING)
        self.assertFalse(report.ok)

    def test_tools_are_task_scoped(self) -> None:
        casual = select_tools(TaskClass.CASUAL, "hi")
        research = select_tools(TaskClass.RESEARCH, "research this")
        self.assertEqual(casual, [])
        self.assertEqual([row["name"] for row in research], ["research_note"])


class DeterministicExpandTests(unittest.TestCase):
    def test_path_exists_inside_repo(self) -> None:
        result = try_deterministic_solution("does aihq/cli.py exist")
        self.assertIsNotNone(result)
        self.assertEqual(result.kind, "path")
        self.assertEqual(result.text, "exists")

    def test_json_sort(self) -> None:
        result = try_deterministic_solution('sort keys {"b": 1, "a": 2}')
        self.assertIsNotNone(result)
        self.assertIn('"a"', result.text)
        self.assertLess(result.text.index('"a"'), result.text.index('"b"'))
