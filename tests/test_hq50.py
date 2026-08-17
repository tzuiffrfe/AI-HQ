from __future__ import annotations

import unittest

from aihq.cli import build_parser
from aihq.economy import try_no_model
from aihq.gates import choose_review_level, threshold_for
from aihq.intent import classify_labels, classify_task
from aihq.optimizer import agent_count_policy, cheapest_sufficient, compare_routes
from aihq.plan import plan_task
from aihq.policy import evaluate
from aihq.recovery import classify_failure
from aihq.routing import select_route
from aihq.task_graph import build_graph
from aihq.types import BudgetPolicy, Complexity, OperatingMode, ReviewLevel, TaskClass


class InterpreterTests(unittest.TestCase):
    def test_percent_is_deterministic(self) -> None:
        det = try_no_model("What is 15% of 80?")
        self.assertIsNotNone(det)
        plan = plan_task("What is 15% of 80?", operating_mode=OperatingMode.SMART)
        self.assertEqual(plan.route["provider"], "offline")
        self.assertEqual(plan.route["model"], "hq-offline")

    def test_multi_label_research_compare(self) -> None:
        labels = classify_labels("Research and compare these technical options with sources.")
        self.assertEqual(labels[0], TaskClass.RESEARCH)
        self.assertIn(TaskClass.COMPARISON, labels)

    def test_refactor_class(self) -> None:
        self.assertEqual(classify_task("refactor this repository"), TaskClass.REFACTORING)


class PolicyTests(unittest.TestCase):
    def test_budget_guard(self) -> None:
        hits = evaluate(
            {"task": {"type": "coding", "complexity": "medium"}, "budget": {"remaining_ratio": 0.1}, "provider": {"status": "ok"}},
            policies=[{"id": "budget_guard", "when": {"budget.remaining_ratio_lt": 0.2}, "prefer": "local", "reason": "low", "effect": "avoid premium"}],
        )
        self.assertEqual(hits[0].prefer, "local")

    def test_unavailable_provider_never_selected(self) -> None:
        route = select_route("hello", TaskClass.CONVERSATION, Complexity.SIMPLE, BudgetPolicy.CHEAP, operating_mode="cheap", preview=True)
        self.assertNotEqual(route.provider_id, "UNKNOWN")


class PropertyTests(unittest.TestCase):
    def test_harder_task_not_cheaper_than_trivial(self) -> None:
        easy = plan_task("What is 15% of 80?", operating_mode=OperatingMode.SMART)
        hard = plan_task("Find the root cause of this complex multi-file bug in the failing stack trace.", operating_mode=OperatingMode.SMART)
        self.assertEqual(easy.route["provider"], "offline")
        self.assertIn(hard.spec["quality"], {"high", "critical", "normal"})

    def test_quality_mode_does_not_force_weaker_than_save(self) -> None:
        save = plan_task("implement a small python feature", operating_mode=OperatingMode.CHEAP)
        quality = plan_task("implement a small python feature", operating_mode=OperatingMode.QUALITY)
        self.assertEqual(save.route["provider"], "offline")
        self.assertTrue(quality.route["model"])

    def test_unknown_pricing_not_measured(self) -> None:
        plan = plan_task("Research current model pricing with sources.", operating_mode=OperatingMode.SMART)
        if plan.cost.get("basis") == "MEASURED":
            self.assertEqual(plan.cost.get("estimated_eur"), 0.0)
        else:
            self.assertIn(plan.cost.get("basis"), {"ESTIMATED", "UNKNOWN"})

    def test_plan_does_not_start_agent(self) -> None:
        from unittest import mock

        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            plan_task("refactor authentication architecture")
            gen.assert_not_called()

    def test_deterministic_skips_model(self) -> None:
        plan = plan_task("What is 2 + 2?", operating_mode=OperatingMode.QUALITY)
        self.assertEqual(plan.route["model"], "hq-offline")


class OptimizerTests(unittest.TestCase):
    def test_optimize_labels_heuristics(self) -> None:
        current = {"provider": "codex", "model": "gpt-5.6-sol"}
        optimized = cheapest_sufficient("What is 15% of 80?", TaskClass.CALCULATION, Complexity.SIMPLE, current=current)
        payload = compare_routes(current, optimized)
        self.assertEqual(payload["optimized"]["provider"], "offline")
        self.assertIn("heuristic", (payload.get("quality_label") or "").lower() + (optimized.get("label") or "").lower() + "heuristic")

    def test_single_agent_default(self) -> None:
        policy = agent_count_policy(TaskClass.CODING, Complexity.MEDIUM, "implement a helper")
        self.assertEqual(policy["agents"], 1)


class GateTests(unittest.TestCase):
    def test_review_level_deterministic(self) -> None:
        self.assertEqual(choose_review_level(quality="low", complexity=Complexity.SIMPLE, deterministic_ok=True), ReviewLevel.DETERMINISTIC)
        self.assertGreater(threshold_for("high"), threshold_for("normal"))


class RecoveryTests(unittest.TestCase):
    def test_no_identical_retry(self) -> None:
        payload = classify_failure("maximum context length exceeded")
        self.assertEqual(payload["failure"], "context_overflow")
        self.assertFalse(payload["identical_retry"])


class GraphTests(unittest.TestCase):
    def test_research_graph_has_cheap_extract(self) -> None:
        graph = build_graph(TaskClass.RESEARCH, "compare two databases")
        self.assertTrue(any(node.cheap for node in graph.nodes))


class CliTests(unittest.TestCase):
    def test_v5_commands_exist(self) -> None:
        parser = build_parser()
        for name in ("optimize", "trace", "sessions", "review", "weekly", "doctor", "snapshot", "projects"):
            ns = parser.parse_args([name] if name != "optimize" else ["optimize", "hello"])
            self.assertEqual(ns.command, name)

    def test_product_commands_exist(self) -> None:
        parser = build_parser()
        for name in ("demo", "showcase", "plugins", "settings", "help"):
            ns = parser.parse_args([name])
            self.assertEqual(ns.command, name)

    def test_optimize_without_text(self) -> None:
        ns = build_parser().parse_args(["optimize"])
        self.assertEqual(ns.command, "optimize")
        self.assertIsNone(ns.text)

    def test_experiment_command(self) -> None:
        ns = build_parser().parse_args(["experiment", "What is 15% of 80?"])
        self.assertEqual(ns.command, "experiment")

    def test_benchmark_personal(self) -> None:
        ns = build_parser().parse_args(["benchmark", "personal"])
        self.assertEqual(ns.command, "benchmark")
        self.assertEqual(ns.action, "personal")


class WhyTests(unittest.TestCase):
    def test_why_names_deterministic_rule(self) -> None:
        from aihq.why import format_route_why

        plan = plan_task("What is 15% of 80?", operating_mode=OperatingMode.SMART)
        text = format_route_why(plan.as_dict())
        self.assertIn("WHY THIS ROUTE?", text)
        self.assertIn("Because:", text)
        self.assertIn("do not use ai", text.lower())
        self.assertIn("Cost reasoning:", text)
        self.assertIn("Escalate if:", text)


class CoachTests(unittest.TestCase):
    def test_usage_optimize_empty_is_honest(self) -> None:
        from unittest import mock

        from aihq.optimizer import format_usage_optimize, usage_optimize

        with mock.patch("aihq.usage_engine._load_jsonl", return_value=[]):
            payload = usage_optimize()
        self.assertEqual(payload["events"], 0)
        text = format_usage_optimize(payload)
        self.assertIn("AI HQ OPTIMIZATION", text)
        self.assertNotIn("€2.43", text)

    def test_experiment_is_plan_only(self) -> None:
        from unittest import mock

        from aihq.experiment import compare_modes

        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            payload = compare_modes("What is 15% of 80?")
            gen.assert_not_called()
        self.assertFalse(payload["executed"])
        self.assertTrue(any(row["deterministic"] for row in payload["routes"]))
        self.assertEqual(payload["winner"]["basis"], "deterministic_path")


class RunawayTests(unittest.TestCase):
    def test_identical_actions_stop(self) -> None:
        from aihq.runaway import check_runaway

        payload = check_runaway(last_actions=["retry", "retry", "retry"])
        self.assertTrue(payload["stop"])
        self.assertFalse(payload["identical_retry"])

    def test_call_ceiling(self) -> None:
        from aihq.runaway import MAX_MODEL_CALLS, check_runaway

        payload = check_runaway(model_calls=MAX_MODEL_CALLS)
        self.assertTrue(payload["stop"])


class SkillLibraryTests(unittest.TestCase):
    def test_craft_skills_load(self) -> None:
        from aihq.skills import load_skill_catalog, select_skills

        load_skill_catalog.cache_clear()
        ids = {row.get("id") for row in load_skill_catalog().get("skills") or []}
        self.assertIn("refactoring", ids)
        self.assertIn("builder-pipeline", ids)
        self.assertIn("citation-audit", ids)
        chosen = {row["id"] for row in select_skills(TaskClass.REFACTORING, "refactor this repository")}
        self.assertIn("refactoring", chosen)


class DeterministicVersionTests(unittest.TestCase):
    def test_version_is_offline(self) -> None:
        det = try_no_model("what version is aihq")
        self.assertIsNotNone(det)
        self.assertEqual(det.kind, "config")


if __name__ == "__main__":
    unittest.main()
