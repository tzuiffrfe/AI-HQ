"""Overall HQ score from recorded metrics only. Missing inputs stay unlabeled."""

from __future__ import annotations

from typing import Any


def hq_score() -> dict[str, Any]:
    from aihq.scorecard import personal_score

    score = personal_score()
    return {
        "quality": score.get("quality"),
        "efficiency": score.get("efficiency"),
        "reliability": score.get("reliability"),
        "speed": None,
        "cost": None,
        "privacy": None,
        "routing": score.get("routing"),
        "local_usage": score.get("local_usage"),
        "waste_pct": score.get("waste_pct"),
        "overall": None,
        "basis": score.get("basis") or {},
        "events": score.get("events") or 0,
        "note": score.get("note"),
    }


def format_score(payload: dict[str, Any] | None = None) -> str:
    from aihq.scorecard import format_score as format_personal
    from aihq.scorecard import personal_score

    if payload is None:
        return format_personal(personal_score())
    return format_personal(
        {
            "efficiency": payload.get("efficiency"),
            "routing": payload.get("routing"),
            "quality": payload.get("quality"),
            "reliability": payload.get("reliability"),
            "local_usage": payload.get("local_usage"),
            "waste_pct": payload.get("waste_pct"),
            "events": payload.get("events") or 0,
            "basis": payload.get("basis") or {},
            "explain": {},
            "note": payload.get("note") or "Omitted fields are unmeasured. Missing never becomes 0.",
        }
    )
