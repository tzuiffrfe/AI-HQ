"""Install and serve the practical Qwen 3.8 / Muse Glimmer / Unsloth fleet.

This is not a second OS. It prepares measured local inference for the existing
lab + router. Downloads happen only from `python -m aihq local setup`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from aihq.local_lab import (
    LAB_DIR,
    append_profile,
    classify_local,
    discover_runtimes,
    estimate_memory,
    load_candidates,
    load_lifecycle,
    load_profiles,
    profile_hardware,
    promote_if_ready,
    set_lifecycle,
)
from aihq.paths import DATA, ROOT

MODELS_DIR = DATA / "local-models"
FLEET_PATH = LAB_DIR / "fleet.json"
SETUP_LOG = LAB_DIR / "setup-log.jsonl"
QUANT_PREFERENCE = ("IQ2_XXS", "Q2", "Q3", "Q4", "Q5", "Q6", "Q8", "FP8", "BF16")


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def models_dir() -> Path:
    catalog = load_candidates()
    raw = catalog.get("models_dir") or "data/local-models"
    path = Path(str(raw))
    if not path.is_absolute():
        path = ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def quant_file_gb(meta: dict[str, Any], fallback_weight_gb: float) -> float:
    if meta.get("bytes"):
        return float(meta["bytes"]) / 1e9
    return fallback_weight_gb


def classify_envelope(candidate: dict[str, Any], quant: str, hardware=None) -> dict[str, Any]:
    """SAFE / SAFE_LIMITED_CONTEXT / TOO_LARGE using this machine's RAM."""
    from aihq.local_lab import HardwareProfile

    hw = hardware or profile_hardware()
    catalog = load_candidates()
    limited_ctx = int(catalog.get("limited_context") or 512)
    safe_ctx = int(catalog.get("safe_context") or 4096)
    known = (candidate.get("known_quants") or {}).get(quant) or {}
    est_safe = estimate_memory(candidate, quant, context=safe_ctx, hardware=hw)
    est_lim = estimate_memory(candidate, quant, context=limited_ctx, hardware=hw)
    file_gb = quant_file_gb(known if isinstance(known, dict) else {}, est_lim.weight_gb)
    ram_gb = (int(hw.ram_bytes or 0) / 1024**3) if hw.ram_bytes else 0.0
    free_gb = (int(hw.ram_available_bytes or 0) / 1024**3) if hw.ram_available_bytes else 0.0
    limited_need = file_gb + 1.2 + 0.25 + 2.0
    if est_safe.fits:
        envelope = "SAFE"
        ctx = safe_ctx
    elif ram_gb and limited_need <= ram_gb:
        envelope = "SAFE_LIMITED_CONTEXT"
        ctx = limited_ctx
    else:
        envelope = "TOO_LARGE"
        ctx = limited_ctx
    return {
        "candidate_id": candidate.get("id"),
        "family": candidate.get("family"),
        "quant": quant,
        "file_gb": round(file_gb, 2),
        "repo": known.get("repo") if isinstance(known, dict) else None,
        "file": known.get("file") if isinstance(known, dict) else None,
        "envelope": envelope,
        "context": ctx,
        "ram_gb": round(ram_gb, 2),
        "free_ram_gb": round(free_gb, 2),
        "fits_safe": est_safe.fits,
        "identity": candidate.get("display_name") or candidate.get("id"),
        "license": candidate.get("license"),
        "source": candidate.get("source"),
        "gguf_repo": candidate.get("gguf_repo") or (known.get("repo") if isinstance(known, dict) else None),
        "serve_alias": candidate.get("serve_alias"),
    }


def discover_fit_plan(hardware=None) -> dict[str, Any]:
    hw = hardware or profile_hardware()
    catalog = load_candidates()
    rows = []
    picks: dict[str, dict[str, Any]] = {}
    for cand in catalog.get("candidates") or []:
        family = str(cand.get("family") or cand.get("id"))
        family_rows = []
        for quant in QUANT_PREFERENCE:
            known = (cand.get("known_quants") or {}).get(quant)
            if not known:
                continue
            if isinstance(known, dict) and known.get("exists") is False:
                continue
            row = classify_envelope(cand, quant, hardware=hw)
            family_rows.append(row)
            rows.append(row)
        usable = [r for r in family_rows if r["envelope"] in {"SAFE", "SAFE_LIMITED_CONTEXT"}]
        if usable:
            safe = [u for u in usable if u["envelope"] == "SAFE"]
            pool = safe or usable
            picks[family] = max(pool, key=lambda r: QUANT_PREFERENCE.index(str(r["quant"]))) if safe else min(
                pool, key=lambda r: float(r["file_gb"])
            )
        else:
            smallest = min(family_rows, key=lambda r: float(r["file_gb"])) if family_rows else None
            picks[family] = smallest or {"envelope": "TOO_LARGE", "candidate_id": cand.get("id"), "reason": "no published quant"}
    return {
        "hardware": {
            "cpu": hw.cpu_name,
            "ram_gb": round((hw.ram_bytes or 0) / 1024**3, 2) if hw.ram_bytes else None,
            "free_ram_gb": round((hw.ram_available_bytes or 0) / 1024**3, 2) if hw.ram_available_bytes else None,
            "acceleration": hw.acceleration,
            "gpus": hw.gpus,
        },
        "candidates": rows,
        "picks": picks,
        "load_both": False,
        "note": "Do not keep Qwen and Muse resident together on this RAM class. Sequential load only.",
    }


def _log(event: str, **payload: Any) -> None:
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    with SETUP_LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": _now(), "event": event, **payload}, ensure_ascii=False, default=str) + "\n")


def _which_unsloth() -> str | None:
    found = shutil.which("unsloth")
    if found:
        return found
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    guesses = [
        home / "AppData" / "Local" / "unsloth" / "unsloth.exe",
        home / "AppData" / "Local" / "Programs" / "unsloth" / "unsloth.exe",
        Path(os.environ.get("LOCALAPPDATA") or "") / "unsloth" / "unsloth.exe",
    ]
    for path in guesses:
        if path and path.exists():
            return str(path)
    return None


def unsloth_status() -> dict[str, Any]:
    exe = _which_unsloth()
    version = None
    if exe:
        try:
            proc = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=12, check=False)
            version = ((proc.stdout or proc.stderr or "").strip().splitlines() or [None])[0]
        except (OSError, subprocess.TimeoutExpired):
            version = "installed (version probe failed)"
    running = False
    endpoint = None
    from aihq.local_lab import discover_runtimes

    for row in discover_runtimes():
        if row.get("id") == "unsloth" and row.get("running"):
            running = True
            endpoint = row.get("base_url")
    return {
        "installed": bool(exe),
        "exe": exe,
        "version": version,
        "running": running,
        "endpoint": endpoint,
        "studio_ui": "http://127.0.0.1:8888",
        "openai_compat": "http://127.0.0.1:8001",
    }


def install_unsloth(*, timeout: int = 300) -> dict[str, Any]:
    current = unsloth_status()
    if current["installed"]:
        return {"ok": True, "already": True, **current}
    # Official Windows path: https://unsloth.ai/docs/new/studio/install
    ps = (
        "Set-ExecutionPolicy -Scope Process Bypass -Force; "
        "try { irm https://unsloth.ai/install.ps1 | iex } catch { Write-Output $_ ; exit 1 }"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        _log("unsloth_install_timeout")
        return {"ok": False, "error": "install timed out", **unsloth_status()}
    except OSError as exc:
        return {"ok": False, "error": type(exc).__name__, **unsloth_status()}
    status = unsloth_status()
    status.update(
        {
            "ok": bool(status["installed"]),
            "returncode": proc.returncode,
            "tail": ((proc.stdout or "") + (proc.stderr or ""))[-800:],
        }
    )
    _log("unsloth_install", ok=status["ok"])
    return status


def start_unsloth_studio() -> dict[str, Any]:
    status = unsloth_status()
    if not status["installed"]:
        return {"ok": False, "error": "unsloth not installed", **status}
    if status["running"]:
        return {"ok": True, "already": True, **status}
    exe = status["exe"]
    try:
        subprocess.Popen(
            [exe, "studio", "-H", "127.0.0.1", "-p", "8888"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        return {"ok": False, "error": str(exc), **status}
    time.sleep(2)
    return {"ok": True, **unsloth_status()}


def hf_download(repo: str, filename: str, dest_dir: Path) -> dict[str, Any]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / filename
    if target.exists() and target.stat().st_size > 1_000_000:
        return {"ok": True, "path": str(target), "bytes": target.stat().st_size, "cached": True}
    try:
        from huggingface_hub import hf_hub_download

        path = hf_hub_download(repo_id=repo, filename=filename, local_dir=str(dest_dir))
        resolved = Path(path)
        if resolved.exists():
            return {"ok": True, "path": str(resolved), "bytes": resolved.stat().st_size, "cached": False, "repo": repo, "via": "huggingface_hub"}
    except Exception:  # noqa: BLE001
        pass
    url = f"https://huggingface.co/{repo}/resolve/main/{filename}?download=true"
    tmp = dest_dir / (filename + ".part")
    headers = {"User-Agent": "AI-HQ/4.4-local-setup"}
    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=60) as response, tmp.open("wb") as handle:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
        tmp.replace(target)
    except Exception as exc:  # noqa: BLE001
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "url": url, "path": str(target)}
    return {"ok": True, "path": str(target), "bytes": target.stat().st_size, "cached": False, "repo": repo}


def ollama_create(alias: str, gguf: Path, context: int) -> dict[str, Any]:
    if not shutil.which("ollama"):
        return {"ok": False, "error": "ollama not installed"}
    mf = gguf.parent / f"{alias}.Modelfile"
    mf.write_text(f"FROM {gguf.resolve()}\nPARAMETER num_ctx {int(context)}\nPARAMETER num_predict 256\n", encoding="utf-8")
    try:
        proc = subprocess.run(
            ["ollama", "create", alias, "-f", str(mf)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=1800,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc), "alias": alias}
    ok = proc.returncode == 0
    return {
        "ok": ok,
        "alias": alias,
        "returncode": proc.returncode,
        "tail": ((proc.stdout or "") + (proc.stderr or ""))[-600:],
        "modelfile": str(mf),
    }


def llama_server_exe() -> Path | None:
    root = models_dir() / "llama.cpp"
    if not root.exists():
        return None
    matches = list(root.rglob("llama-server.exe"))
    return matches[0] if matches else None


def start_llama_server(gguf: Path, *, port: int = 8080, context: int = 512, ngl: int = 0, threads: int | None = None) -> dict[str, Any]:
    exe = llama_server_exe()
    if not exe:
        return {"ok": False, "error": "llama-server.exe not installed"}
    hw = profile_hardware()
    t = threads or min(10, max(4, int(hw.threads or 6) - 2))
    out = models_dir() / "llama-server.out.log"
    err = models_dir() / "llama-server.err.log"
    env = os.environ.copy()
    env["GGML_VK_VISIBLE_DEVICES"] = "-1"
    env["LLAMA_ARG_DEVICE"] = "none"
    try:
        proc = subprocess.Popen(
            [
                str(exe),
                "-m",
                str(gguf),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "-c",
                str(context),
                "-ngl",
                str(int(ngl)),
                "--device",
                "none" if int(ngl) <= 0 else "auto",
                "-t",
                str(t),
                "--alias",
                gguf.stem,
            ],
            stdout=out.open("ab"),
            stderr=err.open("ab"),
            env=env,
        )
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    deadline = time.perf_counter() + 120
    ready = False
    while time.perf_counter() < deadline:
        try:
            with urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as resp:
                if resp.status == 200:
                    ready = True
                    break
        except Exception:  # noqa: BLE001
            time.sleep(2)
    return {
        "ok": ready,
        "pid": proc.pid,
        "port": port,
        "log": str(err),
        "exe": str(exe),
        "model": str(gguf),
        "ngl": ngl,
        "threads": t,
        "ready": ready,
    }


def load_fleet() -> dict[str, Any]:
    if not FLEET_PATH.exists():
        return {"members": {}, "unsloth": {}, "updated_at": None}
    try:
        return json.loads(FLEET_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"members": {}, "unsloth": {}, "updated_at": None}


def save_fleet(payload: dict[str, Any]) -> None:
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    payload["updated_at"] = _now()
    FLEET_PATH.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def resolve_served_model(model: str) -> tuple[str, str] | None:
    """Map catalog/alias ids to (provider, served_model)."""
    fleet = load_fleet()
    blob = str(model or "").lower()
    for member in (fleet.get("members") or {}).values():
        ids = [
            str(member.get("catalog_id") or ""),
            str(member.get("alias") or ""),
            str(member.get("served_model") or ""),
            str(member.get("family") or ""),
        ]
        if blob in {x.lower() for x in ids if x} or any(x.lower() in blob for x in ids if len(x) > 3):
            if member.get("status") == "READY" or member.get("served_model"):
                return str(member.get("provider") or "local-ollama"), str(member.get("served_model") or member.get("alias"))
    return None


def _member_row(pick: dict[str, Any], *, download: dict[str, Any] | None, ollama: dict[str, Any] | None, probe: dict[str, Any] | None) -> dict[str, Any]:
    ready = bool(probe and probe.get("ok"))
    return {
        "catalog_id": pick.get("candidate_id"),
        "family": pick.get("family"),
        "identity": pick.get("identity"),
        "variant": pick.get("file") or pick.get("quant"),
        "quantization": pick.get("quant"),
        "runtime": "ollama" if ollama and ollama.get("ok") else None,
        "provider": "local-ollama" if ollama and ollama.get("ok") else None,
        "alias": pick.get("serve_alias"),
        "served_model": (ollama or {}).get("alias") or pick.get("serve_alias"),
        "endpoint": "http://127.0.0.1:11434" if ollama and ollama.get("ok") else None,
        "context": pick.get("context"),
        "envelope": pick.get("envelope"),
        "file_gb": pick.get("file_gb"),
        "repo": pick.get("repo") or pick.get("gguf_repo"),
        "path": (download or {}).get("path"),
        "status": "READY" if ready else "BLOCKED" if pick.get("envelope") == "TOO_LARGE" and not download else "INSTALLED" if download and download.get("ok") else "DISCOVERED",
        "probe": probe,
        "ttft_ms": (probe or {}).get("ttft_ms"),
        "tok_s": (probe or {}).get("tok_s"),
        "tools": (probe or {}).get("tools"),
        "promotion": None,
        "license": pick.get("license"),
    }


def _probe_compat(provider: str, model: str) -> dict[str, Any]:
    from aihq.providers import ProviderHub
    from aihq.types import NormalizedRequest

    hub = ProviderHub()
    adapter = hub.get(provider)
    request = NormalizedRequest(messages=[{"role": "user", "content": "Reply with the single word pong."}], model=model, max_tokens=32)
    start = time.perf_counter()
    try:
        response = adapter.generate(request)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "ttft_ms": (time.perf_counter() - start) * 1000}
    elapsed = (time.perf_counter() - start) * 1000
    text = response.text or ""
    tokens = max(1, len(text.split()))
    coding = NormalizedRequest(
        messages=[{"role": "user", "content": "Return a Python function add(a,b) that returns a+b. Code only."}],
        model=model,
        max_tokens=80,
    )
    coding_ok = False
    coding_text = ""
    try:
        coding_text = adapter.generate(coding).text or ""
        coding_ok = "def add" in coding_text
    except Exception:  # noqa: BLE001
        pass
    tools = {"tool_success": False}
    try:
        from aihq.local_lab import _tool_probe

        tools = _tool_probe(adapter, model)
    except Exception as exc:  # noqa: BLE001
        tools = {"tool_success": False, "error": type(exc).__name__}
    quality = 0.85 if "pong" in text.lower() else 0.45
    if coding_ok:
        quality = max(quality, 0.78)
    return {
        "ok": True,
        "text": text[:200],
        "ttft_ms": elapsed,
        "tok_s": round(tokens / max(elapsed / 1000, 0.001), 3),
        "quality": quality,
        "coding_ok": coding_ok,
        "coding_preview": coding_text[:160],
        "tools": tools,
        "provider": provider,
        "model": model,
    }


def _probe_alias(alias: str) -> dict[str, Any]:
    return _probe_compat("local-ollama", alias)


def _record_and_promote(member: dict[str, Any]) -> dict[str, Any]:
    probe = member.get("probe") or {}
    if not probe.get("ok"):
        return member
    quality = float(probe.get("quality") or 0)
    skills = {
        "conversation": quality,
        "summarization": quality * 0.95,
        "coding": 0.8 if probe.get("coding_ok") else quality * 0.7,
        "debugging": 0.72 if probe.get("coding_ok") else quality * 0.65,
        "tool_use": 0.75 if (probe.get("tools") or {}).get("tool_success") else 0.3,
        "agentic": 0.7 if (probe.get("tools") or {}).get("tool_success") else quality * 0.6,
        "planning": quality * 0.85,
        "research_assist": quality * 0.7,
        "vision": 0.2,
        "memory": quality * 0.8,
    }
    row = {
        "model": member.get("served_model") or member.get("alias"),
        "catalog_id": member.get("catalog_id"),
        "runtime": member.get("runtime") or "ollama",
        "runtime_provider": member.get("provider") or "local-ollama",
        "quant": member.get("quantization"),
        "quality": quality,
        "success": True,
        "tok_s": probe.get("tok_s"),
        "ttft_ms": probe.get("ttft_ms"),
        "viable": quality >= 0.4 and float(probe.get("tok_s") or 0) >= 0.4,
        "skills": skills,
        "tool_success": (probe.get("tools") or {}).get("tool_success"),
        "capabilities": ["chat", "local", "code", "tools"] if (probe.get("tools") or {}).get("tool_success") else ["chat", "local", "code"],
        "cost_software_eur": 0.0,
        "cost_basis": "MEASURED",
        "identity": member.get("identity"),
    }
    append_profile(row)
    cid = str(member.get("catalog_id") or "")
    if cid and row["viable"]:
        current = str((load_lifecycle().get("models") or {}).get(cid, {}).get("state") or "DISCOVERED")
        try:
            if current == "DISCOVERED":
                set_lifecycle(cid, "VALIDATED", "setup probe completed")
                set_lifecycle(cid, "BENCHMARKED", "setup measured tokens")
                set_lifecycle(cid, "EXPERIMENTAL", "measured on this machine")
            promoted = promote_if_ready(cid, "live setup probe passed promotion thresholds")
            member["promotion"] = promoted
        except ValueError as exc:
            member["promotion"] = {"error": str(exc)}
    return member


def setup_local(*, download: bool = True, install_studio: bool = True, probe: bool = True) -> dict[str, Any]:
    hw = profile_hardware()
    plan = discover_fit_plan(hw)
    unsloth = install_unsloth() if install_studio else unsloth_status()
    if unsloth.get("installed") and not unsloth.get("running"):
        start_unsloth_studio()
        unsloth = unsloth_status()
    dest = models_dir()
    members: dict[str, dict[str, Any]] = {}
    # Sequential: Qwen first (smaller IQ2), then Muse only after Qwen is registered — do not load both.
    order = ["qwen", "muse"]
    for family in order:
        pick = (plan.get("picks") or {}).get(family)
        if not pick or not pick.get("file"):
            members[family] = {
                "family": family,
                "status": "NO_LEGITIMATE_VARIANT",
                "note": "No official smaller dense checkpoint exists; published GGUF still exceeds envelope or listing failed.",
                "pick": pick,
            }
            continue
        if pick.get("envelope") == "TOO_LARGE" and not download:
            members[family] = _member_row(pick, download=None, ollama=None, probe=None)
            continue
        downloaded = {"ok": False}
        served: dict[str, Any] = {"ok": False}
        probed = None
        if download and pick.get("repo") and pick.get("file"):
            _log("download_start", family=family, file=pick.get("file"))
            downloaded = hf_download(str(pick["repo"]), str(pick["file"]), dest)
            _log("download_done", family=family, **{k: downloaded.get(k) for k in ("ok", "bytes", "cached", "error")})
        # On tight RAM, mmap the GGUF in place. Do not copy it into Ollama's blob store.
        if downloaded.get("ok"):
            served = start_llama_server(Path(str(downloaded["path"])), port=8080 if family == "qwen" else 8081, context=int(pick.get("context") or 512))
            if not served.get("ok"):
                served = ollama_create(str(pick.get("serve_alias") or family), Path(str(downloaded["path"])), int(pick.get("context") or 512))
        if probe and served.get("ok"):
            provider = "local-llamacpp" if served.get("port") else "local-ollama"
            model = Path(str(downloaded["path"])).stem if provider == "local-llamacpp" else str(pick.get("serve_alias"))
            probed = _probe_compat(provider, model)
        member = _member_row(pick, download=downloaded, ollama=served if served.get("alias") else None, probe=probed)
        if served.get("port"):
            member["runtime"] = "llamacpp"
            member["provider"] = "local-llamacpp"
            member["endpoint"] = f"http://127.0.0.1:{served.get('port')}"
            member["served_model"] = Path(str(downloaded.get("path") or "")).stem
            if probed and probed.get("ok"):
                member["status"] = "READY"
        if probed and probed.get("ok"):
            member = _record_and_promote(member)
        members[family] = member
        # Sequential only: do not load Muse while Qwen's server is resident.
    fleet = {
        "members": members,
        "unsloth": unsloth_status(),
        "plan": plan,
        "runtimes": discover_runtimes(),
        "load_policy": "sequential; smallest IQ2_XXS of the requested identity",
    }
    save_fleet(fleet)
    return fleet


def fleet_report() -> dict[str, Any]:
    fleet = load_fleet()
    hw = profile_hardware()
    runtimes = discover_runtimes()
    unsloth = unsloth_status()
    members = fleet.get("members") or {}
    lines = []
    for key in ("qwen", "muse"):
        row = members.get(key) or {}
        lines.append(
            {
                "name": "Qwen 3.8" if key == "qwen" else "Muse Glimmer",
                "status": row.get("status") or "ABSENT",
                "identity": row.get("identity"),
                "variant": row.get("variant"),
                "quantization": row.get("quantization"),
                "runtime": row.get("runtime"),
                "endpoint": row.get("endpoint"),
                "context": row.get("context"),
                "ttft_ms": row.get("ttft_ms"),
                "tok_s": row.get("tok_s"),
                "RAM_file_gb": row.get("file_gb"),
                "envelope": row.get("envelope"),
                "tools": row.get("tools"),
                "promotion": row.get("promotion"),
                "last_benchmark": (row.get("probe") or {}).get("ok"),
            }
        )
    lines.append(
        {
            "name": "Unsloth Studio",
            "status": "READY" if unsloth.get("running") else "INSTALLED" if unsloth.get("installed") else "ABSENT",
            "version": unsloth.get("version"),
            "endpoint": unsloth.get("endpoint") or unsloth.get("studio_ui"),
            "openai_compat": unsloth.get("openai_compat"),
            "role": "local runtime / model hub (preferred when serving)",
        }
    )
    return {
        "hardware": {"cpu": hw.cpu_name, "ram_gb": round((hw.ram_bytes or 0) / 1024**3, 2) if hw.ram_bytes else None, "acceleration": hw.acceleration},
        "fleet": lines,
        "runtimes": runtimes,
        "updated_at": fleet.get("updated_at"),
        "classifications": classify_local(load_profiles(), [], hw),
    }


def format_fleet(report: dict[str, Any] | None = None) -> str:
    report = report or fleet_report()
    hw = report.get("hardware") or {}
    lines = [
        f"LOCAL FLEET  cpu={hw.get('cpu')} ram={hw.get('ram_gb')}GB accel={hw.get('acceleration')}",
        "",
    ]
    for row in report.get("fleet") or []:
        lines.append(f"{row.get('name'):<16} {row.get('status')}")
        for key in (
            "identity",
            "variant",
            "quantization",
            "runtime",
            "endpoint",
            "context",
            "ttft_ms",
            "tok_s",
            "RAM_file_gb",
            "envelope",
            "tools",
            "promotion",
            "version",
            "role",
        ):
            if row.get(key) not in (None, "", {}):
                lines.append(f"  {key}: {row.get(key)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def explain_last() -> str:
    from aihq.observe import format_why

    path = ROOT / "data" / "traces" / "latest.json"
    if not path.exists():
        return "No trace yet. Run `python -m aihq chat \"...\"` first.\n"
    raw = json.loads(path.read_text(encoding="utf-8"))
    fleet = load_fleet()
    extra = []
    selected = str(raw.get("model") or "")
    for family, member in (fleet.get("members") or {}).items():
        alias = str(member.get("alias") or "")
        served = str(member.get("served_model") or "")
        used = selected in {alias, served, str(member.get("catalog_id") or "")} or family in selected.lower()
        extra.append(
            f"{member.get('identity') or family}: {'selected' if used else 'not selected'} "
            f"status={member.get('status')} runtime={member.get('runtime')} "
            f"quant={member.get('quantization')} tok/s={member.get('tok_s')} envelope={member.get('envelope')}"
        )
    extra.append(f"Unsloth: {json.dumps(unsloth_status(), default=str)}")
    extra.append(f"Cost: €{raw.get('actual_cost_eur') if raw.get('cost_basis') == 'MEASURED' else 0} (local calls are not billed API tokens)")
    return format_why(raw) + "\n" + "\n".join(extra) + "\n"
