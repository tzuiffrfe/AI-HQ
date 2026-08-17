"""Built-in synthetic project so onboarding needs no git remote or API keys."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aihq.paths import ROOT
from aihq.plan import format_plan, plan_task
from aihq.theme import IDENTITY
from aihq.types import OperatingMode
from aihq.why import format_route_why, format_why_not_premium

DEMO_ROOT = ROOT / "examples" / "demo-project"


def demo_project_files() -> dict[str, str]:
    return {
        "README.md": """# Demo project (synthetic)

DEMO DATA. This is a tiny Python module with a deliberate test failure so you can
see HQ plan, route, optimize, and verify without configuring a real repository.
""",
        "app.py": '''"""Tiny percent helper. The test expects 15% of 80 == 12."""


def percent(whole: float, rate: float) -> float:
    return whole * rate
''',
        "tests/test_app.py": '''import unittest

from app import percent


class PercentTests(unittest.TestCase):
    def test_fifteen_percent_of_eighty(self) -> None:
        self.assertEqual(percent(80, 15), 12)


if __name__ == "__main__":
    unittest.main()
''',
        "pyproject.toml": """[project]
name = "aihq-demo-project"
version = "0.0.0"
description = "Synthetic AI HQ example project (DEMO DATA)"
""",
    }


def ensure_demo_project() -> Path:
    DEMO_ROOT.mkdir(parents=True, exist_ok=True)
    (DEMO_ROOT / "tests").mkdir(parents=True, exist_ok=True)
    for rel, body in demo_project_files().items():
        path = DEMO_ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(body, encoding="utf-8")
    return DEMO_ROOT


def format_demo_project() -> str:
    root = ensure_demo_project()
    coding = plan_task("fix the failing percent unit test in this python module", operating_mode=OperatingMode.SMART)
    calc = plan_task("What is 15% of 80?", operating_mode=OperatingMode.SMART)
    lines = [
        f"{IDENTITY}  EXAMPLE PROJECT MODE",
        "DEMO DATA. Synthetic repo. No API keys. No network.",
        f"path: {root}",
        "",
        "What you can try without configuring anything:",
        "  1. a failing unit test (percent(80, 15) currently returns 1200)",
        "  2. a deterministic calculator route",
        "  3. a coding plan with skills + verification",
        "  4. optimize / why-not-premium",
        "",
        "─ calculator (tool, AI usage NONE) ─",
        format_plan(calc),
        "",
        "─ failing test (plan only) ─",
        format_plan(coding),
        "",
        format_route_why(coding.as_dict()),
        "",
        format_why_not_premium(coding.as_dict()),
        "",
        "COMPLETION CONDITION: tests pass + review passes",
        "When that is true, HQ stops. It does not keep calling models for sport.",
        "",
        f"cd {root}",
        "python -m unittest discover -s tests -q",
        "python -m aihq route \"fix the failing percent unit test\"",
    ]
    return "\n".join(lines)


def demo_project_meta() -> dict[str, Any]:
    root = ensure_demo_project()
    return {"root": str(root), "demo_data": True, "network": False, "api_keys": False}
