from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aihq.accountant import account_call
from aihq.local_lab import (
    HardwareProfile,
    best_local_model,
    classify_local,
    demote_model,
    download_preflight,
    estimate_memory,
    load_candidates,
    qwen_reasoning_extra,
    reasoning_extra_for,
    set_lifecycle,
    training_status,
)
from aihq.pipeline import Headquarters
from aihq.routing import select_route
from aihq.types import BudgetPolicy, Complexity, CostBasis, OperatingMode, TaskClass


class CandidateCatalogTests(unittest.TestCase):
    def test_catalog_loads_qwen_and_muse(self) -> None:
        catalog = load_candidates()
        ids = [row.get("id") for row in catalog.get("candidates") or []]
        self.assertIn("qwen3.8-27b", ids)
        self.assertIn("muse-glimmer-30b", ids)
        qwen = next(row for row in catalog["candidates"] if row["id"] == "qwen3.8-27b")
        self.assertTrue(qwen.get("reasoning_control"))
        self.assertTrue(qwen.get("vision"))
        self.assertEqual(qwen.get("license"), "Apache-2.0")
        self.assertFalse(qwen.get("fp8_practical"))

    def test_runtimes_include_unsloth(self) -> None:
        ids = [row.get("id") for row in load_candidates().get("runtimes") or []]
        self.assertEqual(set(ids), {"unsloth", "ollama", "llamacpp", "openai_local"})
        unsloth = next(row for row in load_candidates()["runtimes"] if row["id"] == "unsloth")
        self.assertIsInstance(unsloth.get("default_ports"), list)
        self.assertEqual(int(unsloth["default_ports"][0]), 8001)


class MemoryEstimateTests(unittest.TestCase):
    def test_bf16_27b_does_not_fit_16gb(self) -> None:
        catalog = load_candidates()
        qwen = next(row for row in catalog["candidates"] if row["id"] == "qwen3.8-27b")
        hw = HardwareProfile(ram_bytes=16 * 1024**3, ram_available_bytes=10 * 1024**3, vram_bytes=0, acceleration="cpu")
        est = estimate_memory(qwen, "BF16", hardware=hw)
        self.assertFalse(est.fits)
        self.assertGreater(est.weight_gb, 40)

    def test_q4_may_fit_high_unified_memory(self) -> None:
        catalog = load_candidates()
        qwen = next(row for row in catalog["candidates"] if row["id"] == "qwen3.8-27b")
        hw = HardwareProfile(
            ram_bytes=64 * 1024**3,
            ram_available_bytes=48 * 1024**3,
            vram_bytes=24 * 1024**3,
            acceleration="cuda",
        )
        est = estimate_memory(qwen, "Q4", context=4096, hardware=hw)
        self.assertTrue(est.fits)
        self.assertGreater(est.headroom_gb, 0)


class ReasoningMapTests(unittest.TestCase):
    def test_simple_turns_thinking_off(self) -> None:
        extra = qwen_reasoning_extra(Complexity.SIMPLE, TaskClass.CONVERSATION, supported=True)
        self.assertEqual(extra["enable_thinking"], False)
        self.assertEqual(extra["reasoning_effort"], "low")

    def test_hard_debug_is_high(self) -> None:
        extra = qwen_reasoning_extra(Complexity.COMPLEX, TaskClass.DEBUGGING, supported=True)
        self.assertEqual(extra["reasoning_effort"], "xhigh")
        self.assertTrue(extra["preserve_thinking"])

    def test_unsupported_sends_nothing(self) -> None:
        self.assertEqual(qwen_reasoning_extra(Complexity.COMPLEX, TaskClass.CODING, supported=False), {})

    def test_muse_does_not_get_qwen_flags(self) -> None:
        self.assertEqual(reasoning_extra_for("muse-glimmer-30b", Complexity.COMPLEX, TaskClass.CODING), {})

    def test_qwen_id_maps(self) -> None:
        extra = reasoning_extra_for("Qwen/Qwen3.8-27B", Complexity.MEDIUM, TaskClass.SUMMARIZATION)
        self.assertEqual(extra.get("reasoning_effort"), "low")


class EnvelopeAndFleetTests(unittest.TestCase):
    def test_iq2_is_limited_on_14gb_not_abandoned(self) -> None:
        from aihq.local_setup import classify_envelope, discover_fit_plan

        catalog = load_candidates()
        qwen = next(row for row in catalog["candidates"] if row["id"] == "qwen3.8-27b")
        hw = HardwareProfile(ram_bytes=int(14.92 * 1024**3), ram_available_bytes=4 * 1024**3, vram_bytes=0, acceleration="cpu")
        row = classify_envelope(qwen, "IQ2_XXS", hardware=hw)
        self.assertEqual(row["envelope"], "SAFE_LIMITED_CONTEXT")
        self.assertEqual(row["file"], "Qwen3.8-27B-UD-IQ2_XXS.gguf")
        plan = discover_fit_plan(hw)
        self.assertEqual(plan["picks"]["qwen"]["quant"], "IQ2_XXS")
        self.assertEqual(plan["picks"]["muse"]["quant"], "IQ2_XXS")

    def test_bf16_is_too_large_on_14gb(self) -> None:
        from aihq.local_setup import classify_envelope

        catalog = load_candidates()
        qwen = next(row for row in catalog["candidates"] if row["id"] == "qwen3.8-27b")
        hw = HardwareProfile(ram_bytes=int(14.92 * 1024**3), ram_available_bytes=4 * 1024**3, acceleration="cpu")
        row = classify_envelope(qwen, "BF16", hardware=hw)
        self.assertEqual(row["envelope"], "TOO_LARGE")

    def test_qwen_balanced_profile_exists(self) -> None:
        from aihq.paths import ROUTING_PROFILES_PATH
        from aihq.yamlutil import load_yaml_file

        profiles = load_yaml_file(ROUTING_PROFILES_PATH)["profiles"]
        self.assertIn("qwen_balanced", profiles)
        self.assertEqual(profiles["qwen_balanced"]["reasoning_effort"], "low")


class RoutingLocalModeTests(unittest.TestCase):
    def test_local_mode_does_not_select_codex(self) -> None:
        route = select_route(
            "This test fails after a null check.",
            TaskClass.DEBUGGING,
            Complexity.COMPLEX,
            BudgetPolicy.CHEAP,
            operating_mode=OperatingMode.LOCAL.value,
        )
        self.assertEqual(route.provider_id, "offline")
        self.assertIn("local mode", route.reason.lower())

    def test_smart_debug_still_offline_without_profiles(self) -> None:
        with patch("aihq.routing._measured_local", return_value=None), patch(
            "aihq.capabilities.capability_table",
            return_value={"models": [{"id": "hq-offline", "provider": "offline", "free": True, "auto_route": True, "quality_floor": 0.5, "tasks": ["debugging"]}]},
        ):
            route = select_route(
                "This test fails after a null check.",
                TaskClass.DEBUGGING,
                Complexity.COMPLEX,
                BudgetPolicy.BALANCED,
                operating_mode=OperatingMode.SMART.value,
            )
        self.assertEqual(route.provider_id, "offline")
        self.assertEqual(route.model, "hq-offline")

    def test_no_global_best_constant(self) -> None:
        with patch("aihq.local_lab.load_profiles", return_value=[]):
            self.assertIsNone(best_local_model("coding", {"quality_floor": 0.7}))


class LifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)
        self.patches = [
            patch("aihq.local_lab.LAB_DIR", root),
            patch("aihq.local_lab.LIFECYCLE_PATH", root / "lifecycle.json"),
            patch("aihq.local_lab.PROMOTED_OVERLAY", root / "promoted-overlay.json"),
            patch("aihq.local_lab.PROFILES_PATH", root / "profiles.jsonl"),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self) -> None:
        for item in self.patches:
            item.stop()
        self.tmp.cleanup()

    def test_cannot_promote_from_discovered(self) -> None:
        with self.assertRaises(ValueError):
            set_lifecycle("qwen3.8-27b", "PROMOTED", "hype")

    def test_demote_from_experimental(self) -> None:
        set_lifecycle("qwen3.8-27b", "VALIDATED", "served")
        set_lifecycle("qwen3.8-27b", "BENCHMARKED", "probed")
        set_lifecycle("qwen3.8-27b", "EXPERIMENTAL", "measured")
        row = demote_model("qwen3.8-27b", "underperformed on coding")
        self.assertEqual(row["state"], "EXPERIMENTAL")


class AccountingLocalTests(unittest.TestCase):
    def test_unsloth_is_measured_zero(self) -> None:
        ledger = account_call(
            inference_path="model",
            provider="local-unsloth",
            model="muse-glimmer",
            usage={"prompt_tokens": 10, "completion_tokens": 4, "cost": 0},
            latency_ms=12,
            cache_hit=None,
        )
        self.assertEqual(ledger.cost_basis, CostBasis.MEASURED)
        self.assertEqual(ledger.measured_cost_eur, 0.0)
        self.assertEqual(ledger.local_calls, 1)
        self.assertEqual(ledger.paid_calls, 0)


class ClassificationHonestyTests(unittest.TestCase):
    def test_empty_profiles_are_not_recommended(self) -> None:
        hw = HardwareProfile(acceleration="cpu")
        result = classify_local([], [], hw)
        self.assertEqual(result["BEST LOCAL CODER"], "NOT RECOMMENDED LOCALLY")
        self.assertIn("NOT RECOMMENDED LOCALLY", result["Should Qwen3.8-27B be used locally?"])
        self.assertIn("NOT RECOMMENDED LOCALLY", result["Should Muse Glimmer be used locally?"])
        self.assertEqual(result["realistic_local_share"], 0.0)

    def test_download_stays_opt_in(self) -> None:
        catalog = load_candidates()
        qwen = next(row for row in catalog["candidates"] if row["id"] == "qwen3.8-27b")
        with patch("aihq.local_lab.profile_hardware", return_value=HardwareProfile(ram_bytes=8 * 1024**3)):
            result = download_preflight(qwen, "BF16", allow_download=False)
        self.assertFalse(result["allow_download"])

    def test_training_is_off(self) -> None:
        status = training_status()
        self.assertFalse(status["fine_tune"])
        self.assertFalse(status["future_personal_model"]["pipeline_built"])


class LocalModePipelineTests(unittest.TestCase):
    def test_local_mode_arithmetic_still_deterministic(self) -> None:
        hq = Headquarters(operating_mode=OperatingMode.LOCAL)
        result = hq.run("What is 17×24?", operating_mode=OperatingMode.LOCAL)
        self.assertEqual(result.text, "408")
        self.assertEqual(result.trace.inference_path, "deterministic")
        self.assertEqual(result.trace.paid_calls, 0)


if __name__ == "__main__":
    unittest.main()
