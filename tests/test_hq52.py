from __future__ import annotations

import json
import unittest
from unittest import mock

from aihq.cli import build_parser
from aihq.coach import (
    DEMO_AUDIT_ROWS,
    DEMO_CONTEXT,
    DEMO_MARK,
    DEMO_PROMPT,
    DEMO_RESPONSE,
    RECIPES,
    best_quality_for,
    cheapest_for,
    compare_routes,
    compile_workflow,
    format_demo_audit,
    format_demo_need,
    format_demo_prompt,
    format_missions,
    inspect_response,
    missions,
    need_ai,
    stack_advisor,
    workflow_coach,
)
from aihq.product import format_onboarding
from aihq.prompt_opt import optimize_context, optimize_prompt
from aihq.theme import IDENTITY
from aihq.tui import Session, handle_command


class Parser52Tests(unittest.TestCase):
    def test_coach_commands_exist(self) -> None:
        parser = build_parser()
        for name in ("need", "prompt", "context", "inspect", "coach", "stack", "recipes", "missions", "compile", "cheap", "best"):
            ns = parser.parse_args([name] if name not in {"cheap", "best", "need", "prompt", "inspect", "compile", "context"} else [name, "hello"])
            self.assertEqual(ns.command, name)
        ns = parser.parse_args(["demo", "prompt"])
        self.assertEqual(ns.mode, "prompt")
        ns = parser.parse_args(["demo", "need"])
        self.assertEqual(ns.mode, "need")
        ns = parser.parse_args(["demo", "audit"])
        self.assertEqual(ns.mode, "audit")


class PromptOptimizerTests(unittest.TestCase):
    def test_versions_and_honest_tokens(self) -> None:
        payload = optimize_prompt(DEMO_PROMPT)
        self.assertTrue(payload["improved"])
        self.assertTrue(payload["concise"])
        self.assertTrue(payload["coding_agent"])
        self.assertTrue(payload["reasoning"])
        self.assertIsNone(payload["token_savings"])
        self.assertEqual(payload["token_savings_basis"], "UNKNOWN")
        self.assertEqual(payload["char_basis"], "MEASURED")
        self.assertEqual(payload["token_est_basis"], "ESTIMATED")
        kinds = {row["kind"] for row in payload["analysis"]["issues"]}
        self.assertTrue({"ambiguity", "missing_constraints"} & kinds)
        self.assertTrue(payload["changes"])
        text = json.dumps(payload)
        self.assertNotIn("saved $", text.lower())

    def test_repetition_still_measured(self) -> None:
        payload = optimize_prompt("Please please do the thing.\nPlease please do the thing.\nKeep the tests.")
        self.assertGreaterEqual(payload["repetition_removed"], 1)
        self.assertIsNone(payload["token_savings"])


class ContextOptimizerTests(unittest.TestCase):
    def test_measured_chars_unknown_tokens(self) -> None:
        payload = optimize_context(DEMO_CONTEXT)
        self.assertEqual(payload["char_basis"], "MEASURED")
        self.assertEqual(payload["token_reduction_basis"], "UNKNOWN")
        self.assertIsNone(payload["token_reduction"])
        self.assertLess(payload["compressed_chars"], payload["original_chars"])
        self.assertTrue(payload["dropped"])
        self.assertIn("health endpoint", payload["compressed"])


class NeedAiTests(unittest.TestCase):
    def test_calculator_does_not_need_ai(self) -> None:
        payload = need_ai("What is 15% of 80?")
        self.assertFalse(payload["needed"])
        self.assertEqual(payload["where"], "local")
        self.assertEqual(payload["model"], "hq-offline")
        self.assertIn(payload["basis"], {"MEASURED", "HEURISTIC"})

    def test_coding_does_need_ai(self) -> None:
        payload = need_ai("refactor this function into smaller helpers")
        self.assertTrue(payload["needed"])
        self.assertEqual(payload["basis"], "HEURISTIC")


class RouteToolsTests(unittest.TestCase):
    def test_cheapest_and_best_are_honest(self) -> None:
        cheap = cheapest_for("What is 15% of 80?")
        self.assertEqual(cheap["model"], "hq-offline")
        self.assertIsNone(cheap["quality_score"])
        self.assertIsNone(cheap["savings_eur"])
        best = best_quality_for("What is 15% of 80?")
        self.assertEqual(best["model"], "hq-offline")
        self.assertIsNone(best["quality_score"])
        coding = cheapest_for("implement a small python helper")
        self.assertIn("model", coding)
        self.assertIsNone(coding.get("savings_eur"))

    def test_compare_has_tradeoffs_no_quality_score(self) -> None:
        payload = compare_routes("refactor this function")
        self.assertEqual(len(payload["routes"]), 4)
        self.assertEqual(len(payload["tradeoffs"]), 4)
        self.assertIsNone(payload["quality_scores"])
        modes = {row["mode"] for row in payload["routes"]}
        self.assertEqual(modes, {"local", "cheap", "balanced", "premium"})


class WasteCoachStackTests(unittest.TestCase):
    def test_coach_empty_is_unknown(self) -> None:
        with mock.patch("aihq.usage_engine._load_jsonl", return_value=[]):
            payload = workflow_coach()
        self.assertEqual(payload["events"], 0)
        self.assertEqual(payload["basis"], "UNKNOWN")
        self.assertEqual(payload["improvements"], [])

    def test_demo_audit_is_labeled(self) -> None:
        text = format_demo_audit()
        self.assertIn(DEMO_MARK, text)
        self.assertIn("YOUR AI WORKFLOW", text)
        self.assertNotIn("€2.43", text)

    def test_stack_unknown_subscription(self) -> None:
        payload = stack_advisor(rows=DEMO_AUDIT_ROWS)
        self.assertIsNone(payload["subscription_eur"])
        self.assertEqual(payload["subscription_basis"], "UNKNOWN")
        self.assertGreaterEqual(len(payload["providers"]), 2)
        self.assertTrue(payload["overlap"] or payload["substitutions"])

    def test_missions_have_no_xp(self) -> None:
        payload = missions(rows=DEMO_AUDIT_ROWS)
        self.assertIsNone(payload["xp"])
        self.assertIsNone(payload["streaks"])
        ids = {row["id"] for row in payload["missions"]}
        self.assertEqual(ids, {"save-usage", "improve-quality", "go-local", "improve-verification", "improve-prompts"})
        text = format_missions(payload)
        self.assertNotRegex(text, r"\bXP\b")
        self.assertNotRegex(text, r"streaks?:\s*\d")


class InspectorCompilerRecipeTests(unittest.TestCase):
    def test_inspector_flags_and_unknown_scores(self) -> None:
        payload = inspect_response(DEMO_RESPONSE, prompt="fix the auth bug and add a test")
        kinds = {row["kind"] for row in payload["flags"]}
        self.assertIn("hallucination_risk", kinds)
        self.assertIn("verbosity", kinds)
        self.assertIn("missing_requirements", kinds)
        self.assertIsNone(payload["quality_score"])
        self.assertIsNone(payload["hallucination_score"])
        self.assertIn("test", payload["improved"].lower())

    def test_compiler_has_five_stages(self) -> None:
        payload = compile_workflow("build a small python CLI")
        names = [row["stage"] for row in payload["stages"]]
        self.assertEqual(names, ["research", "planning", "implementation", "testing", "verification"])
        self.assertTrue(all(row["basis"] == "HEURISTIC" for row in payload["stages"]))

    def test_all_recipes_exist(self) -> None:
        from aihq.coach import format_recipes

        expected = {"coding", "research", "learning", "debugging", "hardware", "game-development", "writing"}
        self.assertEqual(set(RECIPES), expected)
        text = format_recipes("coding")
        self.assertIn("RECIPE", text)
        self.assertIn("HEURISTIC", text)


class DemoAndOnboardTests(unittest.TestCase):
    def test_demos_offline_and_labeled(self) -> None:
        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            need = format_demo_need()
            prompt = format_demo_prompt()
            audit = format_demo_audit()
            gen.assert_not_called()
        for text in (need, prompt, audit):
            self.assertIn(DEMO_MARK, text)
            self.assertIn(IDENTITY, text)
        self.assertIn("Needed:", need)
        self.assertIn("NO", need)
        self.assertIn("PROMPT OPTIMIZER", prompt)

    def test_first_run_offers_three_coach_tools(self) -> None:
        text = format_onboarding()
        self.assertIn("Do I need AI?", text)
        self.assertIn("Optimize a prompt", text)
        self.assertIn("Audit my workflow", text)
        self.assertIn("saves AI calls", text)
        self.assertIn("5.2", IDENTITY)

    def test_tui_coach_commands(self) -> None:
        text, cont = handle_command(Session(), "need")
        self.assertTrue(cont)
        self.assertIn("DO I NEED AI?", text)
        text, cont = handle_command(Session(), "prompt")
        self.assertIn("PROMPT OPTIMIZER", text)
        text, cont = handle_command(Session(), "audit")
        self.assertIn("AUDIT MY WORKFLOW", text)
        text, cont = handle_command(Session(), "recipes")
        self.assertIn("coding", text.lower())


class ProfileShareTests(unittest.TestCase):
    def test_profile_empty_stays_dash(self) -> None:
        from aihq.scorecard import ai_profile, format_ai_profile

        with mock.patch("aihq.usage_engine._load_jsonl", return_value=[]):
            payload = ai_profile()
        self.assertEqual(payload["events"], 0)
        text = format_ai_profile(payload)
        self.assertIn("—", text)
        self.assertNotRegex(text, r"Coding\s+0\b")

    def test_report_mentions_coach_demos(self) -> None:
        from aihq.report import format_report_markdown

        md = format_report_markdown()
        self.assertIn("demo need", md)
        self.assertIn("UNKNOWN", md)
        self.assertNotIn("OPENAI_API_KEY=", md)
