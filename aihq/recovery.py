"""Classify failures and recommend a different recovery — never identical retry."""

from __future__ import annotations

from typing import Any


def classify_failure(text: str, *, tests_failed: bool = False, tool_error: str | None = None) -> dict[str, Any]:
    lower = (text or "").lower()
    if tests_failed:
        kind = "insufficient_quality"
        recovery = "inspect the failing assertion, change one mechanism, re-run tests locally"
        recommended = "fix the failing check → verify on the same route before escalating"
    elif "context length" in lower or "too many tokens" in lower or "maximum context" in lower:
        kind = "context_overflow"
        recovery = "compress context, drop unused files, retry on a balanced route"
        recommended = "compress context → retry on balanced route"
    elif "missing context" in lower or "file not found" in lower or "no such file" in lower:
        kind = "missing_context"
        recovery = "add the named file or error to context, then retry once"
        recommended = "attach the missing file → retry once"
    elif "rate limit" in lower or "429" in lower:
        kind = "provider_failure"
        recovery = "wait or route around this provider; do not hammer it"
        recommended = "switch provider / wait — do not retry immediately"
    elif "timeout" in lower:
        kind = "timeout"
        recovery = "retry once with backoff, then switch provider"
        recommended = "backoff once → other provider"
    elif "wrong model" in lower or "not capable" in lower:
        kind = "wrong_model"
        recovery = "escalate one quality step after a named check fails"
        recommended = "escalate one class after verification fails"
    elif "tool" in lower and "malformed" in lower:
        kind = "tool_failure"
        recovery = "repair the tool request schema"
        recommended = "fix tool schema → retry tool, not the whole prompt"
    elif tool_error:
        kind = "tool_failure"
        recovery = f"inspect tool output: {tool_error[:120]}"
        recommended = "inspect tool output → change the tool call"
    elif "connection" in lower or "network" in lower:
        kind = "environment_failure"
        recovery = "retry automatically with backoff"
        recommended = "environment/network → backoff, then retry once"
    elif "quality" in lower or "not good enough" in lower:
        kind = "insufficient_quality"
        recovery = "change strategy (context or one escalation), do not repeat the identical call"
        recommended = "improve context or escalate once"
    else:
        kind = "model"
        recovery = "change strategy (context, prompt, or cheaper-then-stronger), do not repeat the identical call"
        recommended = "change context or route — never identical retry"
    return {
        "failure": kind,
        "probable_cause": kind.replace("_", " "),
        "recommended_recovery": recovery,
        "recommended": recommended,
        "identical_retry": False,
    }


def format_recovery(payload: dict[str, Any]) -> str:
    return "\n".join(
        [
            "FAILURE",
            "",
            "probable cause:",
            str(payload.get("probable_cause") or payload.get("failure") or "unknown"),
            "",
            "recommended:",
            str(payload.get("recommended") or payload.get("recommended_recovery") or "change strategy"),
            "",
            "Identical retry: no",
        ]
    )
