from __future__ import annotations

import ast
import json
import operator
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from aihq.paths import ECONOMY_POLICY, MODE_PATH, ROOT
from aihq.types import OperatingMode, TaskClass
from aihq.yamlutil import load_yaml_file

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.Mod: operator.mod,
}


@lru_cache(maxsize=1)
def policy() -> dict:
    return load_yaml_file(ECONOMY_POLICY) if ECONOMY_POLICY.exists() else {}


def load_mode() -> OperatingMode:
    if MODE_PATH.exists():
        try:
            raw = json.loads(MODE_PATH.read_text(encoding="utf-8")).get("mode", "smart")
            return OperatingMode(raw)
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    return OperatingMode.SMART


def save_mode(mode: OperatingMode) -> None:
    MODE_PATH.parent.mkdir(parents=True, exist_ok=True)
    MODE_PATH.write_text(json.dumps({"mode": mode.value}, indent=2) + "\n", encoding="utf-8")


def mode_to_budget(mode: OperatingMode):
    from aihq.types import BudgetPolicy

    return {
        OperatingMode.ULTRA_FREE: BudgetPolicy.CHEAP,
        OperatingMode.FREE: BudgetPolicy.CHEAP,
        OperatingMode.FREE_MAX: BudgetPolicy.CHEAP,
        OperatingMode.SMART: BudgetPolicy.BALANCED,
        OperatingMode.BALANCED: BudgetPolicy.BALANCED,
        OperatingMode.BEST: BudgetPolicy.BALANCED,
        OperatingMode.QUALITY: BudgetPolicy.QUALITY,
        OperatingMode.MAX_QUALITY: BudgetPolicy.MAXIMUM_QUALITY,
        OperatingMode.LOCAL: BudgetPolicy.CHEAP,
        OperatingMode.CHEAP: BudgetPolicy.CHEAP,
        OperatingMode.FAST: BudgetPolicy.CHEAP,
        OperatingMode.PRIVATE: BudgetPolicy.CHEAP,
        OperatingMode.NAIVE: BudgetPolicy.BALANCED,
        OperatingMode.UNLIMITED_LOCAL: BudgetPolicy.CHEAP,
        OperatingMode.LOCAL_QUALITY: BudgetPolicy.QUALITY,
        OperatingMode.LOCAL_FAST: BudgetPolicy.CHEAP,
        OperatingMode.LOCAL_MAX: BudgetPolicy.MAXIMUM_QUALITY,
        OperatingMode.QWEN: BudgetPolicy.BALANCED,
        OperatingMode.MUSE: BudgetPolicy.CHEAP,
        OperatingMode.UNSLOTH: BudgetPolicy.BALANCED,
        OperatingMode.BUILD: BudgetPolicy.BALANCED,
        OperatingMode.RESEARCH_MODE: BudgetPolicy.QUALITY,
        OperatingMode.LEARN: BudgetPolicy.BALANCED,
        OperatingMode.EXPERIMENT: BudgetPolicy.BALANCED,
        OperatingMode.DEBUG_MODE: BudgetPolicy.QUALITY,
    }.get(mode, BudgetPolicy.BALANCED)


def policy_version() -> str:
    return str(policy().get("policy_version") or "4.0")


def ttl_for(task: TaskClass, text: str) -> float:
    table = policy().get("ttl_seconds") or {}
    lower = text.lower()
    if any(token in lower for token in (policy().get("no_cache_tokens") or [])):
        return float(table.get("news_prices", 300))
    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH}:
        return float(table.get("research", 86400))
    if task in {TaskClass.ARCHITECTURE}:
        return float(table.get("coding_architecture", 259200))
    if task in {TaskClass.CODING, TaskClass.DEBUGGING}:
        return float(table.get("project_state", 3600))
    if task in {TaskClass.CASUAL, TaskClass.CONVERSATION, TaskClass.SUMMARIZATION, TaskClass.TRANSLATION}:
        return float(table.get("static_explanation", 1209600))
    return float(table.get("default", 86400))


def cache_allowed(task: TaskClass, text: str, mode: OperatingMode) -> bool:
    if mode == OperatingMode.NAIVE:
        return False
    lower = text.lower()
    if task in {TaskClass.DEEP_RESEARCH} or any(token in lower for token in ("right now", "live score", "latest price")):
        return False
    return True


@dataclass
class DeterministicResult:
    text: str
    kind: str
    confidence: float


def try_no_model(text: str) -> DeterministicResult | None:
    return try_deterministic_solution(text)


def try_deterministic_solution(text: str) -> DeterministicResult | None:
    stripped = text.strip()
    arith = _arithmetic(stripped)
    if arith is not None:
        return DeterministicResult(arith, "arithmetic", 0.99)
    percent = _percent(stripped)
    if percent is not None:
        return DeterministicResult(percent, "percent", 0.99)
    converted = _convert(stripped)
    if converted is not None:
        return DeterministicResult(converted, "conversion", 0.99)
    hashed = _hash_text(stripped)
    if hashed is not None:
        return DeterministicResult(hashed, "hash", 0.99)
    formatted = _json_pretty(stripped)
    if formatted is not None:
        return DeterministicResult(formatted, "json", 0.99)
    git = _git_meta(stripped)
    if git is not None:
        return DeterministicResult(git, "git", 0.95)
    mode = _config_lookup(stripped)
    if mode is not None:
        return DeterministicResult(mode, "config", 0.99)
    exists = _path_exists(stripped)
    if exists is not None:
        return DeterministicResult(exists, "path", 0.99)
    env = _env_set(stripped)
    if env is not None:
        return DeterministicResult(env, "env", 0.99)
    sorted_json = _json_sort(stripped)
    if sorted_json is not None:
        return DeterministicResult(sorted_json, "json_sort", 0.99)
    return None


def _json_pretty(text: str) -> str | None:
    lowered = text.lower()
    if not any(token in lowered for token in ("pretty print", "format this json", "validate this json", "json:")):
        stripped = text.strip()
        if not ((stripped.startswith("{") and stripped.endswith("}")) or (stripped.startswith("[") and stripped.endswith("]"))):
            return None
        if len(stripped) > 4000 or len(text.split()) > 40:
            return None
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            return None
        return json.dumps(payload, indent=2, ensure_ascii=False)
    match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
    if not match:
        return None
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _arithmetic(text: str) -> str | None:
    lowered = text.lower().replace("what's", "what is").replace("×", "*")
    lowered = re.sub(r"(\d)\s*x\s*(\d)", r"\1*\2", lowered)
    match = re.search(r"(-?\d+(?:\.\d+)?)\s*([\+\-\*/])\s*(-?\d+(?:\.\d+)?)", lowered)
    if not match:
        return None
    if not re.search(r"(what is|whats|calc|compute|equals|\?)", lowered) and len(text) > 40:
        return None
    expr = f"{match.group(1)}{match.group(2)}{match.group(3)}"
    try:
        value = _eval_arith(expr)
    except (ValueError, ZeroDivisionError, SyntaxError, TypeError):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def _eval_arith(expr: str) -> float:
    tree = ast.parse(expr, mode="eval")

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        raise ValueError("unsupported")

    return walk(tree)


def _percent(text: str) -> str | None:
    match = re.search(r"(-?\d+(?:\.\d+)?)\s*%\s*of\s*(-?\d+(?:\.\d+)?)", text.lower())
    if not match:
        return None
    value = float(match.group(1)) * float(match.group(2)) / 100.0
    if value.is_integer():
        return str(int(value))
    return str(round(value, 6))


_CONVERT = {
    ("c", "f"): lambda n: n * 9 / 5 + 32,
    ("f", "c"): lambda n: (n - 32) * 5 / 9,
    ("km", "mi"): lambda n: n * 0.621371,
    ("mi", "km"): lambda n: n / 0.621371,
    ("kg", "lb"): lambda n: n * 2.20462,
    ("lb", "kg"): lambda n: n / 2.20462,
}
_UNIT_ALIASES = {
    "c": "c",
    "celsius": "c",
    "°c": "c",
    "f": "f",
    "fahrenheit": "f",
    "°f": "f",
    "km": "km",
    "kilometer": "km",
    "kilometers": "km",
    "mi": "mi",
    "mile": "mi",
    "miles": "mi",
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "lb": "lb",
    "lbs": "lb",
    "pound": "lb",
    "pounds": "lb",
}


def _convert(text: str) -> str | None:
    match = re.search(
        r"(-?\d+(?:\.\d+)?)\s*(celsius|fahrenheit|kilometers?|kilograms?|pounds?|miles?|°c|°f|[cf]|km|mi|kg|lbs?)\s+(?:to|in|as)\s+(celsius|fahrenheit|kilometers?|kilograms?|pounds?|miles?|°c|°f|[cf]|km|mi|kg|lbs?)\b",
        text.lower(),
    )
    if not match:
        return None
    src = _UNIT_ALIASES.get(match.group(2))
    dst = _UNIT_ALIASES.get(match.group(3))
    if not src or not dst or src == dst:
        return None
    fn = _CONVERT.get((src, dst))
    if not fn:
        return None
    value = fn(float(match.group(1)))
    return str(int(value)) if abs(value - round(value)) < 1e-9 else str(round(value, 4))


def _hash_text(text: str) -> str | None:
    import hashlib

    match = re.search(r"sha256(?:\s+of|\s+hash(?:\s+of)?)\s+['\"]?(.+?)['\"]?\s*$", text, re.I)
    if not match:
        match = re.search(r"sha256\((['\"])(.+)\1\)", text, re.I)
        if not match:
            return None
        payload = match.group(2)
    else:
        payload = match.group(1).strip().strip("'\"")
    if not payload or len(payload) > 4000:
        return None
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _git_meta(text: str) -> str | None:
    import subprocess

    from aihq.paths import ROOT

    lowered = text.lower().strip().rstrip("?")
    mapping = {
        "git branch": ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        "current git branch": ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        "what's the git branch": ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        "what is the git branch": ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        "what branch am i on": ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        "current branch": ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        "git status --short": ["git", "status", "--short"],
        "git status short": ["git", "status", "--short"],
        "git status": ["git", "status", "--short"],
    }
    args = mapping.get(lowered)
    if args is None:
        return None
    try:
        completed = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=3, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = (completed.stdout or completed.stderr or "").strip()
    return out or None


def _config_lookup(text: str) -> str | None:
    lowered = text.lower().strip().rstrip("?")
    if lowered in {"what operating mode", "what's the operating mode", "current operating mode", "aihq mode"}:
        return load_mode().value
    if lowered in {"aihq version", "what version is aihq", "hq version", "what is the aihq version"}:
        from aihq import __version__

        return __version__
    return None


def _path_exists(text: str) -> str | None:
    lowered = text.lower()
    if not any(token in lowered for token in ("exist", "exists", "file there", "path check")):
        return None
    match = re.search(r"(([A-Za-z]:\\[^\s?]+)|(/[^\s?]+)|([\w./\\-]+\.[A-Za-z0-9]+))", text)
    if not match:
        return None
    raw = match.group(1).strip().strip("\"'")
    path = Path(raw)
    if not path.is_absolute():
        path = (ROOT / raw).resolve()
    try:
        path.relative_to(ROOT.resolve())
    except ValueError:
        return None
    return "exists" if path.exists() else "missing"


def _env_set(text: str) -> str | None:
    match = re.search(r"(?:is|does)\s+([A-Z][A-Z0-9_]{1,64})\s+(?:set|exist|defined)", text)
    if not match:
        return None
    name = match.group(1)
    present = name in os.environ and bool(os.environ.get(name))
    return f"{name} is set" if present else f"{name} is not set"


def _json_sort(text: str) -> str | None:
    if "sort" not in text.lower() or "{" not in text:
        return None
    match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
    if not match:
        return None
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True)


def is_transform_request(text: str) -> str | None:
    lower = text.lower()
    for name, needle in (
        ("shorten", "shorter"),
        ("shorten", "simply"),
        ("shorten", "more simply"),
        ("translate-de", "german"),
        ("translate-de", "auf deutsch"),
        ("translate-de", "übersetz"),
        ("naturalize", "more natural"),
        ("bullets", "as bullets"),
    ):
        if needle in lower:
            return name
    if lower.strip() in {"shorter", "again but shorter", "make that shorter"}:
        return "shorten"
    return None


def apply_transform(kind: str, source: str) -> str | None:
    if kind == "shorten":
        first = re.split(r"(?<=[.!?])\s+", source.strip())
        return " ".join(first[:2]).strip() or source
    if kind == "translate-de":
        return None
    if kind == "bullets":
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", source) if p.strip()]
        return "\n".join(f"- {p}" for p in parts[:6])
    if kind == "naturalize":
        return source
    return None


def paid_allowed(mode: OperatingMode) -> bool:
    return mode not in {
        OperatingMode.FREE,
        OperatingMode.ULTRA_FREE,
        OperatingMode.FREE_MAX,
        OperatingMode.LOCAL,
        OperatingMode.CHEAP,
        OperatingMode.PRIVATE,
        OperatingMode.FAST,
        OperatingMode.UNLIMITED_LOCAL,
        OperatingMode.LOCAL_QUALITY,
        OperatingMode.LOCAL_FAST,
        OperatingMode.QWEN,
        OperatingMode.MUSE,
        OperatingMode.UNSLOTH,
    }


def cloud_allowed(mode: OperatingMode) -> bool:
    return mode not in {
        OperatingMode.FREE,
        OperatingMode.ULTRA_FREE,
        OperatingMode.FREE_MAX,
        OperatingMode.LOCAL,
        OperatingMode.CHEAP,
        OperatingMode.PRIVATE,
        OperatingMode.FAST,
        OperatingMode.UNLIMITED_LOCAL,
        OperatingMode.LOCAL_QUALITY,
        OperatingMode.LOCAL_FAST,
        OperatingMode.QWEN,
        OperatingMode.MUSE,
        OperatingMode.UNSLOTH,
    }


def estimate_tokens(text: str) -> int:
    return max(1, len(text.split()))


def memory_likely(text: str, task: TaskClass, complexity) -> bool:
    from aihq.types import Complexity

    if complexity == Complexity.SIMPLE and task in {
        TaskClass.CASUAL,
        TaskClass.CONVERSATION,
        TaskClass.CLASSIFICATION,
        TaskClass.TRANSLATION,
        TaskClass.SUMMARIZATION,
    }:
        return False
    lower = text.lower()
    hints = (
        "remember",
        "last time",
        "prefer",
        "project",
        "continue",
        "my editor",
        "blocker",
        "did we decide",
        "what did we",
        "previous approach",
        "already solve",
        "preference",
    )
    if any(h in lower for h in hints):
        return True
    return task in {
        TaskClass.CODING,
        TaskClass.DEBUGGING,
        TaskClass.ARCHITECTURE,
        TaskClass.PLANNING,
        TaskClass.AGENTIC_EXECUTION,
        TaskClass.DEEP_RESEARCH,
    }


def output_token_budget(complexity, task: TaskClass) -> int:
    from aihq.types import Complexity

    if complexity == Complexity.SIMPLE or task in {TaskClass.CLASSIFICATION, TaskClass.TRANSLATION}:
        return 400
    if complexity == Complexity.COMPLEX or task in {TaskClass.ARCHITECTURE, TaskClass.DEEP_RESEARCH, TaskClass.AGENTIC_EXECUTION}:
        return 2400
    return 1200


def skip_llm_judge(path: str, complexity, text: str, mode: OperatingMode, *, flags: list[str] | None = None) -> bool:
    from aihq.types import Complexity

    if path in {"deterministic", "cache", "transform", "quality_amplify"}:
        return True
    if mode == OperatingMode.ULTRA_FREE:
        return True
    if complexity == Complexity.SIMPLE and len(text) < 500:
        return True
    if flags is not None and not flags and complexity != Complexity.COMPLEX:
        return True
    return False


def append_economy(event: dict) -> None:
    from datetime import datetime

    from aihq.paths import ECONOMY_LOG

    payload = dict(event)
    if not payload.get("ts") and not payload.get("at") and not payload.get("time"):
        payload["ts"] = datetime.now().astimezone().isoformat(timespec="seconds")
    ECONOMY_LOG.parent.mkdir(parents=True, exist_ok=True)
    with ECONOMY_LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def summarize_economy(limit: int = 400) -> dict:
    from aihq.paths import ECONOMY_LOG

    if not ECONOMY_LOG.exists():
        return {
            "events": 0,
            "assumption": "No economy log yet. Cost figures are ESTIMATED from a $3/$15 per 1M token baseline for paid routes.",
        }
    rows = []
    for line in ECONOMY_LOG.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    avoided = sum(1 for r in rows if r.get("path") in {"deterministic", "cache", "transform"})
    paid = sum(int(r.get("paid_calls") or 0) for r in rows)
    free = sum(int(r.get("free_calls") or 0) for r in rows)
    local = sum(int(r.get("local_calls") or 0) for r in rows) or sum(
        1 for r in rows if r.get("provider") in {"offline", "local-ollama", "local-unsloth", "local-llamacpp", "local-openai"} and r.get("path") == "model"
    )
    cache_hits = sum(1 for r in rows if r.get("path") == "cache")
    measured = [float(r.get("measured_cost_eur")) for r in rows if r.get("cost_basis") == "MEASURED" and r.get("measured_cost_eur") not in (None, "")]
    estimated = [float(r.get("estimated_cost_eur") or r.get("actual_cost_eur") or 0) for r in rows if r.get("cost_basis") == "ESTIMATED"]
    unknown = sum(1 for r in rows if r.get("cost_basis") == "UNKNOWN")
    tokens_in = sum(int(r.get("tokens_in") or 0) for r in rows)
    tokens_out = sum(int(r.get("tokens_out") or 0) for r in rows)
    model_calls = sum(int(r.get("model_calls") or 0) for r in rows)
    return {
        "events": len(rows),
        "requests_avoided_model": avoided,
        "cache_hits": cache_hits,
        "local_model_calls": local,
        "free_calls": free,
        "paid_calls": paid,
        "model_calls": model_calls,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "measured_cost_eur": round(sum(measured), 6) if measured else 0.0,
        "estimated_cost_eur": round(sum(estimated), 6) if estimated else 0.0,
        "unknown_cost_events": unknown,
        "assumption": "MEASURED is 0 for local/cache/deterministic or a provider cost field. ESTIMATED uses catalog rates × tokens. UNKNOWN means no invoice and no usable prices (typical for Codex quota). Do not report 'we saved €X' from ESTIMATED or UNKNOWN.",
        "mode": load_mode().value,
    }
