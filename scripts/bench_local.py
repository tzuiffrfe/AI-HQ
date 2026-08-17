"""Targeted local model benchmark for AI-HQ optimizer."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aihq.local_optimizer import probe_inference, start_server, unload_model


def bench_family(family: str, threads: list[int], contexts: list[int]) -> dict:
    results = {"threads": [], "contexts": []}
    for t in threads:
        started = start_server(family, threads=t, context=512)
        if not started.get("ok"):
            results["threads"].append({"threads": t, "ok": False, "error": started.get("error")})
            continue
        time.sleep(3)
        warm = probe_inference(family, prompt="Reply pong.")
        gen = probe_inference(
            family,
            prompt="Write exactly 25 words describing why local AI inference matters for privacy.",
        )
        results["threads"].append(
            {
                "threads": t,
                "ok": gen.get("ok"),
                "load_ms": started.get("load_ms"),
                "warm_tok_s": warm.get("tok_s"),
                "gen_tok_s": gen.get("tok_s"),
                "ttft_ms": gen.get("ttft_ms"),
                "latency_ms": gen.get("latency_ms"),
                "text_preview": (gen.get("text") or "")[:120],
            }
        )
    best_t = max((r for r in results["threads"] if r.get("ok")), key=lambda r: float(r.get("gen_tok_s") or 0), default={"threads": 6})
    bt = int(best_t.get("threads") or 6)
    for ctx in contexts:
        started = start_server(family, threads=bt, context=ctx)
        if not started.get("ok"):
            results["contexts"].append({"context": ctx, "ok": False, "error": started.get("error")})
            continue
        time.sleep(3)
        gen = probe_inference(family, prompt="Summarize local model scheduling in one sentence.")
        results["contexts"].append(
            {
                "context": ctx,
                "ok": gen.get("ok"),
                "gen_tok_s": gen.get("tok_s"),
                "ttft_ms": gen.get("ttft_ms"),
                "load_ms": started.get("load_ms"),
            }
        )
    return results


def main() -> None:
    import sys

    family = sys.argv[1] if len(sys.argv) > 1 else "qwen"
    if family == "muse":
        unload_model("qwen")
        time.sleep(3)
    threads = [4, 6, 8, 10]
    contexts = [256, 512, 1024]
    out = bench_family(family, threads, contexts)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
