from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from aihq.cli import build_parser
from aihq.evidence_bench import (
    format_evidence_cli,
    format_evidence_markdown,
    naive_plan,
    public_results,
    run_evidence_bench,
)
from aihq.report import sanitize
from aihq.showcase import format_demo, format_showcase
from aihq.why import format_spend_comparison, format_why_ai, format_why_this_model


class EvidenceBenchTests(unittest.TestCase):
    def test_parser_evidence_and_markdown(self) -> None:
        parser = build_parser()
        ns = parser.parse_args(["benchmark", "evidence"])
        self.assertEqual(ns.action, "evidence")
        ns = parser.parse_args(["benchmark", "routing", "--markdown"])
        self.assertTrue(ns.markdown)
        ns = parser.parse_args(["profile"])
        self.assertEqual(ns.command, "profile")

    def test_offline_and_no_provider_calls(self) -> None:
        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            payload = run_evidence_bench(generated_at="2026-08-17T00:00:00+00:00")
            gen.assert_not_called()
        self.assertGreaterEqual(payload["metrics"]["task_count"], 14)
        self.assertEqual(payload["metrics"]["basis"], "MEASURED")
        self.assertFalse(payload["metrics"]["executed"])
        self.assertEqual(payload["metrics"]["cost"], "UNKNOWN")
        self.assertEqual(payload["metrics"]["retry_rate"], "UNMEASURED")
        self.assertIn("unavailable", payload["metrics"]["monetary_ab"].lower())

    def test_naive_sends_calculator_to_ai_hq_does_not(self) -> None:
        payload = run_evidence_bench(generated_at="2026-08-17T00:00:00+00:00")
        percent = next(row for row in payload["tasks"] if row["id"] == "percent")
        self.assertTrue(percent["naive"]["ai_required"])
        self.assertEqual(percent["aihq"]["ai_usage"], "none")
        self.assertTrue(percent["ok"])
        self.assertGreater(payload["metrics"]["deterministic_sent_to_ai_naive"], payload["metrics"]["deterministic_sent_to_ai_hq"])
        self.assertGreater(payload["metrics"]["ai_calls_naive"], payload["metrics"]["ai_calls_hq"])

    def test_no_fake_savings_or_secrets(self) -> None:
        payload = run_evidence_bench(generated_at="2026-08-17T00:00:00+00:00")
        md = format_evidence_markdown(payload)
        blob = json.dumps(public_results(payload))
        home = str(Path.home())
        for text in (md, blob, format_evidence_cli(payload)):
            self.assertNotIn(home, text)
            self.assertNotRegex(text, r"(?i)sk-[A-Za-z0-9]{8,}")
            self.assertNotIn("saved €", text.lower())
            self.assertNotIn("C:\\Users\\", text)
        self.assertIn("must NOT be made", md)
        self.assertIn("UNKNOWN", md)
        self.assertIn("UNMEASURED", md)
        self.assertIn("NAIVE BASELINE", md)
        self.assertIn("WITHOUT AI HQ", md)
        self.assertIn("does **not** claim", md)

    def test_json_and_markdown_agree(self) -> None:
        payload = run_evidence_bench(generated_at="2026-08-17T00:00:00+00:00")
        md = format_evidence_markdown(payload)
        metrics = payload["metrics"]
        routing = payload["routing_bench"]
        self.assertIn(f"{metrics['passed']}/{metrics['task_count']}", md)
        self.assertIn(f"{routing['passed']}/{routing['task_count']}", md)
        self.assertEqual(metrics["cost"], "UNKNOWN")
        public = public_results(payload)
        self.assertEqual(public["metrics"]["passed"], metrics["passed"])
        self.assertEqual(public["metrics"]["ai_calls_naive"], metrics["ai_calls_naive"])
        self.assertEqual(public["metrics"]["ai_calls_hq"], metrics["ai_calls_hq"])

    def test_deterministic_for_frozen_timestamp(self) -> None:
        a = run_evidence_bench(generated_at="2026-08-17T00:00:00+00:00")
        b = run_evidence_bench(generated_at="2026-08-17T00:00:00+00:00")
        self.assertEqual(a["metrics"], b["metrics"])
        self.assertEqual(
            [(row["id"], row["ok"], row["aihq"]["ai_usage"], row["naive"]["ai_usage"]) for row in a["tasks"]],
            [(row["id"], row["ok"], row["aihq"]["ai_usage"], row["naive"]["ai_usage"]) for row in b["tasks"]],
        )

    def test_sanitize_strips_home(self) -> None:
        home = str(Path.home())
        text = sanitize(f"path {home}/secret and sk-abcdefghijklmnop")
        self.assertNotIn(home, text)
        self.assertIn("[REDACTED]", text)

    def test_naive_plan_has_no_skills_or_verification(self) -> None:
        row = naive_plan("What is 15% of 80?")
        self.assertTrue(row["ai_required"])
        self.assertEqual(row["skills"], [])
        self.assertIsNone(row["verification"])
        self.assertIsNone(row["tool"])


class HonestySurfaceTests(unittest.TestCase):
    def test_why_ai_for_calculator(self) -> None:
        from aihq.plan import plan_task
        from aihq.types import OperatingMode

        plan = plan_task("What is 15% of 80?", operating_mode=OperatingMode.SMART)
        text = format_why_ai(plan.as_dict())
        self.assertIn("WHY AI?", text)
        self.assertIn("It wasn't needed.", text)
        self.assertIn("NONE", text)
        self.assertIn("saved an AI call", text)
        model = format_why_this_model(plan.as_dict())
        self.assertIn("WHY THIS MODEL?", model)
        spend = format_spend_comparison("What is 15% of 80?")
        self.assertIn("WHAT WOULD YOU HAVE SPENT?", spend)
        self.assertIn("UNKNOWN", spend)

    def test_why_ai_for_coding(self) -> None:
        from aihq.plan import plan_task
        from aihq.types import OperatingMode

        plan = plan_task("refactor this function", operating_mode=OperatingMode.SMART)
        text = format_why_ai(plan.as_dict())
        self.assertIn("Needed because:", text)
        self.assertNotIn("It wasn't needed.", text)

    def test_demo_has_six_scenes(self) -> None:
        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            text = format_demo()
            gen.assert_not_called()
        self.assertIn("EASY TASK", text)
        self.assertIn("GIT TASK", text)
        self.assertIn("NORMAL CODING", text)
        self.assertIn("HARD TASK", text)
        self.assertIn("OPTIMIZATION", text)
        self.assertIn("TOOL", text)
        self.assertIn("AI HQ saved an AI call", text)

    def test_showcase_optimize_does_not_fake_distinct_costs(self) -> None:
        text = format_showcase(include_home=False)
        if "No cheaper distinct model exists" in text:
            self.assertIn("not a fake price", text.lower())
        self.assertIn("CURRENT ROUTE", text)
        self.assertIn("BETTER ROUTE", text)
        self.assertIn("OFFLINE DEMO", text)
        self.assertIn("NO API KEYS", text)

    def test_profile_unknown_without_logs(self) -> None:
        from aihq.scorecard import ai_profile, format_ai_profile

        with mock.patch("aihq.usage_engine._load_jsonl", return_value=[]):
            payload = ai_profile()
        self.assertEqual(payload["events"], 0)
        self.assertIsNone(payload["bands"]["coding"])
        text = format_ai_profile(payload)
        self.assertIn("YOUR AI WORKFLOW", text)
        self.assertIn("—", text)
        self.assertNotIn("HIGH", text)

    def test_onboarding_try_this(self) -> None:
        from aihq.product import format_onboarding

        text = format_onboarding()
        self.assertIn("TRY THIS", text)
        self.assertIn("[1]", text)
        self.assertIn("saves AI calls", text)


class RoutingMarkdownTests(unittest.TestCase):
    def test_routing_markdown(self) -> None:
        from aihq.routing_bench import format_routing_bench_markdown, run_routing_bench

        payload = run_routing_bench()
        md = format_routing_bench_markdown(payload)
        self.assertIn("AI HQ ROUTING BENCH", md)
        self.assertIn("not a universal llm leaderboard", md.lower())
        self.assertIn(f"{payload['passed']}/{payload['task_count']}", md)
