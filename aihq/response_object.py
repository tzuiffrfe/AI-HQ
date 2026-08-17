"""Internal response object — factual core separate from style rendering."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from aihq.honesty import Claim, HonestyReport


@dataclass
class InternalResponse:
    answer: str
    claims: list[Claim] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.5
    uncertainty: list[str] = field(default_factory=list)
    actions_taken: list[str] = field(default_factory=list)
    verification: dict[str, Any] = field(default_factory=dict)
    style_target: str = "natural"
    assumptions: list[dict[str, Any]] = field(default_factory=list)
    model_team: dict[str, Any] = field(default_factory=dict)
    thinking: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "claims": [{"text": c.text, "status": c.status.value, "evidence": c.evidence} for c in self.claims],
            "evidence": self.evidence,
            "confidence": self.confidence,
            "uncertainty": self.uncertainty,
            "actions_taken": self.actions_taken,
            "verification": self.verification,
            "style_target": self.style_target,
            "assumptions": self.assumptions,
            "model_team": self.model_team,
            "thinking": self.thinking,
        }

    def render(self) -> str:
        """Model-agnostic final prose. Style already applied upstream."""
        return self.answer.strip()


def build_response_object(
    text: str,
    *,
    honesty: HonestyReport | None = None,
    confidence: float = 0.5,
    tools_used: list[str] | None = None,
    verification: dict[str, Any] | None = None,
    style_target: str = "natural",
    assumptions: list[dict[str, Any]] | None = None,
    model_team: dict[str, Any] | None = None,
    thinking: dict[str, Any] | None = None,
    uncertainty: list[str] | None = None,
) -> InternalResponse:
    final = honesty.rewritten if honesty and honesty.rewritten else text
    cap = honesty.confidence_cap if honesty else 1.0
    conf = min(confidence, cap)
    claims = list(honesty.claims) if honesty else []
    return InternalResponse(
        answer=final,
        claims=claims,
        evidence={"tools": tools_used or [], "verification": verification or {}},
        confidence=conf,
        uncertainty=uncertainty or [],
        actions_taken=list(tools_used or []),
        verification=verification or {},
        style_target=style_target,
        assumptions=assumptions or [],
        model_team=model_team or {},
        thinking=thinking or {},
    )
