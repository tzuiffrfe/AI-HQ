from __future__ import annotations

import json
import os
import tempfile
import unittest
from argparse import Namespace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from aihq.cost_report import costs_today, format_costs
from aihq.dashboard import dashboard_state
from aihq.local_optimizer import start_server
from aihq.paths import DATA, ROOT
from aihq.provider_health import normalize_registry_status, provider_snapshot


class IsolationTests(unittest.TestCase):
    def test_data_dir_is_not_the_repo_data_dir(self) -> None:
        self.assertEqual(os.environ.get("AIHQ_TEST"), "1")
        self.assertNotEqual(DATA.resolve(), (ROOT / "data").resolve())
        self.assertEqual(DATA.resolve(), Path(os.environ["AIHQ_DATA"]).resolve())

    def test_mode_file_is_isolated(self) -> None:
        from aihq.paths import MODE_PATH

        self.assertNotEqual(MODE_PATH.resolve(), (ROOT / "data" / "operating-mode.json").resolve())

    def test_start_server_is_disabled(self) -> None:
        result = start_server("qwen")
        self.assertFalse(result.get("ok"))
        self.assertIn("disabled", str(result.get("error") or "").lower())

    def test_dashboard_does_not_http_probe(self) -> None:
        with mock.patch("aihq.providers._http_json") as http:
            dashboard_state()
            http.assert_not_called()


class HealthNormalizeTests(unittest.TestCase):
    def test_registry_strings(self) -> None:
        self.assertEqual(normalize_registry_status("DIRECT_AND_OPENCODE_HEALTHY_COST_OBSERVED"), "healthy")
        self.assertEqual(normalize_registry_status("DEGRADED_CIRCUIT_BREAKER_AND_ZEN_BILLING_UNPROVEN"), "degraded")
        self.assertEqual(normalize_registry_status("AUTH_REQUIRED"), "unconfigured")
        self.assertEqual(normalize_registry_status("UNVERIFIED"), "unknown")
        self.assertEqual(normalize_registry_status("CLIENT_INSTALLED"), "unknown")
        self.assertEqual(normalize_registry_status("UNAVAILABLE_CATALOG_404"), "offline")
        self.assertEqual(normalize_registry_status("weird-custom-label"), "unknown")

    def test_snapshot_does_not_claim_live_without_probe(self) -> None:
        row = provider_snapshot({"id": "openai", "health": "HEALTHY_METERED"}, {"configured": True})
        self.assertTrue(row["configured"])
        self.assertEqual(row["live_status"], "unknown")
        self.assertEqual(row["last_probe_clock"], "never")
        self.assertEqual(row["registry_normalized"], "healthy")


class CostWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.log = Path(self.tmp.name) / "economy.jsonl"
        self.patcher = mock.patch("aihq.cost_report.ECONOMY_LOG", self.log)
        self.patcher.start()

    def tearDown(self) -> None:
        self.patcher.stop()
        self.tmp.cleanup()

    def _write(self, rows: list[dict]) -> None:
        self.log.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def test_today_and_yesterday_and_undated(self) -> None:
        now = datetime.now().astimezone()
        yesterday = now - timedelta(days=1)
        rows = [
            {"ts": now.isoformat(timespec="seconds"), "cost_basis": "MEASURED", "measured_cost_eur": 1.25, "task": "coding"},
            {"ts": yesterday.isoformat(timespec="seconds"), "cost_basis": "MEASURED", "measured_cost_eur": 9.0, "task": "coding"},
            {"cost_basis": "MEASURED", "measured_cost_eur": 4.5, "task": "coding"},
            {"ts": (now + timedelta(days=2)).isoformat(timespec="seconds"), "cost_basis": "ESTIMATED", "estimated_cost_eur": 3.0},
        ]
        self._write(rows)
        data = costs_today(now)
        self.assertEqual(data["measured_eur"], 1.25)
        self.assertEqual(data["undated_events"], 1)
        self.assertEqual(data["undated_measured_eur"], 4.5)
        self.assertEqual(data["invalid_future_events"], 1)
        text = format_costs(data)
        self.assertIn("undated historical usage", text)
        self.assertIn("measured today", text)

    def test_naive_timestamp_is_local(self) -> None:
        now = datetime.now().astimezone()
        naive = now.replace(tzinfo=None).isoformat(timespec="seconds")
        self._write([{"ts": naive, "cost_basis": "ESTIMATED", "estimated_cost_eur": 0.4, "task": "research"}])
        data = costs_today(now)
        self.assertEqual(data["estimated_eur"], 0.4)

    def test_utc_z_timestamp(self) -> None:
        now = datetime.now().astimezone()
        utc = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._write([{"ts": utc, "cost_basis": "MEASURED", "measured_cost_eur": 0.2}])
        data = costs_today(now)
        self.assertEqual(data["measured_eur"], 0.2)


class AskConfirmTests(unittest.TestCase):
    def test_ask_without_yes_does_not_execute(self) -> None:
        from aihq.cli import cmd_ask

        args = Namespace(
            text="what is 15% of 80",
            mode=None,
            budget="balanced",
            operating_mode=None,
            profile=None,
            provider=None,
            json=True,
            yes=False,
        )
        with mock.patch("sys.stdout", mock.Mock(isatty=lambda: False, write=lambda *_: 0, flush=lambda: None)), mock.patch(
            "aihq.plan.execute_plan"
        ) as exe:
            code = cmd_ask(args)
            exe.assert_not_called()
        self.assertEqual(code, 0)

    def test_ask_yes_executes(self) -> None:
        from aihq.cli import cmd_ask

        args = Namespace(
            text="what is 15% of 80",
            mode=None,
            budget="balanced",
            operating_mode=None,
            profile=None,
            provider=None,
            json=True,
            yes=True,
        )
        fake = mock.Mock()
        fake.text = "12"
        fake.trace = mock.Mock()
        fake.trace.__dict__ = {"inference_path": "deterministic"}
        with mock.patch("sys.stdout", mock.Mock(isatty=lambda: False, write=lambda *_: 0, flush=lambda: None)), mock.patch(
            "aihq.plan.execute_plan", return_value=fake
        ) as exe:
            code = cmd_ask(args)
            exe.assert_called_once()
        self.assertEqual(code, 0)


class CatalogHonestyTests(unittest.TestCase):
    def test_missing_scores_are_unmeasured(self) -> None:
        from aihq.model_catalog import format_models

        text = format_models(
            [
                {
                    "model": "demo",
                    "provider": "offline",
                    "local": True,
                    "latency": "FAST",
                    "quality_floor": 0.2,
                    "cost_in": None,
                    "cost_out": None,
                    "coding": None,
                    "score_confidence": "unknown",
                }
            ]
        )
        self.assertIn("unmeasured", text)
        self.assertNotIn("coding=0", text)


if __name__ == "__main__":
    unittest.main()
