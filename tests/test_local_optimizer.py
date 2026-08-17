from __future__ import annotations

import unittest

from aihq.local_optimizer import (
    SpeedClass,
    classify_speed,
    load_best_config,
    load_optimizer_state,
    mode_report,
    select_dynamic_context,
)
from aihq.types import Complexity, OperatingMode, TaskClass


class OptimizerTests(unittest.TestCase):
    def test_speed_classes(self) -> None:
        self.assertEqual(classify_speed(10), SpeedClass.INTERACTIVE)
        self.assertEqual(classify_speed(5), SpeedClass.ACCEPTABLE)
        self.assertEqual(classify_speed(2), SpeedClass.SLOW_BUT_USEFUL)
        self.assertEqual(classify_speed(0.5), SpeedClass.UNUSABLE)

    def test_dynamic_context(self) -> None:
        simple = select_dynamic_context(TaskClass.CASUAL, Complexity.SIMPLE, "muse")
        complex_ctx = select_dynamic_context(TaskClass.CODING, Complexity.COMPLEX, "qwen")
        self.assertGreaterEqual(simple, 256)
        self.assertGreaterEqual(complex_ctx, simple)

    def test_memory_pressure_bool(self) -> None:
        from aihq.local_optimizer import memory_pressure

        self.assertIsInstance(memory_pressure(), bool)

    def test_adaptive_ttl_unload_api(self) -> None:
        from aihq.local_optimizer import check_idle_ttl

        result = check_idle_ttl(memory_pressure=False)
        self.assertIn("ttl_s", result)
        self.assertIn("unloaded", result)

    def test_default_state_has_both_models(self) -> None:
        state = load_optimizer_state()
        self.assertIn("qwen", state.models)
        self.assertIn("muse", state.models)

    def test_new_modes_exist(self) -> None:
        self.assertEqual(OperatingMode.UNLIMITED_LOCAL.value, "unlimited_local")
        self.assertEqual(OperatingMode.QWEN.value, "qwen")

    def test_mode_report_unlimited(self) -> None:
        report = mode_report("unlimited_local")
        self.assertEqual(report["mode"], "unlimited_local")
        self.assertIn("behavior", report)

    def test_best_config_loads_if_present(self) -> None:
        cfg = load_best_config()
        self.assertIsInstance(cfg, dict)


if __name__ == "__main__":
    unittest.main()
