"""Dynamic open/free model discovery and evaluation.

Extends local_lab with ecosystem-wide candidate discovery. Does not auto-install weights.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aihq.paths import CONFIG, DATA, LOCAL_CANDIDATES_PATH
from aihq.yamlutil import load_yaml_file

DISCOVERY_DIR = DATA / "model-discovery"
CANDIDATES_CACHE = DISCOVERY_DIR / "candidates.json"
BENCHMARK_CACHE = DISCOVERY_DIR / "benchmark-matrix.json"
WINNERS_CACHE = DISCOVERY_DIR / "winners.json"

EVAL_DIMENSIONS = (
    "general",
    "reasoning",
    "coding",
    "debugging",
    "tool_use",
    "context",
    "structured_output",
    "writing",
    "humanity",
    "honesty",
    "instructions",
    "speed",
    "memory",
)

# Seed candidates — discovery augments, never replaces measurement
ECOSYSTEM_SEEDS = [
    {
        "id": "gemma-4-e2b",
        "family": "gemma",
        "display_name": "Gemma 4 E2B",
        "params_b": 2,
        "roles": ["router", "fast_chat", "summarizer"],
        "license": "Gemma",
        "source": "https://huggingface.co/google/gemma-4-2b",
        "hf_queries": ["gemma-4-2b", "gemma-4-e2b"],
        "multimodal": True,
        "reasoning": True,
    },
    {
        "id": "gemma-4-e4b",
        "family": "gemma",
        "display_name": "Gemma 4 E4B",
        "params_b": 4,
        "roles": ["router", "planner", "retriever", "critic"],
        "license": "Gemma",
        "source": "https://huggingface.co/google/gemma-4-4b",
        "hf_queries": ["gemma-4-4b", "gemma-4-e4b"],
        "multimodal": True,
        "reasoning": True,
    },
    {
        "id": "gemma-4-12b",
        "family": "gemma",
        "display_name": "Gemma 4 12B",
        "params_b": 12,
        "roles": ["thinker", "reasoning", "vision"],
        "license": "Gemma",
        "source": "https://huggingface.co/google/gemma-4-12b",
        "hf_queries": ["gemma-4-12b"],
        "multimodal": True,
        "reasoning": True,
    },
    {
        "id": "ministral-8b-reasoning",
        "family": "mistral",
        "display_name": "Ministral 8B Reasoning",
        "params_b": 8,
        "roles": ["thinker", "coding_helper"],
        "license": "Apache-2.0",
        "hf_queries": ["ministral-8b-reasoning", "Ministral-8B-reasoning"],
        "reasoning": True,
    },
    {
        "id": "ministral-14b-reasoning",
        "family": "mistral",
        "display_name": "Ministral 14B Reasoning",
        "params_b": 14,
        "roles": ["thinker", "architecture"],
        "license": "Apache-2.0",
        "hf_queries": ["ministral-14b-reasoning"],
        "reasoning": True,
    },
    {
        "id": "qwen3-4b",
        "family": "qwen",
        "display_name": "Qwen3 4B",
        "params_b": 4,
        "roles": ["router", "fast_chat", "context_compressor"],
        "license": "Apache-2.0",
        "hf_queries": ["Qwen3-4B", "qwen3-4b"],
        "reasoning": True,
    },
    {
        "id": "qwen3-8b",
        "family": "qwen",
        "display_name": "Qwen3 8B",
        "params_b": 8,
        "roles": ["coding_helper", "thinker", "verifier"],
        "license": "Apache-2.0",
        "hf_queries": ["Qwen3-8B", "qwen3-8b"],
        "reasoning": True,
    },
    {
        "id": "nemotron-3-4b",
        "family": "nemotron",
        "display_name": "Nemotron 3 4B",
        "params_b": 4,
        "roles": ["router", "retriever"],
        "license": "NVIDIA",
        "hf_queries": ["nemotron-3-4b", "Nemotron-3-4B"],
        "reasoning": True,
    },
]


@dataclass
class DiscoveryCandidate:
    id: str
    display_name: str
    family: str
    params_b: float
    roles: list[str]
    license: str
    source: str
    fits_hardware: bool | None = None
    fit_reason: str = ""
    availability: str = "UNKNOWN"
    hf_id: str = ""
    scores: dict[str, float] = field(default_factory=dict)
    overall_value: float = 0.0
    lifecycle: str = "DISCOVERED"
    evidence: str = "NOT_TESTED"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hf_search(query: str, limit: int = 3) -> list[dict[str, Any]]:
    url = f"https://huggingface.co/api/models?search={urllib.parse.quote(query)}&sort=downloads&direction=-1&limit={limit}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AI-HQ/4.5-discovery"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return []


def _estimate_fits(params_b: float, hw: Any) -> tuple[bool, str]:
    usable_gb = (hw.usable_bytes() / 1024**3) if hasattr(hw, "usable_bytes") else 8.0
    # Q4 rough estimate
    needed = params_b * 0.6 + 1.5
    headroom = usable_gb * 0.78
    if needed <= headroom:
        return True, f"Q4 estimate {needed:.1f}GB fits {headroom:.1f}GB envelope"
    return False, f"Q4 estimate {needed:.1f}GB exceeds {headroom:.1f}GB envelope"


def _merge_local_candidates() -> list[dict[str, Any]]:
    raw = load_yaml_file(LOCAL_CANDIDATES_PATH) if LOCAL_CANDIDATES_PATH.exists() else {}
    return list(raw.get("candidates") or [])


def discover_candidates(*, hf_probe: bool = True) -> dict[str, Any]:
    """Find open-weight and free inference candidates. Does not install."""
    from aihq.local_lab import discover_runtimes, lab_snapshot, profile_hardware

    DISCOVERY_DIR.mkdir(parents=True, exist_ok=True)
    hw = profile_hardware()
    local_rows = _merge_local_candidates()
    local_ids = {str(r.get("id") or "") for r in local_rows}
    discovered: list[DiscoveryCandidate] = []

    for seed in ECOSYSTEM_SEEDS:
        fits, fit_reason = _estimate_fits(float(seed["params_b"]), hw)
        hf_id = ""
        availability = "CATALOG_ONLY"
        if hf_probe:
            for q in seed.get("hf_queries") or [seed["id"]]:
                hits = _hf_search(q, limit=2)
                if hits:
                    hf_id = str(hits[0].get("id") or "")
                    availability = "HF_LISTED"
                    break
                time.sleep(0.15)
        discovered.append(
            DiscoveryCandidate(
                id=seed["id"],
                display_name=seed["display_name"],
                family=seed["family"],
                params_b=float(seed["params_b"]),
                roles=list(seed.get("roles") or []),
                license=str(seed.get("license") or "UNKNOWN"),
                source=str(seed.get("source") or ""),
                fits_hardware=fits,
                fit_reason=fit_reason,
                availability=availability,
                hf_id=hf_id,
                lifecycle="DISCOVERED",
                evidence="NOT_TESTED",
            )
        )

    for row in local_rows:
        cid = str(row.get("id") or "")
        if not cid:
            continue
        params = float(row.get("params_b") or 0)
        fits, fit_reason = _estimate_fits(params, hw) if params else (None, "unknown size")
        discovered.append(
            DiscoveryCandidate(
                id=cid,
                display_name=str(row.get("display_name") or cid),
                family=str(row.get("family") or "local"),
                params_b=params,
                roles=list(row.get("skills") or []),
                license=str(row.get("license") or "UNKNOWN"),
                source=str(row.get("source") or ""),
                fits_hardware=fits,
                fit_reason=fit_reason,
                availability="LOCAL_CATALOG",
                lifecycle="DISCOVERED",
                evidence="NOT_TESTED",
            )
        )

    # Dedupe by id
    by_id: dict[str, DiscoveryCandidate] = {}
    for c in discovered:
        by_id[c.id] = c

    payload = {
        "discovered_at": _now(),
        "hardware": {
            "cpu": hw.cpu_name,
            "ram_gb": round((hw.ram_bytes or 0) / 1024**3, 2),
            "acceleration": hw.acceleration,
        },
        "runtimes": discover_runtimes(),
        "local_lab": lab_snapshot(),
        "candidates": [c.to_dict() for c in by_id.values()],
        "count": len(by_id),
        "hf_probe": hf_probe,
        "note": "DISCOVERED ≠ promoted. Benchmark before production routing.",
    }
    CANDIDATES_CACHE.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return payload


def _prior_score(candidate: dict[str, Any]) -> dict[str, float]:
    """Hand-authored priors — replaced by measurement when lab profiles exist."""
    params = float(candidate.get("params_b") or 8)
    fits = candidate.get("fits_hardware")
    speed = 0.85 if params <= 4 else 0.7 if params <= 8 else 0.45
    if fits is False:
        speed *= 0.2
    family = str(candidate.get("family") or "")
    reasoning = 0.75 if candidate.get("reasoning") or "reasoning" in str(candidate.get("roles")) else 0.55
    if family == "gemma":
        reasoning = min(0.82, reasoning + 0.05)
    coding = 0.7 if "coding" in str(candidate.get("roles")) or family == "qwen" else 0.5
    return {
        "general": 0.6,
        "reasoning": reasoning,
        "coding": coding,
        "debugging": coding * 0.95,
        "tool_use": 0.55,
        "context": 0.65 if params >= 8 else 0.5,
        "structured_output": 0.6,
        "writing": 0.65,
        "humanity": 0.6,
        "honesty": 0.5,
        "instructions": 0.65,
        "speed": speed,
        "memory": 0.9 if fits else 0.3,
    }


def benchmark_matrix(*, live: bool = False) -> dict[str, Any]:
    """Build evaluation matrix. Live measurement delegates to local_lab when runtimes serve weights."""
    if not CANDIDATES_CACHE.exists():
        discover_candidates(hf_probe=False)
    base = json.loads(CANDIDATES_CACHE.read_text(encoding="utf-8"))
    rows = []
    measured_ids: set[str] = set()

    if live:
        from aihq.local_lab import run_live_if_loaded

        live_result = run_live_if_loaded("local")
        for prof in live_result.get("profiles") or []:
            cid = str(prof.get("candidate_id") or prof.get("model") or "")
            if cid:
                measured_ids.add(cid)

    from aihq.optimize import task_winners

    winners = task_winners()

    for cand in base.get("candidates") or []:
        cid = str(cand.get("id") or "")
        scores = _prior_score(cand)
        evidence = "PRIOR"
        if cid in measured_ids:
            evidence = "MEASURED"
        elif any(cid in str(v) for v in (winners or {}).values()):
            evidence = "PROMOTED"
        overall = _overall_value(scores, cand)
        rows.append({**cand, "scores": scores, "overall_value": overall, "evidence": evidence})

    rows.sort(key=lambda r: r.get("overall_value") or 0, reverse=True)
    payload = {
        "benchmarked_at": _now(),
        "live": live,
        "dimensions": list(EVAL_DIMENSIONS),
        "matrix": rows,
        "measured_count": len(measured_ids),
    }
    BENCHMARK_CACHE.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return payload


def _overall_value(scores: dict[str, float], candidate: dict[str, Any]) -> float:
    quality = (
        scores.get("reasoning", 0.5) * 0.2
        + scores.get("coding", 0.5) * 0.2
        + scores.get("general", 0.5) * 0.15
        + scores.get("instructions", 0.5) * 0.15
        + scores.get("honesty", 0.5) * 0.1
        + scores.get("speed", 0.5) * 0.2
    )
    reliability = 0.9 if candidate.get("availability") == "HF_LISTED" else 0.7
    cost_eff = 1.0  # open-weight local
    hw_fit = 1.0 if candidate.get("fits_hardware") else 0.25 if candidate.get("fits_hardware") is False else 0.6
    return round(quality * reliability * cost_eff * hw_fit, 4)


def compare_models(left: str, right: str) -> dict[str, Any]:
    if not BENCHMARK_CACHE.exists():
        benchmark_matrix()
    matrix = json.loads(BENCHMARK_CACHE.read_text(encoding="utf-8")).get("matrix") or []
    a = next((r for r in matrix if r.get("id") == left), None)
    b = next((r for r in matrix if r.get("id") == right), None)
    if not a or not b:
        return {"error": "models not in benchmark matrix", "left": left, "right": right}
    delta = {dim: round((a.get("scores") or {}).get(dim, 0) - (b.get("scores") or {}).get(dim, 0), 3) for dim in EVAL_DIMENSIONS}
    winner = left if (a.get("overall_value") or 0) >= (b.get("overall_value") or 0) else right
    return {"left": a, "right": b, "delta": delta, "winner": winner, "note": "Prior-based until live benchmark profiles exist."}


def compute_winners() -> dict[str, Any]:
    if not BENCHMARK_CACHE.exists():
        benchmark_matrix()
    matrix = json.loads(BENCHMARK_CACHE.read_text(encoding="utf-8")).get("matrix") or []
    from aihq.optimize import task_winners

    lab_winners = task_winners()
    role_winners: dict[str, Any] = {}
    categories = {
        "router": lambda s: s.get("speed", 0) * 0.6 + s.get("instructions", 0) * 0.4,
        "thinker": lambda s: s.get("reasoning", 0) * 0.7 + s.get("debugging", 0) * 0.3,
        "coder": lambda s: s.get("coding", 0) * 0.8 + s.get("tool_use", 0) * 0.2,
        "summarizer": lambda s: s.get("writing", 0) * 0.5 + s.get("speed", 0) * 0.5,
        "fast_chat": lambda s: s.get("speed", 0) * 0.7 + s.get("humanity", 0) * 0.3,
        "retriever": lambda s: s.get("context", 0) * 0.6 + s.get("speed", 0) * 0.4,
        "verifier": lambda s: s.get("honesty", 0) * 0.5 + s.get("reasoning", 0) * 0.5,
    }
    eligible = [r for r in matrix if r.get("fits_hardware") is not False]
    for role, scorer in categories.items():
        best = max(eligible, key=lambda r: scorer(r.get("scores") or {}), default=None)
        if best:
            role_winners[role] = {
                "id": best.get("id"),
                "overall_value": best.get("overall_value"),
                "evidence": best.get("evidence"),
                "note": "Prior until measured; lab winners override when promoted.",
            }
    payload = {
        "computed_at": _now(),
        "role_winners": role_winners,
        "lab_winners": lab_winners,
        "top_candidates": [r.get("id") for r in matrix[:8]],
    }
    WINNERS_CACHE.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return payload
