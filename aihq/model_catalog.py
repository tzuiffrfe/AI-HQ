"""Model catalog view from local capability data. No fabricated scores."""

from __future__ import annotations

import json
from typing import Any

from aihq.capabilities import capability_table
from aihq.paths import MODEL_SCORES
from aihq.routing import load_scores


def _score_confidence(blob: dict[str, Any]) -> str:
    quality = str(blob.get("quality") or blob.get("evidence") or "").upper()
    notes = str(blob.get("notes") or blob.get("evidenceRule") or "").lower()
    if quality in {"UNKNOWN", "UNAVAILABLE", ""} and not any(blob.get(key) not in (None, "") for key in ("coding", "code", "reasoning", "research")):
        return "unknown"
    if "catalog" in notes or quality in {"CATALOG_ONLY"}:
        return "provider metadata"
    if "community" in notes or "estimate" in notes:
        return "community estimate"
    if quality in {"MEASURED", "MEASURED_BASELINE_WORKFLOW_NOT_THIS_PAIRED_SUITE"} or blob.get("coding") is not None:
        return "measured benchmark"
    return "unknown"


def _index_scores(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    models = payload.get("models")
    if isinstance(models, dict):
        for key, value in models.items():
            if isinstance(value, dict):
                indexed[str(key)] = value
    for row in payload.get("scores") or []:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("model") or row.get("id") or "")
        if mid:
            indexed[mid] = row
    for key, value in payload.items():
        if key in {"schemaVersion", "lastUpdated", "scoringPolicy", "scores", "models"}:
            continue
        if isinstance(value, dict) and ("coding" in value or "reasoning" in value or "quality" in value):
            indexed[str(key)] = value
    return indexed


def _metric(blob: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in blob and blob[key] not in (None, ""):
            value = blob[key]
            if isinstance(value, str) and value.upper() in {"UNKNOWN", "UNAVAILABLE", "UNMEASURED"}:
                return None
            return value
    return None


def model_catalog() -> list[dict[str, Any]]:
    scores: dict[str, Any] = {}
    if MODEL_SCORES.exists():
        try:
            scores = _index_scores(load_scores())
        except (OSError, json.JSONDecodeError):
            scores = {}
    rows = []
    for row in capability_table().get("models") or []:
        mid = str(row.get("id") or "")
        scored = scores.get(mid) or {}
        coding = _metric(scored, "coding", "code")
        reasoning = _metric(scored, "reasoning")
        research = _metric(scored, "research")
        confidence = _score_confidence(scored) if scored else "unknown"
        rows.append(
            {
                "model": mid,
                "provider": row.get("provider"),
                "free": row.get("free"),
                "latency": row.get("latency_class") or "UNKNOWN",
                "context": row.get("context") or row.get("context_length") or "UNKNOWN",
                "cost_in": row.get("cost_input_per_m"),
                "cost_out": row.get("cost_output_per_m"),
                "quality_floor": row.get("quality_floor"),
                "capabilities": row.get("capabilities") or [],
                "tasks": row.get("tasks") or [],
                "local": str(row.get("provider") or "").startswith(("offline", "local")),
                "coding": coding,
                "reasoning": reasoning,
                "research": research,
                "score_source": "models/model-scores.json" if scored else None,
                "score_confidence": confidence,
                "strengths": row.get("strengths") or row.get("tasks") or [],
                "weaknesses": row.get("avoid") or row.get("notes") or "",
            }
        )
    return rows


def _badge(row: dict[str, Any]) -> str:
    confidence = str(row.get("score_confidence") or "unknown").lower()
    if "measured" in confidence:
        return "MEASURED"
    if "provider" in confidence:
        return "PROVIDER"
    if "community" in confidence or "estimate" in confidence:
        return "HEURISTIC"
    if row.get("cost_in") not in (None, "", "UNKNOWN") and row.get("cost_out") not in (None, "", "UNKNOWN"):
        return "ESTIMATED"
    return "UNKNOWN"


def filter_models(query: str, rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    rows = rows or model_catalog()
    needle = query.strip().lower()
    if not needle:
        return rows
    if needle == "cheap":
        return [row for row in rows if bool(row.get("free")) or str(row.get("provider") or "").startswith(("offline", "local"))]
    if needle == "coding":
        return [row for row in rows if row.get("coding") is not None or "code" in str(row.get("tasks") or "").lower()]
    if needle == "reasoning":
        return [row for row in rows if row.get("reasoning") is not None]
    if needle == "research":
        return [row for row in rows if row.get("research") is not None or "research" in str(row.get("tasks") or "").lower()]
    if needle == "vision":
        return [row for row in rows if "vision" in str(row.get("capabilities") or "").lower()]
    if needle == "local":
        return [row for row in rows if row.get("local")]
    if needle == "fast":
        return [row for row in rows if str(row.get("latency") or "").upper() in {"FAST", "LOW", "INSTANT"}]
    if needle == "high-context":
        filtered = []
        for row in rows:
            ctx = str(row.get("context") or "")
            digits = "".join(ch for ch in ctx if ch.isdigit())
            try:
                size = int(digits) if digits else 0
            except ValueError:
                size = 0
            if size >= 100:
                filtered.append(row)
        return filtered
    if needle == "best-value":
        return [row for row in rows if bool(row.get("free"))]
    return [
        row
        for row in rows
        if needle in " ".join(str(row.get(key) or "") for key in ("model", "provider", "latency", "score_confidence")).lower()
    ]


def format_compare(left: str, right: str, extra: str = "") -> str:
    wanted = [item.strip() for item in (left, right, extra) if item and item.strip()]
    rows = {str(row.get("model")): row for row in model_catalog()}
    picks = []
    for name in wanted:
        match = rows.get(name)
        if match is None:
            match = next((row for key, row in rows.items() if name.lower() in key.lower()), None)
        if match:
            picks.append(match)
    lines = ["MODEL COMPARISON", "", f"{'':<22} {'COST':<10} {'SPEED':<8} {'CODE':<8} {'REASON':<8} {'CONTEXT':<10} {'BASIS'}"]
    if not picks:
        return "MODEL COMPARISON\nUnknown models. python -m aihq models"
    for row in picks:
        cost = row.get("cost_in")
        cost_txt = "UNKNOWN" if cost in (None, "", "UNKNOWN") else str(cost)
        code = row.get("coding")
        reason = row.get("reasoning")
        lines.append(
            f"{str(row.get('model')):<22} {cost_txt:<10} {str(row.get('latency') or '-'):<8} "
            f"{str(code if code is not None else '—'):<8} {str(reason if reason is not None else '—'):<8} "
            f"{str(row.get('context') or '-'):<10} {_badge(row)}"
        )
    lines.append("")
    lines.append("Best for ME: python -m aihq routing   (personal outcomes only; empty logs stay unlabeled)")
    lines.append("Missing scores stay unmeasured. HQ does not fill zeros.")
    return "\n".join(lines)


def format_models(rows: list[dict[str, Any]] | None = None) -> str:
    rows = rows or model_catalog()
    lines = [
        "MODELS  (catalog + recorded scores only; missing scores stay unmeasured)",
        "",
        "DATA QUALITY  measured | benchmark | provider metadata | heuristic | unknown",
        "HQ will not pretend every model score is objective truth.",
        "",
    ]
    for row in rows:
        cost = f"in={row.get('cost_in')} out={row.get('cost_out')}"
        scores = []
        if row.get("coding") is not None:
            scores.append(f"coding={row.get('coding')}")
        if row.get("reasoning") is not None:
            scores.append(f"reasoning={row.get('reasoning')}")
        if row.get("research") is not None:
            scores.append(f"research={row.get('research')}")
        score_txt = ("  " + " ".join(str(item) for item in scores)) if scores else "  scores=unmeasured"
        confidence = row.get("score_confidence") or "unknown"
        local = "local" if row.get("local") else "cloud"
        lines.append(
            f"{str(row.get('model')):<22} {str(row.get('provider')):<16} {local:<6} "
            f"{row.get('latency'):<8} floor={row.get('quality_floor')} {cost}{score_txt}  [{confidence}] [{_badge(row)}]"
        )
        if row.get("weaknesses"):
            lines.append(f"  note: {row.get('weaknesses')}")
    lines.append("")
    lines.append("Filters: cheap coding reasoning research vision local fast high-context best-value")
    return "\n".join(lines)
