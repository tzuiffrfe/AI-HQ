from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from aihq.memory import MemoryStore
from aihq.paths import ROOT
from aihq.personality import adapt_personality, baseline_state
from aihq.pipeline import Headquarters
from aihq.providers import ProviderHub, connect_codex_profile
from aihq.routing import registry_health
from aihq.secrets import redact_mapping
from aihq.types import BudgetPolicy, Emotion, OperatingMode, TaskClass

HQ_HTML = ROOT / "hq" / "index.html"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="aihq", description="AI HQ 5.2 - personal AI efficiency coach")
    sub = parser.add_subparsers(dest="command", required=False)

    chat = sub.add_parser("chat", help="run the HQ lifecycle")
    chat.add_argument("text")
    chat.add_argument("--mode")
    chat.add_argument("--budget", default="balanced", choices=[item.value for item in BudgetPolicy])
    chat.add_argument("--project")
    chat.add_argument("--style")
    chat.add_argument("--provider")
    chat.add_argument("--json", action="store_true")
    chat.add_argument("--operating-mode", dest="operating_mode")
    chat.add_argument("--profile")
    chat.add_argument("--yes", action="store_true", help="execute without the confirmation screen")

    ask = sub.add_parser("ask", help="plan a task; execute only after confirmation or --yes")
    ask.add_argument("text")
    ask.add_argument("--mode")
    ask.add_argument("--budget", default="balanced", choices=[item.value for item in BudgetPolicy])
    ask.add_argument("--project")
    ask.add_argument("--style")
    ask.add_argument("--provider")
    ask.add_argument("--json", action="store_true")
    ask.add_argument("--operating-mode", dest="operating_mode")
    ask.add_argument("--profile")
    ask.add_argument("--yes", action="store_true", help="execute the plan without an interactive confirmation prompt")

    route_cmd = sub.add_parser("route", help="classify and route a task without executing")
    route_cmd.add_argument("text")
    route_cmd.add_argument("--mode")
    route_cmd.add_argument("--budget", default="balanced", choices=[item.value for item in BudgetPolicy])
    route_cmd.add_argument("--operating-mode", dest="operating_mode")
    route_cmd.add_argument("--profile")
    route_cmd.add_argument("--json", action="store_true")

    sub.add_parser("tui", help="interactive terminal control center")
    sub.add_parser("usage", help="usage-efficiency score from recorded events")

    why = sub.add_parser("why", help="show the last operational trace")
    why.add_argument("topic", nargs="?", help="optional: premium")
    why.add_argument("--json", action="store_true")
    mem = sub.add_parser("memory", help="inspect or edit memory")
    mem.add_argument("action", choices=["list", "get", "delete", "lock", "unlock", "forget", "edit", "export"])
    mem.add_argument("id", nargs="?")
    mem.add_argument("--content")
    pers = sub.add_parser("personality", help="show current personality baseline")
    pers.add_argument("--task", default="conversation")
    sub.add_parser("persona", help="alias for personality")
    prov = sub.add_parser("providers", help="provider/account status (local snapshot unless --live)")
    prov.add_argument("--test")
    prov.add_argument("--live", action="store_true", help="run live adapter probes and store last-known results")
    prov.add_argument("--json", action="store_true")
    connect = sub.add_parser("connect", help="prepare a provider account profile")
    connect.add_argument("--profile", default="new_codex")
    connect.add_argument("--provider", default="codex")
    ev = sub.add_parser("eval", help="run the golden behavioral suite")
    ev.add_argument("--personality", action="store_true")
    ev.add_argument("--communication", action="store_true")
    ev.add_argument("--economy", action="store_true")
    ev.add_argument("--prompt", action="store_true")
    ev.add_argument("--skills", action="store_true")
    ev.add_argument("--calibration", action="store_true")
    ev.add_argument("--live", action="store_true")
    ev.add_argument("--ci", action="store_true")
    ev.add_argument("--benchmark", action="store_true")
    ev.add_argument("--suite", choices=["fast", "normal", "full", "live"], default="normal")
    sub.add_parser("routing", help="show learned routing weights")
    fb = sub.add_parser("feedback", help="record a simple quality signal")
    fb.add_argument(
        "signal",
        choices=["good", "bad", "too_verbose", "too_formal", "not_helpful", "incorrect", "great", "too_long", "too_robotic"],
    )
    hq = sub.add_parser("hq", help="serve the control center")
    hq.add_argument("--port", type=int, default=8787)
    md = sub.add_parser("mode", help="get or set inference operating mode")
    md.add_argument(
        "name",
        nargs="?",
        choices=[
            "ultra_free",
            "free",
            "free_max",
            "smart",
            "balanced",
            "quality",
            "max_quality",
            "best",
            "local",
            "cheap",
            "fast",
            "private",
            "naive",
            "unlimited_local",
            "local_quality",
            "local_fast",
            "local_max",
            "qwen",
            "muse",
            "unsloth",
            "save",
            "auto",
            "build",
            "learn",
            "research",
            "experiment",
            "debug",
        ],
    )
    sub.add_parser("economy", help="show measured/estimated inference economy")
    sub.add_parser("costs", help="explain recorded spend (human); use economy for JSON")
    sub.add_parser("cache", help="response cache stats")
    hl = sub.add_parser("health", help="check core HQ subsystems (local; no cloud probes unless --live)")
    hl.add_argument("--live", action="store_true", help="optional live provider probes; not used at TUI startup")
    sk = sub.add_parser("skills", help="list or create skills")
    sk.add_argument("action", nargs="?", default="list", choices=["list", "create", "show", "compose", "search", "recommend", "stats"])
    sk.add_argument("name", nargs="?")
    sk.add_argument("--goal", default="")
    sk.add_argument("--trigger", default="coding")
    sk.add_argument("--tools", default="none")
    sk.add_argument("--models", default="")
    sk.add_argument("--verification", default="named check")
    sk.add_argument("--cost", default="cheap")
    sk.add_argument("--json", action="store_true")
    exp = sub.add_parser("export", help="backup memory and identity without secrets")
    exp.add_argument("--out")
    cap = sub.add_parser("capabilities", help="refresh local market overlay from the provider registry")
    cap.add_argument("--refresh", action="store_true")
    bm = sub.add_parser("benchmark", help="run the HQ measurement suite")
    bm.add_argument("action", nargs="?", choices=["compare", "personal", "task", "routing", "evidence"], help="optional: personal, compare, routing, evidence, or plan a task")
    bm.add_argument("target", nargs="?", help="for compare: left,right  for task: prompt")
    bm.add_argument("--after", action="store_true", help="with personal: capture an after snapshot and compare")
    bm.add_argument("--markdown", action="store_true", help="with routing/evidence: print markdown")
    bm.add_argument("--write", action="store_true", help="with evidence: write docs/AI-HQ-EVIDENCE.md and benchmarks/evidence/results.json")
    bm.add_argument("--economy", action="store_true")
    bm.add_argument("--routing", action="store_true")
    bm.add_argument("--memory", action="store_true")
    bm.add_argument("--prompt", action="store_true")
    bm.add_argument("--personality", action="store_true")
    bm.add_argument("--communication", action="store_true")
    bm.add_argument("--coding", action="store_true")
    bm.add_argument("--live", action="store_true")
    bm.add_argument("--full", action="store_true")
    bm.add_argument("--ci", action="store_true")
    bm.add_argument("--local", action="store_true")
    bm.add_argument("--local-models", action="store_true")
    bm.add_argument("--runtimes", action="store_true")
    bm.add_argument("--coding-local", action="store_true")
    bm.add_argument("--agent-local", action="store_true")
    bm.add_argument("--vision-local", action="store_true")
    cl = sub.add_parser("cleanup", help="disk space audit and conservative cache cleanup")
    cl.add_argument("--scan", action="store_true", help="report only; writes cleanup-report.md")
    cl.add_argument("--safe", action="store_true", help="remove only explicitly safe disposable caches/temp")
    cl.add_argument("--dry-run", action="store_true", help="with --safe, report without deleting")
    cl.add_argument("--fast", action="store_true", help="with --scan, skip large-file walk")
    cl.add_argument("--rank-dirs", action="store_true", help="with --scan, include slow top-directory ranking")
    cl.add_argument("--out", help="report output path (default: cleanup-report.md in repo root)")
    lab = sub.add_parser("lab", help="local intelligence lab: discover, benchmark, compare, promote")
    lab.add_argument("action", choices=["discover", "benchmark", "compare", "promote", "demote", "winners", "trusted", "setup", "optimize"])
    lab.add_argument("model", nargs="?")
    lab.add_argument("--reason", default="")
    lab.add_argument("--quick", action="store_true", help="faster optimizer sweep (fewer thread/context points)")
    loc = sub.add_parser("local", help="install and serve the practical local fleet")
    loc.add_argument("action", nargs="?", default="status", choices=["setup", "status", "start", "recommend", "optimize", "benchmark"])
    loc.add_argument("--no-download", action="store_true")
    loc.add_argument("--skip-unsloth", action="store_true")
    loc.add_argument("--json", action="store_true")
    sub.add_parser("fleet", help="show Qwen / Muse / Unsloth fleet status")

    qwen = sub.add_parser("qwen", help="Qwen local optimizer")
    qwen.add_argument("action", nargs="?", default="status", choices=["status", "optimize", "memory"])
    qwen.add_argument("--quick", action="store_true")

    muse = sub.add_parser("muse", help="Muse local optimizer")
    muse.add_argument("action", nargs="?", default="status", choices=["status", "optimize", "memory"])
    muse.add_argument("--quick", action="store_true")

    unsloth = sub.add_parser("unsloth", help="Unsloth integration and benchmarks")
    unsloth.add_argument("action", nargs="?", default="status", choices=["status", "optimize", "install"])

    quality = sub.add_parser("quality", help="quality amplification diagnostics and benchmarks")
    quality.add_argument("action", nargs="?", default="why", choices=["why", "benchmark"])
    quality.add_argument("--fixture", default="Return a Python function is_palindrome(s). Code only.")
    quality.add_argument("--json", action="store_true")

    models = sub.add_parser("models", help="discover, benchmark, compare, and rank open/free models")
    models.add_argument("action", nargs="?", default="list", choices=["list", "discover", "benchmark", "compare", "winners"])
    models.add_argument("model", nargs="?", help="for compare: left,right")
    models.add_argument("--live", action="store_true", help="run live measurement when runtimes serve weights")
    from aihq.v5_cli import add_v5_parsers

    add_v5_parsers(sub)
    return parser


def cmd_chat(args: argparse.Namespace) -> int:
    hq = Headquarters()
    op = OperatingMode(args.operating_mode) if getattr(args, "operating_mode", None) else None
    result = hq.run(
        args.text,
        mode=args.mode,
        budget=BudgetPolicy(args.budget),
        project_id=args.project,
        style=args.style,
        preferred_provider=args.provider,
        operating_mode=op,
        profile=getattr(args, "profile", None),
    )
    if args.json:
        print(json.dumps({"text": result.text, "trace": result.trace.__dict__}, indent=2, default=str, ensure_ascii=False))
    else:
        print(result.text)
        print("\n---")
        print(
            f"provider={result.provider} model={result.model} class={result.trace.task_class} "
            f"complexity={result.trace.complexity} path={result.trace.inference_path} "
            f"mode={result.trace.economy_mode} calls={result.trace.model_calls}"
        )
    return 0


def cmd_why(args: argparse.Namespace) -> int:
    topic = str(getattr(args, "topic", "") or "").strip().lower()
    if topic in {"premium", "stronger", "expensive"}:
        from aihq.plan import plan_task
        from aihq.why import format_why_not_premium
        from aihq.paths import TRACE_DIR

        text = "No plan yet. python -m aihq route \"…\" then python -m aihq why premium"
        latest = TRACE_DIR / "latest.json"
        if latest.exists():
            try:
                raw = json.loads(latest.read_text(encoding="utf-8"))
                prompt = str((raw.get("intent") or {}).get("literal") or raw.get("user_text") or "")
                if prompt:
                    from aihq.types import OperatingMode

                    plan = plan_task(prompt, operating_mode=OperatingMode.SMART)
                    text = format_why_not_premium(plan.as_dict())
            except (OSError, json.JSONDecodeError):
                pass
        print(text)
        return 0
    from aihq.local_setup import explain_last

    text = explain_last()
    print(text, end="" if text.endswith("\n") else "\n")
    if args.json:
        path = ROOT / "data" / "traces" / "latest.json"
        if path.exists():
            print("\n--- json ---")
            print(path.read_text(encoding="utf-8"))
    return 0 if "No trace yet" not in text else 1


def cmd_memory(args: argparse.Namespace) -> int:
    store = MemoryStore()
    if args.action == "list":
        for row in store.list():
            print(f"{row.id}\t{row.layer.value}\t{row.key}\tlock={int(row.locked)}\tc={row.confidence:.2f}\t{row.content[:80]}")
        return 0
    if args.action == "export":
        from aihq.exportutil import export_bundle

        path = export_bundle(store)
        print(str(path))
        return 0
    if not args.id:
        print("id required")
        return 2
    if args.action == "get":
        row = store.get(args.id)
        print(json.dumps(row.__dict__, default=str, indent=2) if row else "missing")
        return 0 if row else 1
    if args.action in {"delete", "forget"}:
        ok = store.delete(args.id)
        print("deleted" if ok else "blocked or missing")
        return 0 if ok else 1
    if args.action == "edit":
        if not args.content:
            print("--content required")
            return 2
        ok = store.update_content(args.id, args.content)
        print("updated" if ok else "blocked or missing")
        return 0 if ok else 1
    store.lock(args.id, args.action == "lock")
    print(args.action)
    return 0


def cmd_personality(args: argparse.Namespace) -> int:
    try:
        task = TaskClass(getattr(args, "task", "conversation"))
    except ValueError:
        task = TaskClass.CONVERSATION
    state = adapt_personality(task, Emotion.NEUTRAL, 0.4, 0.3)
    print(json.dumps({"baseline": baseline_state().__dict__, "adapted": state.__dict__}, indent=2))
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from aihq.eval_suite import run_anti_behavior, run_economy_benchmark, run_golden, run_personality_swap, run_prompt_suite, run_skill_suite

    if getattr(args, "benchmark", False):
        from aihq.benchmark import _print_dashboard, run_benchmark

        result = run_benchmark(["full"], live=bool(args.live))
        if result.get("dashboard"):
            _print_dashboard(result["dashboard"])
        print(json.dumps({k: result[k] for k in ("meta", "dashboard", "regression", "artifact_dir", "report_path") if k in result}, indent=2, default=str))
        if result.get("regression") and result["regression"].get("ok") is False:
            return 1
        return 0
    if args.ci or args.suite == "fast":
        import unittest

        suite = unittest.defaultTestLoader.discover("tests")
        result = unittest.TextTestRunner(verbosity=1).run(suite)
        return 0 if result.wasSuccessful() else 1
    if args.calibration or args.suite == "full":
        from aihq.calibration import run_calibration

        result = run_calibration(live=bool(args.live or args.suite == "live"))
        print(json.dumps({k: result[k] for k in ("version", "kpis", "overlay_decision", "routers", "memory", "prompts") if k in result}, indent=2, default=str))
        out = ROOT / "data" / "calibration-42.json"
        out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
        print(f"wrote {out}")
        return 0
    if args.live or args.suite == "live":
        from aihq.calibration import _try_live_codex

        print(json.dumps(_try_live_codex(), indent=2, default=str))
        return 0
    if args.personality:
        result = run_personality_swap()
        print(json.dumps(result, indent=2))
        return 0 if result.get("consistent") else 1
    if args.communication:
        result = run_anti_behavior()
        print(json.dumps(result, indent=2))
        return 0 if result["failed"] == 0 else 1
    if args.economy:
        result = run_economy_benchmark()
        print(json.dumps(result, indent=2))
        return 0
    if args.prompt:
        result = run_prompt_suite()
        print(json.dumps(result, indent=2))
        return 0 if result.get("failed") == 0 else 1
    if args.skills:
        result = run_skill_suite()
        print(json.dumps(result, indent=2))
        return 0 if result.get("failed") == 0 else 1
    result = run_golden()
    print(json.dumps(result, indent=2))
    return 0 if result["failed"] == 0 else 1


def cmd_mode(args: argparse.Namespace) -> int:
    from aihq.dashboard import resolve_mode_alias
    from aihq.economy import load_mode, save_mode
    from aihq.local_max import apply_local_fast_mode, apply_local_max_mode, apply_local_quality_mode
    from aihq.local_optimizer import mode_report

    if args.name:
        mode = OperatingMode(resolve_mode_alias(args.name))
        save_mode(mode)
        if mode == OperatingMode.LOCAL_QUALITY:
            apply_local_quality_mode()
        elif mode == OperatingMode.LOCAL_FAST:
            apply_local_fast_mode()
        elif mode == OperatingMode.LOCAL_MAX:
            apply_local_max_mode()
    mode = load_mode().value
    payload = {"mode": mode}
    if mode in {"unlimited_local", "local_quality", "local_fast", "local_max", "qwen", "muse", "unsloth"}:
        payload["local_profile"] = mode_report(mode)
    print(json.dumps(payload, indent=2, default=str))
    return 0


def cmd_quality(args: argparse.Namespace) -> int:
    from aihq.quality_engine import benchmark_workflows, explain_quality_trace

    if args.action == "benchmark":
        result = benchmark_workflows(args.fixture)
        if args.json:
            print(json.dumps(result, indent=2, default=str))
        else:
            winner = (result.get("winner") or {})
            print(f"Workflow benchmark — winner: {winner.get('workflow')} (EI={winner.get('effective_intelligence')})")
            for row in result.get("ranked") or []:
                print(
                    f"  {row.get('workflow'):<18} quality={row.get('quality')} "
                    f"time={row.get('time_s')}s success={row.get('success')} "
                    f"EI={row.get('effective_intelligence')}"
                )
        return 0
    text = explain_quality_trace()
    print(text)
    if args.json:
        from aihq.quality_engine import QUALITY_TRACE_PATH

        if QUALITY_TRACE_PATH.exists():
            print("\n--- json ---")
            print(QUALITY_TRACE_PATH.read_text(encoding="utf-8"))
    return 0 if "No quality amplification trace yet" not in text else 1


def cmd_economy(_args: argparse.Namespace) -> int:
    from aihq.economy import summarize_economy

    print(json.dumps(summarize_economy(), indent=2))
    return 0


def cmd_costs(_args: argparse.Namespace) -> int:
    from aihq.cost_report import format_costs
    from aihq.usage_engine import format_usage

    print(format_costs())
    print()
    print(format_usage())
    return 0


def cmd_cache(_args: argparse.Namespace) -> int:
    from aihq.cache import ResponseCache

    print(json.dumps(ResponseCache().stats(), indent=2))
    return 0


def cmd_capabilities(args: argparse.Namespace) -> int:
    from aihq.capabilities import catalog_free_ids, discover_live_catalog, refresh_market_overlay
    from aihq.providers import ProviderHub

    if args.refresh:
        hub = ProviderHub()
        payload = refresh_market_overlay(hub)
        payload["live"] = discover_live_catalog(hub)
    else:
        payload = {"free_ids": catalog_free_ids(), "hint": "pass --refresh to probe adapter.models() and stamp data/live-catalog.json"}
    print(json.dumps(payload, indent=2, default=str))
    return 0


def cmd_routing(_args: argparse.Namespace) -> int:
    from aihq.learning import format_personal_routing, summarize_outcomes

    payload = summarize_outcomes()
    print(format_personal_routing(payload))
    print()
    print(json.dumps(payload, indent=2))
    return 0


def cmd_feedback(args: argparse.Namespace) -> int:
    from aihq.learning import record_feedback
    from aihq.paths import TRACE_DIR

    latest = TRACE_DIR / "latest.json"
    trace_id = None
    if latest.exists():
        trace_id = json.loads(latest.read_text(encoding="utf-8")).get("id")
    print(json.dumps(record_feedback(args.signal, trace_id), indent=2))
    return 0


def cmd_providers(args: argparse.Namespace) -> int:
    from aihq.dashboard import format_providers, provider_status
    from aihq.provider_health import run_live_probes

    probes = []
    if args.live:
        probes = run_live_probes()
    payload = {
        "providers": provider_status(),
        "registry": registry_health(),
        "live": bool(args.live),
        "probes": probes,
        "note": "configured ≠ live reachable ≠ healthy. Default output is a local snapshot.",
    }
    if args.test:
        hub = ProviderHub()
        adapter = hub.get(args.test)
        try:
            result = adapter.generate(
                __import__("aihq.types", fromlist=["NormalizedRequest"]).NormalizedRequest(
                    messages=[{"role": "user", "content": "Reply with the single word pong."}]
                )
            )
            payload["test"] = {
                "provider": result.provider,
                "model": result.model,
                "text": result.text[:200],
                "live": True,
                "usage": result.usage,
            }
        except Exception as exc:  # noqa: BLE001
            payload["test"] = {"error": str(exc), "live": True}
    if args.json or args.test or args.live:
        print(json.dumps(redact_mapping(payload), indent=2, default=str))
    else:
        print(format_providers(payload["providers"]))
    return 0


def cmd_connect(args: argparse.Namespace) -> int:
    if args.provider in {"codex", "openai"}:
        print(json.dumps(connect_codex_profile(args.profile), indent=2))
        return 0
    from aihq.product import format_error

    print(
        format_error(
            title="PROVIDER ERROR",
            message=f"{args.provider} has no connect helper in this build.",
            fix="python -m aihq providers    # local snapshot\nAdd credentials to .env. See docs/EXTENDING.md.",
            detail=f"unsupported provider for connect helper: {args.provider}",
        )
    )
    return 2


def cmd_hq(args: argparse.Namespace) -> int:
    hq = Headquarters()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *log_args) -> None:  # noqa: A003
            return

        def _send(self, code: int, body: bytes, content_type: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in {"/", "/index.html"}:
                html = HQ_HTML.read_bytes() if HQ_HTML.exists() else b"<h1>AI HQ</h1>"
                self._send(200, html, "text/html; charset=utf-8")
                return
            if parsed.path == "/api/lab":
                from aihq.lab_cli import run_lab
                from aihq.optimize import task_winners

                payload = {"winners": task_winners(), **run_lab("discover")}
                self._send(200, json.dumps(payload, default=str).encode("utf-8"))
                return
            if parsed.path == "/api/snapshot":
                self._send(200, json.dumps(hq.snapshot(), default=str).encode("utf-8"))
                return
            if parsed.path == "/api/memory":
                rows = [row.__dict__ for row in hq.store.list()]
                self._send(200, json.dumps(rows, default=str).encode("utf-8"))
                return
            self._send(404, b'{"error":"not found"}')

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw.decode("utf-8") or "{}")
            if parsed.path == "/api/chat":
                result = hq.run(str(data.get("text") or ""), project_id=data.get("project"))
                self._send(200, json.dumps({"text": result.text, "trace": result.trace.__dict__}, default=str).encode("utf-8"))
                return
            if parsed.path == "/api/lab":
                from aihq.lab_cli import run_lab

                action = str(data.get("action") or "winners")
                payload = run_lab(action, data.get("model"), str(data.get("reason") or ""))
                self._send(200, json.dumps(payload, default=str).encode("utf-8"))
                return
            self._send(404, b'{"error":"not found"}')

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"AI HQ control center: http://127.0.0.1:{args.port}")
    server.serve_forever()
    return 0


def cmd_health(args: argparse.Namespace) -> int:
    from aihq.dashboard import provider_status
    from aihq.health import run_health
    from aihq.provider_health import run_live_probes

    probes = run_live_probes() if getattr(args, "live", False) else []
    result = run_health()
    result["providers"] = provider_status()
    result["live_probes"] = probes
    result["live"] = bool(getattr(args, "live", False))
    print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("ok") else 1


def cmd_skills(args: argparse.Namespace) -> int:
    from aihq.skills import format_chain, format_skills, load_skill_catalog
    from aihq.types import TaskClass

    action = getattr(args, "action", None) or "list"
    if action == "create":
        from aihq.skill_builder import create_skill, format_created

        skill_name = str(getattr(args, "name", None) or "")
        if not skill_name:
            print("Usage: python -m aihq skills create <id> --goal \"...\"")
            return 2
        payload = create_skill(
            name=str(skill_name),
            goal=str(args.goal or f"User skill {skill_name}"),
            trigger=str(args.trigger),
            tools=str(args.tools),
            models=str(args.models),
            verification=str(args.verification),
            cost=str(args.cost),
        )
        print(json.dumps(payload, indent=2) if args.json else format_created(payload))
        return 0
    if action == "compose":
        try:
            task = TaskClass(str(args.name or "coding"))
        except ValueError:
            task = TaskClass.CODING
        print(format_chain(task))
        return 0
    if action == "show":
        catalog = load_skill_catalog().get("skills") or []
        needle = str(args.name or "")
        rows = [row for row in catalog if str(row.get("id")) == needle]
        print(json.dumps(rows, indent=2, default=str) if args.json else format_skills(rows or catalog))
        return 0 if rows or not needle else 1
    if action == "search":
        from aihq.skills import format_skill_search

        query = str(args.name or "")
        if not query:
            print("Usage: python -m aihq skills search <query>")
            return 2
        print(format_skill_search(query))
        return 0
    if action == "recommend":
        from aihq.skills import format_skill_recommend

        query = str(args.name or "")
        if not query:
            print("Usage: python -m aihq skills recommend \"refactor a React app\"")
            return 2
        print(format_skill_recommend(query))
        return 0
    if action == "stats":
        from aihq.skills import format_skill_stats, skill_stats

        payload = skill_stats()
        print(json.dumps(payload, indent=2, default=str) if args.json else format_skill_stats(payload))
        return 0
    print(format_skills())
    return 0


def cmd_lab(args: argparse.Namespace) -> int:
    from aihq.lab_cli import dumps, run_lab

    payload = run_lab(
        args.action,
        getattr(args, "model", None),
        getattr(args, "reason", "") or "",
        quick=bool(getattr(args, "quick", False)),
    )
    print(dumps(payload))
    return 0 if not payload.get("error") else 1


def cmd_local(args: argparse.Namespace) -> int:
    from aihq.local_setup import fleet_report, format_fleet, setup_local, start_unsloth_studio, unsloth_status

    action = getattr(args, "action", None) or "status"
    if action == "recommend":
        from aihq.hardware import format_recommend, recommend_local

        print(json.dumps(recommend_local(), indent=2, default=str) if args.json else format_recommend())
        return 0
    if action == "optimize":
        from aihq.hardware import format_recommend, recommend_local
        from aihq.optimizer import format_usage_optimize, usage_optimize

        if args.json:
            print(json.dumps({"hardware": recommend_local(), "usage": usage_optimize()}, indent=2, default=str))
        else:
            print(format_recommend())
            print()
            print(format_usage_optimize())
        return 0
    if action == "benchmark":
        from aihq.learning import format_personal_routing, summarize_outcomes

        print(json.dumps(summarize_outcomes(), indent=2, default=str) if args.json else format_personal_routing())
        return 0
    if action == "setup":
        fleet = setup_local(download=not args.no_download, install_studio=not args.skip_unsloth, probe=True)
        print(json.dumps(fleet, indent=2, default=str, ensure_ascii=False) if args.json else format_fleet())
        return 0
    if action == "start":
        print(json.dumps(start_unsloth_studio(), indent=2, default=str))
        return 0
    report = fleet_report()
    report["unsloth"] = unsloth_status()
    print(json.dumps(report, indent=2, default=str, ensure_ascii=False) if args.json else format_fleet(report))
    return 0


def cmd_fleet(_args: argparse.Namespace) -> int:
    from aihq.local_setup import format_fleet

    print(format_fleet())
    return 0


def cmd_qwen(args: argparse.Namespace) -> int:
    from aihq.local_max import format_memory_report, run_model_maximize
    from aihq.local_optimizer import load_best_config, mode_report

    action = getattr(args, "action", None) or "status"
    if action == "optimize":
        result = run_model_maximize("qwen", quick=bool(getattr(args, "quick", False)))
        print(json.dumps(result, indent=2, default=str))
        return 0 if result.get("task_benchmark") else 1
    if action == "memory":
        cfg = load_best_config()
        ctx = int((cfg.get("models") or {}).get("qwen", {}).get("context") or 512)
        print(format_memory_report("qwen", ctx))
        return 0
    print(json.dumps(mode_report("qwen"), indent=2, default=str))
    return 0


def cmd_muse(args: argparse.Namespace) -> int:
    from aihq.local_max import format_memory_report, run_model_maximize
    from aihq.local_optimizer import load_best_config, mode_report

    action = getattr(args, "action", None) or "status"
    if action == "optimize":
        result = run_model_maximize("muse", quick=bool(getattr(args, "quick", False)))
        print(json.dumps(result, indent=2, default=str))
        return 0 if result.get("task_benchmark") else 1
    if action == "memory":
        cfg = load_best_config()
        ctx = int((cfg.get("models") or {}).get("muse", {}).get("context") or 256)
        print(format_memory_report("muse", ctx))
        return 0
    print(json.dumps(mode_report("muse"), indent=2, default=str))
    return 0


def cmd_unsloth(args: argparse.Namespace) -> int:
    from aihq.local_max import run_unsloth_maximize
    from aihq.local_setup import install_unsloth, unsloth_status

    action = getattr(args, "action", None) or "status"
    if action == "install":
        print(json.dumps(install_unsloth(), indent=2, default=str))
        return 0
    if action == "optimize":
        print(json.dumps(run_unsloth_maximize(), indent=2, default=str))
        return 0
    print(json.dumps(unsloth_status(), indent=2, default=str))
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    from aihq.model_catalog import format_models
    from aihq.models_cli import dumps, run_models

    action = getattr(args, "action", None) or "list"
    if action == "list":
        query = getattr(args, "model", None)
        if query:
            from aihq.model_catalog import filter_models, format_models

            print(format_models(filter_models(query)))
            return 0
        print(format_models())
        return 0
    payload = run_models(action, getattr(args, "model", None), live=bool(getattr(args, "live", False)))
    print(dumps(payload))
    return 0 if not payload.get("error") else 1


def cmd_ask(args: argparse.Namespace) -> int:
    import sys

    from aihq.plan import execute_plan, format_plan, format_result, plan_task
    from aihq.why import format_route_why

    op = OperatingMode(args.operating_mode) if getattr(args, "operating_mode", None) else None
    plan = plan_task(
        args.text,
        mode=getattr(args, "mode", None),
        budget=BudgetPolicy(args.budget) if getattr(args, "budget", None) else None,
        operating_mode=op,
        profile=getattr(args, "profile", None),
        preferred_provider=getattr(args, "provider", None),
    )
    if args.json:
        print(json.dumps(plan.as_dict(), indent=2, default=str, ensure_ascii=False))
        if not args.yes:
            return 0
    else:
        print(format_plan(plan))
        print()
        print(format_route_why(plan.as_dict()))
    if not args.yes:
        if sys.stdin.isatty():
            try:
                reply = input("\n[ENTER] execute, anything else cancel: ")
            except (EOFError, KeyboardInterrupt):
                print("\nCancelled.")
                return 0
            if reply.strip().lower() not in {"", "y", "yes"}:
                print("Cancelled.")
                return 0
        else:
            print("\nPlan only. Pass --yes to execute without a confirmation prompt.")
            return 0
    result = execute_plan(plan)
    if args.json:
        print(json.dumps({"text": result.text, "trace": result.trace.__dict__}, indent=2, default=str, ensure_ascii=False))
    else:
        print()
        print(format_result(result))
    return 0


def cmd_route(args: argparse.Namespace) -> int:
    from aihq.plan import format_plan, plan_task
    from aihq.why import format_route_why

    op = OperatingMode(args.operating_mode) if getattr(args, "operating_mode", None) else None
    plan = plan_task(
        args.text,
        mode=getattr(args, "mode", None),
        budget=BudgetPolicy(args.budget) if getattr(args, "budget", None) else None,
        operating_mode=op,
        profile=getattr(args, "profile", None),
    )
    if args.json:
        print(json.dumps(plan.as_dict(), indent=2, default=str, ensure_ascii=False))
        return 0
    print(format_plan(plan))
    print()
    print(format_route_why(plan.as_dict()))
    return 0


def cmd_tui(_args: argparse.Namespace) -> int:
    from aihq.tui import run_tui

    return run_tui()


def cmd_usage(_args: argparse.Namespace) -> int:
    from aihq.usage_engine import format_usage

    print(format_usage())
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    from pathlib import Path

    from aihq.exportutil import export_bundle

    dest = Path(args.out) if args.out else None
    path = export_bundle(dest=dest)
    print(str(path))
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    parser = build_parser()
    args = parser.parse_args()
    if not args.command:
        return cmd_tui(args)
    commands = {
        "chat": cmd_chat,
        "ask": cmd_ask,
        "route": cmd_route,
        "tui": cmd_tui,
        "usage": cmd_usage,
        "why": cmd_why,
        "memory": cmd_memory,
        "personality": cmd_personality,
        "persona": cmd_personality,
        "providers": cmd_providers,
        "connect": cmd_connect,
        "eval": cmd_eval,
        "benchmark": __import__("aihq.benchmark", fromlist=["cmd_benchmark"]).cmd_benchmark,
        "routing": cmd_routing,
        "feedback": cmd_feedback,
        "hq": cmd_hq,
        "mode": cmd_mode,
        "economy": cmd_economy,
        "cache": cmd_cache,
        "capabilities": cmd_capabilities,
        "costs": cmd_costs,
        "health": cmd_health,
        "skills": cmd_skills,
        "export": cmd_export,
        "lab": cmd_lab,
        "local": cmd_local,
        "fleet": cmd_fleet,
        "qwen": cmd_qwen,
        "muse": cmd_muse,
        "unsloth": cmd_unsloth,
        "quality": cmd_quality,
        "models": cmd_models,
        "cleanup": __import__("aihq.cleanup", fromlist=["cmd_cleanup"]).cmd_cleanup,
    }
    from aihq.v5_cli import V5_COMMANDS

    commands.update(V5_COMMANDS)
    return int(commands[args.command](args))
