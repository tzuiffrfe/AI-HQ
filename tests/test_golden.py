from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from aihq.cache import ResponseCache
from aihq.eval_suite import run_golden, run_personality_swap
from aihq.memory import MemoryStore
from aihq.pipeline import Headquarters


class GoldenTests(unittest.TestCase):
    def test_golden_dataset(self) -> None:
        root = Path(tempfile.mkdtemp())
        hq = Headquarters(store=MemoryStore(root / "golden.sqlite"), cache=ResponseCache(root / "cache.sqlite"))
        result = run_golden(hq)
        self.assertEqual(result["failed"], 0, msg=result["failures"])

    def test_personality_swap_suite(self) -> None:
        result = run_personality_swap()
        self.assertTrue(result["consistent"], msg=result)


if __name__ == "__main__":
    unittest.main()
