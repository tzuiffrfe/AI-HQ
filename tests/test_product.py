from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aihq.cli import build_parser
from aihq.economy import try_no_model
from aihq.plan import format_plan, plan_task
from aihq.plugins import discover_plugins, enable_plugin, format_plugins, load_plugin
from aihq.product import format_error, format_help, format_onboarding, format_settings, format_workspace
from aihq.showcase import format_demo, format_showcase, showcase_steps
from aihq.skills import load_skill_catalog, skill_chain
from aihq.terminal import render_dashboard
from aihq.theme import IDENTITY, PIPELINE
from aihq.tui import Session, handle_command
from aihq.types import OperatingMode, TaskClass
from aihq.why import format_route_why


class IdentityTests(unittest.TestCase):
    def test_home_still_names_the_product(self) -> None:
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
        self.assertIn(IDENTITY, text)
        self.assertIn("CURRENT TASK", text)
        self.assertIn("Ask HQ", text)
        self.assertIn(PIPELINE, text)
        self.assertIn("READY", text)

    def test_help_topics(self) -> None:
        self.assertIn("WHAT IS AI HQ?", format_help("what"))
        self.assertIn("MEASURED", format_help("cost"))
        self.assertIn("HELP", format_help())
        self.assertIn("Unknown topic", format_help("nope-not-a-topic"))

    def test_onboarding_does_not_require_cloud(self) -> None:
        text = format_onboarding()
        self.assertIn("WELCOME TO", text)
        self.assertIn("optional", text.lower())
        self.assertIn("Telemetry stays off", text)

    def test_error_is_actionable(self) -> None:
        text = format_error(title="PROVIDER ERROR", message="OpenAI configuration is incomplete.", fix="python -m aihq connect openai")
        self.assertIn("PROVIDER ERROR", text)
        self.assertIn("No request was sent.", text)
        self.assertIn("aihq connect openai", text)


class ShowcaseTests(unittest.TestCase):
    def test_showcase_is_offline(self) -> None:
        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            text = format_showcase(include_home=False)
            gen.assert_not_called()
        self.assertIn("SHOWCASE", text)
        self.assertIn("no API keys", text)
        self.assertIn("WHY THIS ROUTE?", text)
        self.assertIn("15% of 80", text)

    def test_demo_is_offline(self) -> None:
        with mock.patch("aihq.providers.ProviderHub.generate_with_fallback") as gen:
            text = format_demo()
            gen.assert_not_called()
        self.assertIn("DEMO", text)
        self.assertIn("15% of 80", text)

    def test_showcase_steps_are_real_plans(self) -> None:
        steps = showcase_steps()
        self.assertEqual(steps[0]["plan"].route["model"], "hq-offline")
        self.assertTrue(any(step["id"] == "coding" for step in steps))


class PluginTests(unittest.TestCase):
    def setUp(self) -> None:
        from aihq.plugins import disable_plugin

        disable_plugin("git-tools")

    def test_discover_does_not_import_python(self) -> None:
        with mock.patch("importlib.util.spec_from_file_location") as loader:
            rows = discover_plugins()
            loader.assert_not_called()
        ids = {row.id for row in rows}
        self.assertIn("git-tools", ids)
        self.assertIn("ollama-status", ids)
        text = format_plugins(rows)
        self.assertIn("PLUGINS", text)
        self.assertIn("Git tools", text)

    def test_load_requires_enable(self) -> None:
        payload = load_plugin("git-tools")
        self.assertFalse(payload.get("ok"))
        self.assertIn("not enabled", str(payload.get("error")))

    def test_enable_and_load_git(self) -> None:
        enable_plugin("git-tools")
        payload = load_plugin("git-tools")
        self.assertTrue(payload.get("ok"))
        tool = payload["object"]
        self.assertTrue(tool.can_handle("git status"))
        text = tool.run("git status")
        self.assertIn("GIT", text)
        self.assertIn("never commits", text.lower())


class SkillTests(unittest.TestCase):
    def test_product_skills_load(self) -> None:
        load_skill_catalog.cache_clear()
        ids = {row.get("id") for row in load_skill_catalog().get("skills") or []}
        self.assertIn("stop-when-done", ids)
        self.assertIn("teach-by-building", ids)
        self.assertIn("dependency-review", ids)

    def test_chain_for_refactor(self) -> None:
        chain = skill_chain(TaskClass.REFACTORING, ["git", "refactoring", "testing", "code-review", "coding"])
        self.assertEqual(chain[0], "git")
        self.assertIn("refactoring", chain)

    def test_skill_builder_writes_yaml(self) -> None:
        from aihq import skill_builder

        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        folder = Path(tmp.name)
        try:
            with mock.patch.object(skill_builder, "SKILLS_DIR", folder):
                payload = skill_builder.create_skill(name="Review Diffs", goal="Review the changed path", trigger="coding")
            path = Path(payload["path"])
            self.assertTrue(path.exists())
            self.assertIn("review-diffs", path.read_text(encoding="utf-8"))
        finally:
            tmp.cleanup()


class PlanSurfaceTests(unittest.TestCase):
    def test_calculator_is_tool_route(self) -> None:
        plan = plan_task("What is 15% of 80?", operating_mode=OperatingMode.SMART)
        text = format_plan(plan)
        self.assertIn("TASK PLAN", text)
        self.assertIn("TOOL ROUTE", text)
        self.assertIn("[ENTER] execute", text)
        why = format_route_why(plan.as_dict())
        self.assertIn("Why not stronger?", why)
        self.assertIn("Why not cheaper?", why)

    def test_git_is_deterministic(self) -> None:
        det = try_no_model("git status")
        self.assertIsNotNone(det)
        plan = plan_task("git status", operating_mode=OperatingMode.SMART)
        self.assertEqual(plan.route["provider"], "offline")

    def test_workspace_mentions_model(self) -> None:
        plan = plan_task("What is 2 + 2?", operating_mode=OperatingMode.SMART)
        text = format_workspace(plan.as_dict(), stage="done")
        self.assertIn("TASK", text)
        self.assertIn("hq-offline", text)


class TuiProductTests(unittest.TestCase):
    def test_plugins_command(self) -> None:
        text, cont = handle_command(Session(), "plugins")
        self.assertTrue(cont)
        self.assertIn("PLUGINS", text)

    def test_help_routing(self) -> None:
        text, cont = handle_command(Session(), "help routing")
        self.assertTrue(cont)
        self.assertIn("HOW DOES ROUTING WORK?", text)

    def test_settings(self) -> None:
        text = format_settings()
        self.assertIn("SETTINGS", text)
        self.assertIn("TELEMETRY", text)
        self.assertIn("OFF", text)


class ParserProductTests(unittest.TestCase):
    def test_skills_create_parser(self) -> None:
        ns = build_parser().parse_args(["skills", "create", "review-diffs", "--goal", "Review the changed path"])
        self.assertEqual(ns.command, "skills")
        self.assertEqual(ns.action, "create")
        self.assertEqual(ns.name, "review-diffs")

    def test_plugins_parser(self) -> None:
        ns = build_parser().parse_args(["plugins", "enable", "git-tools"])
        self.assertEqual(ns.command, "plugins")
        self.assertEqual(ns.action, "enable")


if __name__ == "__main__":
    unittest.main()
