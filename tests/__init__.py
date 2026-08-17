"""Isolate tests from the developer's persistent HQ data and local runtimes."""

from __future__ import annotations

import atexit
import os
import tempfile
from pathlib import Path

os.environ["AIHQ_TEST"] = "1"
_TMP = tempfile.TemporaryDirectory(prefix="aihq-tests-", ignore_cleanup_errors=True)
os.environ["AIHQ_DATA"] = str(Path(_TMP.name) / "data")
Path(os.environ["AIHQ_DATA"]).mkdir(parents=True, exist_ok=True)
atexit.register(_TMP.cleanup)
