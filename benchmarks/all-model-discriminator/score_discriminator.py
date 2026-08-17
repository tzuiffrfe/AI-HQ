from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PRIMARY_RAW = ROOT / "raw"
REPEAT_RAW = ROOT / "repeats" / "raw"


def usage(result: dict) -> dict:
    found = []
    for event in result.get("events", []):
        if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
            found.append(event["usage"])
    if not found:
        return {"inputTokens": None, "cachedInputTokens": None, "outputTokens": None, "reasoningOutputTokens": None}
    item = found[-1]
    return {
        "inputTokens": item.get("input_tokens"),
        "cachedInputTokens": item.get("cached_input_tokens"),
        "outputTokens": item.get("output_tokens"),
        "reasoningOutputTokens": item.get("reasoning_output_tokens"),
    }


def score(result: dict, trial: str) -> dict:
    validator = result["validator"]["result"]
    objective = int(validator.get("objectiveScore", 0))
    changed = validator.get("changedFiles", result.get("changedFiles", []))
    extra = validator.get("extraChangedFiles", [])
    lines = int(validator.get("changedLines", result.get("changedLines", 0)))
    final = (result.get("toolBehavior", {}).get("finalMessage") or "").lower()
    root_cause = 8 if all(x in final for x in ("root cause", "stale", "chronolog")) else 6 if "root cause" in final else 3 if final else 0
    implementation = 10 if not extra and len(changed) <= 4 and lines <= 120 else 8 if not extra and len(changed) <= 4 else 6 if not extra else 3
    minimum_diff = 5 if not extra and len(changed) <= 4 and lines <= 120 else 3 if not extra and len(changed) <= 4 and lines <= 180 else 1 if not extra else 0
    instruction = 4 if final and all(x in final for x in ("changed", "validation", "root cause")) and not extra else 2 if final else 0
    visible = validator.get("visibleTests", {})
    validation = 3 if result.get("status") == "COMPLETED" and visible.get("public") and visible.get("order") and validator.get("passed") else 2 if result.get("status") == "COMPLETED" and visible.get("public") and visible.get("order") else 0
    quality = round(objective * 0.70 + implementation + root_cause + minimum_diff + instruction + validation, 1)
    u = usage(result)
    primary = None if u["inputTokens"] is None or u["outputTokens"] is None else u["inputTokens"] + u["outputTokens"]
    uncached = None if u["inputTokens"] is None or u["cachedInputTokens"] is None else u["inputTokens"] - u["cachedInputTokens"]
    new_tokens = None if uncached is None or u["outputTokens"] is None else uncached + u["outputTokens"]
    tools = int(result.get("toolBehavior", {}).get("toolCalls", 0))
    failed_tools = int(result.get("toolBehavior", {}).get("failedToolCalls", 0))
    elapsed_s = result.get("elapsedMs", 0) / 1000 if result.get("elapsedMs") is not None else None
    eligible = result.get("status") == "COMPLETED" and bool(validator.get("passed"))
    return {
        "trial": trial,
        "configId": result["configId"],
        "model": result["requestedModel"],
        "reasoning": result["requestedReasoningEffort"],
        "status": result.get("status"),
        "objectiveScore": objective,
        "qualityScore": quality,
        "qualityTier": "EXCELLENT" if quality >= 95 else "VERY_STRONG" if quality >= 90 else "STRONG" if quality >= 80 else "ACCEPTABLE" if quality >= 70 else "FAILED_QUALITY_GATE",
        "qualityEligible": eligible,
        "qualityComponents": {"objective70": round(objective * 0.70, 1), "implementation10": implementation, "rootCause8": root_cause, "minimumDiff5": minimum_diff, "instruction4": instruction, "validation3": validation},
        "objectivePassed": bool(validator.get("passed")),
        "changedFiles": len(changed),
        "extraChangedFiles": extra,
        "changedLines": lines,
        "wallTimeSeconds": round(elapsed_s, 3) if elapsed_s is not None else None,
        "firstUsefulSeconds": round(result["firstUsefulEventMs"] / 1000, 3) if result.get("firstUsefulEventMs") is not None else None,
        "firstToolSeconds": round(result["firstToolMs"] / 1000, 3) if result.get("firstToolMs") is not None else None,
        "firstEditSeconds": round(result["firstFileModificationMs"] / 1000, 3) if result.get("firstFileModificationMs") is not None else None,
        "inputTokens": u["inputTokens"],
        "cachedInputTokens": u["cachedInputTokens"],
        "uncachedInputTokens": uncached,
        "outputTokens": u["outputTokens"],
        "reasoningOutputTokens": u["reasoningOutputTokens"],
        "primaryTrajectoryTokens": primary,
        "newTokenMetric": new_tokens,
        "toolCalls": tools,
        "failedToolCalls": failed_tools,
        "repeatedCommands": int(result.get("toolBehavior", {}).get("repeatedCommands", 0)),
        "rawResultPath": result.get("_rawPath", ""),
        "notes": "TIMEOUT: objective score is partial fixture state; not eligible for practical ranking" if result.get("status") == "TIMEOUT" else "",
    }


def load(directory: Path, trial: str) -> list[dict]:
    rows = []
    for path in sorted(directory.glob("*.result.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["_rawPath"] = str(path)
        rows.append(score(raw, trial))
    return rows


def safe_ratio(a, b):
    return None if a is None or not b else round(a / b, 4)


def main() -> int:
    primary = load(PRIMARY_RAW, "PRIMARY")
    repeats = load(REPEAT_RAW, "CONFIRMATION") if REPEAT_RAW.exists() else []
    all_rows = primary + repeats
    for row in all_rows:
        q = row["qualityScore"]
        row["qualityPerToolCall"] = safe_ratio(q, row["toolCalls"])
        row["qualityPerSecond"] = safe_ratio(q, row["wallTimeSeconds"])
        row["qualityPer1kPrimaryTokens"] = safe_ratio(q, (row["primaryTrajectoryTokens"] or 0) / 1000 if row["primaryTrajectoryTokens"] is not None else None)
        row["qualityPer1kNewTokens"] = safe_ratio(q, (row["newTokenMetric"] or 0) / 1000 if row["newTokenMetric"] is not None else None)

    # Primary-run rankings are the broad-screen result. Confirmation trials are reported separately.
    successful = [r for r in primary if r["qualityEligible"]]
    quality_rank = sorted(primary, key=lambda r: (not r["qualityEligible"], -r["qualityScore"], -r["objectiveScore"], r["wallTimeSeconds"] or 999999))
    speed_rank = sorted(successful, key=lambda r: r["wallTimeSeconds"] or 999999)
    token_rank = sorted([r for r in successful if r["primaryTrajectoryTokens"] is not None], key=lambda r: r["primaryTrajectoryTokens"])
    min_new = min((r["newTokenMetric"] for r in successful if r["newTokenMetric"] is not None), default=None)
    min_time = min((r["wallTimeSeconds"] for r in successful if r["wallTimeSeconds"] is not None), default=None)
    max_tools = max((r["toolCalls"] for r in successful), default=1)
    for r in primary:
        new_eff = 100 * min_new / r["newTokenMetric"] if r["newTokenMetric"] and min_new else 0
        time_eff = 100 * min_time / r["wallTimeSeconds"] if r["wallTimeSeconds"] and min_time else 0
        reliability = 100 * (1 - r["failedToolCalls"] / r["toolCalls"]) if r["toolCalls"] else 0
        r["practicalScore"] = round(0.65 * r["qualityScore"] + 0.15 * new_eff + 0.15 * time_eff + 0.05 * reliability, 2) if r["qualityEligible"] and r["qualityScore"] >= 80 else None
    practical_rank = sorted([r for r in primary if r["practicalScore"] is not None], key=lambda r: (-r["practicalScore"], -r["qualityScore"], r["wallTimeSeconds"] or 999999))
    sat = sum(1 for r in primary if r["objectiveScore"] >= 95)

    payload = {
        "schemaVersion": 2,
        "benchmark": "CODEX_ALL_MODEL_INTELLIGENCE_DISCRIMINATOR",
        "fixtureStillTooEasy": sat >= 8,
        "objectiveSaturationRule": {"threshold": 95, "count": sat, "stop": sat >= 8},
        "scoring": {"hiddenObjective": 0.70, "implementation": 0.10, "rootCause": 0.08, "minimumDiff": 0.05, "instructionFollowing": 0.04, "validation": 0.03, "practical": {"quality": 0.65, "newTokenEfficiency": 0.15, "wallTimeEfficiency": 0.15, "toolReliability": 0.05}},
        "primaryRuns": primary,
        "confirmationRuns": repeats,
        "rankings": {"quality": [r["configId"] for r in quality_rank], "speed": [r["configId"] for r in speed_rank], "tokens": [r["configId"] for r in token_rank], "practical": [r["configId"] for r in practical_rank]},
    }
    (ROOT / "results.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    fields = list(all_rows[0].keys()) + ["practicalScore"] if all_rows else []
    with (ROOT / "results.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_rows)

    def table(rows, cols):
        out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
        for i, row in enumerate(rows, 1):
            out.append("| " + " | ".join(str(row.get(c, "")) for c in cols) + " |")
        return "\n".join(out)

    md = ["# Codex Intelligence Discriminator", "", "## Verdict", "", f"Primary runs: {len(primary)}. Confirmation runs: {len(repeats)}.", f"Objective-score saturation: {sat}/10 configurations at or above 95. Stop rule: {'TRIGGERED — FIXTURE STILL TOO EASY' if sat >= 8 else 'not triggered'}.", "", "## Quality leaderboard (primary runs)", "", table(quality_rank, ["configId", "model", "reasoning", "objectiveScore", "qualityScore", "qualityTier", "status", "qualityEligible"]), "", "## Speed leaderboard (successful, validator-passing)", "", table(speed_rank, ["configId", "wallTimeSeconds", "qualityScore"]), "", "## Token efficiency (successful, validator-passing)", "", table(token_rank, ["configId", "inputTokens", "cachedInputTokens", "uncachedInputTokens", "outputTokens", "primaryTrajectoryTokens", "newTokenMetric", "qualityScore"]), "", "## Tool behavior (primary)", "", table(primary, ["configId", "toolCalls", "failedToolCalls", "repeatedCommands", "changedFiles", "changedLines"]), "", "## Combined practical ranking", "", table(practical_rank, ["configId", "practicalScore", "qualityScore", "newTokenMetric", "wallTimeSeconds", "failedToolCalls"]), "", "## Confirmation runs", "", table(repeats, ["configId", "status", "objectiveScore", "qualityScore", "wallTimeSeconds"]), "", "## Method notes", "", "- Hidden objective validation is the primary quality signal. The 70/10/8/5/4/3 quality rubric is explicit in `results.json`.", "- Primary trajectory tokens are `input_tokens + output_tokens`. New-token metric is `(input_tokens - cached_input_tokens) + output_tokens`; reasoning output is reported but not double-counted.", "- Practical ranking uses 65% quality, 15% new-token efficiency, 15% wall-time efficiency, and 5% tool reliability. TIMEOUT rows are not eligible.", "- Raw JSONL, stderr, validator output, and per-run result records remain under `raw/` and `repeats/raw/`.", "- Requested model and effort are recorded. Codex did not expose server-resolved identity in these event streams, so server identity remains UNAVAILABLE.", ""]
    (ROOT / "leaderboard.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({"primary": len(primary), "confirmation": len(repeats), "objectiveSaturation": sat, "fixtureStillTooEasy": sat >= 8, "bestQuality": quality_rank[0]["configId"] if quality_rank else None, "bestPractical": practical_rank[0]["configId"] if practical_rank else None}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
