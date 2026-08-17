from __future__ import annotations

import unittest
from pathlib import Path

from aihq.cleanup import Candidate, PROTECTED_AI_HQ_FILES, safe_clean, scan, write_report_markdown
from aihq.paths import ROOT


class CleanupTests(unittest.TestCase):
    def test_scan_returns_report(self) -> None:
        report = scan(include_large_files=False, include_directory_ranking=False)
        self.assertGreaterEqual(report.free_bytes_before, 0)
        self.assertIn("safe_gb", report.totals)

    def test_protected_ai_hq_files_classified(self) -> None:
        report = scan(include_large_files=False, include_directory_ranking=False)
        protected_paths = {str(c.path) for c in report.candidates if c.category == "DO_NOT_TOUCH"}
        for path in PROTECTED_AI_HQ_FILES:
            if path.exists():
                self.assertIn(str(path), protected_paths)

    def test_write_report_markdown(self) -> None:
        report = scan(include_large_files=False, include_directory_ranking=False)
        out = ROOT / "cleanup-report-test.md"
        write_report_markdown(out, report)
        self.assertTrue(out.exists())
        text = out.read_text(encoding="utf-8")
        self.assertIn("Disk Cleanup Report", text)
        out.unlink(missing_ok=True)

    def test_safe_clean_dry_run(self) -> None:
        result = safe_clean(dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertIn("would_remove_bytes", result)

    def test_safe_candidate_categories(self) -> None:
        item = Candidate(
            path=Path("C:/temp/foo"),
            size_bytes=1024,
            category="SAFE",
            kind="temp",
            reason="test",
        )
        self.assertAlmostEqual(item.size_gb, 1024 / (1024 ** 3))


if __name__ == "__main__":
    unittest.main()
