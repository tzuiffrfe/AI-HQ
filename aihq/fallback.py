"""Classified fallbacks. Do not blindly retry the same request."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from aihq.paths import FALLBACKS_PATH
from aihq.yamlutil import load_yaml_file


@lru_cache(maxsize=1)
def _policy() -> dict[str, Any]:
    return load_yaml_file(FALLBACKS_PATH) if FALLBACKS_PATH.exists() else {}


def classify_failure(exc: BaseException | str, status: int | None = None) -> str:
    text = str(exc).lower()
    code = status or 0
    if code in {401, 403} or any(token in text for token in ("unauthenticated", "missing env", "api key", "auth", "forbidden")):
        return "auth"
    if code == 429 or "429" in text or "rate limit" in text or "too many requests" in text:
        return "rate"
    if code == 413 or any(token in text for token in ("context length", "too many tokens", "maximum context", "context overflow")):
        return "context"
    if any(token in text for token in ("timeout", "timed out", "timeouterror")):
        return "timeout"
    if any(token in text for token in ("tool", "tools not", "tool_call", "function call")):
        return "tool"
    if any(token in text for token in ("not running", "connection", "unavailable", "503", "refused")):
        return "unavailable"
    return "generic"


def chain_for(kind: str, primary: str, fallback: str = "offline") -> list[str]:
    policy = _policy()
    steps = list((policy.get("chains") or {}).get(kind) or (policy.get("chains") or {}).get("generic") or [])
    local_order = list(policy.get("local_order") or ["offline"])
    out: list[str] = [primary]
    for step in steps:
        if step in {"fallback"}:
            out.append(fallback)
        elif step in {"offline"}:
            out.append("offline")
        elif step in {"local", "next_provider"}:
            for loc in local_order:
                if loc != primary and loc not in out:
                    out.append(loc)
                    break
        elif step == "faster":
            out.append("offline")
        elif step in {"tool_compatible", "larger_context", "stronger", "compress"}:
            out.extend(local_order)
            out.append("offline")
    cleaned: list[str] = []
    for pid in out:
        if pid and pid not in cleaned:
            cleaned.append(pid)
    if "offline" not in cleaned:
        cleaned.append("offline")
    max_hops = int(policy.get("max_hops") or 4)
    if "offline" not in cleaned[:max_hops]:
        return cleaned[: max_hops - 1] + ["offline"]
    return cleaned[: max(1, max_hops)]
