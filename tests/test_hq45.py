from __future__ import annotations

import unittest
from unittest import mock

from aihq.cli import build_parser
from aihq.dashboard import budget_label, resolve_mode_alias
from aihq.intent import classify_task
from aihq.plan import format_plan, plan_task
from aihq.playbook import research_stages
from aihq.skills import select_skills
from aihq.task_spec import build_spec
from aihq.tui import Session, handle_command
from aihq.types import BudgetPolicy, Complexity, OperatingMode, TaskClass
from aihq.why import format_route_why


class ParserTests(unittest.TestCase):
    def test_default_command_is_optional(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        self.assertIsNone(args.command)

    def test_models_defaults_to_list(self) -> None:
        ns = build_parser().parse_args(["models"])
        self.assertEqual(ns.command, "models")
        self.assertEqual(ns.action, "list")

    def test_route_and_ask_exist(self) -> None:
        ns = build_parser().parse_args(["route", "explain this function"])
        self.assertEqual(ns.command, "route")
        ns = build_parser().parse_args(["ask", "hello"])
        self.assertEqual(ns.command, "ask")


class RoutingPlanTests(unittest.TestCase):
    def test_easy_explanation(self) -> None:
        plan = plan_task("Explain this function.", operating_mode=OperatingMode.SMART)
        self.assertEqual(plan.spec["task_class"], TaskClass.CODING.value)
        self.assertIn("learning", plan.skills)
        why = format_route_why(plan.as_dict())
        self.assertIn("WHY THIS ROUTE?", why)

    def test_coding_selects_cost_aware_skill(self) -> None:
        plan = plan_task("implement a small python feature", operating_mode=OperatingMode.SMART)
        self.assertEqual(plan.spec["task_class"], TaskClass.CODING.value)
        ids = {row["id"] for row in select_skills(TaskClass.CODING, plan.user_text)}
        self.assertIn("coding", ids)
        self.assertIn("cost-aware-coding", ids)
        self.assertIn("git", ids)

    def test_difficult_debug(self) -> None:
        plan = plan_task("Find the root cause of this bug in the failing stack trace.", operating_mode=OperatingMode.SMART)
        self.assertEqual(plan.spec["task_class"], TaskClass.DEBUGGING.value)
        self.assertEqual(plan.spec["quality"], "high")
        self.assertIn("debugging", plan.skills)

    def test_research_funnel(self) -> None:
        plan = plan_task("Research and compare these technical options with sources.", operating_mode=OperatingMode.SMART)
        self.assertEqual(plan.spec["task_class"], TaskClass.RESEARCH.value)
        self.assertEqual(plan.research, research_stages(plan.spec["quality"], plan.spec["effort"]))
        self.assertIn("search_extract", plan.research)

    def test_cheapest_sufficient_prefers_local(self) -> None:
        plan = plan_task("Choose the cheapest sufficient model for a simple rename.", operating_mode=OperatingMode.SMART)
        self.assertIn(plan.route["provider"], {"offline", "local-ollama", "local-llamacpp", "local-unsloth"})
        self.assertIn("WHY THIS ROUTE?", format_route_why(plan.as_dict()))

    def test_local_first_mode(self) -> None:
        plan = plan_task("Handle this summarization without cloud inference.", operating_mode=OperatingMode.LOCAL)
        self.assertEqual(plan.route["provider"], "offline")
        self.assertEqual(plan.cost["basis"], "MEASURED")
        self.assertEqual(plan.cost["estimated_eur"], 0.0)

    def test_plan_does_not_call_generate(self) -> None:
        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            plan_task("refactor this repository", budget=BudgetPolicy.BALANCED)
            gen.assert_not_called()


class TuiTests(unittest.TestCase):
    def test_route_command_does_not_execute(self) -> None:
        session = Session()
        with mock.patch("aihq.plan.execute_plan") as exe:
            text, cont = handle_command(session, "route what is 15% of 80")
            exe.assert_not_called()
        self.assertTrue(cont)
        self.assertIn("TASK PLAN", text)
        self.assertIsNotNone(session.last_plan)

    def test_confirm_executes_once(self) -> None:
        session = Session()
        handle_command(session, "what is 15% of 80")
        with mock.patch("aihq.plan.execute_plan") as exe:
            exe.return_value = mock.Mock(
                text="12",
                provider="offline",
                model="hq-offline",
                trace=mock.Mock(
                    inference_path="deterministic",
                    task_class="conversation",
                    skills=[],
                    model_calls=0,
                    paid_calls=0,
                    local_calls=1,
                    cache_hit=None,
                    cost_basis="MEASURED",
                    actual_cost_eur=0.0,
                    explanation={},
                ),
            )
            text, cont = handle_command(session, "")
            exe.assert_called_once()
        self.assertTrue(cont)
        self.assertIn("RESULT", text)

    def test_dashboard_renders(self) -> None:
        from aihq.terminal import render_dashboard

        text = render_dashboard(
            {
                "budget_mode": "AUTO",
                "mode": "smart",
                "profile": "smart",
                "economy": {"measured_cost_eur": 0, "estimated_cost_eur": 0},
                "spend": {"day": 0},
                "health_ok": 1,
                "health_total": 1,
                "local": {"ready": 0, "total": 3},
                "usage": {},
                "latest": None,
            }
        )
        self.assertIn("AI HQ 5.2", text)
        self.assertIn("CURRENT TASK", text)
        self.assertIn("Ask HQ", text)
        self.assertIn("tool → skill → context → model → verification", text)


class AliasTests(unittest.TestCase):
    def test_budget_aliases(self) -> None:
        self.assertEqual(resolve_mode_alias("save"), "cheap")
        self.assertEqual(resolve_mode_alias("auto"), "smart")
        self.assertEqual(budget_label("smart"), "AUTO")
        spec = build_spec(TaskClass.CODING, Complexity.MEDIUM, "implement", "save")
        self.assertEqual(spec.budget_sensitivity, "aggressive_saving")

    def test_classify_refactor(self) -> None:
        self.assertEqual(classify_task("refactor this repository"), TaskClass.REFACTORING)

    def test_format_plan_mentions_controls(self) -> None:
        plan = plan_task("summarize this")
        text = format_plan(plan)
        self.assertIn("[ENTER] execute", text)

    def test_help_flag(self) -> None:
        parser = build_parser()
        with self.assertRaises(SystemExit) as raised:
            parser.parse_args(["--help"])
        self.assertEqual(raised.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
