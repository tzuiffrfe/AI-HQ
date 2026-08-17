"""Local Intelligence Lab: discover, estimate, and measure local models.

Does not add a second identity or routing architecture. Production defaults stay
offline/SMART until a measured profile is explicitly promoted.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aihq.paths import CONFIG, DATA, ROOT
from aihq.types import Complexity, NormalizedRequest, NormalizedResponse, TaskClass
from aihq.yamlutil import load_yaml_file

CANDIDATES_PATH = CONFIG / "local" / "candidates.yaml"
LAB_DIR = DATA / "local-lab"
PROFILES_PATH = LAB_DIR / "profiles.jsonl"
LIFECYCLE_PATH = LAB_DIR / "lifecycle.json"
WARMING_PATH = LAB_DIR / "warming.json"
PROMOTED_OVERLAY = LAB_DIR / "promoted-overlay.json"
LAST_REPORT = LAB_DIR / "last-report.json"
DEFICIENCIES_PATH = LAB_DIR / "deficiencies.jsonl"

LIFECYCLE_ORDER = ("DISCOVERED", "VALIDATED", "BENCHMARKED", "EXPERIMENTAL", "PROMOTED", "TRUSTED")
AUTO_ROUTE_STATES = frozenset({"PROMOTED", "TRUSTED"})
LOCAL_PROVIDER_IDS = frozenset(
    {"offline", "local-ollama", "local-unsloth", "local-llamacpp", "local-openai", "cache", "deterministic", "transform"}
)
SKILLS = (
    "coding",
    "debugging",
    "research_assist",
    "planning",
    "summarization",
    "memory",
    "tool_use",
    "agentic",
    "vision",
    "conversation",
)
TASK_TO_SKILL = {
    TaskClass.CODING: "coding",
    TaskClass.DEBUGGING: "debugging",
    TaskClass.RESEARCH: "research_assist",
    TaskClass.DEEP_RESEARCH: "research_assist",
    TaskClass.PLANNING: "planning",
    TaskClass.SUMMARIZATION: "summarization",
    TaskClass.AGENTIC_EXECUTION: "agentic",
    TaskClass.CONVERSATION: "conversation",
    TaskClass.CASUAL: "conversation",
    TaskClass.ARCHITECTURE: "planning",
    TaskClass.CLASSIFICATION: "memory",
}


@dataclass
class HardwareProfile:
    cpu_name: str = "UNKNOWN"
    cores: int | None = None
    threads: int | None = None
    ram_bytes: int | None = None
    ram_available_bytes: int | None = None
    gpus: list[dict[str, Any]] = field(default_factory=list)
    vram_bytes: int | None = None
    shared_memory_bytes: int | None = None
    driver: str = "UNKNOWN"
    acceleration: str = "cpu"
    evidence: str = "MEASURED"

    def usable_bytes(self) -> int:
        ram = int(self.ram_bytes or self.ram_available_bytes or 0)
        vram = int(self.vram_bytes or 0)
        if vram and self.acceleration in {"cuda", "metal", "rocm"}:
            return vram + max(0, ram // 4)
        return ram


@dataclass
class MemoryEstimate:
    candidate_id: str
    quant: str
    context: int
    weight_gb: float
    kv_gb: float
    runtime_overhead_gb: float
    context_gb: float
    vision_gb: float
    total_gb: float
    headroom_gb: float
    fits: bool
    reason: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_candidates() -> dict[str, Any]:
    if not CANDIDATES_PATH.exists():
        return {"candidates": [], "runtimes": []}
    return load_yaml_file(CANDIDATES_PATH)


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def profile_hardware() -> HardwareProfile:
    profile = HardwareProfile()
    try:
        import platform

        profile.cpu_name = platform.processor() or platform.machine() or "UNKNOWN"
    except Exception:  # noqa: BLE001
        pass
    if os.name == "nt":
        _windows_hardware(profile)
    else:
        _posix_hardware(profile)
    if shutil.which("nvidia-smi"):
        _nvidia(profile)
    elif any("radeon" in str(g.get("name") or "").lower() or "amd" in str(g.get("name") or "").lower() for g in profile.gpus):
        profile.acceleration = "vulkan"
    elif profile.gpus:
        profile.acceleration = "igpu_or_unknown"
    else:
        profile.acceleration = "cpu"
    return profile


def _cim(query: str) -> str:
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-Command", query],
            capture_output=True,
            text=True,
            timeout=12,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (completed.stdout or "").strip()


def _windows_hardware(profile: HardwareProfile) -> None:
    blob = _cim(
        "($os=Get-CimInstance Win32_OperatingSystem); ($cs=Get-CimInstance Win32_ComputerSystem); "
        "($cpu=Get-CimInstance Win32_Processor | Select-Object -First 1); "
        "Write-Output ('RAM=' + $cs.TotalPhysicalMemory); "
        "Write-Output ('FREE=' + ([int64]$os.FreePhysicalMemory * 1024)); "
        "Write-Output ('CPU=' + $cpu.Name); "
        "Write-Output ('CORES=' + $cpu.NumberOfCores); "
        "Write-Output ('THREADS=' + $cpu.NumberOfLogicalProcessors); "
        "Get-CimInstance Win32_VideoController | ForEach-Object { "
        "Write-Output ('GPU=' + $_.Name + '|VRAM=' + $_.AdapterRAM + '|DRV=' + $_.DriverVersion) }"
    )
    for line in blob.splitlines():
        if line.startswith("RAM="):
            profile.ram_bytes = _int_or_none(line[4:])
        elif line.startswith("FREE="):
            profile.ram_available_bytes = _int_or_none(line[5:])
        elif line.startswith("CPU="):
            profile.cpu_name = line[4:].strip() or profile.cpu_name
        elif line.startswith("CORES="):
            profile.cores = _int_or_none(line[6:])
        elif line.startswith("THREADS="):
            profile.threads = _int_or_none(line[8:])
        elif line.startswith("GPU="):
            name, _, rest = line[4:].partition("|VRAM=")
            vram_s, _, drv = rest.partition("|DRV=")
            vram = _int_or_none(vram_s)
            profile.gpus.append({"name": name.strip(), "adapter_ram": vram, "driver": drv.strip()})
            if vram and (profile.shared_memory_bytes or 0) < vram:
                profile.shared_memory_bytes = vram
            if drv.strip():
                profile.driver = drv.strip()


def _posix_hardware(profile: HardwareProfile) -> None:
    try:
        page = os.sysconf("SC_PAGE_SIZE")
        profile.ram_bytes = int(os.sysconf("SC_PHYS_PAGES")) * page
        profile.ram_available_bytes = int(os.sysconf("SC_AVPHYS_PAGES")) * page
    except (ValueError, OSError, AttributeError):
        pass
    profile.threads = os.cpu_count()


def _nvidia(profile: HardwareProfile) -> None:
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.free,memory.used,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return
    if completed.returncode != 0:
        return
    total = 0
    gpus = []
    for line in (completed.stdout or "").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            continue
        mem_total = int(float(parts[1]) * 1024 * 1024)
        gpus.append(
            {
                "name": parts[0],
                "vram_total_bytes": mem_total,
                "vram_free_bytes": int(float(parts[2]) * 1024 * 1024),
                "vram_used_bytes": int(float(parts[3]) * 1024 * 1024),
                "driver": parts[4],
            }
        )
        total += mem_total
        profile.driver = parts[4]
    if gpus:
        profile.gpus = gpus
        profile.vram_bytes = total
        profile.acceleration = "cuda"


def estimate_memory(candidate: dict[str, Any], quant: str, context: int = 4096, *, hardware: HardwareProfile | None = None) -> MemoryEstimate:
    params = float(candidate.get("params_b") or 0) * 1_000_000_000
    bpp_table = candidate.get("estimated_bytes_per_param") or {}
    bpp = float(bpp_table.get(quant) or bpp_table.get(quant.upper()) or 0.57)
    known = (candidate.get("known_quants") or {}).get(quant) or (candidate.get("known_quants") or {}).get(quant.upper()) or {}
    if isinstance(known, dict) and known.get("bytes"):
        weight = float(known["bytes"])
    else:
        weight = params * bpp
    layers = float(candidate.get("layers") or 32)
    kv_heads = float(candidate.get("kv_heads") or 8)
    head_dim = float(candidate.get("head_dim") or 128)
    kv = 2 * layers * kv_heads * head_dim * context * 2
    runtime = 1.5 * 1024**3
    vision = float(candidate.get("vision_overhead_gb") or 0) * 1024**3 if candidate.get("multimodal") else 0.0
    catalog = load_candidates()
    headroom_frac = float(catalog.get("headroom_fraction") or 0.22)
    total = weight + kv + runtime + vision
    headroom = total * headroom_frac
    needed = total + headroom
    hw = hardware or HardwareProfile()
    usable = hw.usable_bytes()
    min_free = float(catalog.get("min_free_ram_gb") or 6) * 1024**3
    ram = int(hw.ram_bytes or 0)
    fits = False
    reason = "hardware unknown"
    if usable:
        fits = needed <= max(0, usable - min_free * 0.25) and (not ram or needed + min_free <= ram + int(hw.vram_bytes or 0))
        if not fits:
            reason = "would thrash or starve OS headroom"
        else:
            reason = "within safe envelope"
    gb = 1024**3
    return MemoryEstimate(
        candidate_id=str(candidate.get("id")),
        quant=quant,
        context=context,
        weight_gb=round(weight / gb, 2),
        kv_gb=round(kv / gb, 2),
        runtime_overhead_gb=round(runtime / gb, 2),
        context_gb=round(kv / gb, 2),
        vision_gb=round(vision / gb, 2),
        total_gb=round(total / gb, 2),
        headroom_gb=round(headroom / gb, 2),
        fits=fits,
        reason=reason,
    )


def safe_limits(hardware: HardwareProfile | None = None) -> dict[str, Any]:
    hw = hardware or profile_hardware()
    usable_gb = (hw.usable_bytes() or 0) / 1024**3
    rec = []
    if usable_gb >= 48:
        rec.append("30B Q5/Q6 if VRAM/unified memory is stable")
    elif usable_gb >= 24:
        rec.append("30B Q4 or 27B Q4")
    elif usable_gb >= 16:
        rec.append("8B–14B Q4/Q5; 27B/30B expected to thrash")
    elif usable_gb >= 14:
        rec.append("8B Q4 if other apps are closed; 27B/30B NOT RECOMMENDED LOCALLY")
    elif usable_gb >= 8:
        rec.append("3B–8B Q4; 27B/30B NOT RECOMMENDED LOCALLY")
    else:
        rec.append("tiny models only; 27B/30B NOT RECOMMENDED LOCALLY")
    return {
        "hardware": asdict(hw),
        "usable_gb": round(usable_gb, 2),
        "safe_recommendations": rec,
        "do_not": "Recommend a config expected to swap or thrash.",
    }


def _http_ok(url: str, timeout: float = 2.0) -> tuple[bool, int, dict[str, Any] | None]:
    from aihq.providers import _http_json

    status, body, _ = _http_json(url, None, {"User-Agent": "AI-HQ/4.2-local-lab"}, timeout=int(timeout))
    return status == 200, status, body if isinstance(body, dict) else None


def _ports_for(runtime: dict[str, Any]) -> list[str]:
    urls = []
    for env_name in runtime.get("env_urls") or []:
        raw = os.environ.get(str(env_name), "").strip()
        if raw:
            urls.append(raw.rstrip("/"))
    ports = runtime.get("default_ports") or []
    if isinstance(ports, str):
        ports = [p.strip() for p in ports.strip("[]").split(",") if p.strip()]
    for port in ports:
        urls.append(f"http://127.0.0.1:{int(port)}")
    return urls


def _runtime_installed(runtime_id: str) -> bool:
    names = {
        "ollama": ["ollama"],
        "llamacpp": ["llama-server", "llama-cli", "llama-cpp"],
        "unsloth": ["unsloth", "unsloth.exe"],
        "openai_local": [],
    }
    return any(shutil.which(name) for name in names.get(runtime_id, []))


def discover_runtimes() -> list[dict[str, Any]]:
    catalog = load_candidates()
    rows = []
    for runtime in catalog.get("runtimes") or []:
        rid = str(runtime.get("id"))
        installed = _runtime_installed(rid)
        running = False
        loaded: list[str] = []
        base = None
        unhealthy = False
        detail = "not running"
        for url in _ports_for(runtime):
            if rid == "ollama":
                ok, status, body = _http_ok(url + "/api/tags")
                if ok:
                    running = True
                    base = url
                    loaded = [str(item.get("name")) for item in (body or {}).get("models") or [] if item.get("name")]
                    detail = f"HTTP_{status}"
                    break
                if status:
                    unhealthy = True
                    detail = f"HTTP_{status}"
            else:
                probe = url if url.endswith("/v1") else url + "/v1"
                ok, status, body = _http_ok(probe + "/models")
                if ok:
                    running = True
                    base = probe
                    loaded = [str(item.get("id")) for item in (body or {}).get("data") or [] if item.get("id")]
                    detail = f"HTTP_{status}"
                    break
                if status:
                    unhealthy = True
                    detail = f"HTTP_{status}"
        state = "model_loaded" if loaded else "runtime_running" if running else "runtime_installed" if installed else "absent"
        if running and unhealthy and not loaded:
            state = "model_unhealthy"
        rows.append(
            {
                "id": rid,
                "provider": runtime.get("provider"),
                "installed": installed,
                "running": running,
                "unhealthy": unhealthy and not running,
                "base_url": base,
                "models": loaded,
                "state": state,
                "detail": detail,
                "openai_compat": bool(runtime.get("openai_compat")),
            }
        )
    return rows


def discover_quants(candidate: dict[str, Any], live_ids: list[str] | None = None) -> list[dict[str, Any]]:
    live = [str(x).lower() for x in (live_ids or [])]
    rows = []
    known = candidate.get("known_quants") or {}
    for name, meta in known.items():
        exists = meta.get("exists") if isinstance(meta, dict) else "unknown"
        repo = meta.get("repo") if isinstance(meta, dict) else None
        live_hit = any(name.lower() in item or str(candidate.get("id")).lower() in item for item in live)
        if exists is True or live_hit:
            status = "exists" if exists is True else "live"
        elif exists is False:
            status = "absent"
        else:
            status = "unknown"
        rows.append({"quant": name, "exists": status, "repo": repo, "testable": status in {"exists", "live"} and live_hit})
    return rows


def load_lifecycle() -> dict[str, Any]:
    if not LIFECYCLE_PATH.exists():
        return {"models": {}}
    try:
        return json.loads(LIFECYCLE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"models": {}}


def save_lifecycle(payload: dict[str, Any]) -> None:
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    LIFECYCLE_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def set_lifecycle(model_id: str, state: str, reason: str) -> dict[str, Any]:
    if state not in LIFECYCLE_ORDER:
        raise ValueError(state)
    data = load_lifecycle()
    models = data.setdefault("models", {})
    current = str((models.get(model_id) or {}).get("state") or "DISCOVERED")
    if state == "PROMOTED" and current not in {"EXPERIMENTAL", "TRUSTED"}:
        raise ValueError("promotion requires EXPERIMENTAL after a measured benchmark")
    if state == "TRUSTED" and current != "PROMOTED":
        raise ValueError("TRUSTED requires a PROMOTED measured model")
    models[model_id] = {"state": state, "reason": reason, "updated_at": _now(), "previous": current}
    data["auto_promote"] = False
    save_lifecycle(data)
    if state in {"PROMOTED", "TRUSTED"}:
        _write_promoted_overlay()
    elif current in {"PROMOTED", "TRUSTED"} and state not in {"PROMOTED", "TRUSTED"}:
        _write_promoted_overlay()
    return models[model_id]


def demote_model(model_id: str, reason: str) -> dict[str, Any]:
    current = str((load_lifecycle().get("models") or {}).get(model_id, {}).get("state") or "DISCOVERED")
    if current == "TRUSTED":
        return set_lifecycle(model_id, "PROMOTED", reason)
    return set_lifecycle(model_id, "EXPERIMENTAL", reason)


def promote_if_ready(model_id: str, reason: str) -> dict[str, Any]:
    """Promote only after a viable measured profile exists."""
    profiles = [
        p
        for p in load_profiles()
        if model_id in str(p.get("model") or "")
        or str(p.get("model")) == model_id
        or str(p.get("catalog_id") or "") == model_id
    ]
    viable = [p for p in profiles if p.get("viable")]
    if not viable:
        return {"error": "no viable measured profile", "model": model_id, "profiles": len(profiles)}
    best = max(viable, key=lambda p: float(p.get("quality") or 0))
    if float(best.get("quality") or 0) < 0.4:
        return {"error": "quality below promotion threshold", "quality": best.get("quality")}
    current = str((load_lifecycle().get("models") or {}).get(model_id, {}).get("state") or "DISCOVERED")
    if current in {"PROMOTED", "TRUSTED"}:
        return (load_lifecycle().get("models") or {}).get(model_id) or {"state": current}
    walk = ["VALIDATED", "BENCHMARKED", "EXPERIMENTAL", "PROMOTED"]
    if current in walk:
        walk = walk[walk.index(current) + 1 :]
    row = {"state": current}
    for state in walk:
        row = set_lifecycle(model_id, state, reason if state == "PROMOTED" else f"lab walk → {state}")
    return row


def compare_lab() -> dict[str, Any]:
    profiles = load_profiles()
    by_model: dict[str, list[dict[str, Any]]] = {}
    for row in profiles:
        by_model.setdefault(str(row.get("model")), []).append(row)
    summary = []
    for mid, rows in by_model.items():
        best = max(rows, key=lambda p: (float(p.get("quality") or 0), float(p.get("tok_s") or 0)))
        summary.append(
            {
                "model": mid,
                "runtime": best.get("runtime"),
                "quality": best.get("quality"),
                "tok_s": best.get("tok_s"),
                "ttft_ms": best.get("ttft_ms"),
                "viable": best.get("viable"),
            }
        )
    summary.sort(key=lambda row: float(row.get("quality") or 0), reverse=True)
    return {"candidates": summary, "winners": classify_local([p for p in profiles if p.get("viable")], [], profile_hardware())}


def concurrency_limit(hardware: HardwareProfile | None = None) -> int:
    hw = hardware or profile_hardware()
    free = int(hw.ram_available_bytes or 0)
    ram = int(hw.ram_bytes or 0)
    if ram and free and free / ram < 0.22:
        return 1
    threads = int(hw.threads or 2)
    if threads <= 4:
        return 1
    return 2


def thermal_state(model: str | None = None) -> str:
    data = load_warming()
    if not model:
        return "cold" if not data.get("primary") else "warm"
    row = (data.get("models") or {}).get(model) or {}
    if not row:
        return "cold"
    if data.get("primary") == model:
        return "hot"
    return "warm"


def _write_promoted_overlay() -> None:
    life = load_lifecycle()
    catalog = load_candidates()
    models = []
    for cand in catalog.get("candidates") or []:
        cid = str(cand.get("id"))
        state = str((life.get("models") or {}).get(cid, {}).get("state") or "DISCOVERED")
        if state not in {"PROMOTED", "TRUSTED"}:
            continue
        profiles = [p for p in load_profiles() if p.get("model") == cid or p.get("catalog_id") == cid]
        quality = max((float(p.get("quality") or 0) for p in profiles), default=0.0)
        if quality < 0.01:
            continue
        served = str((profiles[0].get("model") if profiles else cid) or cid)
        models.append(
            {
                "id": served,
                "catalog_id": cid,
                "provider": (profiles[0].get("runtime_provider") if profiles else "local-ollama"),
                "free": True,
                "cost_input_per_m": 0,
                "cost_output_per_m": 0,
                "latency_class": "MEDIUM",
                "quality_floor": round(quality, 3),
                "capabilities": list(cand.get("capabilities") or ["chat", "local"]),
                "tasks": list(cand.get("skills") or []),
                "auto_route": True,
                "lifecycle": "promoted",
                "supports_tools": bool(cand.get("tools")),
                "supports_reasoning_control": bool(cand.get("reasoning_control")),
            }
        )
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    PROMOTED_OVERLAY.write_text(json.dumps({"models": models, "source": "explicit promotion only"}, indent=2) + "\n", encoding="utf-8")


def load_profiles() -> list[dict[str, Any]]:
    if not PROFILES_PATH.exists():
        return []
    rows = []
    for line in PROFILES_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def append_profile(row: dict[str, Any]) -> None:
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    with PROFILES_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def qwen_reasoning_extra(complexity: Complexity, task: TaskClass, *, supported: bool) -> dict[str, Any]:
    if not supported:
        return {}
    if complexity == Complexity.SIMPLE:
        return {
            "enable_thinking": False,
            "reasoning_effort": "low",
            "chat_template_kwargs": {"enable_thinking": False},
        }
    if complexity == Complexity.MEDIUM:
        return {
            "enable_thinking": True,
            "reasoning_effort": "low",
            "preserve_thinking": False,
            "chat_template_kwargs": {"enable_thinking": True, "preserve_thinking": False},
        }
    hard = task in {TaskClass.ARCHITECTURE, TaskClass.AGENTIC_EXECUTION, TaskClass.DEBUGGING, TaskClass.DEEP_RESEARCH}
    effort = "xhigh" if hard else "medium"
    preserve = task in {TaskClass.AGENTIC_EXECUTION, TaskClass.DEBUGGING}
    return {
        "enable_thinking": True,
        "reasoning_effort": effort,
        "preserve_thinking": preserve,
        "chat_template_kwargs": {"enable_thinking": True, "preserve_thinking": preserve},
    }


def reasoning_extra_for(model: str, complexity: Complexity, task: TaskClass) -> dict[str, Any]:
    catalog = load_candidates()
    for cand in catalog.get("candidates") or []:
        ids = [str(cand.get("id")), *(str(x) for x in (cand.get("official_ids") or []))]
        if model in ids or str(cand.get("family")) in model.lower() or "qwen3.8" in model.lower() or "qwen3-8" in model.lower():
            if not cand.get("reasoning_control"):
                return {}
            return qwen_reasoning_extra(complexity, task, supported=True)
    return {}


def load_warming() -> dict[str, Any]:
    if not WARMING_PATH.exists():
        return {"models": {}, "primary": None}
    try:
        return json.loads(WARMING_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"models": {}, "primary": None}


def record_use(model: str, *, load_cost_ms: float, memory_gb: float) -> dict[str, Any]:
    data = load_warming()
    models = data.setdefault("models", {})
    row = models.get(model) or {"frequency": 0, "load_cost_ms": load_cost_ms, "memory_gb": memory_gb}
    row["frequency"] = int(row.get("frequency") or 0) + 1
    row["last_used"] = _now()
    row["load_cost_ms"] = load_cost_ms
    row["memory_gb"] = memory_gb
    models[model] = row
    ranked = sorted(models.items(), key=lambda item: (-int(item[1].get("frequency") or 0), float(item[1].get("memory_gb") or 99)))
    data["primary"] = ranked[0][0] if ranked else None
    data["note"] = "Keep one primary model warm. Do not keep every model loaded."
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    WARMING_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def switch_cost_penalty(model: str, *, currently_warm: str | None) -> float:
    if currently_warm and currently_warm == model:
        return 0.0
    data = load_warming()
    row = (data.get("models") or {}).get(model) or {}
    load_ms = float(row.get("load_cost_ms") or 25000)
    return load_ms / 1000.0


def best_local_model(task: str, constraints: dict[str, Any] | None = None) -> dict[str, Any] | None:
    constraints = constraints or {}
    floor = float(constraints.get("quality_floor") or 0)
    max_latency = constraints.get("max_ttft_ms")
    need_caps = set(constraints.get("capabilities") or [])
    warm = constraints.get("warm_model") or load_warming().get("primary")
    life = load_lifecycle().get("models") or {}
    scored: list[tuple[float, dict[str, Any]]] = []
    for profile in load_profiles():
        if not profile.get("viable"):
            continue
        mid = str(profile.get("model"))
        state = str((life.get(mid) or {}).get("state") or "DISCOVERED")
        if state not in {"EXPERIMENTAL", "PROMOTED", "TRUSTED"}:
            continue
        if float(profile.get("quality") or 0) < floor:
            continue
        caps = set(profile.get("capabilities") or [])
        if need_caps and not need_caps.issubset(caps):
            continue
        if max_latency is not None and float(profile.get("ttft_ms") or 9e9) > float(max_latency):
            continue
        skill_quality = float((profile.get("skills") or {}).get(task) or profile.get("quality") or 0)
        if skill_quality < floor:
            continue
        speed = float(profile.get("tok_s") or 0)
        mem = float(profile.get("ram_gb") or 0)
        switch = switch_cost_penalty(mid, currently_warm=str(warm) if warm else None)
        score = skill_quality * 10 + speed - switch * 0.15 - mem * 0.02
        scored.append((score, profile))
    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    winner = dict(scored[0][1])
    winner["selection"] = "best_local_model(task, constraints)"
    return winner


def download_preflight(candidate: dict[str, Any], quant: str, *, allow_download: bool = False) -> dict[str, Any]:
    hw = profile_hardware()
    estimate = estimate_memory(candidate, quant, hardware=hw)
    disk = shutil.disk_usage(str(ROOT))
    needed = estimate.weight_gb * 1024**3
    license_name = str(candidate.get("license") or "UNKNOWN")
    ok_space = disk.free > needed * 1.15 + 10 * 1024**3
    result = {
        "candidate": candidate.get("id"),
        "quant": quant,
        "disk_free_gb": round(disk.free / 1024**3, 2),
        "needed_gb": estimate.weight_gb,
        "ram_feasible": estimate.fits,
        "license": license_name,
        "hash": "UNKNOWN",
        "source": candidate.get("source"),
        "version": "UNKNOWN",
        "allow_download": False,
        "reason": "",
    }
    if not allow_download:
        result["reason"] = "Downloads are opt-in. Lab will not pull multi-GB weights."
        return result
    if not ok_space:
        result["reason"] = "insufficient disk"
        return result
    if not estimate.fits:
        result["reason"] = estimate.reason
        return result
    result["allow_download"] = True
    result["reason"] = "preflight passed; still requires an explicit download command"
    return result


def record_deficiency(model: str, example: str, skill: str) -> None:
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    with DEFICIENCIES_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"model": model, "skill": skill, "example": example, "at": _now()}, ensure_ascii=False) + "\n")


def training_status() -> dict[str, Any]:
    rows = []
    if DEFICIENCIES_PATH.exists():
        for line in DEFICIENCIES_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    counts: dict[str, int] = {}
    for row in rows:
        key = f"{row.get('model')}:{row.get('skill')}"
        counts[key] = counts.get(key, 0) + 1
    ready = any(v >= 8 for v in counts.values())
    return {
        "fine_tune": False,
        "reason": "No Unsloth LoRA until a repeated, well-defined deficiency exists against a measured baseline.",
        "deficiency_counts": counts,
        "lora_consideration": ready,
        "future_personal_model": {
            "path": ["base model", "selected examples", "LoRA", "benchmark", "promotion"],
            "pipeline_built": False,
        },
    }


def resources_available_for_background(hardware: HardwareProfile | None = None) -> bool:
    hw = hardware or profile_hardware()
    free = int(hw.ram_available_bytes or 0)
    ram = int(hw.ram_bytes or 0)
    if ram and free and free / ram < 0.28:
        return False
    return True


def should_batch_background(foreground_busy: bool) -> bool:
    return (not foreground_busy) and resources_available_for_background()


def _latency_stats(samples_ms: list[float]) -> dict[str, float | None]:
    if not samples_ms:
        return {"p50": None, "p95": None, "mean": None}
    ordered = sorted(samples_ms)
    def pct(p: float) -> float:
        idx = min(len(ordered) - 1, max(0, int(round((p / 100) * (len(ordered) - 1)))))
        return round(ordered[idx], 3)
    return {"p50": pct(50), "p95": pct(95), "mean": round(sum(ordered) / len(ordered), 3)}


def _probe_generate(adapter: Any, model: str, prompt: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    request = NormalizedRequest(messages=[{"role": "user", "content": prompt}], model=model, max_tokens=64, extra=extra or {})
    start = time.perf_counter()
    try:
        response: NormalizedResponse = adapter.generate(request)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": type(exc).__name__, "latency_ms": (time.perf_counter() - start) * 1000}
    elapsed = (time.perf_counter() - start) * 1000
    text = response.text or ""
    tokens = max(1, len(text.split()))
    return {
        "ok": True,
        "text": text[:240],
        "latency_ms": elapsed,
        "ttft_ms": elapsed,
        "tok_s": round(tokens / max(elapsed / 1000, 0.001), 3),
        "usage": response.usage,
        "model": response.model,
        "provider": response.provider,
    }


def _tool_probe(adapter: Any, model: str) -> dict[str, Any]:
    tools = [{"type": "function", "function": {"name": "echo", "parameters": {"type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"]}}}]
    request = NormalizedRequest(
        messages=[{"role": "user", "content": "Call echo with x=ping as a tool call. If you cannot, return JSON {\"x\":\"ping\"}."}],
        model=model,
        max_tokens=120,
        tools=tools,
        extra={"response_format": {"type": "json_object"}},
    )
    try:
        response = adapter.generate(request)
    except Exception as exc:  # noqa: BLE001
        return {"tool_success": False, "structured_success": False, "error": type(exc).__name__}
    text = response.text or ""
    structured = False
    try:
        parsed = json.loads(text)
        structured = isinstance(parsed, dict) and ("x" in parsed or "name" in parsed)
    except json.JSONDecodeError:
        structured = "ping" in text.lower() and "{" in text
    toolish = "echo" in text.lower() or "ping" in text.lower() or structured
    return {"tool_success": toolish, "structured_success": structured, "text": text[:200]}


def _score_text(text: str, expect: str | None) -> float:
    if not text.strip():
        return 0.0
    if expect and expect.lower() in text.lower():
        return 0.85
    return 0.45


def _agent_fixture_prompt() -> str:
    return (
        "Inspect this tiny repo: aihq/local_lab.py exists. "
        "Find one issue: downloads must stay opt-in. "
        "Plan a fix in one sentence, then say TEST: skip live download."
    )


def run_live_if_loaded(kind: str = "local") -> dict[str, Any]:
    from aihq.providers import ProviderHub

    hw = profile_hardware()
    limits = safe_limits(hw)
    runtimes = discover_runtimes()
    catalog = load_candidates()
    hub = ProviderHub()
    profiles: list[dict[str, Any]] = []
    live_ids: list[str] = []
    available = int(hw.ram_available_bytes or 0)
    skip_live = bool(available and available < 4 * 1024**3)
    if not skip_live:
        for runtime in runtimes:
            live_ids.extend(runtime.get("models") or [])
            provider_id = str(runtime.get("provider") or "")
            adapter = hub.adapters.get(provider_id)
            if not runtime.get("running") or not adapter:
                continue
            for model in runtime.get("models") or []:
                if kind == "vision-local" and "vision" not in str(model).lower() and "qwen" not in str(model).lower() and "muse" not in str(model).lower():
                    continue
                samples = []
                first = _probe_generate(adapter, model, "Reply with the single word pong.")
                if not first.get("ok"):
                    profiles.append(_profile_row(model, runtime, first, hw, viable=False, quality=0, skills={}))
                    continue
                samples.append(float(first["latency_ms"]))
                extra_prompts = {
                    "local": ["Summarize in five words: local models must earn routing."],
                    "coding-local": ["Return a Python function add(a,b) that returns a+b. Code only."],
                    "agent-local": [_agent_fixture_prompt()],
                    "vision-local": ["Describe this UI: a coral button on cream. No image attached; say IMAGE_MISSING."],
                }.get(kind, ["Say ready."])
                qualities = [_score_text(str(first.get("text") or ""), "pong")]
                for prompt in extra_prompts:
                    probe = _probe_generate(adapter, model, prompt)
                    if probe.get("ok"):
                        samples.append(float(probe["latency_ms"]))
                        qualities.append(_score_text(str(probe.get("text") or ""), None))
                tools = _tool_probe(adapter, model) if kind in {"local", "agent-local", "coding-local"} else {"tool_success": None, "structured_success": None}
                stats = _latency_stats(samples)
                quality = round(sum(qualities) / len(qualities), 3) if qualities else 0.0
                tok_s = float(first.get("tok_s") or 0)
                ttft = float(first.get("ttft_ms") or 0)
                viable = quality >= 0.4 and tok_s >= 1.0 and ttft <= 20000 and first.get("ok") is True
                skills = {skill: quality if skill in {"conversation", "summarization"} else quality * 0.9 for skill in SKILLS}
                if kind == "coding-local":
                    skills["coding"] = quality
                if kind == "agent-local":
                    skills["agentic"] = quality
                    skills["tool_use"] = 0.8 if tools.get("tool_success") else 0.2
                row = _profile_row(model, runtime, first, hw, viable=viable, quality=quality, skills=skills)
                row.update(
                    {
                        "p50": stats["p50"],
                        "p95": stats["p95"],
                        "tool_success": tools.get("tool_success"),
                        "structured_output_success": tools.get("structured_success"),
                        "stability": "ok" if viable else "weak",
                    }
                )
                if "muse" in model.lower() and kind in {"local", "agent-local"}:
                    on = _probe_generate(adapter, model, "Reply with the single word pong.", extra={"speculative": "dflash"})
                    if on.get("ok") and first.get("ok"):
                        faster = float(on.get("tok_s") or 0) > float(first.get("tok_s") or 0)
                        row["dflash"] = {"without": first.get("tok_s"), "with": on.get("tok_s"), "enable": faster}
                        row["dflash_enabled"] = faster
                profiles.append(row)
                append_profile(row)
                record_use(model, load_cost_ms=ttft, memory_gb=float(row.get("ram_gb") or 0))
                cid = _match_candidate(model, catalog)
                if cid:
                    current = str((load_lifecycle().get("models") or {}).get(cid, {}).get("state") or "DISCOVERED")
                    if current == "DISCOVERED":
                        set_lifecycle(cid, "VALIDATED", "runtime served a completion")
                        set_lifecycle(cid, "BENCHMARKED", f"{kind} probe recorded")
                        set_lifecycle(cid, "EXPERIMENTAL", "measured, not promoted")
    estimates = []
    for cand in catalog.get("candidates") or []:
        quants = discover_quants(cand, live_ids)
        for quant_row in quants:
            if quant_row["exists"] == "absent":
                continue
            estimates.append(asdict(estimate_memory(cand, quant_row["quant"], hardware=hw)) | {"exists": quant_row["exists"]})
        life = (load_lifecycle().get("models") or {}).get(str(cand.get("id")))
        if not life:
            data = load_lifecycle()
            data.setdefault("models", {})[str(cand.get("id"))] = {
                "state": "DISCOVERED",
                "reason": "cataloged, not auto-promoted",
                "updated_at": _now(),
            }
            save_lifecycle(data)
    report = {
        "kind": kind,
        "hardware": limits,
        "runtimes": runtimes,
        "profiles": profiles,
        "estimates": estimates,
        "classifications": classify_local(profiles, estimates, hw),
        "training": training_status(),
        "download_policy": "opt-in; no silent multi-GB pulls",
        "live_probe_skipped": skip_live,
        "identity": "HQ communication engine only; no vendor personality",
        "at": _now(),
    }
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    LAST_REPORT.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    return report


def _match_candidate(model: str, catalog: dict[str, Any]) -> str | None:
    lower = model.lower()
    for cand in catalog.get("candidates") or []:
        alias = str(cand.get("serve_alias") or "").lower()
        if str(cand.get("id")) in lower or str(cand.get("family")) in lower or (alias and alias in lower):
            return str(cand.get("id"))
        for oid in cand.get("official_ids") or []:
            if str(oid).split("/")[-1].lower() in lower:
                return str(cand.get("id"))
    return None


def _profile_row(model: str, runtime: dict[str, Any], probe: dict[str, Any], hw: HardwareProfile, *, viable: bool, quality: float, skills: dict[str, float]) -> dict[str, Any]:
    ram_gb = round((hw.ram_bytes or 0) / 1024**3, 2) if hw.ram_bytes else None
    vram_gb = round((hw.vram_bytes or hw.shared_memory_bytes or 0) / 1024**3, 2)
    return {
        "model": model,
        "runtime": runtime.get("id"),
        "runtime_provider": runtime.get("provider"),
        "quant": "unknown",
        "settings": {},
        "hardware": {"acceleration": hw.acceleration, "ram_gb": ram_gb, "vram_gb": vram_gb},
        "task": "probe",
        "quality": quality,
        "success": bool(probe.get("ok")),
        "tok_s": probe.get("tok_s"),
        "ttft_ms": probe.get("ttft_ms") or probe.get("latency_ms"),
        "p50": None,
        "p95": None,
        "ram_gb": ram_gb,
        "gpu_or_shared_gb": vram_gb,
        "load_time_ms": probe.get("latency_ms"),
        "tool_success": None,
        "structured_output_success": None,
        "viable": viable,
        "skills": skills,
        "error": probe.get("error"),
        "cost_software_eur": 0.0,
        "cost_basis": "MEASURED",
        "energy_estimate": None,
    }


def classify_local(profiles: list[dict[str, Any]], estimates: list[dict[str, Any]], hardware: HardwareProfile) -> dict[str, Any]:
    def pick(pred) -> str:
        ranked = [p for p in profiles if p.get("viable") and pred(p)]
        if not ranked:
            return "NOT RECOMMENDED LOCALLY"
        ranked.sort(key=lambda p: (float(p.get("quality") or 0), float(p.get("tok_s") or 0)), reverse=True)
        return str(ranked[0].get("model"))

    qwen_est = [e for e in estimates if e.get("candidate_id") == "qwen3.8-27b" and e.get("fits")]
    muse_est = [e for e in estimates if e.get("candidate_id") == "muse-glimmer-30b" and e.get("fits")]
    qwen_live = [p for p in profiles if "qwen" in str(p.get("model")).lower() and p.get("viable")]
    muse_live = [p for p in profiles if "muse" in str(p.get("model")).lower() and p.get("viable")]

    def rec(name: str, live: list, fits: list) -> str:
        if live:
            return "YES — measured viable on this machine"
        if not fits:
            return "NOT RECOMMENDED LOCALLY — memory envelope fails or unknown hardware"
        return "NOT RECOMMENDED LOCALLY — weights not loaded; do not promote from catalog claims"

    runtime_scores: dict[str, list[float]] = {}
    for p in profiles:
        if p.get("viable"):
            runtime_scores.setdefault(str(p.get("runtime")), []).append(float(p.get("tok_s") or 0))
    best_runtime = "UNKNOWN"
    if runtime_scores:
        best_runtime = max(runtime_scores, key=lambda k: sum(runtime_scores[k]) / len(runtime_scores[k]))
    best_quant = "UNKNOWN"
    fitting = [e for e in estimates if e.get("fits")]
    if fitting:
        fitting.sort(key=lambda e: (e.get("quant") != "Q4", e.get("total_gb") or 99))
        best_quant = str(fitting[0].get("quant"))
    local_share = 0.0
    if any(p.get("viable") for p in profiles):
        local_share = 0.25
    elif qwen_est or muse_est:
        local_share = 0.0
    return {
        "BEST LOCAL FAST": pick(lambda p: float(p.get("tok_s") or 0) >= 8),
        "BEST LOCAL CHAT": pick(lambda p: float((p.get("skills") or {}).get("conversation") or 0) >= 0.4),
        "BEST LOCAL CODER": pick(lambda p: float((p.get("skills") or {}).get("coding") or 0) >= 0.5),
        "BEST LOCAL AGENT": pick(lambda p: float((p.get("skills") or {}).get("agentic") or 0) >= 0.5),
        "BEST LOCAL PRIVATE": pick(lambda p: True),
        "BEST LOCAL VISION": pick(lambda p: float((p.get("skills") or {}).get("vision") or 0) >= 0.5),
        "BEST LOCAL REASONER": pick(lambda p: float(p.get("quality") or 0) >= 0.6),
        "BEST LOCAL VALUE": pick(lambda p: True),
        "BEST OVERALL LOCAL": pick(lambda p: True),
        "BEST RUNTIME": best_runtime if best_runtime != "UNKNOWN" else "NOT RECOMMENDED LOCALLY",
        "BEST QUANT": best_quant if best_quant != "UNKNOWN" else "NOT RECOMMENDED LOCALLY",
        "Should Qwen3.8-27B be used locally?": rec("qwen", qwen_live, qwen_est),
        "Should Muse Glimmer be used locally?": rec("muse", muse_live, muse_est),
        "Is Unsloth better than Ollama/llama.cpp on THIS machine?": (
            "UNKNOWN — need the same model measured on each runtime"
            if len(runtime_scores) < 2
            else f"measured leader: {best_runtime}"
        ),
        "tasks_local": [s for s in SKILLS if pick(lambda p, skill=s: float((p.get("skills") or {}).get(skill) or 0) >= 0.55) != "NOT RECOMMENDED LOCALLY"],
        "tasks_cloud": ["hardest coding (Codex)", "deep research", "architecture when local floor fails"],
        "realistic_local_share": local_share,
        "hardware_acceleration": hardware.acceleration,
        "note": "Classifications are MEASURED when profiles exist, else NOT RECOMMENDED LOCALLY. No global best_local_model constant.",
    }


def lab_snapshot() -> dict[str, Any]:
    hw = profile_hardware()
    catalog = load_candidates()
    runtimes = discover_runtimes()
    live = [m for r in runtimes for m in (r.get("models") or [])]
    estimates = []
    for cand in catalog.get("candidates") or []:
        for quant_row in discover_quants(cand, live):
            if quant_row["exists"] == "absent":
                continue
            estimates.append(asdict(estimate_memory(cand, quant_row["quant"], hardware=hw)) | {"exists": quant_row["exists"]})
    return {
        "hardware": asdict(hw),
        "limits": safe_limits(hw),
        "runtimes": runtimes,
        "lifecycle": load_lifecycle(),
        "warming": load_warming(),
        "estimates": estimates,
        "profiles": load_profiles()[-20:],
        "best_local_model_api": "best_local_model(task, constraints)",
        "promoted_overlay": PROMOTED_OVERLAY.exists(),
    }


def run_benchmark_cli(flags: dict[str, bool]) -> dict[str, Any]:
    if flags.get("runtimes"):
        return {"runtimes": discover_runtimes(), "hardware": asdict(profile_hardware())}
    if flags.get("local_models"):
        return lab_snapshot()
    kind = "local"
    if flags.get("coding_local"):
        kind = "coding-local"
    elif flags.get("agent_local"):
        kind = "agent-local"
    elif flags.get("vision_local"):
        kind = "vision-local"
    return run_live_if_loaded(kind)
