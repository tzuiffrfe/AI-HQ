"""Local maximization layer: memory budgeting, context Pareto, KV options, sub-modes,
prompt engineering, context compression, project memory, cross-model workflows, and
quality-per-second metrics. Sits under local_optimizer; does not replace SMART routing."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from aihq.local_lab import (
    LAB_DIR,
    TASK_TO_SKILL,
    append_profile,
    estimate_memory,
    load_candidates,
    load_warming,
    profile_hardware,
    qwen_reasoning_extra,
    record_use,
)
from aihq.paths import CONFIG, DATA, ROOT
from aihq.types import Complexity, TaskClass
from aihq.yamlutil import load_yaml_file

SUB_MODES_PATH = CONFIG / "local" / "sub-modes.yaml"
SYSTEM_PROMPTS_PATH = CONFIG / "local" / "system-prompts.yaml"
CONTEXT_PACKS_PATH = CONFIG / "local" / "context-packs.yaml"
PROJECT_MEMORY_DIR = DATA / "project-memory"
PROFILES_JSONL = LAB_DIR / "profiles.jsonl"

CONTEXT_SWEEP_POINTS = [256, 384, 512, 768, 1024, 1536, 2048, 3072, 4096]
THREAD_SWEEP_POINTS = [4, 5, 6, 7, 8, 9, 10, 11, 12]
BATCH_SWEEP = [(256, 256), (512, 256), (512, 512), (1024, 512)]

FAMILY_CATALOG = {
    "qwen": "qwen3.8-27b",
    "muse": "muse-glimmer-30b",
}

KV_CACHE_OPTIONS = [
    {"id": "f16_f16", "cache_type_k": "f16", "cache_type_v": "f16", "note": "baseline full precision"},
    {"id": "q8_q8", "cache_type_k": "q8_0", "cache_type_v": "q8_0", "note": "half KV memory, CPU-friendly"},
    {"id": "q4_q4", "cache_type_k": "q4_0", "cache_type_v": "q4_0", "note": "aggressive KV quant"},
]


@dataclass
class MemoryBreakdown:
    family: str
    context: int
    weights_gb: float
    runtime_gb: float
    kv_gb: float
    prompt_gb: float
    tools_gb: float
    generated_gb: float
    safety_gb: float
    total_gb: float
    ram_gb: float
    free_ram_gb: float
    fits: bool
    headroom_gb: float
    kv_by_context: dict[int, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ServerFlags:
    """Validated llama.cpp server flags for this machine."""

    threads: int = 8
    context: int = 512
    batch: int = 512
    ubatch: int = 512
    threads_batch: int | None = None
    cache_type_k: str | None = None
    cache_type_v: str | None = None
    flash_attn: str | None = None  # auto | on | off
    mlock: bool = False
    parallel_slots: int = 1
    cpu_mask: str | None = None
    cont_batching: bool = True

    def argv_extensions(self) -> list[str]:
        args: list[str] = []
        if self.batch:
            args.extend(["-b", str(self.batch)])
        if self.ubatch:
            args.extend(["-ub", str(self.ubatch)])
        if self.threads_batch:
            args.extend(["-tb", str(self.threads_batch)])
        if self.cache_type_k:
            args.extend(["--cache-type-k", self.cache_type_k])
        if self.cache_type_v:
            args.extend(["--cache-type-v", self.cache_type_v])
        if self.flash_attn:
            args.extend(["-fa", self.flash_attn])
        if self.mlock:
            args.append("--mlock")
        if self.parallel_slots > 1:
            args.extend(["-np", str(self.parallel_slots)])
        if self.cont_batching:
            args.append("--cont-batching")
        return args


def _candidate_for_family(family: str) -> dict[str, Any] | None:
    catalog = load_candidates()
    cid = FAMILY_CATALOG.get(family)
    for cand in catalog.get("candidates") or []:
        if str(cand.get("id")) == cid or str(cand.get("family")) == family:
            return cand
    return None


def memory_breakdown(
    family: str,
    context: int,
    *,
    prompt_tokens: int = 512,
    tool_tokens: int = 256,
    max_output_tokens: int = 512,
    quant: str = "IQ2_XXS",
    safety_gb: float | None = None,
) -> MemoryBreakdown:
    """Separate weight memory from context/KV and show where RAM goes."""
    hw = profile_hardware()
    cand = _candidate_for_family(family)
    if not cand:
        raise ValueError(f"unknown family {family}")
    est = estimate_memory(cand, quant, context=context, hardware=hw)
    catalog = load_candidates()
    safety = safety_gb if safety_gb is not None else float(catalog.get("min_free_ram_gb") or 6) * 0.22 + 1.4
    # ~4 bytes/token rough for prompt + generation working set
    tok_gb = (prompt_tokens + max_output_tokens) * 4 / 1e9
    tools_gb = tool_tokens * 4 / 1e9
    kv_by_ctx: dict[int, float] = {}
    for ctx in CONTEXT_SWEEP_POINTS:
        e = estimate_memory(cand, quant, context=ctx, hardware=hw)
        kv_by_ctx[ctx] = e.kv_gb
    ram_gb = round((hw.ram_bytes or 0) / 1024**3, 2)
    free_gb = round((hw.ram_available_bytes or 0) / 1024**3, 2)
    total = est.weight_gb + est.runtime_overhead_gb + est.kv_gb + tok_gb + tools_gb + safety
    headroom = ram_gb - total if ram_gb else 0.0
    fits = est.fits and headroom > 0
    return MemoryBreakdown(
        family=family,
        context=context,
        weights_gb=est.weight_gb,
        runtime_gb=est.runtime_overhead_gb,
        kv_gb=est.kv_gb,
        prompt_gb=round(tok_gb * (prompt_tokens / max(prompt_tokens + max_output_tokens, 1)), 3),
        tools_gb=round(tools_gb, 3),
        generated_gb=round(tok_gb * (max_output_tokens / max(prompt_tokens + max_output_tokens, 1)), 3),
        safety_gb=round(safety, 2),
        total_gb=round(total, 2),
        ram_gb=ram_gb,
        free_ram_gb=free_gb,
        fits=fits,
        headroom_gb=round(headroom, 2),
        kv_by_context=kv_by_ctx,
    )


def max_viable_context(family: str, *, quant: str = "IQ2_XXS", reserve_gb: float = 2.0) -> int:
    """Largest context that fits in RAM without paging."""
    hw = profile_hardware()
    cand = _candidate_for_family(family)
    if not cand:
        return 512
    ram_gb = (hw.ram_bytes or 0) / 1024**3
    best = 256
    for ctx in CONTEXT_SWEEP_POINTS:
        est = estimate_memory(cand, quant, context=ctx, hardware=hw)
        need = est.weight_gb + est.runtime_overhead_gb + est.kv_gb + est.headroom_gb + reserve_gb
        if need <= ram_gb:
            best = ctx
    return best


def pareto_context_pick(results: list[dict[str, Any]], *, min_tok_s: float = 1.2) -> dict[str, Any]:
    """Pick maximum practical context without destroying speed or stability."""
    viable = [r for r in results if r.get("ok") and float(r.get("tok_s") or 0) >= min_tok_s]
    if not viable:
        viable = [r for r in results if r.get("ok")]
    if not viable:
        return {"context": 512, "reason": "no viable probes; fallback 512"}
    # Score: context weight + tok/s - TTFT penalty - OOM penalty
    def score(row: dict[str, Any]) -> float:
        ctx = float(row.get("context") or 512)
        tok_s = float(row.get("tok_s") or 0)
        ttft = float(row.get("ttft_ms") or 99999) / 1000
        oom = 5.0 if row.get("oom") else 0.0
        unstable = 2.0 if row.get("unstable") else 0.0
        return ctx * 0.002 + tok_s * 3.0 - ttft * 0.08 - oom - unstable

    best = max(viable, key=score)
    return {
        "context": int(best.get("context") or 512),
        "tok_s": best.get("tok_s"),
        "ttft_ms": best.get("ttft_ms"),
        "reason": f"Pareto: ctx={best.get('context')} tok/s={best.get('tok_s')} ttft={best.get('ttft_ms')}ms",
    }


def quality_per_second(quality: float, total_seconds: float, *, ram_gb: float = 9.0, tokens: int = 1) -> dict[str, float]:
    total_seconds = max(total_seconds, 0.001)
    tokens = max(tokens, 1)
    return {
        "quality_per_second": round(quality / total_seconds, 4),
        "quality_per_gb_ram": round(quality / max(ram_gb, 0.1), 4),
        "quality_per_token": round(quality / tokens, 4),
    }


def load_sub_modes() -> dict[str, Any]:
    if SUB_MODES_PATH.exists():
        return load_yaml_file(SUB_MODES_PATH)
    return {"modes": {}}


def get_sub_mode(family: str, mode_name: str) -> dict[str, Any]:
    cfg = load_sub_modes()
    key = f"{family}_{mode_name}" if not mode_name.startswith(family) else mode_name
    modes = cfg.get("modes") or {}
    if key in modes:
        return dict(modes[key])
    # Aliases like qwen_coding → qwen_coding
    for alias, target in (cfg.get("aliases") or {}).items():
        if alias == mode_name or alias == key:
            return dict(modes.get(str(target)) or {})
    return {}


def resolve_sub_mode(family: str, task: TaskClass, complexity: Complexity) -> str:
    skill = TASK_TO_SKILL.get(task, "conversation")
    if family == "qwen":
        if skill in {"coding", "debugging", "agentic"}:
            return "qwen_coding" if complexity != Complexity.COMPLEX else "qwen_reasoning"
        if complexity == Complexity.COMPLEX:
            return "qwen_reasoning"
        if complexity == Complexity.SIMPLE:
            return "qwen_fast"
        return "qwen_quality"
    if skill in {"summarization", "classification", "memory"}:
        return "muse_summary"
    if skill in {"agentic", "planning"}:
        return "muse_agent"
    if complexity == Complexity.SIMPLE:
        return "muse_fast"
    return "muse_balanced"


def server_flags_for(family: str, task: TaskClass, complexity: Complexity) -> ServerFlags:
    sub = get_sub_mode(family, resolve_sub_mode(family, task, complexity))
    cfg = load_best_config_merged()
    family_cfg = (cfg.get("models") or {}).get(family) or {}
    ctx = budget_context(task, complexity, family)
    return ServerFlags(
        threads=int(sub.get("threads") or family_cfg.get("threads") or 6),
        context=int(sub.get("context") or ctx),
        batch=int(sub.get("batch") or family_cfg.get("batch") or 512),
        ubatch=int(sub.get("ubatch") or family_cfg.get("ubatch") or 512),
        cache_type_k=sub.get("cache_type_k") or family_cfg.get("cache_type_k"),
        cache_type_v=sub.get("cache_type_v") or family_cfg.get("cache_type_v"),
        flash_attn=sub.get("flash_attn"),
        mlock=bool(sub.get("mlock") or False),
        parallel_slots=int(sub.get("parallel_slots") or 1),
    )


def load_best_config_merged() -> dict[str, Any]:
    from aihq.local_optimizer import load_best_config

    return load_best_config()


def load_system_prompts() -> dict[str, Any]:
    if SYSTEM_PROMPTS_PATH.exists():
        return load_yaml_file(SYSTEM_PROMPTS_PATH)
    return {"prompts": {}}


def system_prompt_for(family: str, task: TaskClass, *, pack: str | None = None) -> str:
    prompts = load_system_prompts()
    skill = TASK_TO_SKILL.get(task, "conversation")
    key = f"{family}_{skill}"
    if pack:
        key = f"{family}_{pack}"
    base = str((prompts.get("prompts") or {}).get(key) or (prompts.get("prompts") or {}).get(family) or "")
    shared = str(prompts.get("shared_prefix") or "")
    return f"{shared}\n{base}".strip() if shared else base


def load_context_packs() -> dict[str, Any]:
    if CONTEXT_PACKS_PATH.exists():
        return load_yaml_file(CONTEXT_PACKS_PATH)
    return {"packs": {}}


def context_pack_for(task: TaskClass) -> dict[str, Any]:
    packs = load_context_packs()
    skill = TASK_TO_SKILL.get(task, "conversation")
    mapping = {
        "coding": "CODING_PACK",
        "debugging": "CODING_PACK",
        "agentic": "AGENT_PACK",
        "planning": "REASONING_PACK",
        "summarization": "SUMMARY_PACK",
        "conversation": "SUMMARY_PACK",
        "research_assist": "REASONING_PACK",
        "memory": "PROJECT_PACK",
    }
    name = mapping.get(skill, "PROJECT_PACK")
    return dict((packs.get("packs") or {}).get(name) or {})


def budget_context(
    task: TaskClass,
    complexity: Complexity,
    family: str,
    *,
    prompt_tokens: int = 0,
    tool_count: int = 0,
    expected_output: int = 256,
) -> int:
    """Dynamic context from task complexity, RAM, tools, and prompt length."""
    cfg = load_best_config_merged()
    policy = cfg.get("context_policy") or {}
    simple = int(policy.get("simple") or 512)
    medium = int(policy.get("medium") or 1024)
    complex_ctx = int(policy.get("complex") or 2048)
    skill = TASK_TO_SKILL.get(task, "conversation")
    if complexity == Complexity.SIMPLE and skill in {"summarization", "conversation", "memory"}:
        base = simple
    elif complexity == Complexity.COMPLEX or skill in {"coding", "debugging", "agentic", "planning"}:
        base = complex_ctx if skill in {"coding", "debugging", "agentic", "planning"} else medium
    elif skill in {"coding", "debugging"}:
        base = medium
    else:
        base = simple
    tool_overhead = min(512, tool_count * 64)
    prompt_overhead = min(1024, prompt_tokens // 2)
    needed = base + tool_overhead + prompt_overhead + expected_output
    cap = max_viable_context(family)
    return min(needed, cap, 4096)


def compress_context(text: str, *, max_chars: int = 8000, preserve_signatures: bool = True) -> str:
    """Rank, dedupe, and compact context for higher effective window."""
    if len(text) <= max_chars:
        return text
    blocks = re.split(r"\n(?=#+ |\*\*|```|def |class |import )", text)
    seen: set[str] = set()
    ranked: list[tuple[float, str]] = []
    for block in blocks:
        norm = re.sub(r"\s+", " ", block.strip())[:200]
        if not norm or norm in seen:
            continue
        seen.add(norm)
        score = 0.0
        if preserve_signatures:
            if re.search(r"\b(def |class |import |error|traceback|test_)", block, re.I):
                score += 3.0
            if "```" in block:
                score += 2.0
        score += min(2.0, len(block) / 2000)
        ranked.append((score, block.strip()))
    ranked.sort(key=lambda x: x[0], reverse=True)
    out: list[str] = []
    total = 0
    for _, block in ranked:
        if total + len(block) > max_chars:
            remain = max_chars - total
            if remain > 200:
                out.append(block[:remain] + "\n…")
            break
        out.append(block)
        total += len(block)
    return "\n\n".join(out)


def project_memory_path(project_id: str) -> Path:
    safe = re.sub(r"[^\w\-]+", "_", project_id)[:80]
    return PROJECT_MEMORY_DIR / f"{safe}.json"


def load_project_memory(project_id: str) -> dict[str, Any]:
    path = project_memory_path(project_id)
    if not path.exists():
        return {"project_id": project_id, "summary": "", "modules": [], "known_bugs": [], "test_commands": []}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"project_id": project_id, "summary": "", "modules": [], "known_bugs": [], "test_commands": []}


def save_project_memory(project_id: str, payload: dict[str, Any]) -> Path:
    PROJECT_MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    path = project_memory_path(project_id)
    payload["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def project_context_block(project_id: str) -> str:
    mem = load_project_memory(project_id)
    parts = [
        f"Project: {project_id}",
        f"Architecture: {mem.get('architecture_summary') or mem.get('summary') or 'unknown'}",
        f"Branch: {mem.get('current_branch') or 'unknown'}",
        f"Key files: {', '.join(mem.get('important_files') or mem.get('modules') or [])[:500]}",
        f"Test commands: {', '.join(mem.get('test_commands') or [])}",
    ]
    if mem.get("known_bugs"):
        parts.append(f"Known bugs: {'; '.join(str(x) for x in mem['known_bugs'][:5])}")
    return "\n".join(parts)


def muse_reasoning_extra(complexity: Complexity, task: TaskClass) -> dict[str, Any]:
    """Muse: minimal thinking on simple tasks; enable only when needed."""
    if complexity == Complexity.SIMPLE:
        return {"enable_thinking": False, "chat_template_kwargs": {"enable_thinking": False}}
    if task in {TaskClass.PLANNING, TaskClass.ARCHITECTURE} and complexity == Complexity.COMPLEX:
        return {"enable_thinking": True, "chat_template_kwargs": {"enable_thinking": True}}
    return {"enable_thinking": False, "chat_template_kwargs": {"enable_thinking": False}}


def reasoning_for_model(model: str, complexity: Complexity, task: TaskClass) -> dict[str, Any]:
    if "qwen" in model.lower():
        return qwen_reasoning_extra(complexity, task, supported=True)
    if "muse" in model.lower():
        return muse_reasoning_extra(complexity, task)
    return {}


def output_budget(task: TaskClass, complexity: Complexity) -> int:
    skill = TASK_TO_SKILL.get(task, "conversation")
    if complexity == Complexity.SIMPLE and skill in {"summarization", "conversation", "memory"}:
        return 128
    if skill in {"coding", "debugging"}:
        return 768 if complexity == Complexity.COMPLEX else 512
    if skill in {"agentic", "planning"}:
        return 1024 if complexity == Complexity.COMPLEX else 512
    if skill == "research_assist":
        return 896
    return 384


def adaptive_ttl(*, interactive: bool = True, memory_pressure: bool = False) -> float:
    """Warm TTL: longer in interactive sessions, immediate under pressure."""
    if memory_pressure:
        return 30.0
    if interactive:
        return 900.0
    return 300.0


def predict_next_model(recent_tasks: list[TaskClass]) -> dict[str, float]:
    """P(next=qwen), P(next=muse) from recent task history."""
    if not recent_tasks:
        return {"qwen": 0.55, "muse": 0.45}
    qwen_w = muse_w = 0.0
    for task in recent_tasks[-8:]:
        skill = TASK_TO_SKILL.get(task, "conversation")
        if skill in {"coding", "debugging", "agentic", "planning"}:
            qwen_w += 1.0
        elif skill in {"summarization", "conversation", "memory"}:
            muse_w += 1.0
        else:
            qwen_w += 0.4
            muse_w += 0.6
    total = qwen_w + muse_w or 1.0
    return {"qwen": round(qwen_w / total, 3), "muse": round(muse_w / total, 3)}


def should_prewarm(current: str | None, recent_tasks: list[TaskClass], *, memory_ok: bool = True) -> str | None:
    if not memory_ok:
        return None
    probs = predict_next_model(recent_tasks)
    target = "qwen" if probs["qwen"] >= probs["muse"] else "muse"
    if current == target:
        return None
    if max(probs.values()) < 0.6:
        return None
    return target


def compact_tool_index(tools: list[dict[str, Any]], selected: list[str] | None = None) -> list[dict[str, Any]]:
    """Compact tool schemas: index first, expand only selected tools."""
    if not tools:
        return []
    if not selected:
        return [
            {
                "type": "function",
                "function": {
                    "name": t.get("function", {}).get("name") or t.get("name"),
                    "description": (t.get("function", {}).get("description") or "")[:80],
                },
            }
            for t in tools
        ]
    names = set(selected)
    return [t for t in tools if (t.get("function") or {}).get("name") in names or t.get("name") in names]


def verify_code_deterministic(code: str, project_root: Path | None = None) -> dict[str, Any]:
    """Run typecheck/lint/tests when available; no extra LLM verifier."""
    root = project_root or ROOT
    results: dict[str, Any] = {"ok": True, "steps": []}

    def _run(cmd: list[str], name: str) -> None:
        try:
            proc = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=120, check=False)
            step = {"name": name, "ok": proc.returncode == 0, "code": proc.returncode}
            if proc.stdout:
                step["stdout"] = proc.stdout[-500:]
            if proc.stderr:
                step["stderr"] = proc.stderr[-500:]
            results["steps"].append(step)
            if proc.returncode != 0:
                results["ok"] = False
        except (OSError, subprocess.TimeoutExpired) as exc:
            results["steps"].append({"name": name, "ok": False, "error": type(exc).__name__})
            results["ok"] = False

    if (root / "pyproject.toml").exists() or (root / "setup.py").exists():
        if shutil_which("python"):
            _run(["python", "-m", "compileall", "-q", "aihq"], "py_compile")
    if (root / "package.json").exists() and shutil_which("npm"):
        pkg = json.loads((root / "package.json").read_text(encoding="utf-8"))
        if "scripts" in pkg and "typecheck" in pkg["scripts"]:
            _run(["npm", "run", "typecheck"], "typecheck")
        if "scripts" in pkg and "test" in pkg["scripts"]:
            _run(["npm", "run", "test", "--", "--runInBand"], "test")
    if not results["steps"]:
        syntax_ok = bool(code.strip()) and "def " in code or "function " in code or "class " in code
        results["steps"].append({"name": "heuristic", "ok": syntax_ok})
        results["ok"] = syntax_ok
    return results


def shutil_which(cmd: str) -> bool:
    import shutil

    return bool(shutil.which(cmd))


TASK_FIXTURES: dict[str, list[dict[str, str]]] = {
    "qwen": [
        {"skill": "coding", "prompt": "Return a Python function is_palindrome(s). Code only."},
        {"skill": "coding", "prompt": "Return a TypeScript function clamp(n, min, max). Code only."},
        {"skill": "debugging", "prompt": "Fix: def div(a,b): return a/b when b=0. Return fixed function only."},
        {"skill": "debugging", "prompt": "Why does `x = x + [1]` mutate a default arg? One sentence fix."},
        {"skill": "reasoning", "prompt": "If all bloops are razzies and some razzies are lazzies, can a bloop be a lazzie? Brief."},
        {"skill": "reasoning", "prompt": "Estimate 17*23 without calculator. Show steps briefly."},
        {"skill": "agent", "prompt": "List 3 files to inspect for routing logic in a Python CLI. Names only."},
        {"skill": "agent", "prompt": "Plan: add TTL to model scheduler. Three bullet steps."},
        {"skill": "coding", "prompt": "Return SQL to count rows grouped by status. Query only."},
        {"skill": "reasoning", "prompt": "Compare mmap vs mlock for LLM weights on 16GB RAM. Two sentences."},
    ],
    "muse": [
        {"skill": "summarization", "prompt": "Summarize in 8 words: local models need measured promotion."},
        {"skill": "summarization", "prompt": "TL;DR: sequential load saves RAM on small PCs."},
        {"skill": "classification", "prompt": "Classify: 'refactor the router' → coding|chat|research. One word."},
        {"skill": "classification", "prompt": "Classify: 'what is KV cache' → coding|chat|research. One word."},
        {"skill": "coding", "prompt": "Return one-line bash: list listening TCP ports."},
        {"skill": "coding", "prompt": "Return JSON: {\"ok\":true} only."},
        {"skill": "agent", "prompt": "Name two lightweight tasks for a fast local model."},
        {"skill": "agent", "prompt": "Pick muse or qwen for summarization. One word."},
        {"skill": "summarization", "prompt": "Compress: 'The optimizer benchmarks threads and context to find Pareto points.' 5 words."},
        {"skill": "classification", "prompt": "Route 'fix failing test' to qwen or muse? One word."},
    ],
}


def run_task_completion_benchmark(family: str, *, probe_fn: Any | None = None) -> dict[str, Any]:
    """Run fixture tasks; score completion rate and quality density."""
    from aihq.local_optimizer import probe_inference

    fixtures = TASK_FIXTURES.get(family, [])
    results = []
    for fix in fixtures:
        if probe_fn:
            row = probe_fn(family, prompt=fix["prompt"])
        else:
            row = probe_inference(family, prompt=fix["prompt"])
        text = str(row.get("text") or "").lower()
        ok = bool(row.get("ok"))
        quality = 0.3
        if ok:
            if fix["skill"] == "coding" and ("def " in text or "function" in text or "select" in text):
                quality = 0.85
            elif fix["skill"] == "summarization" and 3 <= len(text.split()) <= 20:
                quality = 0.8
            elif fix["skill"] == "classification" and any(w in text for w in ("coding", "chat", "research", "qwen", "muse")):
                quality = 0.75
            elif fix["skill"] in {"reasoning", "agent", "debugging"} and len(text) > 10:
                quality = 0.7
            else:
                quality = 0.5
        lat_s = float(row.get("latency_ms") or 0) / 1000
        qps = quality_per_second(quality, lat_s)
        results.append({**fix, **row, "quality": quality, **qps})
    completed = [r for r in results if r.get("quality", 0) >= 0.6]
    avg_qps = sum(r["quality_per_second"] for r in results) / max(len(results), 1)
    return {
        "family": family,
        "fixtures": len(fixtures),
        "completion_rate": round(len(completed) / max(len(fixtures), 1), 3),
        "avg_quality_per_second": round(avg_qps, 4),
        "results": results,
    }


def run_cross_model_workflow(workflow: str = "muse_qwen_verify", *, probe_qwen: Any | None = None, probe_muse: Any | None = None) -> dict[str, Any]:
    """Benchmark Muse→Qwen→deterministic chains."""
    from aihq.local_optimizer import probe_inference, switch_model

    steps = []
    t0 = time.perf_counter()
    if workflow in {"muse_qwen", "muse_qwen_verify", "classify_solve"}:
        switch_model("muse")
        muse_row = (probe_muse or probe_inference)("muse", prompt="Classify task 'implement TTL watcher' as light|heavy. One word.")
        steps.append({"step": "muse_classify", **muse_row})
        switch_model("qwen")
        qwen_row = (probe_qwen or probe_inference)(
            "qwen",
            prompt="Implement a Python function ttl_remaining(last_used: float, ttl_s: float) -> float. Code only.",
        )
        steps.append({"step": "qwen_implement", **qwen_row})
        if workflow == "muse_qwen_verify":
            code = str(qwen_row.get("text") or "")
            verify = verify_code_deterministic(code)
            steps.append({"step": "verify", **verify})
    elif workflow == "qwen_muse":
        switch_model("qwen")
        qwen_row = (probe_qwen or probe_inference)("qwen", prompt="Explain KV cache quantization in 2 sentences.")
        switch_model("muse")
        muse_row = (probe_muse or probe_inference)("muse", prompt=f"Summarize in 6 words: {qwen_row.get('text', '')[:200]}")
        steps.append({"step": "qwen_explain", **qwen_row})
        steps.append({"step": "muse_summarize", **muse_row})
    else:
        return {"error": f"unknown workflow {workflow}"}
    total_s = time.perf_counter() - t0
    qualities = [float(s.get("quality") or (0.7 if s.get("ok") else 0.2)) for s in steps if "ok" in s]
    avg_q = sum(qualities) / max(len(qualities), 1)
    return {
        "workflow": workflow,
        "steps": steps,
        "total_seconds": round(total_s, 2),
        **quality_per_second(avg_q, total_s),
    }


def benchmark_kv_option(family: str, option: dict[str, Any], *, threads: int = 6, context: int = 512) -> dict[str, Any]:
    from aihq.local_optimizer import probe_inference, start_server

    flags = ServerFlags(
        threads=threads,
        context=context,
        cache_type_k=option.get("cache_type_k"),
        cache_type_v=option.get("cache_type_v"),
    )
    started = start_server(family, threads=threads, context=context, flags=flags)
    if not started.get("ok"):
        return {"id": option.get("id"), "ok": False, "error": started.get("error")}
    time.sleep(1)
    probe = probe_inference(family)
    mem = memory_breakdown(family, context)
    return {
        "id": option.get("id"),
        "note": option.get("note"),
        "cache_type_k": option.get("cache_type_k"),
        "cache_type_v": option.get("cache_type_v"),
        "memory_kv_gb": mem.kv_gb,
        "memory_total_gb": mem.total_gb,
        **probe,
    }


def benchmark_unsloth_vs_llamacpp(family: str) -> dict[str, Any]:
    from aihq.local_optimizer import probe_inference, start_server
    from aihq.local_setup import unsloth_status

    us = unsloth_status()
    llama_row: dict[str, Any] = {"runtime": "llamacpp"}
    started = start_server(family)
    if started.get("ok"):
        time.sleep(1)
        llama_row.update(probe_inference(family))
        llama_row["load_ms"] = started.get("load_ms")
    else:
        llama_row["ok"] = False
        llama_row["error"] = started.get("error")
    unsloth_row: dict[str, Any] = {"runtime": "unsloth", "installed": us.get("installed"), "running": us.get("running")}
    if us.get("running"):
        import os
        import urllib.request

        base = str(us.get("openai_compat") or us.get("endpoint") or "http://127.0.0.1:8001")
        model = "qwen3.8-local" if family == "qwen" else "muse-glimmer-local"
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": "Reply pong."}],
            "max_tokens": 16,
        }
        start = time.perf_counter()
        try:
            req = urllib.request.Request(
                base.rstrip("/") + "/v1/chat/completions",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = json.loads(resp.read().decode())
            elapsed = (time.perf_counter() - start) * 1000
            timings = body.get("timings") or {}
            unsloth_row.update(
                {
                    "ok": True,
                    "latency_ms": elapsed,
                    "tok_s": timings.get("predicted_per_second"),
                    "ttft_ms": timings.get("prompt_ms"),
                }
            )
        except Exception as exc:  # noqa: BLE001
            unsloth_row["ok"] = False
            unsloth_row["error"] = type(exc).__name__
    else:
        unsloth_row["ok"] = False
        unsloth_row["error"] = "unsloth not running"
    winner = "llamacpp"
    if unsloth_row.get("ok") and llama_row.get("ok"):
        if float(unsloth_row.get("tok_s") or 0) > float(llama_row.get("tok_s") or 0) * 1.1:
            winner = "unsloth"
    elif unsloth_row.get("ok") and not llama_row.get("ok"):
        winner = "unsloth"
    return {"family": family, "llamacpp": llama_row, "unsloth": unsloth_row, "winner": winner}


def promote_config_if_better(new_config: dict[str, Any], *, metric_path: str = "models.qwen.tok_s") -> dict[str, Any]:
    from aihq.local_optimizer import BENCHMARK_RESULTS, load_best_config, write_best_config

    old = load_best_config()
    parts = metric_path.split(".")
    def get_val(cfg: dict, parts_list: list[str]) -> float:
        cur: Any = cfg
        for p in parts_list:
            cur = (cur or {}).get(p) if isinstance(cur, dict) else None
        try:
            return float(cur or 0)
        except (TypeError, ValueError):
            return 0.0

    old_val = get_val(old, parts)
    new_val = get_val(new_config, parts)
    old_qps = float((old.get("metrics") or {}).get("avg_quality_per_second") or 0)
    new_qps = float((new_config.get("metrics") or {}).get("avg_quality_per_second") or 0)
    better = new_qps > old_qps or (new_qps == old_qps and new_val >= old_val)
    if better:
        write_best_config(new_config)
        LAB_DIR.mkdir(parents=True, exist_ok=True)
        if BENCHMARK_RESULTS.exists():
            history = json.loads(BENCHMARK_RESULTS.read_text(encoding="utf-8"))
        else:
            history = {}
        history["promoted_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        history["previous_metric"] = old_val
        BENCHMARK_RESULTS.write_text(json.dumps(history, indent=2, default=str) + "\n", encoding="utf-8")
        return {"promoted": True, "old": old_val, "new": new_val, "old_qps": old_qps, "new_qps": new_qps}
    return {"promoted": False, "old": old_val, "new": new_val, "reason": "new config did not beat incumbent"}


def run_model_maximize(family: str, *, quick: bool = False) -> dict[str, Any]:
    """Full per-model optimization: threads, context Pareto, batch, KV, prompts, fixtures."""
    from aihq.local_optimizer import (
        BENCHMARK_RESULTS,
        benchmark_context,
        benchmark_threads,
        load_best_config,
        pick_best_thread,
        probe_inference,
        start_server,
        write_best_config,
    )

    hw = profile_hardware()
    contexts = [256, 512, 1024] if quick else CONTEXT_SWEEP_POINTS
    threads_list = [4, 6, 8] if quick else [t for t in THREAD_SWEEP_POINTS if t <= int(hw.threads or 12)]
    thread_results = benchmark_threads(family, threads_list, context=512)
    best_t = pick_best_thread(thread_results)
    threads = int(best_t.get("threads") or 6)
    ctx_results = benchmark_context(family, contexts, threads=threads)
    best_c = pareto_context_pick(ctx_results)
    context = int(best_c.get("context") or 512)
    batch_results = []
    for batch, ubatch in (BATCH_SWEEP[:2] if quick else BATCH_SWEEP):
        flags = ServerFlags(threads=threads, context=context, batch=batch, ubatch=ubatch)
        started = start_server(family, threads=threads, context=context, flags=flags)
        if started.get("ok"):
            time.sleep(1)
            probe = probe_inference(family)
            probe["batch"] = batch
            probe["ubatch"] = ubatch
            batch_results.append(probe)
    best_batch = max(batch_results, key=lambda r: float(r.get("tok_s") or 0)) if batch_results else {"batch": 512, "ubatch": 512}
    kv_results = []
    if not quick:
        for opt in KV_CACHE_OPTIONS:
            kv_results.append(benchmark_kv_option(family, opt, threads=threads, context=context))
    best_kv = max(kv_results, key=lambda r: float(r.get("tok_s") or 0)) if kv_results else KV_CACHE_OPTIONS[0]
    flags = ServerFlags(
        threads=threads,
        context=context,
        batch=int(best_batch.get("batch") or 512),
        ubatch=int(best_batch.get("ubatch") or 512),
        cache_type_k=best_kv.get("cache_type_k") or KV_CACHE_OPTIONS[0].get("cache_type_k"),
        cache_type_v=best_kv.get("cache_type_v") or KV_CACHE_OPTIONS[0].get("cache_type_v"),
    )
    start_server(family, threads=threads, context=context, flags=flags)
    task_bench = run_task_completion_benchmark(family)
    mem = memory_breakdown(family, context)
    cfg = load_best_config()
    models = dict(cfg.get("models") or {})
    models[family] = {
        **(models.get(family) or {}),
        "threads": threads,
        "context": context,
        "batch": flags.batch,
        "ubatch": flags.ubatch,
        "cache_type_k": flags.cache_type_k,
        "cache_type_v": flags.cache_type_v,
        "tok_s": task_bench["results"][-1].get("tok_s") if task_bench.get("results") else None,
        "memory_breakdown": mem.to_dict(),
        "sub_modes": {resolve_sub_mode(family, TaskClass.CODING, Complexity.MEDIUM): get_sub_mode(family, resolve_sub_mode(family, TaskClass.CODING, Complexity.MEDIUM))},
    }
    cfg["models"] = models
    cfg["metrics"] = {
        "avg_quality_per_second": task_bench.get("avg_quality_per_second"),
        "completion_rate": task_bench.get("completion_rate"),
    }
    cfg["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    promotion = promote_config_if_better(cfg)
    out = {
        "family": family,
        "threads": threads,
        "context": context,
        "best_threads": best_t,
        "best_context": best_c,
        "batch_results": batch_results,
        "kv_results": kv_results,
        "task_benchmark": task_bench,
        "memory": mem.to_dict(),
        "promotion": promotion,
    }
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    path = LAB_DIR / f"maximize-{family}.json"
    path.write_text(json.dumps(out, indent=2, default=str) + "\n", encoding="utf-8")
    append_profile(
        {
            "model": f"qwen3.8-local" if family == "qwen" else "muse-glimmer-local",
            "catalog_id": FAMILY_CATALOG[family],
            "runtime": "llamacpp",
            "quality": task_bench.get("completion_rate"),
            "tok_s": (task_bench.get("results") or [{}])[-1].get("tok_s"),
            "viable": task_bench.get("completion_rate", 0) >= 0.5,
            "skills": {"coding": task_bench.get("completion_rate")},
            "cost_basis": "MEASURED",
        }
    )
    return out


def run_unsloth_maximize() -> dict[str, Any]:
    from aihq.local_setup import install_unsloth, start_unsloth_studio, unsloth_status

    status = unsloth_status()
    install_result = None
    if not status.get("installed"):
        install_result = install_unsloth()
        status = unsloth_status()
    if not status.get("running"):
        start_result = start_unsloth_studio()
        status = {**status, **start_result}
    benchmarks = {}
    for family in ("qwen", "muse"):
        benchmarks[family] = benchmark_unsloth_vs_llamacpp(family)
    role = "optional_openai_compat"
    winners = [benchmarks[f]["winner"] for f in benchmarks]
    if all(w == "unsloth" for w in winners):
        role = "promote_as_primary"
    elif any(w == "unsloth" for w in winners):
        role = "hybrid"
    payload = {
        "status": status,
        "install": install_result,
        "benchmarks": benchmarks,
        "recommended_role": role,
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    path = LAB_DIR / "unsloth-maximize.json"
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    return payload


def apply_local_quality_mode() -> dict[str, Any]:
    """Configure scheduler for max local quality: Qwen hard tasks, Muse prep, large context when RAM allows."""
    from aihq.economy import save_mode
    from aihq.types import OperatingMode

    save_mode(OperatingMode.LOCAL_QUALITY)
    cfg = load_best_config_merged()
    qwen_ctx = min(max_viable_context("qwen"), int((cfg.get("context_policy") or {}).get("complex") or 2048))
    muse_ctx = min(max_viable_context("muse"), int((cfg.get("context_policy") or {}).get("medium") or 1024))
    return {
        "mode": "local_quality",
        "routing": {
            "coding_model": "qwen",
            "lightweight_model": "muse",
            "preparation_chain": "muse_compress_then_qwen",
            "verification": "deterministic",
        },
        "context_caps": {"qwen": qwen_ctx, "muse": muse_ctx},
        "paid_apis": False,
    }


def apply_local_max_mode() -> dict[str, Any]:
    """Full local quality amplification: Muse prep + Qwen deep work + verify + repair."""
    from aihq.economy import save_mode
    from aihq.types import OperatingMode

    save_mode(OperatingMode.LOCAL_MAX)
    cfg = load_best_config_merged()
    qwen_ctx = min(max_viable_context("qwen"), int((cfg.get("context_policy") or {}).get("complex") or 2048))
    muse_ctx = min(max_viable_context("muse"), int((cfg.get("context_policy") or {}).get("medium") or 1024))
    return {
        "mode": "local_max",
        "routing": {
            "coding_model": "qwen",
            "lightweight_model": "muse",
            "preparation_chain": "muse_compress_then_qwen",
            "verification": "deterministic",
            "critique": "muse_light_verifier",
            "workflow": "full_quality",
        },
        "context_caps": {"qwen": qwen_ctx, "muse": muse_ctx},
        "paid_apis": False,
        "limits": {"max_repairs": 3, "max_steps": 12},
    }


def apply_local_fast_mode() -> dict[str, Any]:
    from aihq.economy import save_mode
    from aihq.types import OperatingMode

    save_mode(OperatingMode.LOCAL_FAST)
    return {
        "mode": "local_fast",
        "routing": {"resident": "muse", "coding_model": "qwen", "prefer": "muse"},
        "context_caps": {"qwen": 512, "muse": 384},
        "reasoning": "minimal",
        "switch_minimize": True,
    }


def format_memory_report(family: str, context: int) -> str:
    mem = memory_breakdown(family, context)
    lines = [
        f"{family.upper()} memory @ ctx {context}",
        f"  weights     {mem.weights_gb:.2f} GB",
        f"  runtime     {mem.runtime_gb:.2f} GB",
        f"  KV @{context:<5} {mem.kv_gb:.2f} GB",
    ]
    for ctx in [512, 1024, 2048]:
        if ctx in mem.kv_by_context and ctx != context:
            lines.append(f"  KV @{ctx:<5} {mem.kv_by_context[ctx]:.2f} GB")
    lines.extend(
        [
            f"  prompt      {mem.prompt_gb:.2f} GB",
            f"  tools       {mem.tools_gb:.2f} GB",
            f"  safety      {mem.safety_gb:.2f} GB",
            f"  total       {mem.total_gb:.2f} GB / {mem.ram_gb:.2f} GB RAM",
            f"  headroom    {mem.headroom_gb:.2f} GB ({'fits' if mem.fits else 'TIGHT'})",
        ]
    )
    return "\n".join(lines)
