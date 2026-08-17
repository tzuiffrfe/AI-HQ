"""Run the golden behavioral suite deterministically on the offline engine.

The recorded green baseline (data/benchmarks/latest.json, 2026-08-14) was
served entirely by the offline provider. Running golden under local modes
against live llama-server models makes the string expectations depend on
live model output. This script reproduces the baseline condition:

- operating mode forced to smart
- promoted local overlay hidden from routing
- local amplification pointed at a dead port, scheduler stubbed
- every persisted artifact redirected into a temp directory

Usage: py -3 scripts/golden_offline.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    import aihq.capabilities as caps_mod
    import aihq.economy as economy_mod
    import aihq.local_optimizer as local_optimizer_mod
    import aihq.memory_engine as memory_engine_mod
    import aihq.pipeline as pipeline_mod
    import aihq.paths as paths_mod
    import aihq.quality_engine as quality_engine_mod
    import aihq.research as research_mod
    from aihq.cache import ResponseCache
    from aihq.eval_suite import run_golden
    from aihq.memory import MemoryStore
    from aihq.pipeline import Headquarters
    from aihq.types import OperatingMode

    tmp = Path(tempfile.mkdtemp())
    (tmp / "traces").mkdir()
    (tmp / "working-memory").mkdir()
    (tmp / "task-scratch").mkdir()
    saved_mode = economy_mod.load_mode()
    dead_overlay = tmp / "no-overlay.json"

    def _no_schedule(*args, **kwargs):
        return {"action": "run", "provider": "local-llamacpp", "model": "hq-offline", "reason": "offline golden driver"}

    patches = [
        mock.patch.object(pipeline_mod, "OUTCOMES_PATH", tmp / "routing-outcomes.jsonl"),
        mock.patch.object(pipeline_mod, "TRACE_DIR", tmp / "traces"),
        mock.patch.object(paths_mod, "ECONOMY_LOG", tmp / "economy.jsonl"),
        mock.patch.object(research_mod, "CACHE_PATH", tmp / "research-cache.jsonl"),
        mock.patch.object(memory_engine_mod, "WORKING_MEMORY_DIR", tmp / "working-memory"),
        mock.patch.object(memory_engine_mod, "TASK_SCRATCH_DIR", tmp / "task-scratch"),
        mock.patch.object(quality_engine_mod, "QUALITY_TRACE_PATH", tmp / "traces" / "quality-latest.json"),
        mock.patch.object(caps_mod, "PROMOTED_LOCAL_PATH", dead_overlay),
        mock.patch.object(local_optimizer_mod, "schedule_model", _no_schedule),
        mock.patch.dict(os.environ, {"LLAMACPP_BASE_URL": "http://127.0.0.1:9"}),
    ]
    hq = Headquarters(
        store=MemoryStore(tmp / "golden.sqlite"),
        cache=ResponseCache(tmp / "cache.sqlite"),
        operating_mode=OperatingMode.SMART,
    )
    try:
        for patch in patches:
            patch.start()
        result = run_golden(hq)
    finally:
        for patch in patches:
            patch.stop()
        economy_mod.save_mode(saved_mode)
    print(json.dumps({"passed": result["passed"], "failed": result["failed"], "failures": result["failures"]}, indent=2))
    return 0 if result["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
