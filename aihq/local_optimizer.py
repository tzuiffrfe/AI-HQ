"""Hardware-aware local model optimizer: lifecycle, scheduler, benchmark, config.

Sits beneath SMART policy. Determines *how* Qwen/Muse run — not *whether* to route.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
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
    record_use,
    set_lifecycle,
)
from aihq.local_max import (
    CONTEXT_SWEEP_POINTS,
    THREAD_SWEEP_POINTS,
    ServerFlags,
    adaptive_ttl,
    budget_context,
    max_viable_context,
    memory_breakdown,
    pareto_context_pick,
    promote_config_if_better,
    quality_per_second,
    should_prewarm,
)
from aihq.paths import CONFIG, ROOT
from aihq.types import Complexity, NormalizedRequest, TaskClass
from aihq.yamlutil import load_yaml_file

BEST_CONFIG_PATH = CONFIG / "local" / "best-local-config.yaml"
OPTIMIZER_STATE = LAB_DIR / "optimizer-state.json"
BENCHMARK_RESULTS = LAB_DIR / "benchmark-results.json"

QWEN_GGUF = "Qwen3.8-27B-UD-IQ2_XXS.gguf"
MUSE_GGUF = "Muse-Glimmer-30B-UD-IQ2_XXS.gguf"
QWEN_PORT = 8080
MUSE_PORT = 8081


class ModelState(str, Enum):
    UNLOADED = "UNLOADED"
    LOADING = "LOADING"
    WARM = "WARM"
    ACTIVE = "ACTIVE"
    IDLE = "IDLE"
    UNLOADING = "UNLOADING"


class SpeedClass(str, Enum):
    INTERACTIVE = "INTERACTIVE"  # >= 8 tok/s
    ACCEPTABLE = "ACCEPTABLE"  # >= 4 tok/s
    SLOW_BUT_USEFUL = "SLOW_BUT_USEFUL"  # >= 1.5 tok/s
    UNUSABLE = "UNUSABLE"  # < 1.5 tok/s


def classify_speed(tok_s: float) -> SpeedClass:
    if tok_s >= 8:
        return SpeedClass.INTERACTIVE
    if tok_s >= 4:
        return SpeedClass.ACCEPTABLE
    if tok_s >= 1.5:
        return SpeedClass.SLOW_BUT_USEFUL
    return SpeedClass.UNUSABLE


def models_dir() -> Path:
    from aihq.local_setup import models_dir as _md

    return _md()


def llama_server_exe() -> Path | None:
    from aihq.local_setup import llama_server_exe as _exe

    return _exe()


@dataclass
class ModelRuntime:
    catalog_id: str
    family: str
    gguf: str
    port: int
    state: ModelState = ModelState.UNLOADED
    pid: int | None = None
    threads: int = 6
    context: int = 512
    quantization: str = "IQ2_XXS"
    load_ms: float = 0.0
    last_used: float = 0.0
    tok_s: float = 0.0
    ttft_ms: float = 0.0
    memory_gb: float = 0.0


@dataclass
class OptimizerState:
    active_model: str | None = None
    models: dict[str, ModelRuntime] = field(default_factory=dict)
    resident: str | None = None
    warm_ttl_s: float = 300.0
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "active_model": self.active_model,
            "resident": self.resident,
            "warm_ttl_s": self.warm_ttl_s,
            "updated_at": self.updated_at,
            "models": {k: {**asdict(v), "state": v.state.value} for k, v in self.models.items()},
        }


def load_optimizer_state() -> OptimizerState:
    if not OPTIMIZER_STATE.exists():
        return _default_state()
    try:
        raw = json.loads(OPTIMIZER_STATE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _default_state()
    models = {}
    for key, row in (raw.get("models") or {}).items():
        row["state"] = ModelState(row.get("state", "UNLOADED"))
        models[key] = ModelRuntime(**{k: v for k, v in row.items() if k in ModelRuntime.__dataclass_fields__})
    return OptimizerState(
        active_model=raw.get("active_model"),
        models=models,
        resident=raw.get("resident"),
        warm_ttl_s=float(raw.get("warm_ttl_s") or 300),
        updated_at=raw.get("updated_at") or "",
    )


def save_optimizer_state(state: OptimizerState) -> None:
    from datetime import datetime, timezone

    state.updated_at = datetime.now(timezone.utc).isoformat()
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    OPTIMIZER_STATE.write_text(json.dumps(state.to_dict(), indent=2) + "\n", encoding="utf-8")


def _default_state() -> OptimizerState:
    hw = profile_hardware()
    threads = min(10, max(4, int(hw.threads or 6) - 2))
    return OptimizerState(
        models={
            "qwen": ModelRuntime("qwen3.8-27b", "qwen", QWEN_GGUF, QWEN_PORT, threads=threads),
            "muse": ModelRuntime("muse-glimmer-30b", "muse", MUSE_GGUF, MUSE_PORT, threads=threads),
        },
        resident="qwen",
    )


def _cpu_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GGML_VK_VISIBLE_DEVICES"] = "-1"
    env["LLAMA_ARG_DEVICE"] = "none"
    return env


def stop_server(port: int) -> dict[str, Any]:
    killed = []
    if os.name == "nt":
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", f"Get-NetTCPConnection -LocalPort {port} -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            for line in (out.stdout or "").splitlines():
                pid = line.strip()
                if pid.isdigit():
                    subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, timeout=10, check=False)
                    killed.append(int(pid))
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            subprocess.run(["fuser", "-k", f"{port}/tcp"], capture_output=True, timeout=10, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
    time.sleep(1)
    return {"ok": True, "port": port, "killed": killed}


def start_server(
    family: str,
    *,
    threads: int | None = None,
    context: int = 512,
    port: int | None = None,
    flags: ServerFlags | None = None,
) -> dict[str, Any]:
    from aihq.paths import tests_offline

    if tests_offline():
        return {"ok": False, "error": "local runtimes are disabled during tests", "family": family, "preview": True}
    state = load_optimizer_state()
    runtime = state.models.get(family)
    if not runtime:
        return {"ok": False, "error": f"unknown family {family}"}
    exe = llama_server_exe()
    if not exe:
        return {"ok": False, "error": "llama-server.exe not found"}
    gguf_path = models_dir() / runtime.gguf
    if not gguf_path.exists():
        return {"ok": False, "error": f"GGUF missing: {gguf_path}"}
    target_port = port or runtime.port
    stop_server(target_port)
    hw = profile_hardware()
    sf = flags or ServerFlags()
    t = threads or sf.threads or runtime.threads or min(10, max(4, int(hw.threads or 6) - 2))
    ctx = context or sf.context
    alias = "qwen3.8-local" if family == "qwen" else "muse-glimmer-local"
    out_log = models_dir() / f"optimizer-{family}.out.log"
    err_log = models_dir() / f"optimizer-{family}.err.log"
    runtime.state = ModelState.LOADING
    save_optimizer_state(state)
    start = time.perf_counter()
    argv = [
        str(exe),
        "-m",
        str(gguf_path),
        "--host",
        "127.0.0.1",
        "--port",
        str(target_port),
        "-c",
        str(ctx),
        "-ngl",
        "0",
        "--device",
        "none",
        "-t",
        str(t),
        "--alias",
        alias,
    ]
    argv.extend(sf.argv_extensions())
    try:
        proc = subprocess.Popen(
            argv,
            stdout=out_log.open("ab"),
            stderr=err_log.open("ab"),
            env=_cpu_env(),
        )
    except OSError as exc:
        runtime.state = ModelState.UNLOADED
        save_optimizer_state(state)
        return {"ok": False, "error": str(exc)}
    deadline = time.perf_counter() + 120
    ready = False
    while time.perf_counter() < deadline:
        try:
            import urllib.request

            with urllib.request.urlopen(f"http://127.0.0.1:{target_port}/health", timeout=2) as resp:
                if resp.status == 200:
                    ready = True
                    break
        except Exception:  # noqa: BLE001
            time.sleep(2)
    load_ms = (time.perf_counter() - start) * 1000
    if not ready:
        try:
            proc.kill()
        except OSError:
            pass
        runtime.state = ModelState.UNLOADED
        save_optimizer_state(state)
        tail = ""
        if err_log.exists():
            tail = err_log.read_text(encoding="utf-8", errors="replace")[-500:]
        return {"ok": False, "error": "load timeout", "load_ms": load_ms, "tail": tail}
    runtime.state = ModelState.WARM
    runtime.pid = proc.pid
    runtime.threads = t
    runtime.context = ctx
    runtime.port = target_port
    runtime.load_ms = load_ms
    runtime.last_used = time.time()
    mem = memory_breakdown(family, ctx)
    runtime.memory_gb = mem.total_gb
    state.active_model = family
    state.resident = family
    save_optimizer_state(state)
    return {
        "ok": True,
        "family": family,
        "port": target_port,
        "pid": proc.pid,
        "load_ms": round(load_ms, 1),
        "threads": t,
        "context": ctx,
        "memory": mem.to_dict(),
    }


def unload_model(family: str | None = None) -> dict[str, Any]:
    state = load_optimizer_state()
    target = family or state.active_model
    if not target:
        return {"ok": True, "note": "nothing loaded"}
    runtime = state.models.get(target)
    if not runtime:
        return {"ok": False, "error": "unknown model"}
    runtime.state = ModelState.UNLOADING
    save_optimizer_state(state)
    result = stop_server(runtime.port)
    runtime.state = ModelState.UNLOADED
    runtime.pid = None
    if state.active_model == target:
        state.active_model = None
    save_optimizer_state(state)
    return {"ok": True, "family": target, **result}


def switch_model(
    family: str,
    *,
    context: int | None = None,
    threads: int | None = None,
    flags: ServerFlags | None = None,
) -> dict[str, Any]:
    state = load_optimizer_state()
    if state.active_model and state.active_model != family:
        unload_model(state.active_model)
    cfg = load_best_config()
    family_cfg = (cfg.get("models") or {}).get(family) or {}
    ctx = context or int(family_cfg.get("context") or 512)
    thr = threads or int(family_cfg.get("threads") or 6)
    return start_server(family, threads=thr, context=ctx, flags=flags)


def probe_inference(family: str, *, port: int | None = None, prompt: str | None = None) -> dict[str, Any]:
    from aihq.paths import tests_offline

    if tests_offline():
        return {"ok": False, "error": "local inference probes are disabled during tests", "family": family}
    runtime = load_optimizer_state().models.get(family)
    if not runtime:
        return {"ok": False, "error": "unknown family"}
    p = port or runtime.port
    base = f"http://127.0.0.1:{p}/v1"
    user_prompt = prompt or "Reply with the single word pong."
    payload = {
        "model": "qwen3.8-local" if family == "qwen" else "muse-glimmer-local",
        "messages": [{"role": "user", "content": user_prompt}],
        "max_tokens": 48,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    start = time.perf_counter()
    try:
        import urllib.request

        req = urllib.request.Request(
            base + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": type(exc).__name__, "latency_ms": (time.perf_counter() - start) * 1000}
    elapsed = (time.perf_counter() - start) * 1000
    choice = (body.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    text = message.get("content") or message.get("reasoning_content") or ""
    timings = body.get("timings") or {}
    tok_s = float(timings.get("predicted_per_second") or 0)
    if not tok_s:
        usage = body.get("usage") or {}
        out_toks = int(usage.get("completion_tokens") or 1)
        pred_ms = float(timings.get("predicted_ms") or elapsed)
        tok_s = out_toks / max(pred_ms / 1000, 0.001)
    prompt_tps = float(timings.get("prompt_per_second") or 0)
    ttft_ms = float(timings.get("prompt_ms") or elapsed * 0.6)
    return {
        "ok": True,
        "text": text[:200],
        "latency_ms": round(elapsed, 1),
        "ttft_ms": round(ttft_ms, 1),
        "tok_s": round(tok_s, 3),
        "prompt_tps": round(prompt_tps, 3),
        "speed_class": classify_speed(tok_s).value,
        "usage": body.get("usage"),
    }


def benchmark_threads(family: str, thread_counts: list[int] | None = None, context: int = 512) -> list[dict[str, Any]]:
    hw = profile_hardware()
    counts = thread_counts or [4, 6, 8, 10, min(12, int(hw.threads or 12))]
    results = []
    for t in counts:
        started = start_server(family, threads=t, context=context)
        if not started.get("ok"):
            results.append({"threads": t, "ok": False, "error": started.get("error")})
            continue
        time.sleep(2)
        probe = probe_inference(family)
        probe["threads"] = t
        probe["load_ms"] = started.get("load_ms")
        results.append(probe)
    return results


def benchmark_context(family: str, contexts: list[int] | None = None, threads: int = 6) -> list[dict[str, Any]]:
    ctx_list = contexts or [256, 512, 1024, 2048]
    results = []
    for ctx in ctx_list:
        started = start_server(family, threads=threads, context=ctx)
        if not started.get("ok"):
            results.append({"context": ctx, "ok": False, "error": started.get("error")})
            continue
        time.sleep(2)
        probe = probe_inference(family)
        probe["context"] = ctx
        probe["load_ms"] = started.get("load_ms")
        results.append(probe)
    return results


def _score_config(row: dict[str, Any]) -> float:
    if not row.get("ok"):
        return -1.0
    tok_s = float(row.get("tok_s") or 0)
    load_s = float(row.get("load_ms") or 99999) / 1000
    quality_penalty = 0.0
    text = str(row.get("text") or "").lower()
    if "pong" in text:
        quality_penalty = -0.5
    return tok_s * 2.0 - load_s * 0.05 + quality_penalty


def pick_best_thread(results: list[dict[str, Any]]) -> dict[str, Any]:
    viable = [r for r in results if r.get("ok")]
    if not viable:
        return {"threads": 6, "reason": "fallback default"}
    best = max(viable, key=_score_config)
    return {"threads": best.get("threads", 6), "tok_s": best.get("tok_s"), "reason": f"best tok/s={best.get('tok_s')} at {best.get('threads')} threads"}


def pick_best_context(results: list[dict[str, Any]]) -> dict[str, Any]:
    return pareto_context_pick(results)


def touch_model(family: str) -> None:
    state = load_optimizer_state()
    runtime = state.models.get(family)
    if runtime:
        runtime.last_used = time.time()
        if runtime.state == ModelState.WARM:
            runtime.state = ModelState.ACTIVE
        save_optimizer_state(state)


def check_idle_ttl(*, memory_pressure: bool = False) -> dict[str, Any]:
    """Unload models that exceeded warm TTL. Call periodically from scheduler."""
    state = load_optimizer_state()
    ttl = adaptive_ttl(interactive=True, memory_pressure=memory_pressure)
    state.warm_ttl_s = ttl
    now = time.time()
    unloaded = []
    for key, runtime in state.models.items():
        if runtime.state not in {ModelState.WARM, ModelState.ACTIVE, ModelState.IDLE}:
            continue
        if not runtime.last_used:
            continue
        idle_s = now - runtime.last_used
        if idle_s > ttl and state.active_model != key:
            unload_model(key)
            unloaded.append({"family": key, "idle_s": round(idle_s, 1)})
        elif idle_s > ttl * 0.5 and runtime.state == ModelState.ACTIVE:
            runtime.state = ModelState.IDLE
    save_optimizer_state(state)
    return {"ttl_s": ttl, "unloaded": unloaded}


def memory_pressure() -> bool:
    hw = profile_hardware()
    ram = int(hw.ram_bytes or 0)
    free = int(hw.ram_available_bytes or 0)
    if not ram or not free:
        return False
    return free / ram < 0.18


def select_dynamic_context(task: TaskClass, complexity: Complexity, family: str = "qwen") -> int:
    return budget_context(task, complexity, family)


def schedule_model(
    task: TaskClass,
    complexity: Complexity,
    *,
    force: str | None = None,
    interactive: bool = True,
    preview: bool = False,
) -> dict[str, Any]:
    """Decide which model to load and whether to switch."""
    cfg = load_best_config()
    state = load_optimizer_state()
    skill = TASK_TO_SKILL.get(task, "conversation")
    if force:
        family = force
        reason = f"forced {force}"
    elif skill in {"coding", "debugging", "agentic", "planning"}:
        family = str((cfg.get("routing") or {}).get("coding_model") or "qwen")
        reason = f"coding/agent task → {family}"
    elif skill in {"summarization", "conversation", "memory"} and complexity == Complexity.SIMPLE:
        family = str((cfg.get("routing") or {}).get("lightweight_model") or "muse")
        reason = f"lightweight task → {family}"
    else:
        family = str(state.resident or (cfg.get("routing") or {}).get("resident") or "qwen")
        reason = f"resident default → {family}"
    family_cfg = (cfg.get("models") or {}).get(family) or {}
    if preview:
        return {
            "action": "run",
            "family": family,
            "provider": family_cfg.get("provider") or "local-llamacpp",
            "model": family_cfg.get("served_model") or ("qwen3.8-local" if family == "qwen" else "muse-glimmer-local"),
            "reason": f"{reason} (preview; did not start a runtime)",
            "preview": True,
        }
    switch_cost = 0.0
    if state.active_model and state.active_model != family:
        prev = state.models.get(state.active_model)
        switch_cost = float(prev.load_ms if prev else 25000) / 1000
        if interactive:
            unload_model(state.active_model)
        else:
            return {"action": "queue", "target": family, "reason": reason, "switch_cost_s": switch_cost}
    family_cfg = (cfg.get("models") or {}).get(family) or {}
    ctx = select_dynamic_context(task, complexity, family) if not force else int(family_cfg.get("context") or 512)
    check_idle_ttl(memory_pressure=False)
    prewarm = should_prewarm(state.active_model, [task], memory_ok=not memory_pressure())
    if prewarm and prewarm != family and state.active_model != prewarm:
        # Background prewarm hint — only when switching anyway
        pass
    if state.active_model != family or state.models.get(family, ModelRuntime("", "", "", 0)).state not in {ModelState.WARM, ModelState.ACTIVE}:
        started = switch_model(family, context=ctx)
        if not started.get("ok"):
            alt = "muse" if family == "qwen" else "qwen"
            started = switch_model(alt, context=ctx)
            family = alt if started.get("ok") else family
    runtime = state.models.get(family)
    if runtime:
        touch_model(family)
    port = int(family_cfg.get("port") or (8080 if family == "qwen" else 8081))
    os.environ["LLAMACPP_BASE_URL"] = f"http://127.0.0.1:{port}"
    record_use(family, load_cost_ms=float(runtime.load_ms if runtime else 0), memory_gb=float(runtime.memory_gb if runtime else 9))
    return {
        "action": "run",
        "family": family,
        "provider": family_cfg.get("provider") or "local-llamacpp",
        "model": family_cfg.get("served_model") or ("qwen3.8-local" if family == "qwen" else "muse-glimmer-local"),
        "context": ctx,
        "port": port,
        "reason": reason,
        "switch_cost_s": switch_cost,
    }


def load_best_config() -> dict[str, Any]:
    if BEST_CONFIG_PATH.exists():
        return load_yaml_file(BEST_CONFIG_PATH)
    return {}


def write_best_config(payload: dict[str, Any]) -> Path:
    BEST_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    import yaml

    BEST_CONFIG_PATH.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return BEST_CONFIG_PATH


def run_full_optimization(*, quick: bool = False) -> dict[str, Any]:
    """Benchmark threads + context for Qwen and Muse, write best-local-config.yaml."""
    hw = profile_hardware()
    ram_gb = round((hw.ram_bytes or 0) / 1024**3, 2)
    results: dict[str, Any] = {"hardware": {"cpu": hw.cpu_name, "ram_gb": ram_gb, "threads": hw.threads, "acceleration": hw.acceleration}, "models": {}}
    families = ["qwen", "muse"]
    for family in families:
        gguf = models_dir() / (QWEN_GGUF if family == "qwen" else MUSE_GGUF)
        if not gguf.exists():
            results["models"][family] = {"ok": False, "error": "GGUF not on disk"}
            continue
        if family == "muse":
            unload_model("qwen")
            time.sleep(2)
        thread_counts = [4, 6, 8] if quick else [t for t in THREAD_SWEEP_POINTS if t <= int(hw.threads or 12)]
        thread_results = benchmark_threads(family, thread_counts, context=512)
        best_t = pick_best_thread(thread_results)
        ctx_list = [256, 512, 1024] if quick else [c for c in CONTEXT_SWEEP_POINTS if c <= max_viable_context(family)]
        ctx_results = benchmark_context(family, ctx_list, threads=int(best_t["threads"]))
        best_c = pick_best_context(ctx_results)
        started = start_server(family, threads=int(best_t["threads"]), context=int(best_c["context"]))
        coding_probe = probe_inference(family, prompt="Return a Python function add(a,b). Code only, no explanation.")
        final_probe = probe_inference(family)
        catalog_id = "qwen3.8-27b" if family == "qwen" else "muse-glimmer-30b"
        quality = 0.85 if "pong" in str(final_probe.get("text") or "").lower() else 0.5
        if coding_probe.get("ok") and "def add" in str(coding_probe.get("text") or ""):
            quality = max(quality, 0.78)
        mem = memory_breakdown(family, int(best_c["context"]))
        qps = quality_per_second(quality, float(final_probe.get("latency_ms") or 1000) / 1000, ram_gb=mem.total_gb)
        results["models"][family] = {
            "thread_sweep": thread_results,
            "context_sweep": ctx_results,
            "best_threads": best_t,
            "best_context": best_c,
            "memory_breakdown": mem.to_dict(),
            "coding_probe": coding_probe,
            "final_probe": final_probe,
            "load_ms": started.get("load_ms"),
            "quality_per_second": qps,
        }
        append_profile(
            {
                "model": f"{family}-local" if family == "muse" else "qwen3.8-local",
                "catalog_id": catalog_id,
                "runtime": "llamacpp",
                "runtime_provider": "local-llamacpp",
                "quant": "IQ2_XXS",
                "quality": quality,
                "success": final_probe.get("ok"),
                "tok_s": final_probe.get("tok_s"),
                "ttft_ms": final_probe.get("ttft_ms"),
                "viable": bool(final_probe.get("ok")) and float(final_probe.get("tok_s") or 0) >= 1.0,
                "skills": {
                    "coding": 0.8 if "def add" in str(coding_probe.get("text") or "") else 0.6,
                    "conversation": quality,
                    "summarization": quality * 0.95,
                    "agentic": quality * 0.7,
                    "tool_use": 0.5,
                },
                "capabilities": ["chat", "local", "code"],
                "cost_software_eur": 0.0,
                "cost_basis": "MEASURED",
                "identity": "Qwen3.8-27B" if family == "qwen" else "Muse Glimmer 30B",
                "ram_gb": round(gguf.stat().st_size / 1e9, 2),
            }
        )
        if final_probe.get("ok"):
            set_lifecycle(catalog_id, "VALIDATED", "optimizer probe passed")
            set_lifecycle(catalog_id, "BENCHMARKED", f"tok/s={final_probe.get('tok_s')}")
            set_lifecycle(catalog_id, "EXPERIMENTAL", "measured by local optimizer")
    qwen_r = results["models"].get("qwen") or {}
    muse_r = results["models"].get("muse") or {}
    qwen_final = qwen_r.get("final_probe") or {}
    muse_final = muse_r.get("final_probe") or {}
    qwen_tok = float(qwen_final.get("tok_s") or 0)
    muse_tok = float(muse_final.get("tok_s") or 0)
    resident = "qwen" if qwen_tok >= muse_tok else "muse"
    from aihq.local_setup import unsloth_status

    unsloth = unsloth_status()
    max_qwen_ctx = max_viable_context("qwen")
    max_muse_ctx = max_viable_context("muse")
    config = {
        "schema": "best-local-config-1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hardware": results["hardware"],
        "architecture": {
            "strategy": "sequential_load",
            "resident": resident,
            "load_policy": "one model warm at a time; mmap GGUF from data/local-models",
            "runtime": "llamacpp",
            "unsloth_role": "model management / optional OpenAI-compat fallback" if unsloth.get("installed") else "install pending — use llamacpp primary",
        },
        "routing": {
            "resident": resident,
            "coding_model": "qwen",
            "lightweight_model": "muse",
            "role_split": "Muse for classify/summarize; Qwen for coding/reasoning",
        },
        "context_policy": {
            "simple": min(512, max_muse_ctx),
            "medium": min(1024, max_qwen_ctx),
            "complex": min(2048, max_qwen_ctx),
            "max_qwen": max_qwen_ctx,
            "max_muse": max_muse_ctx,
        },
        "models": {
            "qwen": {
                "runtime": "llamacpp",
                "provider": "local-llamacpp",
                "quantization": "IQ2_XXS",
                "threads": int((qwen_r.get("best_threads") or {}).get("threads") or 6),
                "context": int((qwen_r.get("best_context") or {}).get("context") or 512),
                "offload": 0,
                "port": QWEN_PORT,
                "gguf": QWEN_GGUF,
                "served_model": "qwen3.8-local",
                "temperature": 0.7,
                "memory_gb": round((models_dir() / QWEN_GGUF).stat().st_size / 1e9, 2) if (models_dir() / QWEN_GGUF).exists() else 9.0,
                "ttft_ms": qwen_final.get("ttft_ms"),
                "tok_s": qwen_final.get("tok_s"),
                "speed_class": qwen_final.get("speed_class"),
                "reasoning": "IQ2_XXS is the only quant that fits 15GB RAM with KV headroom",
            },
            "muse": {
                "runtime": "llamacpp",
                "provider": "local-llamacpp",
                "quantization": "IQ2_XXS",
                "threads": int((muse_r.get("best_threads") or {}).get("threads") or 6),
                "context": int((muse_r.get("best_context") or {}).get("context") or 512),
                "offload": 0,
                "port": MUSE_PORT,
                "gguf": MUSE_GGUF,
                "served_model": "muse-glimmer-local",
                "temperature": 0.7,
                "memory_gb": round((models_dir() / MUSE_GGUF).stat().st_size / 1e9, 2) if (models_dir() / MUSE_GGUF).exists() else 10.7,
                "ttft_ms": muse_final.get("ttft_ms"),
                "tok_s": muse_final.get("tok_s"),
                "speed_class": muse_final.get("speed_class"),
                "reasoning": "Sequential load after Qwen; agent/lightweight tasks",
            },
        },
        "unsloth": {
            "installed": unsloth.get("installed"),
            "running": unsloth.get("running"),
            "endpoint": unsloth.get("endpoint") or unsloth.get("openai_compat"),
            "role": "orchestration and model hub when installed",
            "tool_mode": "openai_compat",
        },
        "speed_thresholds": {
            "INTERACTIVE": 8,
            "ACCEPTABLE": 4,
            "SLOW_BUT_USEFUL": 1.5,
        },
        "metrics": {
            "avg_quality_per_second": (
                float((results["models"].get("qwen") or {}).get("quality_per_second", {}).get("quality_per_second") or 0)
                + float((results["models"].get("muse") or {}).get("quality_per_second", {}).get("quality_per_second") or 0)
            )
            / 2,
        },
    }
    promotion = promote_config_if_better(config)
    if promotion.get("promoted") or not BEST_CONFIG_PATH.exists():
        write_best_config(config)
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    BENCHMARK_RESULTS.write_text(json.dumps(results, indent=2, default=str) + "\n", encoding="utf-8")
    state = load_optimizer_state()
    state.resident = resident
    save_optimizer_state(state)
    return {
        "ok": True,
        "config_path": str(BEST_CONFIG_PATH),
        "results_path": str(BENCHMARK_RESULTS),
        "config": config,
        "benchmark": results,
        "promotion": promotion,
        "max_context": {"qwen": max_qwen_ctx, "muse": max_muse_ctx},
    }


def mode_report(mode: str) -> dict[str, Any]:
    cfg = load_best_config()
    state = load_optimizer_state()
    unsloth = __import__("aihq.local_setup", fromlist=["unsloth_status"]).unsloth_status()
    if mode in {"unlimited_local", "unlimited-local"}:
        return {
            "mode": "unlimited_local",
            "behavior": "all local models via scheduler; no paid calls",
            "resident": state.resident,
            "config": str(BEST_CONFIG_PATH),
            "models": list((cfg.get("models") or {}).keys()),
        }
    if mode in {"local_quality", "local_fast", "local_max"}:
        from aihq.local_max import max_viable_context

        behaviors = {
            "local_quality": "max local quality (Qwen hard, Muse prep, verify)",
            "local_fast": "max local speed (Muse-first, small ctx)",
            "local_max": "full quality amplification (Muse→Qwen→verify→repair→critique)",
        }
        return {
            "mode": mode,
            "behavior": behaviors.get(mode, mode),
            "resident": state.resident,
            "max_context": {"qwen": max_viable_context("qwen"), "muse": max_viable_context("muse")},
            "context_policy": cfg.get("context_policy"),
            "workflow": "full_quality" if mode == "local_max" else None,
            "config_path": str(BEST_CONFIG_PATH),
        }
    if mode in {"qwen", "muse"}:
        m = (cfg.get("models") or {}).get(mode) or {}
        active = state.active_model == mode
        return {"mode": mode, "config": m, "active": active, "state": (state.models.get(mode) or ModelRuntime("", "", "", 0)).state.value}
    if mode == "unsloth":
        return {"mode": "unsloth", **unsloth, "config": cfg.get("unsloth")}
    return {"mode": mode, "error": "unknown mode"}
