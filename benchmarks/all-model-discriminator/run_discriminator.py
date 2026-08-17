from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import random
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


sys.dont_write_bytecode = True
AI_HQ = Path(__file__).resolve().parents[2]
ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "template"
PROMPT_PATH = ROOT / "prompt.txt"
HIDDEN_VALIDATOR = ROOT / "hidden_validator.py"
EXTERNAL_ROOT = Path(r"C:\AI-HQ-all-model-discriminator-20260809")
TIMEOUT_SECONDS = 300.0
ORDER_SEED = 20260810
CONFIGS = [
    {"id": "sol_xhigh", "model": "gpt-5.6-sol", "effort": "xhigh", "reason": "requested Sol maximum strategic variant"},
    {"id": "gpt54mini_medium", "model": "gpt-5.4-mini", "effort": "medium", "reason": "requested compact-family medium baseline"},
    {"id": "terra_high", "model": "gpt-5.6-terra", "effort": "high", "reason": "requested Terra higher-effort variant"},
    {"id": "gpt54_medium", "model": "gpt-5.4", "effort": "medium", "reason": "requested GPT-5.4 medium baseline"},
    {"id": "luna_medium", "model": "gpt-5.6-luna", "effort": "medium", "reason": "requested Luna medium baseline"},
    {"id": "terra_medium", "model": "gpt-5.6-terra", "effort": "medium", "reason": "requested Terra medium baseline"},
    {"id": "gpt55_medium", "model": "gpt-5.5", "effort": "medium", "reason": "requested GPT-5.5 medium baseline"},
    {"id": "sol_medium", "model": "gpt-5.6-sol", "effort": "medium", "reason": "requested Sol medium baseline"},
    {"id": "luna_xhigh", "model": "gpt-5.6-luna", "effort": "xhigh", "reason": "requested Luna highest strategic variant"},
    {"id": "sol_high", "model": "gpt-5.6-sol", "effort": "high", "reason": "requested Sol higher-effort variant"},
]


def load_runner():
    source = AI_HQ / "benchmarks" / "all-model-micro" / "run_micro_benchmark.py"
    spec = importlib.util.spec_from_file_location("previous_micro_runner", source)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the existing runner")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ARTIFACT_ROOT = ROOT
    module.TEMPLATE = TEMPLATE
    module.PROMPT_PATH = PROMPT_PATH
    module.HIDDEN_VALIDATOR = HIDDEN_VALIDATOR
    module.EXTERNAL_ROOT = EXTERNAL_ROOT
    module.TIMEOUT_SECONDS = TIMEOUT_SECONDS
    module.CONFIGS = CONFIGS
    return module


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def compact_catalog() -> dict:
    cache = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".codex" / "models_cache.json"
    raw = json.loads(cache.read_text(encoding="utf-8"))
    return {
        "source": str(cache),
        "fetchedAt": raw.get("fetched_at"),
        "clientVersion": raw.get("client_version"),
        "models": [
            {"slug": m.get("slug"), "displayName": m.get("display_name"), "defaultReasoning": m.get("default_reasoning_level"), "efforts": [x.get("effort") for x in m.get("supported_reasoning_levels", [])], "visibility": m.get("visibility"), "supportedInApi": m.get("supported_in_api")}
            for m in raw.get("models", [])
        ],
    }


def main() -> int:
    runner = load_runner()
    ROOT.mkdir(parents=True, exist_ok=True)
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
    manifest = {
        "schemaVersion": 1,
        "benchmark": "CODEX_ALL_MODEL_INTELLIGENCE_DISCRIMINATOR",
        "asOf": now(),
        "codexVersion": subprocess.run(["codex", "--version"], capture_output=True, text=True).stdout.strip(),
        "catalog": compact_catalog(),
        "configurations": CONFIGS,
        "fixtureRoot": str(EXTERNAL_ROOT),
        "template": str(TEMPLATE),
        "prompt": str(PROMPT_PATH),
        "promptSha256": prompt_hash,
        "timeoutSeconds": TIMEOUT_SECONDS,
        "orderSeed": ORDER_SEED,
        "automaticPaidSpillover": "DISABLED",
    }
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if EXTERNAL_ROOT.exists():
        raise RuntimeError(f"Refusing to overwrite existing root: {EXTERNAL_ROOT}")
    EXTERNAL_ROOT.mkdir(parents=True)
    baseline = EXTERNAL_ROOT / "template"
    shutil.copytree(TEMPLATE, baseline)
    baseline_hashes = runner.tree_hashes(baseline)
    (ROOT / "fixture-hashes.json").write_text(json.dumps({"template": baseline_hashes}, indent=2) + "\n", encoding="utf-8")
    configs = list(CONFIGS)
    random.Random(ORDER_SEED).shuffle(configs)
    results = []
    for index, config in enumerate(configs, 1):
        print(f"START {index}/10 {config['id']}", flush=True)
        result = runner.run_one(config, index, prompt, baseline)
        results.append(result)
        print(json.dumps({"config": config["id"], "status": result["status"], "elapsedMs": result["elapsedMs"], "objective": result["validator"]["result"].get("objectiveScore"), "qualityBand": result["validator"]["result"].get("qualityBand")}), flush=True)
    payload = {"schemaVersion": 1, "benchmark": "CODEX_ALL_MODEL_INTELLIGENCE_DISCRIMINATOR", "asOf": now(), "manifest": str(ROOT / "manifest.json"), "order": [{"index": i + 1, "configId": c["id"]} for i, c in enumerate(configs)], "results": results}
    (ROOT / "results.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (ROOT / "fixture-hashes.json").write_text(json.dumps({"template": baseline_hashes, "runs": {r["configId"]: {"initial": r["fixtureInitialHashes"], "final": r["fixtureFinalHashes"], "promptSha256": r["promptSha256"]} for r in results}}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    manifest["executionOrder"] = payload["order"]
    manifest["completedAt"] = payload["asOf"]
    manifest["resultsPath"] = str(ROOT / "results.json")
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
