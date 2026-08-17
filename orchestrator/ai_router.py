#!/usr/bin/env python3
"""Small, explainable AI-HQ routing CLI.

The router recommends existing clients. It is intentionally not an agent
runtime, patch engine, background service, or billing proxy.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "orchestrator" / "config.json"
REGISTRY_PATH = ROOT / "providers" / "provider-registry.json"
SCORES_PATH = ROOT / "models" / "model-scores.json"
BENCHMARK_DIR = ROOT / "benchmarks"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def save_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def load_state() -> tuple[dict[str, Any], dict[str, Any]]:
    return load_json(CONFIG_PATH), load_json(REGISTRY_PATH)


def command_available(name: str) -> bool:
    return shutil.which(name) is not None


def env_present(names: list[str]) -> bool:
    return any(bool(os.environ.get(name)) for name in names)


def provider_map(registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in registry.get("providers", []) if isinstance(row, dict) and row.get("id")}


def circuit_open(provider: dict[str, Any]) -> bool:
    until = provider.get("degradedUntil")
    return isinstance(until, str) and until > utc_now()


def model_rows(registry: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for provider in registry.get("providers", []):
        for model in provider.get("models", []):
            if isinstance(model, dict):
                row = dict(model)
                row.setdefault("provider", provider.get("id"))
                row.setdefault("providerHealth", provider.get("health", "UNKNOWN"))
                row.setdefault("providerAutoRoute", provider.get("autoRoute", False))
                rows.append(row)
    return rows


def infer_class(task: str, mode: str | None) -> tuple[str, str, str]:
    text = task.lower()
    if mode:
        normalized = mode.upper().replace("-", "_")
        aliases = {
            "SCOUT": "SCOUT_FREE",
            "FAST": "FAST_FREE",
            "RESEARCH": "RESEARCH_FREE",
            "BUILD": "BUILD_BALANCED",
            "NORMAL": "BUILD_BALANCED",
            "HARD": "DEEP",
            "DEEP": "DEEP",
            "REVIEW": "REVIEW_FREE",
            "LONG": "LONG",
        }
        route = aliases.get(normalized, normalized)
    elif any(token in text for token in ("rename ", "typo", "one-line", "one line", "known constant", "format this")):
        route = "DIRECT"
    elif any(token in text for token in ("find where", "locate ", "where does", "map the repo", "repository reconnaissance")):
        route = "SCOUT_FREE"
    elif any(token in text for token in ("research", "current ", "sources", "transfers", "provenance", "latest")):
        route = "RESEARCH_FREE"
    elif any(token in text for token in ("review", "diff", "audit")):
        route = "REVIEW_FREE"
    elif any(token in text for token in ("architecture", "calibrate", "simulation", "hard debug", "after two attempts", "subtle")):
        route = "DEEP"
    elif any(token in text for token in ("large context", "whole repository", "long document")):
        route = "LONG"
    else:
        route = "BUILD_BALANCED"

    risk = "LOW" if route in {"DIRECT", "FAST_FREE", "SCOUT_FREE"} else "MEDIUM"
    if route in {"DEEP", "LONG"}:
        risk = "HIGH"
    context = "SMALL" if route in {"DIRECT", "FAST_FREE"} else "TARGETED"
    if route in {"RESEARCH_FREE", "LONG"}:
        context = "LARGE"
    return route, risk, context


def skills_for(task: str, route: str) -> list[str]:
    text = task.lower()
    selected: list[str] = []
    if route == "DIRECT":
        return selected
    if route in {"SCOUT_FREE", "LONG"}:
        selected.append("repo-scout")
    if route == "RESEARCH_FREE" or any(token in text for token in ("source", "current", "transfer", "provenance")):
        selected.append("research-provenance")
    if any(token in text for token in ("why", "randomly fail", "debug", "broken", "regression")):
        selected.append("root-cause-debug")
    if route == "REVIEW_FREE":
        selected.append("diff-review")
    if any(token in text for token in ("test", "coverage", "flaky")):
        selected.append("test-router")
    if any(token in text for token in ("budget", "context", "whole repo")):
        selected.append("context-budget")
    if any(token in text for token in ("godot", "gdscript")):
        selected.append("godot")
    if any(token in text for token in ("typescript", "react", "tauri", "javascript")):
        selected.append("typescript")
    if any(token in text for token in ("ui", "interface", "frontend", "visual")):
        selected.append("ui-quality")
    if any(token in text for token in ("football", "squad", "transfer")):
        selected.append("football-data-provenance")
    if any(token in text for token in ("simulation", "calibrate", "shot generation")):
        selected.append("simulation-calibration")
    if any(token in text for token in ("data", "integrity", "schema")):
        selected.append("data-integrity")
    return list(dict.fromkeys(selected))


def model_score(row: dict[str, Any], route: str, providers: dict[str, dict[str, Any]]) -> tuple[float, dict[str, float]]:
    provider = providers.get(row.get("provider", ""), {})
    role_fit = 1.0 if route in row.get("bestRoles", []) else 0.0
    free_fit = 1.0 if row.get("free") and route.endswith("FREE") else 0.0
    health_fit = {"HEALTHY": 1.0, "CATALOG_REACHABLE": 0.7, "UNKNOWN": 0.25, "DEGRADED": 0.0}.get(provider.get("health"), 0.0)
    evidence_fit = {"MEASURED": 1.0, "DOCUMENTED": 0.7, "CATALOG": 0.45, "UNAVAILABLE": 0.0}.get(row.get("evidenceStatus", "CATALOG"), 0.3)
    availability = 1.0 if provider.get("autoRoute") else 0.0
    score = role_fit * 5 + free_fit * 2 + health_fit * 2 + evidence_fit + availability
    return score, {"roleFit": role_fit, "freeFit": free_fit, "healthFit": health_fit, "evidenceFit": evidence_fit, "autoRoute": availability}


def find_model(registry: dict[str, Any], route: str) -> tuple[dict[str, Any] | None, dict[str, float]]:
    providers = provider_map(registry)
    candidates = []
    for row in model_rows(registry):
        if route not in row.get("bestRoles", []):
            continue
        if route.endswith("FREE") and row.get("evidenceStatus") != "MEASURED":
            continue
        provider = providers.get(row.get("provider", ""), {})
        if circuit_open(provider):
            continue
        discovered = provider.get("discoveredFreeModels", [])
        if row.get("free") and discovered and provider.get("health") == "CATALOG_REACHABLE" and row.get("modelId") not in discovered:
            continue
        candidates.append(row)
    if route.endswith("FREE"):
        candidates = [row for row in candidates if row.get("free")]
    ranked = sorted(((model_score(row, route, providers), row) for row in candidates), key=lambda item: item[0][0], reverse=True)
    return (ranked[0][1], ranked[0][0][1]) if ranked else (None, {})


def build_route(task: str, mode: str | None, policy: str, registry: dict[str, Any]) -> dict[str, Any]:
    route, risk, context = infer_class(task, mode)
    if policy == "PREMIUM_ONLY" and route != "DIRECT":
        route = "DEEP"
    elif policy == "FREE_PREFERRED" and route == "BUILD_BALANCED":
        route = "BUILD_FREE"
    skills = skills_for(task, route)
    providers = provider_map(registry)
    if route == "DIRECT":
        return {
            "taskClass": "DIRECT_NARROW",
            "route": route,
            "risk": risk,
            "selectedClient": "Cursor",
            "selectedProvider": "subscription",
            "selectedModel": "Auto / Inline",
            "why": "Known narrow work does not justify orchestration overhead.",
            "freeOrPremium": "SUBSCRIPTION_INCLUDED",
            "skill": skills,
            "fallback": "Cursor Tab",
            "contextBudget": context,
            "execution": "UNCHANGED_DAILY_WORKFLOW",
            "autoRouteAllowed": True,
            "policy": policy,
        }

    if route in {"BUILD_BALANCED", "DEEP", "LONG"}:
        if route == "BUILD_BALANCED":
            client, provider, model, premium, fallback, why = "Cursor", "subscription", "Auto /build", "SUBSCRIPTION_INCLUDED", "Codex GPT-5.6 Sol Medium", "Preserve the proven normal workflow; use free evidence only when explicitly requested."
        elif route == "DEEP":
            client, provider, model, premium, fallback, why = "Codex", "subscription", "GPT-5.6 Terra Medium", "SUBSCRIPTION_INCLUDED", "GPT-5.6 Sol Medium", "The final four-task real-project battery was 4/4 for Terra versus 3/4 for Sol; use Terra when task failure is unacceptable."
        else:
            client, provider, model, premium, fallback, why = "Codex", "subscription", "GPT-5.6 Terra Medium", "SUBSCRIPTION_INCLUDED", "GPT-5.6 Sol Medium", "Terra completed all four bounded real-project tasks; prefer the robust route for long autonomous work."
        return {
            "taskClass": route,
            "route": route,
            "risk": risk,
            "selectedClient": client,
            "selectedProvider": provider,
            "selectedModel": model,
            "why": why,
            "freeOrPremium": premium,
            "skill": skills,
            "fallback": fallback,
            "contextBudget": context,
            "execution": "EXPLICIT_CLIENT_HANDOFF",
            "autoRouteAllowed": False if route in {"DEEP", "LONG"} else True,
            "policy": policy,
        }

    row, breakdown = find_model(registry, route)
    if row:
        provider = providers.get(row.get("provider", ""), {})
        auto_allowed = bool(provider.get("autoRoute")) and provider.get("billingMode") in {"HARD_FREE", "SUBSCRIPTION_INCLUDED"} and provider.get("billingSafety") in {"SAFE_FREE", "SAFE_INCLUDED"}
        selected_provider = row.get("provider")
        selected_model = row.get("modelId")
        evidence = row.get("evidenceStatus", "CATALOG")
    else:
        auto_allowed = False
        selected_provider = "UNKNOWN"
        selected_model = "UNKNOWN"
        evidence = "UNAVAILABLE"
        breakdown = {}
    fallback = "Cursor Auto /scout" if route == "SCOUT_FREE" else "Cursor Auto /build"
    return {
        "taskClass": route,
        "route": route,
        "risk": risk,
        "selectedClient": provider.get("client", "recommendation-only") if row else "recommendation-only",
        "selectedProvider": selected_provider,
        "selectedModel": selected_model,
        "why": ("Use the recent paired-fixture winner for this role; automatic execution remains blocked until the provider has a hard zero-spend guard." if evidence == "MEASURED" else "Use a catalog/documented free-capacity candidate for bounded discovery; quality is not yet empirically qualified.") if row else "No eligible free candidate is currently evidenced.",
        "freeOrPremium": "FREE",
        "skill": skills,
        "fallback": fallback,
        "contextBudget": context,
        "execution": "RECOMMENDATION_ONLY" if not auto_allowed else "EXPLICIT_CLIENT_HANDOFF",
        "autoRouteAllowed": auto_allowed,
        "policy": policy,
        "evidenceStatus": evidence,
        "scoreBreakdown": breakdown,
    }


def print_route(route: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(route, indent=2, ensure_ascii=False))
        return
    print(f"ROUTE: {route['route']}  RISK: {route['risk']}  POLICY: {route['policy']}")
    print(f"CLIENT: {route['selectedClient']}  PROVIDER: {route['selectedProvider']}  MODEL: {route['selectedModel']}")
    print(f"COST: {route['freeOrPremium']}  EXECUTION: {route['execution']}  AUTO: {route['autoRouteAllowed']}")
    print(f"SKILLS: {', '.join(route['skill']) or 'none'}")
    print(f"FALLBACK: {route['fallback']}")
    print(f"WHY: {route['why']}")


def cmd_route(args: argparse.Namespace) -> int:
    config, registry = load_state()
    policy = (args.policy or config.get("defaultPolicy", "BALANCED")).upper()
    route = build_route(args.task, args.mode, policy, registry)
    print_route(route, args.json)
    if getattr(args, "shadow", False):
        record_shadow_route(args.task, route)
    return 0


def record_shadow_route(task: str, route: dict[str, Any]) -> None:
    """Record a recommendation without retaining task text or invoking a client."""
    path = BENCHMARK_DIR / "shadow-routes.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": utc_now(),
        "taskSha256": hashlib.sha256(task.encode("utf-8")).hexdigest(),
        "route": route.get("route"),
        "risk": route.get("risk"),
        "selectedProvider": route.get("selectedProvider"),
        "selectedModel": route.get("selectedModel"),
        "freeOrPremium": route.get("freeOrPremium"),
        "execution": route.get("execution"),
        "policy": route.get("policy"),
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def cmd_models(args: argparse.Namespace) -> int:
    _, registry = load_state()
    rows = model_rows(registry)
    if not args.all:
        rows = [row for row in rows if row.get("curated", False) or row.get("bestRoles")]
    else:
        known = {(row.get("provider"), row.get("modelId")) for row in rows}
        for provider in registry.get("providers", []):
            for model_id in provider.get("discoveredModelIds", []):
                key = (provider.get("id"), model_id)
                if key not in known:
                    rows.append({"provider": provider.get("id"), "modelId": model_id, "free": model_id in provider.get("discoveredFreeModels", []), "bestRoles": [], "evidenceStatus": "CATALOG", "latencyClass": "UNKNOWN", "context": "UNKNOWN"})
                    known.add(key)
    print("ROLE\tMODEL\tPROVIDER\tFREE\tQUALITY\tSPEED\tCONTEXT\tHEALTH")
    providers = provider_map(registry)
    for row in rows:
        roles = ",".join(row.get("bestRoles", [])) or "-"
        print("{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}".format(roles, row.get("modelId", "UNKNOWN"), row.get("provider", "UNKNOWN"), "YES" if row.get("free") else "NO", row.get("evidenceStatus", "UNKNOWN"), row.get("latencyClass", "UNKNOWN"), row.get("context", "UNKNOWN"), providers.get(row.get("provider"), {}).get("health", "UNKNOWN")))
    return 0


def cmd_health(args: argparse.Namespace) -> int:
    _, registry = load_state()
    print("PROVIDER\tAUTH\tHEALTH\tFREE?\tMODELS\tQUOTA\tRESET\tDEGRADED UNTIL\tLAST CHECK")
    for provider in registry.get("providers", []):
        print("{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}".format(provider.get("displayName", provider.get("id")), provider.get("authStatus", "UNKNOWN"), provider.get("health", "UNKNOWN"), provider.get("freeStatus", "UNKNOWN"), provider.get("discoveredCount", len(provider.get("models", []))), provider.get("freeQuota", "UNKNOWN"), provider.get("quotaReset", "UNKNOWN"), provider.get("degradedUntil", "-"), provider.get("lastChecked", provider.get("lastVerified", "UNKNOWN"))))
    return 0


def cmd_quota(args: argparse.Namespace) -> int:
    _, registry = load_state()
    rows = []
    for provider in registry.get("providers", []):
        rows.append({"provider": provider.get("id"), "requests": provider.get("quotaLedger", {}).get("requests", "UNKNOWN"), "tokens": provider.get("quotaLedger", {}).get("tokens", "UNKNOWN"), "remaining": provider.get("quotaLedger", {}).get("remaining", "UNKNOWN"), "reset": provider.get("quotaReset", "UNKNOWN"), "source": provider.get("quotaLedger", {}).get("source", "UNKNOWN")})
    print(json.dumps({"asOf": utc_now(), "sourcePolicy": "provider dashboards/API are authoritative; local counters are advisory", "providers": rows}, indent=2))
    return 0


def http_json(url: str, env_names: list[str], timeout: int) -> tuple[int | None, dict[str, Any] | None, str | None]:
    headers = {"User-Agent": "AI-HQ-Router/1.0"}
    key = next((os.environ.get(name) for name in env_names if os.environ.get(name)), None)
    if key:
        headers["Authorization"] = f"Bearer {key}"
        headers["x-api-key"] = key
        headers["x-goog-api-key"] = key
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(2_000_000)
            return response.status, json.loads(body.decode("utf-8")), None
    except urllib.error.HTTPError as exc:
        return exc.code, None, f"HTTP_{exc.code}"
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return None, None, type(exc).__name__


def cmd_refresh(args: argparse.Namespace) -> int:
    config, registry = load_state()
    providers = provider_map(registry)
    timeout = int(config.get("catalogTimeoutSeconds", 12))
    refreshed = utc_now()
    for provider in registry.get("providers", []):
        endpoint = provider.get("catalogEndpoint")
        if not endpoint:
            continue
        was_circuit_open = circuit_open(provider)
        status, payload, error = http_json(endpoint, provider.get("authEnv", []), timeout)
        provider["lastChecked"] = refreshed
        provider["catalogStatus"] = status if status is not None else error
        if payload is None:
            if status in {401, 403}:
                provider["health"] = "AUTH_REQUIRED"
            elif status == 410:
                provider["health"] = "MODEL_CATALOG_REMOVED"
            else:
                provider["health"] = "UNREACHABLE" if status is None else "CATALOG_ERROR"
            continue
        rows = payload.get("data", payload if isinstance(payload, list) else [])
        if not isinstance(rows, list):
            provider["health"] = "CATALOG_ERROR"
            continue
        ids = [row.get("id") for row in rows if isinstance(row, dict) and row.get("id")]
        free_ids = [mid for row, mid in ((row, row.get("id")) for row in rows if isinstance(row, dict)) if mid and (":free" in mid.lower() or "free" in mid.lower() or row.get("pricing", {}).get("prompt") == "0")]
        provider["discoveredCount"] = len(ids)
        provider["discoveredModelIds"] = ids[:500]
        provider["discoveredFreeModels"] = free_ids[:80]
        provider["health"] = "CATALOG_REACHABLE"
        if was_circuit_open:
            provider["health"] = "DEGRADED"
        provider["catalogRefreshed"] = refreshed
        if provider.get("id") == "opencode":
            provider["freeStatus"] = "FREE_MODELS_OBSERVED"
    registry["lastRefresh"] = refreshed
    save_json(REGISTRY_PATH, registry)
    print(json.dumps({"refreshed": refreshed, "providers": [{"id": p.get("id"), "status": p.get("catalogStatus"), "health": p.get("health"), "models": p.get("discoveredCount", "UNKNOWN"), "freeModels": len(p.get("discoveredFreeModels", []))} for p in registry.get("providers", [])]}, indent=2))
    return 0


def fixture_files() -> list[Path]:
    return sorted((BENCHMARK_DIR / "fixtures").glob("*.json"))


def cmd_benchmark(args: argparse.Namespace) -> int:
    if getattr(args, "live", False):
        script = ROOT / "orchestrator" / "live_benchmark.py"
        completed = subprocess.run([sys.executable, str(script), "--budget", str(args.budget), "--timeout", str(args.timeout)], cwd=str(ROOT), check=False)
        return completed.returncode
    _, registry = load_state()
    start = time.perf_counter()
    fixtures = []
    invalid: list[str] = []
    for path in fixture_files():
        try:
            value = load_json(path)
            required = {"id", "taskClass", "prompt", "rubric"}
            if not required.issubset(value):
                invalid.append(path.name)
            else:
                fixtures.append(value)
        except (OSError, ValueError, json.JSONDecodeError):
            invalid.append(path.name)
    runs = []
    for fixture in fixtures:
        route = build_route(fixture["prompt"], fixture.get("route"), "BALANCED", registry)
        runs.append({"fixture": fixture["id"], "taskClass": fixture["taskClass"], "baseline": {"status": "UNAVAILABLE", "premiumTokens": "UNAVAILABLE", "quality": "UNAVAILABLE"}, "orchestrated": {"status": "UNAVAILABLE", "premiumTokens": "UNAVAILABLE", "quality": "UNAVAILABLE"}, "routeDryRun": route, "notes": "No paired model execution was performed; this is not a quality claim."})
    elapsed_ms = round((time.perf_counter() - start) * 1000, 3)
    result = {"schemaVersion": 1, "asOf": utc_now(), "status": "FIXTURES_VALIDATED_MODEL_RUNS_UNAVAILABLE", "measurementLabels": ["MEASURED", "ESTIMATED", "UNAVAILABLE"], "fixtureValidation": {"passed": len(invalid) == 0, "count": len(fixtures), "invalid": invalid}, "routerOverheadMs": {"status": "MEASURED", "value": elapsed_ms}, "pairedResults": runs, "ablation": {"premiumOnly": "UNAVAILABLE", "freeOnly": "UNAVAILABLE", "freeScoutPremiumIntegrator": "UNAVAILABLE", "selectedOrchestration": "UNAVAILABLE"}, "requiredMetrics": {"premiumTokensPerSuccessfulTask": "UNAVAILABLE", "premiumCostPerSuccessfulTask": "UNAVAILABLE", "taskSuccess": "UNAVAILABLE", "quality": "UNAVAILABLE", "elapsed": "UNAVAILABLE"}}
    save_json(BENCHMARK_DIR / "MULTI-MODEL-BENCHMARK.json", result)
    csv_fields = ["fixture", "taskClass", "baselineStatus", "orchestratedStatus", "route", "selectedProvider", "selectedModel", "premiumInputTokensBefore", "premiumOutputTokensBefore", "premiumInputTokensAfter", "premiumOutputTokensAfter", "freeTokensAfter", "premiumCallsBefore", "premiumCallsAfter", "totalTokensBefore", "totalTokensAfter", "taskSuccessBefore", "taskSuccessAfter", "qualityBefore", "qualityAfter", "elapsedBeforeMs", "elapsedAfterMs", "retries", "filesRead", "validationQuality", "diffSize", "slopFindings", "routerOverheadMs"]
    with (BENCHMARK_DIR / "MULTI-MODEL-BENCHMARK.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields)
        writer.writeheader()
        for row in runs:
            unavailable = "UNAVAILABLE"
            writer.writerow({"fixture": row["fixture"], "taskClass": row["taskClass"], "baselineStatus": row["baseline"]["status"], "orchestratedStatus": row["orchestrated"]["status"], "route": row["routeDryRun"]["route"], "selectedProvider": row["routeDryRun"]["selectedProvider"], "selectedModel": row["routeDryRun"]["selectedModel"], "premiumInputTokensBefore": unavailable, "premiumOutputTokensBefore": unavailable, "premiumInputTokensAfter": unavailable, "premiumOutputTokensAfter": unavailable, "freeTokensAfter": unavailable, "premiumCallsBefore": unavailable, "premiumCallsAfter": unavailable, "totalTokensBefore": unavailable, "totalTokensAfter": unavailable, "taskSuccessBefore": unavailable, "taskSuccessAfter": unavailable, "qualityBefore": unavailable, "qualityAfter": unavailable, "elapsedBeforeMs": unavailable, "elapsedAfterMs": unavailable, "retries": unavailable, "filesRead": unavailable, "validationQuality": unavailable, "diffSize": unavailable, "slopFindings": unavailable, "routerOverheadMs": elapsed_ms})
    print(json.dumps(result, indent=2))
    return 0 if not invalid else 2


def cmd_run(args: argparse.Namespace) -> int:
    config, registry = load_state()
    route = build_route(args.task, args.mode, (args.policy or config.get("defaultPolicy", "BALANCED")).upper(), registry)
    print_route(route, args.json)
    if getattr(args, "shadow", False):
        record_shadow_route(args.task, route)
    if not args.execute:
        print("DRY RUN: no client launched")
        return 0
    if not route.get("autoRouteAllowed"):
        print("EXECUTION BLOCKED: route lacks a verified hard-free or explicitly authorized client path.", file=sys.stderr)
        return 3
    if route.get("freeOrPremium") != "FREE" and not args.allow_premium:
        print("EXECUTION BLOCKED: add --allow-premium for a subscription/premium route.", file=sys.stderr)
        return 3
    client = route.get("selectedClient", "")
    if route.get("freeOrPremium") == "FREE" and client in {"OpenCode", "Cline CLI", "Cline"}:
        print("EXECUTION BLOCKED: free-client model binding is recommendation-only; launch the selected client manually after verifying its model and billing guard.", file=sys.stderr)
        return 3
    executable = {"OpenCode": "opencode", "Cline": "cline", "Codex": "codex", "Cursor": "cursor"}.get(client)
    if not executable or not command_available(executable):
        print(f"EXECUTION BLOCKED: client not installed or unsupported: {client}", file=sys.stderr)
        return 3
    if client == "Cursor":
        print("Cursor handoff is interactive; open the repository and use the preserved daily route.")
        return 0
    command = [executable, args.task]
    if client == "Codex":
        command = [executable, "--sandbox", "workspace-write", args.task]
    completed = subprocess.run(command, cwd=str(Path(args.repo).resolve()), check=False)
    return completed.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai", description="Optional AI-HQ multi-model router")
    sub = parser.add_subparsers(dest="command", required=True)
    route = sub.add_parser("route", help="recommend a route without calling a model")
    route.add_argument("task")
    route.add_argument("--mode")
    route.add_argument("--policy", choices=["FREE_PREFERRED", "BALANCED", "QUALITY_FIRST", "PREMIUM_ONLY"])
    route.add_argument("--json", action="store_true")
    route.add_argument("--shadow", action="store_true", help="record a hashed recommendation without invoking a model")
    route.set_defaults(func=cmd_route)
    models = sub.add_parser("models", help="show curated live/catalog model records")
    models.add_argument("--all", action="store_true")
    models.set_defaults(func=cmd_models)
    health = sub.add_parser("health", help="show provider health without generation")
    health.set_defaults(func=cmd_health)
    quota = sub.add_parser("quota", help="show the advisory quota ledger")
    quota.set_defaults(func=cmd_quota)
    refresh = sub.add_parser("refresh", help="refresh safe provider catalogs once")
    refresh.set_defaults(func=cmd_refresh)
    benchmark = sub.add_parser("benchmark", help="validate fixtures and record honest benchmark availability")
    benchmark.add_argument("--live", action="store_true", help="run the bounded read-only live free-model benchmark")
    benchmark.add_argument("--budget", type=int, default=26, help="maximum live model calls; premium calls are never allowed")
    benchmark.add_argument("--timeout", type=int, default=45, help="per-call timeout in seconds")
    benchmark.set_defaults(func=cmd_benchmark)
    run = sub.add_parser("run", help="recommend, then optionally launch an existing client")
    run.add_argument("task")
    run.add_argument("--mode")
    run.add_argument("--policy", choices=["FREE_PREFERRED", "BALANCED", "QUALITY_FIRST", "PREMIUM_ONLY"])
    run.add_argument("--repo", default=str(Path.cwd()))
    run.add_argument("--execute", action="store_true")
    run.add_argument("--allow-premium", action="store_true")
    run.add_argument("--json", action="store_true")
    run.add_argument("--shadow", action="store_true", help="record a hashed recommendation without launching a client")
    run.set_defaults(func=cmd_run)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
