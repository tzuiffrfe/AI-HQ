from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aihq.cli import build_parser
from aihq.plan import plan_task
from aihq.recovery import classify_failure, format_recovery
from aihq.theme import IDENTITY
from aihq.types import OperatingMode
from aihq.tui import Session, handle_command


class Parser51Tests(unittest.TestCase):
    def test_new_commands_exist(self) -> None:
        parser = build_parser()
        for name in ("audit", "score", "features", "privacy", "report", "profile"):
            ns = parser.parse_args([name])
            self.assertEqual(ns.command, name)
        ns = parser.parse_args(["optimize", "--all"])
        self.assertEqual(ns.command, "optimize")

    def test_optimize_all_flag(self) -> None:
        ns = build_parser().parse_args(["optimize", "--all"])
        self.assertTrue(ns.all)

    def test_benchmark_routing_and_after(self) -> None:
        parser = build_parser()
        ns = parser.parse_args(["benchmark", "routing"])
        self.assertEqual(ns.action, "routing")
        ns = parser.parse_args(["benchmark", "evidence", "--markdown"])
        self.assertEqual(ns.action, "evidence")
        self.assertTrue(ns.markdown)
        ns = parser.parse_args(["benchmark", "personal", "--after"])
        self.assertEqual(ns.action, "personal")
        self.assertTrue(ns.after)

    def test_skills_search_recommend(self) -> None:
        parser = build_parser()
        ns = parser.parse_args(["skills", "search", "refactor"])
        self.assertEqual(ns.action, "search")
        ns = parser.parse_args(["skills", "recommend", "refactor a React app"])
        self.assertEqual(ns.action, "recommend")

    def test_plugins_create(self) -> None:
        ns = build_parser().parse_args(["plugins", "create", "echo_lab"])
        self.assertEqual(ns.action, "create")
        self.assertEqual(ns.name, "echo_lab")

    def test_demo_project(self) -> None:
        ns = build_parser().parse_args(["demo", "project"])
        self.assertEqual(ns.mode, "project")

    def test_showcase_markdown(self) -> None:
        ns = build_parser().parse_args(["showcase", "--markdown"])
        self.assertTrue(ns.markdown)

    def test_report_flags(self) -> None:
        ns = build_parser().parse_args(["report", "--json"])
        self.assertTrue(ns.json)

    def test_projects_inspect(self) -> None:
        ns = build_parser().parse_args(["projects", "inspect"])
        self.assertEqual(ns.action, "inspect")


class AuditScoreTests(unittest.TestCase):
    def test_audit_empty_is_honest(self) -> None:
        from aihq.audit import collect_findings, format_audit

        with mock.patch("aihq.usage_engine._load_jsonl", return_value=[]):
            payload = collect_findings()
        self.assertEqual(payload["events"], 0)
        text = format_audit(payload)
        self.assertIn("YOUR AI WORKFLOW", text)
        self.assertIn("TOP 5 IMPROVEMENTS", text)
        self.assertNotIn("€2.43", text)

    def test_score_missing_is_dash_not_zero(self) -> None:
        from aihq.scorecard import format_score, personal_score

        with mock.patch("aihq.usage_engine._load_jsonl", return_value=[]):
            payload = personal_score()
        self.assertIsNone(payload["efficiency"])
        self.assertIsNone(payload["waste_pct"])
        text = format_score(payload)
        self.assertIn("AI HQ PERFORMANCE", text)
        self.assertIn("—", text)
        self.assertNotRegex(text, r"Efficiency\s+0\b")

    def test_before_after_unknown_without_snapshots(self) -> None:
        from aihq.scorecard import compare_snapshots, format_before_after

        cmp = compare_snapshots(None, None)
        self.assertEqual(cmp["change_basis"], "UNKNOWN")
        text = format_before_after(cmp)
        self.assertIn("AI WORKFLOW AUDIT", text)
        self.assertIn("UNKNOWN", text)


class RoutingBenchTests(unittest.TestCase):
    def test_routing_bench_offline_and_honest(self) -> None:
        from aihq.routing_bench import format_routing_bench, run_routing_bench

        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            payload = run_routing_bench()
            gen.assert_not_called()
        self.assertGreaterEqual(payload["task_count"], 6)
        self.assertEqual(payload["basis"], "MEASURED")
        self.assertFalse(payload["executed"])
        calc = next(row for row in payload["tasks"] if row["id"] == "calc")
        self.assertTrue(calc["ok"])
        self.assertEqual(calc["ai_usage"], "none")
        text = format_routing_bench(payload)
        self.assertIn("ROUTING BENCH", text)
        self.assertIn("Not a universal LLM", text)

    def test_suite_file_exists(self) -> None:
        from aihq.routing_bench import SUITE_PATH, load_suite

        self.assertTrue(SUITE_PATH.exists())
        suite = load_suite()
        self.assertIn("AI HQ Routing Bench", suite.get("name") or "")


class Showcase51Tests(unittest.TestCase):
    def test_six_scenes_offline(self) -> None:
        from aihq.showcase import format_showcase, showcase_steps, showcase_summary

        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            text = format_showcase(include_home=False)
            gen.assert_not_called()
        self.assertIn("Scene 1", text)
        self.assertIn("AI usage: NONE", text)
        self.assertIn("TOOL → SKILL → CONTEXT → MODEL → VERIFY", text)
        self.assertIn("[S] save report", text)
        self.assertIn(IDENTITY, text)
        steps = showcase_steps()
        self.assertGreaterEqual(len(steps), 5)
        summary = showcase_summary()
        self.assertEqual(summary["tasks"], 6)

    def test_markdown_export_sanitizes(self) -> None:
        from aihq.report import format_report_markdown, format_showcase_markdown, sanitize

        md = format_showcase_markdown()
        self.assertIn("```text", md)
        self.assertIn("DON'T USE AI WHEN IT DOESN'T", md)
        public = format_report_markdown()
        self.assertIn("Omitted", public)
        self.assertNotIn("OPENAI_API_KEY=", public)
        dirty = "key=sk-abcdefghijklmnopqrstuvwxyz HOME=" + str(Path.home())
        self.assertIn("[REDACTED]", sanitize(dirty) + sanitize("api_key: secretvalue123"))


class PrivacyPluginSkillTests(unittest.TestCase):
    def test_privacy_telemetry_off(self) -> None:
        from aihq.privacy import format_privacy, privacy_payload

        payload = privacy_payload()
        self.assertEqual(payload["telemetry_default"], "OFF")
        text = format_privacy(payload)
        self.assertIn("PRIVACY", text)
        self.assertIn("Plugin permissions", text)
        self.assertIn("OFF", text)

    def test_plugin_permissions_transparent(self) -> None:
        from aihq.plugins import format_plugin

        text = format_plugin("git-tools")
        self.assertIn("PERMISSIONS", text)
        self.assertIn("Filesystem:", text)
        self.assertIn("Network:", text)
        self.assertIn("NONE", text)

    def test_plugin_create_not_enabled(self) -> None:
        from aihq.plugins import create_plugin, format_created_plugin

        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        folder = Path(tmp.name)
        try:
            payload = create_plugin("echo lab", destination=folder)
            self.assertTrue(payload.get("ok"))
            self.assertFalse(payload.get("enabled"))
            root = Path(payload["path"])
            self.assertTrue((root / "plugin.yaml").exists())
            self.assertTrue((root / "tool.py").exists())
            self.assertTrue((root / "README.md").exists())
            yaml = (root / "plugin.yaml").read_text(encoding="utf-8")
            self.assertIn("network: false", yaml)
            self.assertIn("not enabled", format_created_plugin(payload).lower())
        finally:
            tmp.cleanup()

    def test_skill_search_and_recommend(self) -> None:
        from aihq.skills import format_skill_recommend, format_skill_search, recommend_skills, search_skills

        hits = search_skills("refactor")
        self.assertTrue(any(str(row.get("id")) == "refactoring" for row in hits))
        recs = recommend_skills("refactor a React app")
        ids = [str(row.get("id")) for row in recs]
        self.assertTrue(ids)
        text = format_skill_recommend("refactor a React app")
        self.assertIn("why:", text)
        self.assertIn("SKILL SEARCH", format_skill_search("testing"))

    def test_skill_stats_omit_zeros(self) -> None:
        from aihq.skills import format_skill_stats, skill_stats

        with mock.patch("aihq.usage_engine._load_jsonl", return_value=[]):
            payload = skill_stats()
        self.assertEqual(payload["skills"], [])
        text = format_skill_stats(payload)
        self.assertNotIn("0%", text)


class PromptRetryProjectTests(unittest.TestCase):
    def test_prompt_opt_unknown_tokens(self) -> None:
        from aihq.prompt_opt import format_prompt_opt, optimize_prompt

        payload = optimize_prompt("Please please do the thing.\nPlease please do the thing.\nKeep the tests.")
        self.assertIsNone(payload["token_savings"])
        self.assertEqual(payload["token_savings_basis"], "UNKNOWN")
        self.assertIn("UNKNOWN", format_prompt_opt(payload))

    def test_context_efficiency_unknown_without_trace(self) -> None:
        from aihq.prompt_opt import context_efficiency, format_context_efficiency

        plan = plan_task("refactor this function", operating_mode=OperatingMode.SMART)
        payload = context_efficiency(plan.as_dict())
        self.assertIn(payload["basis"], {"HEURISTIC", "UNKNOWN"})
        text = format_context_efficiency(payload)
        self.assertIn("CONTEXT EFFICIENCY", text)
        if payload.get("sent") is None:
            self.assertIn("UNKNOWN", text)

    def test_retry_intelligence_no_identical(self) -> None:
        payload = classify_failure("maximum context length exceeded")
        self.assertEqual(payload["failure"], "context_overflow")
        self.assertFalse(payload["identical_retry"])
        text = format_recovery(payload)
        self.assertIn("FAILURE", text)
        self.assertIn("compress context", text.lower())

    def test_project_profile_and_doctor(self) -> None:
        from aihq.project_intel import format_inspect, format_project_doctor, inspect_project, project_doctor

        profile = inspect_project()
        self.assertIn("language", profile)
        text = format_inspect(profile)
        self.assertIn("AI PROFILE", text)
        doc = project_doctor()
        self.assertIn("index_freshness", doc)
        self.assertIn("PROJECT HEALTH", format_project_doctor(doc))

    def test_why_not_premium_and_compare_routes(self) -> None:
        from aihq.experiment import compare_modes, format_experiment
        from aihq.why import format_why_not_premium

        plan = plan_task("What is 15% of 80?", operating_mode=OperatingMode.SMART)
        text = format_why_not_premium(plan.as_dict())
        self.assertIn("WHY NOT PREMIUM?", text)
        self.assertIn("Selected:", text)
        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            payload = compare_modes("What is 15% of 80?")
            gen.assert_not_called()
        modes = {row["mode"] for row in payload["routes"]}
        self.assertEqual(modes, {"local", "cheap", "balanced", "premium"})
        self.assertIsNone(payload["routes"][0]["quality_number"])
        self.assertIn("COMPARE ROUTES", format_experiment(payload))

    def test_demo_project_offline(self) -> None:
        from aihq.demo_project import format_demo_project

        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            text = format_demo_project()
            gen.assert_not_called()
        self.assertIn("EXAMPLE PROJECT MODE", text)
        self.assertIn("DEMO DATA", text)

    def test_features_and_privacy_tui(self) -> None:
        text, cont = handle_command(Session(), "features")
        self.assertTrue(cont)
        self.assertIn("WHAT CAN AI HQ DO?", text)
        text, cont = handle_command(Session(), "privacy")
        self.assertTrue(cont)
        self.assertIn("PRIVACY", text)
        text, cont = handle_command(Session(), "audit")
        self.assertTrue(cont)
        self.assertIn("YOUR AI WORKFLOW", text)

    def test_cost_trace_empty(self) -> None:
        from aihq.observe import format_cost_trace

        text = format_cost_trace({})
        self.assertIn("WHY WAS THIS MORE EXPENSIVE?", text)

    def test_agent_report_no_invented_cost(self) -> None:
        from aihq.observe import format_agent_report

        text = format_agent_report({"model_calls": 2, "tools_used": ["git"], "cost_basis": "UNKNOWN"})
        self.assertIn("AGENT REPORT", text)
        self.assertIn("UNKNOWN", text)
        self.assertNotIn("€", text)


class OptimizeAllTests(unittest.TestCase):
    def test_optimize_all_not_destructive(self) -> None:
        from aihq.audit import format_optimize_all, optimize_all, preview_apply

        payload = optimize_all()
        self.assertFalse(payload.get("destructive"))
        text = format_optimize_all(payload)
        self.assertIn("QUICK WINS", text)
        self.assertIn("MEDIUM IMPROVEMENTS", text)
        self.assertIn("OPTIONAL EXPERIMENTS", text)
        preview = preview_apply()
        self.assertIn("PREVIEW", preview)


class MarkdownSanitizeTests(unittest.TestCase):
    def test_report_json_roundtrip(self) -> None:
        from aihq.report import format_report_json, public_report

        payload = public_report()
        self.assertEqual(payload["telemetry"], "OFF")
        self.assertIn("API keys", payload["omitted"])
        raw = format_report_json(payload)
        json.loads(raw.replace("<repo>", "/repo").replace("<home>", "/home"))


if __name__ == "__main__":
    unittest.main()
