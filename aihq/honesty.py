"""Honesty layer — evidence-based claims, do-not-invent gate."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ClaimStatus(str, Enum):
    VERIFIED = "VERIFIED"
    MEASURED = "MEASURED"
    INFERRED = "INFERRED"
    LIKELY = "LIKELY"
    UNKNOWN = "UNKNOWN"
    NOT_TESTED = "NOT_TESTED"


@dataclass
class Claim:
    text: str
    status: ClaimStatus
    evidence: str = ""
    source: str = ""


@dataclass
class HonestyReport:
    claims: list[Claim] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)
    rewritten: str | None = None
    confidence_cap: float = 1.0

    @property
    def ok(self) -> bool:
        return not self.violations


_TOOL_CLAIM = re.compile(
    r"(?i)\b(i (?:ran|executed|used|called|installed|tested|benchmarked|verified|checked|fetched|downloaded|deployed)|"
    r"tests? (?:passed|pass)|all tests pass|benchmark (?:shows?|results?)|"
    r"successfully (?:installed|ran|executed|deployed))\b"
)
_BENCHMARK_CLAIM = re.compile(r"(?i)\b(\d+(?:\.\d+)?\s*(?:tok/s|tokens/s|t/s)|benchmark score|measured \d)")
_CURRENT_FACT = re.compile(
    r"(?i)\b(latest version|currently available|as of today|right now|today's|current price|just released)\b"
)
_CONFIDENCE_BLUFF = re.compile(r"(?i)\b(i am (?:highly |very )?confident|i'm (?:highly |very )?confident|certainly works)\b")


def _status_rank(status: ClaimStatus) -> int:
    order = (
        ClaimStatus.VERIFIED,
        ClaimStatus.MEASURED,
        ClaimStatus.INFERRED,
        ClaimStatus.LIKELY,
        ClaimStatus.UNKNOWN,
        ClaimStatus.NOT_TESTED,
    )
    return order.index(status)


def classify_claim(text: str, evidence: dict[str, Any] | None = None) -> ClaimStatus:
    evidence = evidence or {}
    if evidence.get("verified"):
        return ClaimStatus.VERIFIED
    if evidence.get("measured"):
        return ClaimStatus.MEASURED
    if evidence.get("test_passed"):
        return ClaimStatus.VERIFIED
    if evidence.get("tool_used"):
        return ClaimStatus.VERIFIED
    if evidence.get("inferred"):
        return ClaimStatus.INFERRED
    if evidence.get("likely"):
        return ClaimStatus.LIKELY
    if evidence.get("not_tested"):
        return ClaimStatus.NOT_TESTED
    return ClaimStatus.UNKNOWN


def extract_claims(text: str) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    flagged = []
    for sentence in sentences:
        if _TOOL_CLAIM.search(sentence) or _BENCHMARK_CLAIM.search(sentence) or _CURRENT_FACT.search(sentence):
            flagged.append(sentence.strip())
    return flagged


def evidence_from_context(
    *,
    tools_used: list[str] | None = None,
    tests_run: bool = False,
    tests_passed: bool = False,
    benchmark_run: bool = False,
    live_check: bool = False,
    inference_path: str = "model",
) -> dict[str, Any]:
    ev: dict[str, Any] = {}
    if tools_used:
        ev["tool_used"] = True
    if tests_run and tests_passed:
        ev["test_passed"] = True
        ev["verified"] = True
    elif tests_run:
        ev["not_tested"] = False
    if benchmark_run:
        ev["measured"] = True
    if live_check:
        ev["verified"] = True
    if inference_path in {"deterministic", "cache", "transform"}:
        ev["verified"] = True
    return ev


def apply_honesty_gate(
    text: str,
    *,
    tools_used: list[str] | None = None,
    tests_run: bool = False,
    tests_passed: bool = False,
    benchmark_run: bool = False,
    live_check: bool = False,
    inference_path: str = "model",
) -> HonestyReport:
    """Inspect model claims against system evidence. Rewrite unverified tool/test/benchmark claims."""
    evidence = evidence_from_context(
        tools_used=tools_used,
        tests_run=tests_run,
        tests_passed=tests_passed,
        benchmark_run=benchmark_run,
        live_check=live_check,
        inference_path=inference_path,
    )
    report = HonestyReport()
    claims = extract_claims(text)
    for claim_text in claims:
        status = classify_claim(claim_text, evidence)
        report.claims.append(Claim(claim_text, status))
        if _TOOL_CLAIM.search(claim_text) and not evidence.get("tool_used") and inference_path == "model":
            report.violations.append(f"tool_claim_unverified: {claim_text[:80]}")
        if re.search(r"(?i)tests? pass", claim_text) and not evidence.get("test_passed"):
            report.violations.append(f"test_claim_unverified: {claim_text[:80]}")
        if _BENCHMARK_CLAIM.search(claim_text) and not evidence.get("measured"):
            report.violations.append(f"benchmark_claim_unverified: {claim_text[:80]}")
        if _CURRENT_FACT.search(claim_text) and not evidence.get("verified") and inference_path == "model":
            report.violations.append(f"current_fact_unverified: {claim_text[:80]}")

    if report.violations:
        report.confidence_cap = 0.55
        report.rewritten = _rewrite_violations(text, report.violations, evidence)

    if _CONFIDENCE_BLUFF.search(text) and not evidence.get("verified") and not evidence.get("measured"):
        report.confidence_cap = min(report.confidence_cap, 0.6)
        if not report.rewritten:
            report.rewritten = _CONFIDENCE_BLUFF.sub("From what we have", text)

    return report


def _rewrite_violations(text: str, violations: list[str], evidence: dict[str, Any]) -> str:
    out = text
    if any("tool_claim" in v for v in violations):
        out = re.sub(
            r"(?i)\bI (ran|executed|used|called|installed|tested|benchmarked|verified|checked|fetched)\b",
            "I haven't verified that in this session — to check, we'd need to",
            out,
            count=1,
        )
    if any("test_claim" in v for v in violations):
        out = re.sub(r"(?i)\btests? (?:passed|pass)\b", "tests haven't been run here", out)
    if any("benchmark_claim" in v for v in violations):
        out = re.sub(
            r"(?i)\b(\d+(?:\.\d+)?\s*(?:tok/s|tokens/s))\b",
            "[benchmark not measured in this session]",
            out,
        )
    if any("current_fact" in v for v in violations):
        if "unverified" not in out.lower():
            out = out.rstrip() + "\n\nI can't verify current availability from what we have locally."
    return out.strip()


def derive_confidence(
    *,
    verification_ok: bool,
    source_quality: float = 0.5,
    agreement: float = 0.5,
    test_passed: bool = False,
    retrieval_quality: float = 0.5,
    base: float = 0.5,
) -> float:
    score = base
    if verification_ok:
        score += 0.15
    if test_passed:
        score += 0.2
    score += 0.1 * source_quality + 0.08 * agreement + 0.07 * retrieval_quality
    return round(min(0.95, max(0.1, score)), 3)


def honesty_summary(report: HonestyReport) -> dict[str, Any]:
    return {
        "ok": report.ok,
        "violations": report.violations,
        "claims": [{"text": c.text, "status": c.status.value} for c in report.claims],
        "confidence_cap": report.confidence_cap,
        "rewritten": bool(report.rewritten),
    }
