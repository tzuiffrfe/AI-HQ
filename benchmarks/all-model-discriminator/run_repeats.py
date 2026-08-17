from __future__ import annotations

import hashlib
import importlib.util
import json
import random
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
AI_HQ = ROOT.parents[1]
TEMPLATE = ROOT / "template"
REPEAT_ROOT = Path(r"C:\AI-HQ-all-model-discriminator-repeat-20260809")
ARTIFACT_ROOT = ROOT / "repeats"
ORDER_SEED = 20260811
CONFIGS = [
    {"id": "sol_medium", "model": "gpt-5.6-sol", "effort": "medium", "reason": "repeat: current default challenger"},
    {"id": "terra_medium", "model": "gpt-5.6-terra", "effort": "medium", "reason": "repeat: fastest strong first-pass challenger"},
    {"id": "luna_medium", "model": "gpt-5.6-luna", "effort": "medium", "reason": "repeat: fast strong first-pass challenger"},
    {"id": "sol_high", "model": "gpt-5.6-sol", "effort": "high", "reason": "repeat: strategic higher-effort comparison"},
]


def load_runner():
    source = AI_HQ / "benchmarks" / "all-model-micro" / "run_micro_benchmark.py"
    spec = importlib.util.spec_from_file_location("previous_micro_runner_repeat", source)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load existing runner")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ARTIFACT_ROOT = ARTIFACT_ROOT
    module.TEMPLATE = TEMPLATE
    module.PROMPT_PATH = ROOT / "prompt.txt"
    module.HIDDEN_VALIDATOR = ROOT / "hidden_validator.py"
    module.EXTERNAL_ROOT = REPEAT_ROOT
    module.TIMEOUT_SECONDS = 300.0
    module.CONFIGS = CONFIGS
    return module


def main() -> int:
    if REPEAT_ROOT.exists() or ARTIFACT_ROOT.exists():
        raise RuntimeError("Refusing to overwrite existing repeat artifacts")
    runner = load_runner()
    ARTIFACT_ROOT.mkdir(parents=True)
    prompt = (ROOT / "prompt.txt").read_text(encoding="utf-8")
    REPEAT_ROOT.mkdir(parents=True)
    baseline = REPEAT_ROOT / "template"
    shutil.copytree(TEMPLATE, baseline)
    configs = list(CONFIGS)
    random.Random(ORDER_SEED).shuffle(configs)
    results = []
    for index, config in enumerate(configs, 1):
        print(f"START {index}/{len(configs)} {config['id']}", flush=True)
        result = runner.run_one(config, index, prompt, baseline)
        results.append(result)
        payload = {
            "schemaVersion": 1,
            "benchmark": "CODEX_ALL_MODEL_INTELLIGENCE_DISCRIMINATOR_REPEAT",
            "orderSeed": ORDER_SEED,
            "order": [{"index": i + 1, "configId": c["id"]} for i, c in enumerate(configs)],
            "results": results,
        }
        (ARTIFACT_ROOT / "repeat-results.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({"config": config["id"], "status": result["status"], "objective": result["validator"]["result"].get("objectiveScore")}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
