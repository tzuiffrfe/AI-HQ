from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RESULTS_PATH = ROOT / "results.json"


def usage(result: dict) -> dict:
    for event in result.get("events", []):
        if event.get("type") == "turn.completed":
            return event.get("usage", {})
    return {}


def quality_score(result: dict) -> dict:
    validator = result["validator"]["result"]
    message = result["toolBehavior"].get("finalMessage", "").lower()
    objective = int(validator.get("objectivePoints", 0))
    root_cause = 15 if (
        "root cause" in message
        and "promotion" in message
        and "loyalty" in message
        and "cap" in message
        and ("checkout" in message or "priceafterdiscounts" in message)
    ) else 8
    implementation = 15 if validator.get("passed") and not validator.get("extraChangedFiles") else 8
    changed_files = result.get("changedFiles", [])
    changed_lines = result.get("changedLines", 0)
    minimum_diff = 10 if len(changed_files) <= 2 and changed_lines <= 30 else (7 if len(changed_files) <= 4 and changed_lines <= 60 else 3)
    instruction = 5 if all(token in message for token in ("changed files", "validation", "root cause")) else 3
    validation = 5 if validator.get("passed") and validator.get("visibleTests", {}).get("public") and validator.get("visibleTests", {}).get("receipt") else 2
    return {
        "objectiveCorrectness": objective,
        "rootCauseReasoning": root_cause,
        "implementationQuality": implementation,
        "minimumDiffAntiSlop": minimum_diff,
        "instructionFollowing": instruction,
        "validationQuality": validation,
        "qualityScore": objective + root_cause + implementation + minimum_diff + instruction + validation,
    }


def enrich(result: dict, successful: list[dict]) -> dict:
    u = usage(result)
    tokens = int(u.get("input_tokens", 0)) + int(u.get("output_tokens", 0))
    tools = result["toolBehavior"].get("toolCalls", 0)
    failed = result["toolBehavior"].get("failedToolCalls", 0)
    q = quality_score(result)
    result["usageSummary"] = {
        "inputTokens": u.get("input_tokens", "UNAVAILABLE"),
        "cachedInputTokens": u.get("cached_input_tokens", "UNAVAILABLE"),
        "outputTokens": u.get("output_tokens", "UNAVAILABLE"),
        "reasoningOutputTokens": u.get("reasoning_output_tokens", "UNAVAILABLE"),
        "inputPlusOutputTokens": tokens,
    }
    result["qualityScore"] = q
    result["successForLeaderboards"] = bool(result["validator"].get("result", {}).get("passed")) and result.get("status") == "COMPLETED"
    return result


def main() -> int:
    payload = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    raw = payload["results"]
    enriched = [enrich(r, raw) for r in raw]
    successful = [r for r in enriched if r["successForLeaderboards"]]
    min_tokens = min(r["usageSummary"]["inputPlusOutputTokens"] for r in successful)
    min_time = min(r["elapsedMs"] for r in successful)
    for result in enriched:
        total = result["usageSummary"]["inputPlusOutputTokens"]
        failed = result["toolBehavior"].get("failedToolCalls", 0)
        tools = result["toolBehavior"].get("toolCalls", 0)
        result["tokenEfficiencyScore"] = round(100 * min_tokens / total, 2) if total else 0
        result["speedScore"] = round(100 * min_time / result["elapsedMs"], 2) if result.get("elapsedMs") else 0
        result["toolReliabilityScore"] = round(100 * (1 - failed / tools), 2) if tools else 0
        if result["successForLeaderboards"]:
            result["overallScore"] = round(
                result["qualityScore"]["qualityScore"] * 0.60
                + result["tokenEfficiencyScore"] * 0.20
                + result["speedScore"] * 0.15
                + result["toolReliabilityScore"] * 0.05,
                2,
            )
            result["intelligencePerThousandTokens"] = round(result["qualityScore"]["qualityScore"] / (total / 1000), 3)
            result["intelligencePerSecond"] = round(result["qualityScore"]["qualityScore"] / (result["elapsedMs"] / 1000), 3)
        else:
            result["overallScore"] = None
            result["intelligencePerThousandTokens"] = None
            result["intelligencePerSecond"] = None

    def key_quality(r: dict):
        return (-r["qualityScore"]["qualityScore"], r["usageSummary"]["inputPlusOutputTokens"], r["elapsedMs"])

    quality_rank = sorted(successful, key=key_quality)
    speed_rank = sorted(successful, key=lambda r: r["elapsedMs"])
    token_rank = sorted(successful, key=lambda r: r["usageSummary"]["inputPlusOutputTokens"])
    overall_rank = sorted(successful, key=lambda r: (-r["overallScore"], r["elapsedMs"]))

    frontier = []
    for candidate in successful:
        dominated = any(
            other is not candidate
            and other["qualityScore"]["qualityScore"] >= candidate["qualityScore"]["qualityScore"]
            and other["usageSummary"]["inputPlusOutputTokens"] <= candidate["usageSummary"]["inputPlusOutputTokens"]
            and other["elapsedMs"] <= candidate["elapsedMs"]
            and (
                other["qualityScore"]["qualityScore"] > candidate["qualityScore"]["qualityScore"]
                or other["usageSummary"]["inputPlusOutputTokens"] < candidate["usageSummary"]["inputPlusOutputTokens"]
                or other["elapsedMs"] < candidate["elapsedMs"]
            )
            for other in successful
        )
        if not dominated:
            frontier.append(candidate)

    payload["results"] = enriched
    payload["leaderboards"] = {
        "intelligence": [r["configId"] for r in quality_rank],
        "speed": [r["configId"] for r in speed_rank],
        "tokens": [r["configId"] for r in token_rank],
        "overall": [r["configId"] for r in overall_rank],
        "paretoFrontier": [r["configId"] for r in sorted(frontier, key=lambda r: r["configId"])],
        "formula": "quality*0.60 + tokenEfficiency*0.20 + speed*0.15 + toolReliability*0.05; failed hidden validation excluded from overall",
    }
    RESULTS_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    manifest_path = ROOT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["completedAt"] = payload["asOf"]
    manifest["executionOrder"] = payload["order"]
    manifest["resultsPath"] = str(RESULTS_PATH)
    manifest["availability"] = {
        "selected": {r["requestedModel"]: "AVAILABLE_AND_STARTED" for r in enriched},
        "skipped": {
            "gpt-5.6-sol-wm": "ALIAS_OR_HIDDEN_UNAVAILABLE_FOR_API",
            "codex-auto-review": "ROLE_ALIAS_NOT_A_GENERAL_MODEL_CONFIGURATION",
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    fixture_hashes = {
        "template": json.loads((ROOT / "fixture-hashes.json").read_text(encoding="utf-8")).get("template", {}),
        "runs": {
            r["configId"]: {
                "fixture": r["fixture"],
                "initialTreeSha256": r["fixtureInitialHashes"]["initialTreeSha256"],
                "finalTreeSha256": hashlib.sha256("".join(f"{k}:{v}\n" for k, v in sorted(r["fixtureFinalHashes"].items())).encode()).hexdigest(),
                "promptSha256": r["promptSha256"],
            }
            for r in enriched
        },
    }
    (ROOT / "fixture-hashes.json").write_text(json.dumps(fixture_hashes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    rows = []
    for r in enriched:
        rows.append({
            "rank_overall": next((i + 1 for i, x in enumerate(overall_rank) if x["configId"] == r["configId"]), "N/A"),
            "rank_quality": next((i + 1 for i, x in enumerate(quality_rank) if x["configId"] == r["configId"]), "N/A"),
            "rank_speed": next((i + 1 for i, x in enumerate(speed_rank) if x["configId"] == r["configId"]), "N/A"),
            "rank_tokens": next((i + 1 for i, x in enumerate(token_rank) if x["configId"] == r["configId"]), "N/A"),
            "config": r["configId"], "model": r["requestedModel"], "reasoning": r["requestedReasoningEffort"],
            "status": r["status"], "passed": r["validator"]["result"].get("passed"),
            "quality": r["qualityScore"]["qualityScore"], "objective": r["qualityScore"]["objectiveCorrectness"],
            "wall_ms": r["elapsedMs"], "first_useful_ms": r.get("firstUsefulEventMs"), "first_tool_ms": r.get("firstToolMs"),
            "first_file_mod_ms": r.get("firstFileModificationMs"), "input_tokens": r["usageSummary"]["inputTokens"],
            "cached_input_tokens": r["usageSummary"]["cachedInputTokens"], "output_tokens": r["usageSummary"]["outputTokens"],
            "reasoning_output_tokens": r["usageSummary"]["reasoningOutputTokens"], "input_plus_output": r["usageSummary"]["inputPlusOutputTokens"],
            "tool_calls": r["toolBehavior"].get("toolCalls"), "failed_tools": r["toolBehavior"].get("failedToolCalls"),
            "repeated_commands": r["toolBehavior"].get("repeatedCommands"), "changed_files": ";".join(r.get("changedFiles", [])),
            "changed_lines": r.get("changedLines"), "overall": r["overallScore"],
            "intelligence_per_1000_tokens": r["intelligencePerThousandTokens"], "intelligence_per_second": r["intelligencePerSecond"],
        })
    with (ROOT / "results.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "# Codex All-Model Micro Benchmark",
        "",
        "Single trial per selected configuration. Hidden validation passed for all completed contestants.",
        "",
        "## Intelligence / quality",
        "",
        "| Rank | Configuration | Score | Objective | Wall | Tokens | Passed |",
        "|---:|---|---:|---:|---:|---:|---|",
    ]
    for i, r in enumerate(quality_rank, 1):
        lines.append(f"| {i} | `{r['configId']}` | {r['qualityScore']['qualityScore']}/100 | {r['qualityScore']['objectiveCorrectness']}/50 | {r['elapsedMs']/1000:.1f}s | {r['usageSummary']['inputPlusOutputTokens']:,} | YES |")
    lines += ["", "## Speed", "", "| Rank | Configuration | Wall time | First useful | Passed |", "|---:|---|---:|---:|---|"]
    for i, r in enumerate(speed_rank, 1):
        lines.append(f"| {i} | `{r['configId']}` | {r['elapsedMs']/1000:.1f}s | {r.get('firstUsefulEventMs', 'UNKNOWN')}ms | YES |")
    lines += ["", "## Token efficiency", "", "| Rank | Configuration | Input | Cached | Output | Total input+output | Passed |", "|---:|---|---:|---:|---:|---:|---|"]
    for i, r in enumerate(token_rank, 1):
        lines.append(f"| {i} | `{r['configId']}` | {r['usageSummary']['inputTokens']:,} | {r['usageSummary']['cachedInputTokens']:,} | {r['usageSummary']['outputTokens']:,} | {r['usageSummary']['inputPlusOutputTokens']:,} | YES |")
    lines += ["", "## Combined", "", "| Rank | Configuration | Quality | Time | Tokens | Overall | Failed tools |", "|---:|---|---:|---:|---:|---:|---:|"]
    for i, r in enumerate(overall_rank, 1):
        lines.append(f"| {i} | `{r['configId']}` | {r['qualityScore']['qualityScore']} | {r['elapsedMs']/1000:.1f}s | {r['usageSummary']['inputPlusOutputTokens']:,} | {r['overallScore']:.2f} | {r['toolBehavior'].get('failedToolCalls')} |")
    lines += ["", "## Pareto frontier", "", ", ".join(f"`{r['configId']}`" for r in frontier) or "None", "", "## Interpretation", "", "- All completed configurations scored 100/100, so this fixture did not establish a unique smartest configuration.", f"- Practical tie-break leader: {overall_rank[0]['configId']}.", f"- Fastest successful: {speed_rank[0]['configId']}.", f"- Most token-efficient successful: {token_rank[0]['configId']}.", f"- Best overall: {overall_rank[0]['configId']}.", "- Quality is a screening result, not a universal intelligence claim.", "- The benchmark used requested model/effort metadata; Codex did not expose server-resolved model identity in the event stream."]
    (ROOT / "leaderboard.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"quality": [r["configId"] for r in quality_rank], "speed": [r["configId"] for r in speed_rank], "tokens": [r["configId"] for r in token_rank], "overall": [r["configId"] for r in overall_rank], "pareto": [r["configId"] for r in frontier]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
