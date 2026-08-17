"""Regression tests for token/execution efficiency optimizations."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aihq.efficiency import aggregate_scorecards, estimate_task_tier, routing_waste_flags, scorecard_from_trace
from aihq.memory import MemoryStore
from aihq.pipeline import Headquarters
from aihq.research import maybe_research
from aihq.routing import minimal_route, select_route
from aihq.tools import attach_model_tool_schemas, openai_tool_schemas
from aihq.types import BudgetPolicy, Complexity, OperatingMode, TaskClass


class RoutingEfficiencyTests(unittest.TestCase):
    def test_minimal_route_skips_legacy_router(self) -> None:
        with mock.patch("aihq.routing.legacy_route") as legacy:
            route = minimal_route(TaskClass.CASUAL, Complexity.SIMPLE, BudgetPolicy.CHEAP)
            legacy.assert_not_called()
        self.assertTrue(route.explanation.get("routing_skipped"))
        self.assertEqual(route.provider_id, "offline")

    def test_select_route_single_outcomes_read(self) -> None:
        with mock.patch("aihq.routing.summarize_outcomes", return_value={"multipliers": {}}) as outcomes:
            select_route("say hi", TaskClass.CASUAL, Complexity.SIMPLE, BudgetPolicy.CHEAP, operating_mode=OperatingMode.SMART.value)
            self.assertEqual(outcomes.call_count, 1)


class ResearchPromptGateTests(unittest.TestCase):
    def test_research_stub_not_injected_by_default(self) -> None:
        note = maybe_research(TaskClass.RESEARCH, 2, "Codex usage.cost", for_prompt=False)
        self.assertEqual(note, "")

    def test_research_stub_available_for_honesty_api(self) -> None:
        note = maybe_research(TaskClass.RESEARCH, 2, "Codex usage.cost honesty", for_prompt=True)
        self.assertIn("RESEARCH_UNAVAILABLE", note)


class ToolSchemaEfficiencyTests(unittest.TestCase):
    def test_agentic_execution_does_not_attach_schemas(self) -> None:
        self.assertFalse(attach_model_tool_schemas(TaskClass.AGENTIC_EXECUTION))
        self.assertEqual(openai_tool_schemas(TaskClass.AGENTIC_EXECUTION, "run tools"), [])


class PipelineGateTests(unittest.TestCase):
    def test_deterministic_skips_full_routing(self) -> None:
        hq = Headquarters(store=MemoryStore(Path(tempfile.mkdtemp()) / "m.sqlite"))
        with mock.patch("aihq.routing.select_route") as select_route_mock:
            result = hq.run("what is 15% of 80", budget=BudgetPolicy.CHEAP)
            select_route_mock.assert_not_called()
        self.assertEqual(result.trace.inference_path, "deterministic")
        self.assertTrue(result.trace.explanation.get("routing_skipped"))

    def test_efficiency_scorecard_on_trace(self) -> None:
        hq = Headquarters(store=MemoryStore(Path(tempfile.mkdtemp()) / "m.sqlite"))
        result = hq.run("what is 20% of 50", budget=BudgetPolicy.CHEAP)
        efficiency = (result.trace.explanation or {}).get("efficiency") or {}
        self.assertEqual(efficiency.get("inference_path"), "deterministic")
        self.assertIn("quality_per_token", efficiency)


class ScorecardTests(unittest.TestCase):
    def test_estimate_task_tier(self) -> None:
        self.assertEqual(estimate_task_tier(TaskClass.CASUAL, Complexity.SIMPLE, "hey"), "cheap")
        self.assertEqual(estimate_task_tier(TaskClass.ARCHITECTURE, Complexity.COMPLEX, "split the monolith"), "expensive")

    def test_waste_flag_paid_on_simple(self) -> None:
        flags = routing_waste_flags(
            type(
                "T",
                (),
                {
                    "inference_path": "model",
                    "model_calls": 1,
                    "paid_calls": 1,
                    "complexity": "SIMPLE",
                    "explanation": {},
                    "tools_used": [],
                    "prompt_tokens_est": 0,
                },
            )()
        )
        self.assertIn("paid_on_simple_task", flags)

    def test_aggregate_scorecards(self) -> None:
        summary = aggregate_scorecards(
            [
                {"model_calls": 0, "paid_calls": 0, "tokens_in": 0, "tokens_out": 12, "quality_weighted": 0.8, "actual_cost_eur": 0.0, "inference_path": "deterministic", "waste_flags": []},
                {"model_calls": 1, "paid_calls": 0, "tokens_in": 100, "tokens_out": 40, "quality_weighted": 0.7, "actual_cost_eur": 0.0, "inference_path": "model", "waste_flags": []},
            ]
        )
        self.assertEqual(summary["count"], 2)
        self.assertEqual(summary["model_calls_total"], 1)


if __name__ == "__main__":
    unittest.main()
