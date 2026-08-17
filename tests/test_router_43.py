from __future__ import annotations

import unittest

from unittest.mock import patch

from aihq.budgetctl import budget_pressure
from aihq.context import compact_tool_results, context_token_budget
from aihq.fallback import chain_for, classify_failure
from aihq.routing import select_route
from aihq.score import score_model
from aihq.types import BudgetPolicy, Complexity, OperatingMode, TaskClass


class FallbackTests(unittest.TestCase):
    def test_auth_is_not_generic(self) -> None:
        self.assertEqual(classify_failure("missing env key", 401), "auth")
        self.assertEqual(classify_failure("HTTP_429"), "rate")
        self.assertEqual(classify_failure("context length exceeded"), "context")
        self.assertEqual(classify_failure("timed out"), "timeout")

    def test_chain_does_not_loop(self) -> None:
        hops = chain_for("auth", "qwen", "offline")
        self.assertLessEqual(len(hops), 3)
        self.assertEqual(hops[0], "qwen")
        self.assertIn("offline", hops)


class ScoreTests(unittest.TestCase):
    def test_offline_beats_paid_on_simple_private(self) -> None:
        local = {"id": "hq-offline", "provider": "offline", "free": True, "quality_floor": 0.55, "latency_class": "FAST", "cost_input_per_m": 0, "capabilities": ["chat"], "tasks": ["conversation"]}
        paid = {"id": "gpt-5.6-terra", "provider": "codex", "free": False, "quality_floor": 0.85, "latency_class": "MEDIUM", "cost_input_per_m": 40, "capabilities": ["chat", "code"], "tasks": ["architecture"]}
        a = score_model(local, task=TaskClass.CONVERSATION, complexity=Complexity.SIMPLE, needed=["chat"], privacy=True, prefer_fast=True)
        b = score_model(paid, task=TaskClass.CONVERSATION, complexity=Complexity.SIMPLE, needed=["chat"], privacy=True, prefer_fast=True)
        self.assertGreater(a, b)


class ModeAliasTests(unittest.TestCase):
    def test_cheap_blocks_codex(self) -> None:
        route = select_route("Fix this code.", TaskClass.CODING, Complexity.MEDIUM, BudgetPolicy.CHEAP, operating_mode=OperatingMode.CHEAP.value)
        self.assertNotEqual(route.provider_id, "codex")
        self.assertTrue(route.explanation.get("selected"))

    def test_private_stays_local(self) -> None:
        route = select_route("This test fails after a null check.", TaskClass.DEBUGGING, Complexity.COMPLEX, BudgetPolicy.CHEAP, operating_mode=OperatingMode.PRIVATE.value)
        self.assertEqual(route.provider_id, "offline")

    def test_fast_selects_free(self) -> None:
        route = select_route("say hi", TaskClass.CASUAL, Complexity.SIMPLE, BudgetPolicy.CHEAP, operating_mode=OperatingMode.FAST.value)
        self.assertNotEqual(route.provider_id, "codex")

    def test_qwen_profile_without_live_model_does_not_crash(self) -> None:
        route = select_route("summarize this", TaskClass.SUMMARIZATION, Complexity.SIMPLE, BudgetPolicy.CHEAP, operating_mode=OperatingMode.SMART.value, profile="qwen_fast")
        self.assertTrue(route.model)


class ContextTierTests(unittest.TestCase):
    def test_simple_gets_smaller_budget(self) -> None:
        self.assertLess(context_token_budget(Complexity.SIMPLE, TaskClass.CASUAL), context_token_budget(Complexity.COMPLEX, TaskClass.ARCHITECTURE))

    def test_tool_compact(self) -> None:
        blob = compact_tool_results("x" * 2000, max_chars=100)
        self.assertLessEqual(len(blob), 120)
        self.assertIn("truncated", blob)


class BudgetControllerTests(unittest.TestCase):
    def test_null_budgets_do_not_force_local(self) -> None:
        with patch("aihq.budgetctl.spend_windows", return_value={"day": 12.0, "week": 12.0, "month": 12.0, "events": 3}):
            pressure = budget_pressure()
        self.assertTrue(pressure["paid_ok"])
        self.assertFalse(pressure["local_only"])
