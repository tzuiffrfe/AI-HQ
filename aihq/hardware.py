"""Local hardware profile for realistic model recommendations."""

from __future__ import annotations

from typing import Any

from aihq.local_lab import profile_hardware


def capability_profile() -> dict[str, Any]:
    hw = profile_hardware()
    ram = float(hw.ram_bytes or 0) / (1024 ** 3) if hw.ram_bytes else 0.0
    vram = float(hw.vram_bytes or 0) / (1024 ** 3) if hw.vram_bytes else None
    return {
        "cpu": hw.cpu_name,
        "threads": hw.threads,
        "ram_gb": round(ram, 1) if ram else None,
        "acceleration": hw.acceleration,
        "vram_gb": round(vram, 1) if vram else None,
        "note": "From local_lab.profile_hardware(). Evidence is local measurement, not a cloud claim.",
    }


def recommend_local() -> dict[str, Any]:
    hw = capability_profile()
    ram = float(hw.get("ram_gb") or 0)
    rows = []
    if ram and ram < 6:
        rows = [
            {"model": "tiny local (≤3B)", "fit": "practical", "mark": "✓"},
            {"model": "Qwen 4B", "fit": "experimental", "mark": "△"},
            {"model": "9B+", "fit": "not recommended", "mark": "✗"},
        ]
    elif ram and ram < 12:
        rows = [
            {"model": "Qwen 4B", "fit": "practical", "mark": "✓"},
            {"model": "Qwen 9B", "fit": "usable, slower", "mark": "△"},
            {"model": "12B+", "fit": "not recommended", "mark": "✗"},
        ]
    else:
        rows = [
            {"model": "Qwen 4B", "fit": "practical", "mark": "✓"},
            {"model": "Qwen 9B", "fit": "usable", "mark": "✓"},
            {"model": "12B", "fit": "experimental / slower", "mark": "△"},
            {"model": "large 30B+", "fit": "not recommended without dedicated VRAM", "mark": "✗"},
        ]
    return {"hardware": hw, "recommendations": rows, "note": "Fit is a RAM heuristic, not a measured tokens/sec claim."}


def format_recommend(payload: dict[str, Any] | None = None) -> str:
    payload = payload or recommend_local()
    hw = payload.get("hardware") or {}
    lines = [
        "LOCAL AI",
        "Detected hardware",
        f"CPU {hw.get('cpu') or 'unknown'}",
        f"RAM {hw.get('ram_gb')} GB  threads={hw.get('threads')}  accel={hw.get('acceleration')}",
    ]
    if hw.get("vram_gb") is not None:
        lines.append(f"VRAM {hw.get('vram_gb')} GB")
    else:
        lines.append("VRAM  unknown / shared")
    lines.append("")
    lines.append("Recommended")
    for row in payload.get("recommendations") or []:
        bucket = "Recommended" if row.get("mark") == "✓" else "Possible" if row.get("mark") == "△" else "Not recommended"
        lines.append(f"{row.get('mark')} {row.get('model')} — {row.get('fit')}  ({bucket})")
    lines.append("")
    lines.append(str(payload.get("note")))
    lines.append("HQ does not start local servers to render this screen.")
    return "\n".join(lines)
