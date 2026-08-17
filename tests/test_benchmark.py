from __future__ import annotations

import unittest

from aihq.benchmark import dashboard_from_rows
from aihq.benchmark_suites import run_accounting_suite
from aihq.cli import build_parser
from aihq.paths import ROOT


class BenchmarkCommandTests(unittest.TestCase):
    def test_parser_has_benchmark_flags(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["benchmark", "--economy"])
        self.assertEqual(args.command, "benchmark")
        self.assertTrue(args.economy)

    def test_extra_workload_exists(self) -> None:
        path = ROOT / "benchmarks" / "extra-workload.json"
        self.assertTrue(path.exists())

    def test_accounting_suite(self) -> None:
        report = run_accounting_suite()
        self.assertTrue(report["ok"], report["checks"])

    def test_dashboard_zero_inference(self) -> None:
        dash = dashboard_from_rows(
            [
                {
                    "success": True,
                    "model_calls": 0,
                    "latency_ms": 10,
                    "cache_hit": None,
                    "inference_path": "deterministic",
                    "provider": "offline",
                    "free_calls": 0,
                    "paid_calls": 0,
                    "tokens_out": 1,
                    "tokens_in": 0,
                    "cost_basis": "MEASURED",
                    "judged": False,
                    "rewritten": False,
                    "rejected_routes": [],
                    "gate_reason": "",
                    "quality": 0.8,
                    "naturalness": 0.9,
                    "provider_class": "offline",
                },
                {
                    "success": True,
                    "model_calls": 1,
                    "latency_ms": 20,
                    "cache_hit": "L0",
                    "inference_path": "cache",
                    "provider": "offline",
                    "free_calls": 0,
                    "paid_calls": 0,
                    "tokens_out": 2,
                    "tokens_in": 0,
                    "cost_basis": "MEASURED",
                    "judged": False,
                    "rewritten": False,
                    "rejected_routes": [],
                    "gate_reason": "",
                    "quality": 0.7,
                    "naturalness": 0.8,
                    "provider_class": "offline",
                },
            ]
        )
        self.assertEqual(dash["total_tasks"], 2)
        self.assertEqual(dash["zero_inference_rate"], 0.5)
        self.assertEqual(dash["cache_hit_rate"], 0.5)
