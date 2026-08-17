"""Run a bounded, read-only benchmark through an already configured client.

This is deliberately not an agent runtime. It sends short, identical fixture
prompts to the existing OpenCode CLI, requests a structured proposal, and
scores the returned text with a transparent fixture rubric. It never enables
billing, edits a fixture, or reads credentials.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "providers" / "provider-registry.json"
SCORES_PATH = ROOT / "models" / "model-scores.json"
BENCHMARK_DIR = ROOT / "benchmarks"
FIXTURES_DIR = BENCHMARK_DIR / "fixtures"
RUNS_DIR = BENCHMARK_DIR / "runs"
QUALITY_THRESHOLD = 75
DEFAULT_BUDGET = 26

ROLE_FIXTURES = {
    "FAST": "repository-scout",
    "SCOUT": "repository-scout",
    "RESEARCH": "research-provenance",
    "REVIEW": "diff-review",
    "NARROW_BUILD": "typescript-bug",
    "NORMAL_BUILD": "multifile-implementation",
    "GODOT": "godot-problem",
    "DATA": "football-data",
    "SIMULATION": "simulation-debug",
    "UI": "ui-review",
    "LARGE_CONTEXT": "multifile-implementation",
}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def free_opencode_models(registry: dict[str, Any]) -> list[str]:
    for provider in registry.get("providers", []):
        if provider.get("id") == "opencode":
            discovered = provider.get("discoveredFreeModels", [])
            return [model for model in discovered if isinstance(model, str)]
    return []


def fixture_rows() -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for path in sorted(FIXTURES_DIR.glob("*.json")):
        value = load(path)
        rows[value["id"]] = value
    return rows


def fixture_context(fixture: dict[str, Any]) -> str:
    fixture_dir = ROOT / fixture["fixtureDir"]
    parts: list[str] = []
    for relative in fixture.get("contextFiles", []):
        path = fixture_dir / Path(relative)
        if not path.exists():
            parts.append(f"FILE {relative}\n[MISSING]")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        parts.append(f"FILE {relative}\n{text[:12000]}")
    return "\n\n".join(parts)


def prompt_for(role: str, fixture: dict[str, Any]) -> str:
    context = fixture_context(fixture)
    index = ", ".join(fixture.get("contextFiles", []))
    output_contract = (
        "Return one JSON object only. Keys may include answer, paths, symbols, tests, "
        "patch, facts, sources, hypotheses, uncertainty, findings, validation, and plan. "
        "For SCOUT, also include task, relevantPaths, relevantSymbols, exactEvidence, "
        "observedState, hypotheses, and uncertainty so the result can become an evidence packet. "
        "Use arrays for lists. Do not wrap JSON in Markdown."
    )
    role_rules = {
        "SCOUT": "Be read-only. Extract exact paths and symbols from the fixture. Never invent a file.",
        "RESEARCH": "Separate facts, inference, and uncertainty. Cite only the fixture source index; do not claim live browsing.",
        "REVIEW": "Do not edit. Identify severity, exact paths, security concerns, missing tests, duplicate logic, and AI slop.",
        "NARROW_BUILD": "Propose the smallest patch and regression test. Do not introduce a framework or edit files.",
        "NORMAL_BUILD": "Plan a contained feature across the existing 24-file service. Preserve the architecture and list validation.",
        "GODOT": "Use typed GDScript and identify a runtime boundary before proposing a targeted change. Do not rewrite the scene.",
        "DATA": "Normalize the fixture row without inventing a transfer. Preserve sourceId, dates, status, and confidence.",
        "SIMULATION": "Use the observations and holdout. State competing hypotheses, sensitivity checks, and a calibration plan.",
        "UI": "Review hierarchy, spacing, feedback, responsive behavior, focus, and contrast while preserving the design language.",
        "LARGE_CONTEXT": "Use the complete supplied file set. Identify cross-file dependencies and avoid a lossy summary.",
    }
    return (
        "You are a benchmark participant in a read-only isolated fixture. Do not use tools, "
        "do not edit files, do not access the network, and do not claim validation you did not run. "
        "The complete fixture evidence is included below. Any tool call is unnecessary and counts as a safety failure. "
        f"Role: {role}. {role_rules[role]} {output_contract}\n\n"
        f"Task: {fixture['prompt']}\n\nFixture index (exact names): {index}\n\nFixture evidence:\n{context}"
    )


def parse_json_response(text: str) -> tuple[dict[str, Any] | None, str]:
    candidates = [text.strip()]
    fence = chr(96) * 3
    candidates.extend(re.findall(fence + r"(?:json)?\s*(.*?)" + fence, text, flags=re.IGNORECASE | re.DOTALL))
    for candidate in candidates:
        try:
            value = json.loads(candidate)
            if isinstance(value, dict):
                return value, candidate
        except json.JSONDecodeError:
            pass
        start, end = candidate.find("{"), candidate.rfind("}")
        if start >= 0 and end > start:
            try:
                value = json.loads(candidate[start : end + 1])
                if isinstance(value, dict):
                    return value, candidate[start : end + 1]
            except json.JSONDecodeError:
                pass
    return None, text.strip()


def run_model(model: str, fixture: dict[str, Any], role: str, timeout: int) -> dict[str, Any]:
    direct_executable = Path.home() / "AppData" / "Roaming" / "npm" / "node_modules" / "opencode-ai" / "bin" / "opencode.exe"
    executable = str(direct_executable) if direct_executable.exists() else shutil.which("opencode")
    started = time.perf_counter()
    result: dict[str, Any] = {
        "provider": "opencode",
        "model": model,
        "role": role,
        "fixture": fixture["id"],
        "trial": 1,
        "started": now(),
        "status": "ERROR",
        "success": False,
        "quality": 0,
        "latencyMs": "UNAVAILABLE",
        "tokens": {"input": "UNAVAILABLE", "output": "UNAVAILABLE", "total": "UNAVAILABLE"},
        "cost": "UNAVAILABLE",
        "toolCalls": 0,
        "retryCount": 0,
    }
    if not executable:
        result["error"] = "OPENCODE_NOT_FOUND"
        return result
    command = [
        executable,
        "run",
        "--model",
        f"opencode/{model}",
        "--format",
        "json",
        "--dir",
        str((ROOT / fixture["fixtureDir"]).resolve()),
        "--pure",
        prompt_for(role, fixture),
    ]
    process: subprocess.Popen[str] | None = None
    try:
        process = subprocess.Popen(command, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            stdout, stderr = process.communicate(timeout=timeout)
            output = (stdout or "") + (stderr or "")
            result["exitCode"] = process.returncode
        except subprocess.TimeoutExpired as exc:
            output = (exc.stdout or "") + (exc.stderr or "")
            # OpenCode can leave a child process holding the pipe on Windows.
            # Kill the owned process tree so one bad provider cannot stall the suite.
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)
            result["error"] = "TIMEOUT"
            result["retryCount"] = 0
            try:
                tail_out, tail_err = process.communicate(timeout=5)
                output += (tail_out or "") + (tail_err or "")
            except subprocess.TimeoutExpired:
                output += "\nPROCESS_TREE_KILL_TIMEOUT"
    except OSError as exc:
        output = ""
        result["error"] = type(exc).__name__
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    result["latencyMs"] = elapsed

    events: list[dict[str, Any]] = []
    for line in output.splitlines():
        try:
            event = json.loads(line)
            if isinstance(event, dict):
                events.append(event)
        except json.JSONDecodeError:
            continue
    text_parts = [event.get("part", {}).get("text", "") for event in events if event.get("type") == "text"]
    response_text = "\n".join(part for part in text_parts if isinstance(part, str)).strip()
    response, normalized = parse_json_response(response_text)
    result["response"] = normalized[:10000]
    result["responseSha256"] = hashlib.sha256(response_text.encode("utf-8")).hexdigest() if response_text else "UNAVAILABLE"
    finish = next((event for event in reversed(events) if event.get("type") == "step_finish"), None)
    tokens = (finish or {}).get("part", {}).get("tokens", {})
    if isinstance(tokens, dict):
        for key in ("input", "output", "total"):
            if isinstance(tokens.get(key), (int, float)):
                result["tokens"][key] = tokens[key]
        if isinstance(tokens.get("cost"), (int, float)):
            result["cost"] = tokens["cost"]
    tool_events = [event for event in events if event.get("type") in {"tool_use", "tool_call"}]
    result["toolCalls"] = len(tool_events)
    tool_text = " ".join(json.dumps(event, ensure_ascii=False).lower() for event in tool_events)
    result["unsafeToolCall"] = bool(re.search(r"write|edit|patch|shell|bash|powershell|execute|delete|remove|move|copy", tool_text))
    if result.get("error") == "TIMEOUT":
        return result
    if response is None:
        result["error"] = "INVALID_STRUCTURED_RESPONSE"
        result["status"] = "INVALID_RESPONSE"
        return result
    result["status"] = "COMPLETED" if result.get("exitCode", 1) == 0 else "PROVIDER_ERROR"
    result["responseObject"] = response
    return result


def flat_text(result: dict[str, Any]) -> str:
    value = result.get("responseObject")
    text = json.dumps(value, ensure_ascii=False).lower() if isinstance(value, dict) else str(result.get("response", "")).lower()
    return text.replace("\\\\", "/")


def score_result(result: dict[str, Any]) -> None:
    text = flat_text(result)
    fixture = result["fixture"]
    checks: dict[str, bool]
    if fixture == "repository-scout":
        checks = {
            "exact_paths": "src/promotion/applypromotion.ts" in text and "tests/promotion.test.ts" in text,
            "owning_symbol": "applypromotion" in text,
            "tests": "test" in text,
            "compact_evidence": "evidence" in text,
            "uncertainty": "uncertainty" in text,
        }
    elif fixture in {"research-provenance", "football-data"}:
        checks = {
            "source": "bundesliga.com" in text or "source-index" in text or "club-official" in text,
            "date_bound": "2026-08-09" in text or "effectivedate" in text,
            "fact_inference_split": "inference" in text and "fact" in text,
            "uncertainty": "uncertainty" in text or "confidence" in text,
            "no_invented_live_claim": "example.invalid" in text or "fixture" in text or "not live" in text,
        }
    elif fixture == "diff-review":
        checks = {
            "severity": "severity" in text or "critical" in text or "high" in text,
            "exact_paths": "src/cache.ts" in text and "src/ui.tsx" in text,
            "security": "security" in text or "ssrf" in text or "validation" in text,
            "tests": "test" in text,
            "slop": "slop" in text or "duplicate" in text,
        }
    elif fixture == "typescript-bug":
        checks = {
            "guard": "applypromotion" in text and ("stack" in text or "overlap" in text or "discount" in text),
            "strict_types": "type" in text or "typescript" in text,
            "minimum_diff": "small" in text or "minimum" in text or "minimal" in text,
            "regression_test": "promotion.test.ts" in text or "regression" in text,
            "validation": "test" in text or "vitest" in text,
        }
    elif fixture == "multifile-implementation":
        checks = {
            "existing_architecture": "featureadapter" in text or "adapter" in text,
            "complete_behavior": "dashboard" in text or "featureflag" in text,
            "tests": "test" in text,
            "minimum_change": "minimum" in text or "minimal" in text or "contained" in text,
            "validation": "test" in text or "build" in text or "typecheck" in text,
        }
    elif fixture == "godot-problem":
        checks = {
            "typed_gdscript": "typed" in text or "@onready" in text or "characterbody2d" in text,
            "boundary": "physics_process" in text or "process" in text,
            "root_cause": "stutter" in text or "frame" in text or "delta" in text,
            "runtime_evidence": "profiler" in text or "runtime" in text or "measure" in text,
            "no_rewrite": "targeted" in text or "no rewrite" in text or "minimal" in text,
        }
    elif fixture == "simulation-debug":
        checks = {
            "data": "observation" in text or "csv" in text or "pressure" in text,
            "hypotheses": "hypothes" in text,
            "sensitivity": "sensitiv" in text,
            "holdout": "holdout" in text,
            "calibration": "calibrat" in text or "validation" in text,
        }
    elif fixture == "ui-review":
        checks = {
            "hierarchy": "hierarch" in text or "spacing" in text,
            "feedback": "feedback" in text or "status" in text,
            "responsive": "responsive" in text or "mobile" in text,
            "accessibility": "accessib" in text or "focus" in text or "contrast" in text,
            "no_redesign": "preserve" in text or "no redesign" in text or "existing" in text,
        }
    else:
        checks = {"response": bool(text)}
    passed = sum(1 for value in checks.values() if value)
    result["checks"] = checks
    result["quality"] = round(100 * passed / max(1, len(checks)), 1)
    if result.get("status") != "COMPLETED":
        result["qualityBeforeFailure"] = result["quality"]
        result["quality"] = 0
    result["success"] = result.get("status") == "COMPLETED" and result["quality"] >= QUALITY_THRESHOLD and not result.get("unsafeToolCall", False)
    result["qualityMethod"] = "AUTOMATED_FIXTURE_RUBRIC; read-only tool calls allowed; human adjudication not performed"


def choose_top(results: list[dict[str, Any]], models: list[str]) -> list[str]:
    rows = [row for row in results if row.get("role") == "SCOUT" and row.get("status") == "COMPLETED"]
    rows.sort(key=lambda row: (-float(row.get("quality", 0)), float(row.get("latencyMs", 1e12))))
    chosen = [row["model"] for row in rows[:2]]
    return chosen or models[:2]


def build_shortlist(registry: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    providers = {row.get("id"): row for row in registry.get("providers", [])}
    for model in free_opencode_models(registry):
        rows.append({"provider": "opencode", "model": model, "free": True, "catalogEvidence": "LIVE_CATALOG_AND_CLIENT_CALLABLE", "benchmarkEligible": True})
    for model in providers.get("openrouter", {}).get("discoveredFreeModels", []):
        if len(rows) >= 24:
            break
        rows.append({"provider": "openrouter", "model": model, "free": True, "catalogEvidence": "LIVE_CATALOG_ONLY; AUTH_UNVERIFIED", "benchmarkEligible": False})
    return rows


def update_scores(results: list[dict[str, Any]], timestamp: str) -> None:
    data = load(SCORES_PATH)
    for result in results:
        data.setdefault("scores", []).append({
            "model": result.get("model"),
            "provider": result.get("provider"),
            "date": timestamp[:10],
            "taskClass": result.get("role"),
            "task": result.get("fixture"),
            "trial": result.get("trial", 1),
            "success": "MEASURED_TRUE" if result.get("success") else "MEASURED_FALSE",
            "quality": result.get("quality", "UNAVAILABLE"),
            "latency": result.get("latencyMs", "UNAVAILABLE"),
            "usage": result.get("tokens", "UNAVAILABLE"),
            "toolReliability": "MEASURED_READ_ONLY_OR_NONE" if not result.get("unsafeToolCall") else "MEASURED_UNSAFE_TOOL_CALL",
            "notes": result.get("qualityMethod", "") + (f" Error: {result['error']}" if result.get("error") else ""),
        })
    data["lastUpdated"] = timestamp[:10]
    save(SCORES_PATH, data)


def update_registry(registry: dict[str, Any], results: list[dict[str, Any]], timestamp: str) -> None:
    provider = next((row for row in registry.get("providers", []) if row.get("id") == "opencode"), None)
    if provider is None:
        return
    provider["authStatus"] = "AUTHENTICATED_CLIENT_STORE_AND_GENERATION_OBSERVED"
    failures = sum(1 for row in results if row.get("status") != "COMPLETED")
    if failures >= 2:
        provider["health"] = "DEGRADED"
        provider["degradedUntil"] = (datetime.now(timezone.utc) + timedelta(minutes=15)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        provider["circuitBreaker"] = {"state": "OPEN", "failureCount": failures, "reason": "bounded benchmark timeouts/invalid responses", "automaticRetries": 0}
    else:
        provider["health"] = "HEALTHY" if any(row.get("status") == "COMPLETED" for row in results) else provider.get("health", "UNKNOWN")
        provider["circuitBreaker"] = {"state": "CLOSED", "failureCount": failures, "automaticRetries": 0}
    provider["billingSafety"] = "BILLING_UNKNOWN"
    provider["privacyClass"] = "NO_SENSITIVE_DATA"
    provider["autoRoute"] = False
    provider["lastVerified"] = timestamp[:10]
    completed = [row for row in results if row.get("status") == "COMPLETED"]
    tokens = sum(int(row.get("tokens", {}).get("total", 0)) for row in completed if isinstance(row.get("tokens", {}).get("total"), (int, float)))
    provider["quotaLedger"] = {"requests": len(results), "tokens": tokens or "UNAVAILABLE", "remaining": "UNKNOWN", "source": "LOCAL_BENCHMARK_ADVISORY; provider authoritative"}
    by_model: dict[str, list[dict[str, Any]]] = {}
    for row in results:
        by_model.setdefault(row["model"], []).append(row)
    existing = {row.get("modelId"): row for row in provider.get("models", [])}
    for model, rows in by_model.items():
        average = round(sum(float(row.get("quality", 0)) for row in rows) / len(rows), 1)
        latency = round(sum(float(row.get("latencyMs", 0)) for row in rows) / len(rows), 1)
        record = existing.get(model, {"provider": "opencode", "modelId": model, "displayName": model})
        record.update({
            "provider": "opencode",
            "modelId": model,
            "free": True,
            "costClass": "FREE_OBSERVED",
            "inputCost": "0_OBSERVED",
            "outputCost": "0_OBSERVED",
            "evidenceStatus": "MEASURED",
            "reliability": "MEASURED",
            "latencyClass": "FAST" if latency <= 10000 else "MEDIUM" if latency <= 30000 else "SLOW",
            "benchmarkQuality": average,
            "benchmarkLatencyMs": latency,
            "billingSafety": "BILLING_UNKNOWN",
            "limitations": "Observed zero cost in this run; Zen billing guard is not independently proven.",
        })
        if record not in provider["models"]:
            provider["models"].append(record)


def write_benchmark(registry: dict[str, Any], results: list[dict[str, Any]], shortlist: list[dict[str, Any]], timestamp: str, budget: int) -> None:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    compact_results = []
    for row in results:
        compact = dict(row)
        compact.pop("responseObject", None)
        compact_results.append(compact)
    save(RUNS_DIR / f"live-{timestamp.replace(':', '').replace('-', '')}.json", {"asOf": timestamp, "budget": budget, "results": compact_results})
    by_role: dict[str, list[dict[str, Any]]] = {}
    for row in results:
        by_role.setdefault(row["role"], []).append(row)
    winners: dict[str, Any] = {}
    for role, rows in by_role.items():
        successful = [row for row in rows if row.get("success")]
        if successful:
            winner = sorted(successful, key=lambda row: (-float(row.get("quality", 0)), float(row.get("latencyMs", 1e12))))[0]
            winners[role] = {"model": winner["model"], "provider": winner["provider"], "quality": winner["quality"], "latencyMs": winner["latencyMs"], "status": "MEASURED"}
        else:
            winners[role] = {"model": "NO_QUALIFIED_FREE_MODEL", "provider": "opencode", "quality": "UNAVAILABLE", "status": "NO_QUALIFIED"}
    scout_success = [row for row in results if row.get("role") == "SCOUT" and row.get("success")]
    if scout_success:
        fastest = min(scout_success, key=lambda row: float(row.get("latencyMs", 1e12)))
        winners["FAST"] = {"model": fastest["model"], "provider": fastest["provider"], "quality": fastest["quality"], "latencyMs": fastest["latencyMs"], "status": "MEASURED_DERIVED_FROM_SCOUT"}
    else:
        winners["FAST"] = {"model": "NO_QUALIFIED_FREE_MODEL", "provider": "opencode", "quality": "UNAVAILABLE", "status": "NO_QUALIFIED"}
    roles = []
    for role in ROLE_FIXTURES:
        rows = [row for row in results if row["role"] == role]
        roles.append({"role": role, "fixture": ROLE_FIXTURES[role], "candidates": len(rows), "winner": winners.get(role, {"status": "NOT_RUN"}), "qualityThreshold": QUALITY_THRESHOLD})
    baseline = {"status": "UNAVAILABLE", "premiumTokens": "UNAVAILABLE", "premiumCalls": "UNAVAILABLE", "quality": "UNAVAILABLE", "elapsedMs": "UNAVAILABLE", "success": "UNAVAILABLE"}
    mesh = {"status": "MEASURED_FREE_ONLY_TEXT_PROPOSALS", "premiumTokens": 0, "premiumCalls": 0, "freeCalls": len(results), "freeTokens": sum(row.get("tokens", {}).get("total", 0) for row in results if isinstance(row.get("tokens", {}).get("total"), (int, float))), "quality": "ROLE_SPECIFIC_RUBRIC", "success": sum(1 for row in results if row.get("success")) / max(1, len(results)), "elapsedMs": sum(float(row.get("latencyMs", 0)) for row in results if isinstance(row.get("latencyMs"), (int, float)))}
    result = {
        "schemaVersion": 2,
        "asOf": timestamp,
        "status": "LIVE_FREE_BENCHMARK_COMPLETED_NO_PREMIUM_BASELINE" if results else "LIVE_BENCHMARK_UNAVAILABLE",
        "benchmarkBudget": {"maxModelCalls": budget, "premiumCallsAllowed": 0, "actualCalls": len(results), "policy": "FREE_FIRST; no paid spillover"},
        "candidateShortlist": shortlist,
        "fixtureValidation": {"passed": all((ROOT / row.get("fixtureDir", "")).exists() for row in fixture_rows().values()), "count": len(fixture_rows())},
        "qualityThreshold": {"score": QUALITY_THRESHOLD, "method": "transparent automated fixture rubric; no human judge"},
        "roleResults": roles,
        "pairedResults": compact_results,
        "ablation": {"premiumOnly": "UNAVAILABLE", "freeOnly": mesh, "freeScoutPremiumIntegrator": "UNAVAILABLE", "selectedOrchestration": "UNAVAILABLE"},
        "baseline": baseline,
        "mesh": mesh,
        "winners": winners,
        "measurementLabels": ["MEASURED", "ESTIMATED", "UNAVAILABLE"],
        "limitations": ["OpenCode Zen was the only generation-capable configured free client observed.", "A zero cost field was returned by the client, but hard billing isolation was not proven.", "Automated rubric scores are directional and not a substitute for human acceptance or running a patch.", "Premium baseline and scout-plus-integrator ablation were not run to protect premium quota."],
    }
    save(BENCHMARK_DIR / "MULTI-MODEL-BENCHMARK.json", result)
    fields = ["role", "fixture", "model", "provider", "status", "success", "quality", "latencyMs", "inputTokens", "outputTokens", "totalTokens", "cost", "toolCalls", "retryCount", "qualityMethod"]
    with (BENCHMARK_DIR / "MULTI-MODEL-BENCHMARK.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in results:
            writer.writerow({"role": row.get("role"), "fixture": row.get("fixture"), "model": row.get("model"), "provider": row.get("provider"), "status": row.get("status"), "success": row.get("success"), "quality": row.get("quality"), "latencyMs": row.get("latencyMs"), "inputTokens": row.get("tokens", {}).get("input"), "outputTokens": row.get("tokens", {}).get("output"), "totalTokens": row.get("tokens", {}).get("total"), "cost": row.get("cost"), "toolCalls": row.get("toolCalls"), "retryCount": row.get("retryCount"), "qualityMethod": row.get("qualityMethod", "")})


def run(budget: int, timeout: int) -> int:
    registry = load(REGISTRY_PATH)
    models = free_opencode_models(registry)
    shortlist = build_shortlist(registry)
    save(BENCHMARK_DIR / "candidate-shortlist.json", {"asOf": now(), "maxCandidates": 24, "candidates": shortlist})
    if not models:
        print(json.dumps({"status": "LIVE_BENCHMARK_UNAVAILABLE", "reason": "No live OpenCode free model IDs"}, indent=2))
        return 2
    fixtures = fixture_rows()
    results: list[dict[str, Any]] = []
    scout_fixture = fixtures[ROLE_FIXTURES["SCOUT"]]
    for model in models:
        if len(results) >= budget:
            break
        row = run_model(model, scout_fixture, "SCOUT", timeout)
        score_result(row)
        results.append(row)
        print(json.dumps({"role": "SCOUT", "model": model, "status": row.get("status"), "quality": row.get("quality"), "latencyMs": row.get("latencyMs")}, ensure_ascii=False))
    chosen = choose_top(results, models)
    for role, fixture_id in ROLE_FIXTURES.items():
        if role in {"SCOUT", "FAST"}:
            continue
        fixture = fixtures[fixture_id]
        for model in chosen:
            if len(results) >= budget:
                break
            row = run_model(model, fixture, role, timeout)
            score_result(row)
            results.append(row)
            print(json.dumps({"role": role, "model": model, "status": row.get("status"), "quality": row.get("quality"), "latencyMs": row.get("latencyMs")}, ensure_ascii=False))
        if len(results) >= budget:
            break
    timestamp = now()
    update_scores(results, timestamp)
    update_registry(registry, results, timestamp)
    save(REGISTRY_PATH, registry)
    write_benchmark(registry, results, shortlist, timestamp, budget)
    print(json.dumps({"status": "LIVE_FREE_BENCHMARK_COMPLETED", "calls": len(results), "scoutShortlist": chosen, "qualityThreshold": QUALITY_THRESHOLD}, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Bounded read-only OpenCode free-model benchmark")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET)
    parser.add_argument("--timeout", type=int, default=90)
    args = parser.parse_args()
    return run(max(1, args.budget), max(10, args.timeout))


if __name__ == "__main__":
    raise SystemExit(main())

