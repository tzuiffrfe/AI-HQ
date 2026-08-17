"""AI HQ 5.2 CLI commands. Local, no provider calls unless the user already asked for live elsewhere."""

from __future__ import annotations

import argparse
import json

from aihq.optimizer import format_optimize
from aihq.plan import plan_task


def add_v5_parsers(sub: argparse._SubParsersAction) -> None:
    opt = sub.add_parser("optimize", help="usage coach, cheapest sufficient route, or --all audit")
    opt.add_argument("text", nargs="?", help="optional task; omit for the usage-efficiency coach")
    opt.add_argument("--all", action="store_true", help="audit config, routing, skills, cache, logs")
    opt.add_argument("--apply", action="store_true", help="apply safe non-destructive settings from --all")
    opt.add_argument("--preview", action="store_true", help="show what --apply would change")
    opt.add_argument("--explain", metavar="ID", help="explain a recommendation id")
    opt.add_argument("--ignore", metavar="ID", help="ignore a recommendation id")
    opt.add_argument("--json", action="store_true")
    tr = sub.add_parser("trace", help="show the last task timeline")
    tr.add_argument("topic", nargs="?", help="optional: cost")
    sub.add_parser("sessions", help="list resumable sessions")
    res = sub.add_parser("resume", help="resume a session")
    res.add_argument("id")
    pau = sub.add_parser("pause", help="pause a session")
    pau.add_argument("id")
    chk = sub.add_parser("checkpoint", help="add a checkpoint to a session")
    chk.add_argument("id")
    chk.add_argument("label")
    sub.add_parser("review", help="daily review from recorded logs")
    sub.add_parser("weekly", help="weekly review from recorded logs")
    doc = sub.add_parser("doctor", help="self-diagnostics (local)")
    doc.add_argument("--json", action="store_true")
    sub.add_parser("snapshot", help="compact project + git snapshot")
    proj = sub.add_parser("projects", help="cached project profile / AI profile")
    proj.add_argument("action", nargs="?", choices=["inspect", "doctor"])
    proj.add_argument("name", nargs="?")
    sub.add_parser("score", help="HQ performance score from recorded metrics")
    sub.add_parser("profile", help="observed AI workflow from recorded evidence")
    ctl = sub.add_parser("control", help="get or set confirmation policy")
    ctl.add_argument("level", nargs="?", choices=["manual", "smart", "auto", "strict"])
    q = sub.add_parser("queue", help="list the local task queue")
    q.add_argument("action", nargs="?", default="list", choices=["list", "add"])
    q.add_argument("text", nargs="?")
    sub.add_parser("index", help="rebuild the local repository index")
    exp = sub.add_parser("experiment", help="compare local/cheap/balanced/premium plans without executing")
    exp.add_argument("text")
    exp.add_argument("--json", action="store_true")
    need = sub.add_parser("need", help="do I need AI for this task?")
    need.add_argument("text", nargs="?")
    need.add_argument("--json", action="store_true")
    pr = sub.add_parser("prompt", help="optimize a pasted prompt (no model call)")
    pr.add_argument("text", nargs="?")
    pr.add_argument("--constraints", default="")
    pr.add_argument("--demo", action="store_true")
    pr.add_argument("--json", action="store_true")
    ctx = sub.add_parser("context", help="compress pasted or project context")
    ctx.add_argument("text", nargs="?")
    ctx.add_argument("--save", action="store_true", help="write a reusable snapshot under data/")
    ctx.add_argument("--json", action="store_true")
    insp = sub.add_parser("inspect", help="inspect a pasted AI response")
    insp.add_argument("text", nargs="?")
    insp.add_argument("--prompt", default="")
    insp.add_argument("--json", action="store_true")
    sub.add_parser("coach", help="one or two workflow improvements from recorded logs")
    sub.add_parser("stack", help="recorded provider/model overlap and possible substitutions")
    rec = sub.add_parser("recipes", help="reusable workflow recipes")
    rec.add_argument("name", nargs="?")
    sub.add_parser("missions", help="evidence-backed AI missions (no gamification)")
    comp = sub.add_parser("compile", help="turn a vague prompt into routed stages")
    comp.add_argument("text", nargs="?")
    comp.add_argument("--json", action="store_true")
    cheap = sub.add_parser("cheap", help="cheapest sufficient route for a task")
    cheap.add_argument("text")
    cheap.add_argument("--json", action="store_true")
    best = sub.add_parser("best", help="highest-quality reasonable route for a task")
    best.add_argument("text")
    best.add_argument("--json", action="store_true")
    demo = sub.add_parser("demo", help="short offline demo (no API keys)")
    demo.add_argument("mode", nargs="?", choices=["project", "prompt", "need", "audit"], help="optional: synthetic example project or labeled DEMO DATA coach tools")
    show = sub.add_parser("showcase", help="deterministic product walkthrough (no API keys)")
    show.add_argument("--markdown", action="store_true")
    show.add_argument("--save", action="store_true", help="write ai-hq-report.md")
    hlpt = sub.add_parser("help", help="product help")
    hlpt.add_argument("topic", nargs="?")
    sub.add_parser("settings", help="show mode, budget, confirmation, telemetry")
    plug = sub.add_parser("plugins", help="list local plugins (no marketplace)")
    plug.add_argument("action", nargs="?", default="list", choices=["list", "show", "enable", "disable", "load", "create"])
    plug.add_argument("name", nargs="?")
    plug.add_argument("--json", action="store_true")
    sub.add_parser("learn", help="learning workspace")
    sub.add_parser("build", help="builder pipeline")
    sub.add_parser("agents", help="agent policy")
    aud = sub.add_parser("audit", help="audit recorded AI workflow")
    aud.add_argument("--json", action="store_true")
    feat = sub.add_parser("features", help="what AI HQ can do")
    feat.add_argument("topic", nargs="?")
    sub.add_parser("privacy", help="privacy, telemetry, plugin permissions")
    rep = sub.add_parser("report", help="sanitized public report")
    rep.add_argument("--markdown", action="store_true")
    rep.add_argument("--json", action="store_true")
    rep.add_argument("--out", help="write markdown to this path")


def cmd_optimize(args: argparse.Namespace) -> int:
    if getattr(args, "explain", None):
        from aihq.audit import explain_recommendation

        print(explain_recommendation(str(args.explain)))
        return 0
    if getattr(args, "ignore", None):
        from aihq.audit import ignore_recommendation

        payload = ignore_recommendation(str(args.ignore))
        print(json.dumps(payload, indent=2) if args.json else f"ignored {payload.get('ignored')}")
        return 0
    if getattr(args, "all", False) or getattr(args, "apply", False) or getattr(args, "preview", False):
        from aihq.audit import apply_safe, format_optimize_all, optimize_all, preview_apply

        payload = optimize_all()
        if getattr(args, "preview", False):
            print(preview_apply())
            return 0
        if getattr(args, "apply", False):
            result = apply_safe()
            print(json.dumps(result, indent=2, default=str) if args.json else f"applied {len(result.get('applied') or [])} safe setting(s); skipped {len(result.get('skipped') or [])}")
            return 0
        print(json.dumps(payload, indent=2, default=str) if args.json else format_optimize_all(payload))
        return 0
    if not getattr(args, "text", None):
        from aihq.optimizer import format_usage_optimize, usage_optimize

        payload = usage_optimize()
        print(json.dumps(payload, indent=2, default=str) if args.json else format_usage_optimize(payload))
        return 0
    plan = plan_task(args.text)
    if args.json:
        print(json.dumps(plan.optimize, indent=2, default=str))
        return 0
    print(format_optimize(plan.optimize))
    return 0


def cmd_trace(_args: argparse.Namespace) -> int:
    topic = str(getattr(_args, "topic", "") or "").strip().lower()
    if topic == "cost":
        from aihq.observe import format_cost_trace

        print(format_cost_trace())
        return 0
    from aihq.observe import format_why
    from aihq.paths import TRACE_DIR

    latest = TRACE_DIR / "latest.json"
    if not latest.exists():
        print("No trace yet.")
        return 1
    print(format_why(json.loads(latest.read_text(encoding="utf-8"))))
    return 0


def cmd_sessions(_args: argparse.Namespace) -> int:
    from aihq.sessions import format_sessions

    print(format_sessions())
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    from aihq.sessions import resume

    session = resume(args.id)
    print(json.dumps(session, indent=2, default=str) if session else "missing")
    return 0 if session else 1


def cmd_pause(args: argparse.Namespace) -> int:
    from aihq.sessions import pause

    session = pause(args.id)
    print(json.dumps(session, indent=2, default=str) if session else "missing")
    return 0 if session else 1


def cmd_checkpoint(args: argparse.Namespace) -> int:
    from aihq.sessions import checkpoint

    session = checkpoint(args.id, args.label)
    print(json.dumps(session, indent=2, default=str) if session else "missing")
    return 0 if session else 1


def cmd_review(_args: argparse.Namespace) -> int:
    from aihq.review import daily_review, format_review

    print(format_review(daily_review()))
    return 0


def cmd_weekly(_args: argparse.Namespace) -> int:
    from aihq.review import format_review, weekly_review

    print(format_review(weekly_review()))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from aihq.doctor import doctor, format_doctor

    payload = doctor()
    print(json.dumps(payload, indent=2, default=str) if args.json else format_doctor(payload))
    return 0 if payload.get("ok") else 1


def cmd_snapshot(_args: argparse.Namespace) -> int:
    from aihq.gitctx import format_snapshot
    from aihq.project_intel import format_profile

    print(format_profile())
    print()
    print(format_snapshot())
    return 0


def cmd_projects(args: argparse.Namespace) -> int:
    action = getattr(args, "action", None)
    if action == "doctor":
        from aihq.project_intel import format_project_doctor

        print(format_project_doctor())
        return 0
    if action == "inspect" or getattr(args, "name", None):
        from aihq.project_intel import format_inspect, inspect_project

        print(format_inspect(inspect_project(name=getattr(args, "name", None))))
        return 0
    from aihq.project_intel import format_profile

    print(format_profile())
    return 0


def cmd_score(_args: argparse.Namespace) -> int:
    from aihq.scorecard import format_score

    print(format_score())
    return 0


def cmd_profile(_args: argparse.Namespace) -> int:
    from aihq.scorecard import format_ai_profile

    print(format_ai_profile())
    return 0


def cmd_control(args: argparse.Namespace) -> int:
    from aihq.control_level import load_control, save_control
    from aihq.types import ControlLevel

    if args.level:
        save_control(ControlLevel(args.level))
    print(json.dumps({"level": load_control().value}, indent=2))
    return 0


def cmd_queue(args: argparse.Namespace) -> int:
    from aihq.paths import DATA

    path = DATA / "queue.json"
    import json as json_mod

    rows = []
    if path.exists():
        try:
            rows = json_mod.loads(path.read_text(encoding="utf-8"))
        except json_mod.JSONDecodeError:
            rows = []
    if args.action == "add":
        if not args.text:
            print("text required")
            return 2
        rows.append({"text": args.text, "status": "queued"})
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json_mod.dumps(rows, indent=2), encoding="utf-8")
    print(json.dumps(rows, indent=2))
    return 0


def cmd_index(_args: argparse.Namespace) -> int:
    from aihq.repo_index import build_index

    payload = build_index()
    print(json.dumps({"count": payload.get("count"), "root": payload.get("root")}, indent=2))
    return 0


def _blob(args: argparse.Namespace) -> str:
    text = str(getattr(args, "text", None) or "").strip()
    if text:
        return text
    import sys

    if not sys.stdin.isatty():
        return sys.stdin.read().strip()
    return ""


def cmd_experiment(args: argparse.Namespace) -> int:
    from aihq.coach import compare_routes, format_compare_routes

    payload = compare_routes(args.text)
    print(json.dumps(payload, indent=2, default=str) if args.json else format_compare_routes(payload))
    return 0


def cmd_need(args: argparse.Namespace) -> int:
    from aihq.coach import format_need_ai, need_ai

    text = _blob(args)
    if not text:
        print("Paste a task: python -m aihq need \"What is 15% of 80?\"")
        return 2
    payload = need_ai(text)
    print(json.dumps(payload, indent=2, default=str) if args.json else format_need_ai(payload))
    return 0


def cmd_prompt(args: argparse.Namespace) -> int:
    from aihq.coach import format_demo_prompt
    from aihq.prompt_opt import format_prompt_opt, optimize_prompt

    if getattr(args, "demo", False):
        print(format_demo_prompt())
        return 0
    text = _blob(args)
    if not text:
        print("Paste a prompt: python -m aihq prompt \"...\"  or  python -m aihq demo prompt")
        return 2
    payload = optimize_prompt(text, constraints=str(getattr(args, "constraints", "") or ""))
    print(json.dumps(payload, indent=2, default=str) if args.json else format_prompt_opt(payload))
    return 0


def cmd_context(args: argparse.Namespace) -> int:
    from aihq.prompt_opt import format_context_opt, optimize_context

    text = _blob(args)
    if not text:
        print("Paste context: python -m aihq context \"...\"")
        return 2
    payload = optimize_context(text, save_snapshot=bool(getattr(args, "save", False)))
    print(json.dumps(payload, indent=2, default=str) if args.json else format_context_opt(payload))
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    from aihq.coach import format_inspect, inspect_response

    text = _blob(args)
    if not text:
        print("Paste a response: python -m aihq inspect \"...\"")
        return 2
    payload = inspect_response(text, prompt=str(getattr(args, "prompt", "") or ""))
    print(json.dumps(payload, indent=2, default=str) if args.json else format_inspect(payload))
    return 0


def cmd_coach(_args: argparse.Namespace) -> int:
    from aihq.coach import format_coach

    print(format_coach())
    return 0


def cmd_stack(_args: argparse.Namespace) -> int:
    from aihq.coach import format_stack

    print(format_stack())
    return 0


def cmd_recipes(args: argparse.Namespace) -> int:
    from aihq.coach import format_recipes

    print(format_recipes(getattr(args, "name", None)))
    return 0


def cmd_missions(_args: argparse.Namespace) -> int:
    from aihq.coach import format_missions

    print(format_missions())
    return 0


def cmd_compile(args: argparse.Namespace) -> int:
    from aihq.coach import compile_workflow, format_compiled

    text = _blob(args)
    if not text:
        print("Paste a prompt: python -m aihq compile \"build a CLI\"")
        return 2
    payload = compile_workflow(text)
    print(json.dumps(payload, indent=2, default=str) if getattr(args, "json", False) else format_compiled(payload))
    return 0


def cmd_cheap(args: argparse.Namespace) -> int:
    from aihq.coach import cheapest_for, format_cheapest

    payload = cheapest_for(args.text)
    print(json.dumps(payload, indent=2, default=str) if args.json else format_cheapest(payload))
    return 0


def cmd_best(args: argparse.Namespace) -> int:
    from aihq.coach import best_quality_for, format_best_quality

    payload = best_quality_for(args.text)
    print(json.dumps(payload, indent=2, default=str) if args.json else format_best_quality(payload))
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    mode = getattr(args, "mode", None)
    if mode == "project":
        from aihq.demo_project import format_demo_project

        print(format_demo_project())
        return 0
    if mode == "prompt":
        from aihq.coach import format_demo_prompt

        print(format_demo_prompt())
        return 0
    if mode == "need":
        from aihq.coach import format_demo_need

        print(format_demo_need())
        return 0
    if mode == "audit":
        from aihq.coach import format_demo_audit

        print(format_demo_audit())
        return 0
    from aihq.showcase import format_demo

    print(format_demo())
    return 0


def cmd_showcase(args: argparse.Namespace) -> int:
    if getattr(args, "markdown", False) or getattr(args, "save", False):
        from aihq.paths import ROOT
        from aihq.report import format_showcase_markdown, write_public_report

        text = format_showcase_markdown()
        if getattr(args, "save", False):
            path = write_public_report(ROOT / "ai-hq-report.md")
            print(str(path))
        print(text)
        return 0
    from aihq.showcase import format_showcase

    print(format_showcase())
    return 0


def cmd_help(args: argparse.Namespace) -> int:
    from aihq.product import format_help

    print(format_help(getattr(args, "topic", None)))
    return 0


def cmd_settings(_args: argparse.Namespace) -> int:
    from aihq.product import format_settings

    print(format_settings())
    return 0


def cmd_plugins(args: argparse.Namespace) -> int:
    from aihq.plugins import disable_plugin, discover_plugins, enable_plugin, format_plugin, format_plugins, load_plugin

    action = getattr(args, "action", None) or "list"
    name = getattr(args, "name", None)
    if action == "create":
        from aihq.plugins import create_plugin, format_created_plugin

        if not name:
            print("plugin name required")
            return 2
        payload = create_plugin(name)
        print(json.dumps(payload, indent=2, default=str) if args.json else format_created_plugin(payload))
        return 0 if payload.get("ok") else 1
    if action == "show":
        if not name:
            print("plugin id required")
            return 2
        print(json.dumps(next((row.as_dict() for row in discover_plugins() if row.id == name), {"error": "missing"}), indent=2) if args.json else format_plugin(name))
        return 0
    if action == "enable":
        if not name:
            print("plugin id required")
            return 2
        payload = enable_plugin(name)
        print(json.dumps(payload, indent=2, default=str) if args.json else (format_plugin(name) if payload.get("ok") else payload.get("error")))
        return 0 if payload.get("ok") else 1
    if action == "disable":
        if not name:
            print("plugin id required")
            return 2
        payload = disable_plugin(name)
        print(json.dumps(payload, indent=2) if args.json else format_plugins())
        return 0
    if action == "load":
        if not name:
            print("plugin id required")
            return 2
        payload = load_plugin(name)
        safe = {k: v for k, v in payload.items() if k != "object"}
        if payload.get("ok"):
            obj = payload.get("object")
            safe["id_attr"] = getattr(obj, "id", None)
        print(json.dumps(safe, indent=2, default=str) if args.json else ("loaded " + str(safe.get("path") or safe.get("error"))))
        return 0 if payload.get("ok") else 1
    rows = discover_plugins()
    print(json.dumps([row.as_dict() for row in rows], indent=2) if args.json else format_plugins(rows))
    return 0


def cmd_learn(_args: argparse.Namespace) -> int:
    from aihq.product import format_learn

    print(format_learn())
    return 0


def cmd_build(_args: argparse.Namespace) -> int:
    from aihq.product import format_builder

    print(format_builder())
    return 0


def cmd_agents(_args: argparse.Namespace) -> int:
    from aihq.product import format_agents

    print(format_agents())
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    from aihq.audit import collect_findings, format_audit

    payload = collect_findings()
    print(json.dumps(payload, indent=2, default=str) if args.json else format_audit(payload))
    return 0


def cmd_features(args: argparse.Namespace) -> int:
    from aihq.features import format_features

    print(format_features(getattr(args, "topic", None)))
    return 0


def cmd_privacy(_args: argparse.Namespace) -> int:
    from aihq.privacy import format_privacy

    print(format_privacy())
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from pathlib import Path

    from aihq.report import format_report_json, format_report_markdown, write_public_report

    if getattr(args, "out", None):
        path = write_public_report(Path(args.out))
        print(str(path))
        return 0
    if getattr(args, "json", False) and not getattr(args, "markdown", False):
        print(format_report_json())
        return 0
    print(format_report_markdown())
    return 0


V5_COMMANDS = {
    "optimize": cmd_optimize,
    "trace": cmd_trace,
    "sessions": cmd_sessions,
    "resume": cmd_resume,
    "pause": cmd_pause,
    "checkpoint": cmd_checkpoint,
    "review": cmd_review,
    "weekly": cmd_weekly,
    "doctor": cmd_doctor,
    "snapshot": cmd_snapshot,
    "projects": cmd_projects,
    "score": cmd_score,
    "profile": cmd_profile,
    "control": cmd_control,
    "queue": cmd_queue,
    "index": cmd_index,
    "experiment": cmd_experiment,
    "need": cmd_need,
    "prompt": cmd_prompt,
    "context": cmd_context,
    "inspect": cmd_inspect,
    "coach": cmd_coach,
    "stack": cmd_stack,
    "recipes": cmd_recipes,
    "missions": cmd_missions,
    "compile": cmd_compile,
    "cheap": cmd_cheap,
    "best": cmd_best,
    "demo": cmd_demo,
    "showcase": cmd_showcase,
    "help": cmd_help,
    "settings": cmd_settings,
    "plugins": cmd_plugins,
    "learn": cmd_learn,
    "build": cmd_build,
    "agents": cmd_agents,
    "audit": cmd_audit,
    "features": cmd_features,
    "privacy": cmd_privacy,
    "report": cmd_report,
}
