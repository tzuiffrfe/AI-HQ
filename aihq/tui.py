"""Interactive terminal control surface."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any, TextIO

from aihq.dashboard import dashboard_state, format_local, format_providers, resolve_mode_alias
from aihq.economy import load_mode, save_mode
from aihq.skills import format_skills
from aihq.terminal import help_text, render_dashboard
from aihq.types import OperatingMode


@dataclass
class Session:
    last_plan: Any = None
    last_result: Any = None
    awaiting: str | None = None
    hq: Any = None
    state: dict[str, Any] = field(default_factory=dict)

    def refresh(self) -> dict[str, Any]:
        self.state = dashboard_state()
        return self.state


def _plan_mod():
    from aihq import plan as plan_mod

    return plan_mod


def _why_mod():
    from aihq import why as why_mod

    return why_mod


def _memory_text() -> str:
    from aihq.memory import MemoryStore

    store = MemoryStore()
    rows = store.list()[:24]
    if not rows:
        return "MEMORY\n(empty)"
    lines = ["MEMORY  (relevant injection happens per task; this is the store, not the prompt)"]
    for row in rows:
        lines.append(f"{row.id}\t{row.layer.value}\t{row.key}\t{row.content[:72]}")
    return "\n".join(lines)


def _health_text() -> str:
    from aihq.health import run_health

    result = run_health()
    lines = [f"HEALTH  ok={result.get('ok')}"]
    for check in result.get("checks") or []:
        mark = "●" if check.get("ok") else "○"
        lines.append(f"{mark} {check.get('name')}: {check.get('detail')}")
    return "\n".join(lines)


def handle_command(session: Session, raw: str) -> tuple[str, bool]:
    line = raw.strip()
    plan_mod = None
    if session.awaiting == "confirm" and session.last_plan:
        key = line.lower()
        if key in {"", "y", "yes", "e", "enter"}:
            plan_mod = _plan_mod()
            result = plan_mod.execute_plan(session.last_plan, hq=session.hq)
            session.last_result = result
            session.awaiting = None
            from aihq.product import format_workspace

            return format_workspace(session.last_plan.as_dict(), stage="done") + "\n\n" + plan_mod.format_result(result), True
        if key in {"x", "cancel", "n", "no"}:
            session.awaiting = None
            return "Cancelled.", True
        if key in {"w", "why"}:
            blob = session.last_plan.as_dict()
            return (
                _why_mod().format_why_ai(blob)
                + "\n\n"
                + _why_mod().format_why_this_model(blob)
                + "\n\n"
                + _why_mod().format_route_why(blob)
            ), True
        if key in {"c", "cost"}:
            cost = session.last_plan.cost
            return "\n".join(f"{k}={v}" for k, v in cost.items()), True
        if key in {"s", "skills"}:
            return _skills_for_plan(session), True
        if key in {"r", "reroute", "re-route"}:
            session.last_plan = _plan_mod().plan_task(session.last_plan.user_text, operating_mode=OperatingMode.QUALITY)
            return _plan_mod().format_plan(session.last_plan) + "\n(re-routed with QUALITY mode)", True
        if key in {"o", "optimize"}:
            from aihq.optimizer import format_optimize

            session.awaiting = "optimize"
            return format_optimize(session.last_plan.optimize or {}), True
        if key in {"p", "prompt"}:
            from aihq.prompt_opt import format_prompt_opt, optimize_prompt

            session.state["prompt_opt"] = optimize_prompt(session.last_plan.user_text)
            session.awaiting = "prompt"
            return format_prompt_opt(session.state["prompt_opt"]), True
    if session.awaiting == "optimize" and session.last_plan:
        key = line.lower()
        if key in {"", "y", "yes", "e", "enter"}:
            opt = session.last_plan.optimize or {}
            same = opt.get("same")
            session.awaiting = "confirm"
            if same:
                return "Keeping current route (already sufficient).\n\n" + _plan_mod().format_plan(session.last_plan), True
            session.last_plan = _plan_mod().plan_task(session.last_plan.user_text, operating_mode=OperatingMode.CHEAP)
            return "Using optimized route.\n\n" + _plan_mod().format_plan(session.last_plan), True
        if key in {"n", "no", "keep"}:
            session.awaiting = "confirm"
            return "Keeping current route.\n\n" + _plan_mod().format_plan(session.last_plan), True
        if key in {"w", "why"}:
            from aihq.why import format_why_not_premium

            return format_why_not_premium(session.last_plan.as_dict()), True
        session.awaiting = "confirm"
        return "Keeping current route.", True
    if session.awaiting == "prompt" and session.last_plan:
        key = line.lower()
        payload = session.state.get("prompt_opt") or {}
        if key in {"", "y", "yes", "e", "enter"}:
            text = str(payload.get("improved") or payload.get("optimized") or session.last_plan.user_text)
            session.last_plan = _plan_mod().plan_task(text)
            session.awaiting = "confirm"
            return _plan_mod().format_plan(session.last_plan), True
        if key in {"c", "concise"}:
            text = str(payload.get("concise") or session.last_plan.user_text)
            session.last_plan = _plan_mod().plan_task(text)
            session.awaiting = "confirm"
            return _plan_mod().format_plan(session.last_plan), True
        if key in {"a", "coding", "agent", "coding-agent"}:
            text = str(payload.get("coding_agent") or session.last_plan.user_text)
            session.last_plan = _plan_mod().plan_task(text)
            session.awaiting = "confirm"
            return _plan_mod().format_plan(session.last_plan), True
        if key in {"r", "reasoning"}:
            text = str(payload.get("reasoning") or session.last_plan.user_text)
            session.last_plan = _plan_mod().plan_task(text)
            session.awaiting = "confirm"
            return _plan_mod().format_plan(session.last_plan), True
        session.awaiting = "confirm"
        return "Keeping current prompt.\n\n" + _plan_mod().format_plan(session.last_plan), True
    if session.awaiting in {"need-in", "prompt-in", "context-in", "inspect-in", "compile-in"}:
        key = line.lower()
        if key in {"q", "quit", "back", "x"}:
            session.awaiting = None
            return render_dashboard(session.refresh()), True
        if not line:
            return "Paste text, then Enter.", True
        return _finish_paste(session, line), True
    if session.awaiting == "showcase":
        key = line.lower()
        if key in {"s", "save"}:
            from aihq.paths import ROOT
            from aihq.report import write_public_report

            path = write_public_report(ROOT / "ai-hq-report.md")
            session.awaiting = None
            return f"saved {path}", True
        if key in {"m", "markdown"}:
            from aihq.report import format_showcase_markdown

            session.awaiting = None
            return format_showcase_markdown(), True
        if key in {"q", "quit"}:
            return "bye", False
        session.awaiting = None
        return render_dashboard(session.refresh()), True
    if session.awaiting == "onboard":
        from aihq.product import format_help, mark_onboarded

        key = line.lower()
        if key in {"q", "quit"}:
            return "bye", False
        if key in {"?", "help"}:
            return format_help(), True
        if key in {"l", "local"}:
            from aihq.hardware import format_recommend

            mark_onboarded()
            session.awaiting = None
            return format_recommend() + "\n\n" + render_dashboard(session.refresh()), True
        if key in {"1"}:
            from aihq.coach import format_demo_need

            mark_onboarded()
            session.awaiting = None
            return format_demo_need() + "\n\n" + render_dashboard(session.refresh()), True
        if key in {"2"}:
            from aihq.coach import format_demo_prompt

            mark_onboarded()
            session.awaiting = None
            return format_demo_prompt() + "\n\n" + render_dashboard(session.refresh()), True
        if key in {"3"}:
            from aihq.coach import format_demo_audit

            mark_onboarded()
            session.awaiting = None
            return format_demo_audit() + "\n\n" + render_dashboard(session.refresh()), True
        mark_onboarded()
        session.awaiting = None
        return render_dashboard(session.refresh()), True
    if not line:
        return render_dashboard(session.refresh(), last_plan=session.last_plan.as_dict() if session.last_plan else None), True

    lowered = line.lower()
    if session.awaiting == "palette":
        from aihq.palette import search_actions

        session.awaiting = None
        hits = search_actions(line)
        if not hits:
            return "No matching action.", True
        return handle_command(session, hits[0][0])
    if lowered in {"q", "quit", "exit"}:
        return "bye", False
    if lowered in {"help", "?"}:
        from aihq.product import format_help

        return help_text() + "\n\n" + format_help(), True
    if lowered.startswith("help "):
        from aihq.product import format_help

        return format_help(line.split(" ", 1)[1]), True
    if lowered in {"home", "g"}:
        session.awaiting = None
        return render_dashboard(session.refresh(), last_plan=session.last_plan.as_dict() if session.last_plan else None), True
    if lowered in {"1", "ask"}:
        session.awaiting = "ask"
        return "Ask HQ:\n>", True
    if lowered in {"2", "route"}:
        session.awaiting = "route"
        return "Route (no execute):\n>", True
    if lowered in {"3", "skills", "s"}:
        return format_skills() if lowered != "s" or session.last_plan is None else _skills_for_plan(session), True
    if lowered in {"4", "costs", "economy", "c"}:
        from aihq.cost_report import format_costs
        from aihq.usage_engine import format_usage

        if lowered == "c" and session.last_plan:
            cost = session.last_plan.cost
            return "\n".join(f"{k}={v}" for k, v in cost.items()), True
        return format_costs() + "\n\n" + format_usage(), True
    if lowered in {"k", ":", "palette"}:
        from aihq.palette import format_palette

        session.awaiting = "palette"
        return format_palette(), True
    if lowered in {"o", "optimize"}:
        from aihq.optimizer import format_optimize, format_usage_optimize

        if session.last_plan:
            session.awaiting = "optimize"
            return format_optimize(session.last_plan.optimize or {}), True
        return format_usage_optimize(), True
    if lowered in {"optimize --all", "optimize all"}:
        from aihq.audit import format_optimize_all

        return format_optimize_all(), True
    if lowered in {"prompt"} or (lowered in {"p"} and (session.last_plan is not None or session.awaiting in {None, "confirm"})):
        from aihq.prompt_opt import format_prompt_opt, optimize_prompt

        if session.last_plan:
            session.state["prompt_opt"] = optimize_prompt(session.last_plan.user_text)
            session.awaiting = "prompt"
            return format_prompt_opt(session.state["prompt_opt"]), True
        session.awaiting = "prompt-in"
        return "PROMPT OPTIMIZER\nPaste a prompt, then Enter.\n>", True
    if lowered in {"n", "need", "need-ai"}:
        session.awaiting = "need-in"
        return "DO I NEED AI?\nPaste a task, then Enter.\n>", True
    if lowered in {"a", "audit"}:
        from aihq.audit import format_audit

        return format_audit(), True
    if lowered in {"context"}:
        session.awaiting = "context-in"
        return "CONTEXT OPTIMIZER\nPaste context, then Enter.\n>", True
    if lowered in {"inspect"}:
        session.awaiting = "inspect-in"
        return "RESPONSE INSPECTOR\nPaste an AI response, then Enter.\n>", True
    if lowered in {"coach"}:
        from aihq.coach import format_coach

        return format_coach(), True
    if lowered in {"stack"}:
        from aihq.coach import format_stack

        return format_stack(), True
    if lowered in {"missions"}:
        from aihq.coach import format_missions

        return format_missions(), True
    if lowered in {"recipes"} or lowered.startswith("recipes "):
        from aihq.coach import format_recipes

        name = line.split(" ", 1)[1] if lowered.startswith("recipes ") else None
        return format_recipes(name), True
    if lowered in {"compile"}:
        if session.last_plan:
            from aihq.coach import compile_workflow, format_compiled

            return format_compiled(compile_workflow(session.last_plan.user_text)), True
        session.awaiting = "compile-in"
        return "WORKFLOW COMPILER\nPaste a vague prompt, then Enter.\n>", True
    if lowered in {"cheap"}:
        if not session.last_plan:
            return "Plan a task first, or: cheap <text>", True
        from aihq.coach import cheapest_for, format_cheapest

        return format_cheapest(cheapest_for(session.last_plan.user_text)), True
    if lowered.startswith("cheap "):
        from aihq.coach import cheapest_for, format_cheapest

        return format_cheapest(cheapest_for(line.split(" ", 1)[1].strip())), True
    if lowered in {"best"}:
        if not session.last_plan:
            return "Plan a task first, or: best <text>", True
        from aihq.coach import best_quality_for, format_best_quality

        return format_best_quality(best_quality_for(session.last_plan.user_text)), True
    if lowered.startswith("best "):
        from aihq.coach import best_quality_for, format_best_quality

        return format_best_quality(best_quality_for(line.split(" ", 1)[1].strip())), True
    if lowered in {"score"}:
        from aihq.scorecard import format_score

        return format_score(), True
    if lowered in {"profile", "ai profile", "workflow"}:
        from aihq.scorecard import format_ai_profile

        return format_ai_profile(), True
    if lowered in {"features"} or lowered.startswith("features "):
        from aihq.features import format_features

        topic = line.split(" ", 1)[1] if lowered.startswith("features ") else None
        return format_features(topic), True
    if lowered in {"privacy"}:
        from aihq.privacy import format_privacy

        return format_privacy(), True
    if lowered in {"report"}:
        from aihq.report import format_report_markdown

        return format_report_markdown(), True
    if lowered in {"t", "trace"}:
        from aihq.observe import format_why
        from aihq.paths import TRACE_DIR

        latest = TRACE_DIR / "latest.json"
        if not latest.exists():
            return "No trace yet.", True
        import json

        return format_why(json.loads(latest.read_text(encoding="utf-8"))), True
    if lowered in {"trace cost", "cost trace"}:
        from aihq.observe import format_cost_trace

        return format_cost_trace(), True
    if lowered in {"projects", "project"}:
        from aihq.project_intel import format_profile

        return format_profile(), True
    if lowered in {"projects doctor", "project doctor"}:
        from aihq.project_intel import format_project_doctor

        return format_project_doctor(), True
    if lowered.startswith("projects inspect"):
        from aihq.project_intel import format_inspect, inspect_project

        name = line.split(" ", 2)[2] if len(line.split(" ", 2)) > 2 else None
        return format_inspect(inspect_project(name=name)), True
    if lowered in {"doctor"}:
        from aihq.doctor import format_doctor

        return format_doctor(), True
    if lowered in {"sessions"}:
        from aihq.sessions import format_sessions

        return format_sessions(), True
    if lowered in {"review"}:
        from aihq.review import daily_review, format_review

        return format_review(daily_review()), True
    if lowered in {"experiment"}:
        if not session.last_plan:
            return "Plan a task first, or: experiment <text>", True
        from aihq.coach import compare_routes, format_compare_routes

        return format_compare_routes(compare_routes(session.last_plan.user_text)), True
    if lowered.startswith("experiment "):
        from aihq.coach import compare_routes, format_compare_routes

        return format_compare_routes(compare_routes(line.split(" ", 1)[1].strip())), True
    if lowered in {"routing"}:
        from aihq.learning import format_personal_routing

        return format_personal_routing(), True
    if lowered in {"5", "m", "models"}:
        from aihq.model_catalog import format_models

        return format_models(), True
    if lowered in {"6", "l", "local"}:
        return format_local(session.refresh()), True
    if lowered in {"7", "memory"}:
        return _memory_text(), True
    if lowered in {"8", "health", "h"}:
        return _health_text() + "\n\n" + format_providers(), True
    if lowered in {"health refresh", "refresh health"}:
        from aihq.provider_health import run_live_probes

        probed = run_live_probes()
        extra = f"Live probes recorded: {len(probed)}\n\n" if probed else "Live probes skipped (offline/test) or none recorded.\n\n"
        return extra + _health_text() + "\n\n" + format_providers(), True
    if lowered in {"r", "reroute", "re-route"} and session.last_plan:
        session.last_plan = _plan_mod().plan_task(session.last_plan.user_text, operating_mode=OperatingMode.QUALITY)
        session.awaiting = "confirm"
        return _plan_mod().format_plan(session.last_plan) + "\n(re-routed with QUALITY mode)", True
    if lowered in {"w", "why"}:
        if session.last_plan:
            blob = session.last_plan.as_dict()
            return (
                _why_mod().format_why_ai(blob)
                + "\n\n"
                + _why_mod().format_why_this_model(blob)
                + "\n\n"
                + _why_mod().format_route_why(blob)
            ), True
        return _why_mod().format_last_why(), True
    if lowered in {"why premium", "why not premium"}:
        from aihq.why import format_why_not_premium

        if session.last_plan:
            return format_why_not_premium(session.last_plan.as_dict()), True
        return "Plan a task first.", True
    if lowered in {"usage", "efficiency"}:
        from aihq.usage_engine import format_usage

        return format_usage(), True
    if lowered in {"providers"}:
        return format_providers(), True
    if lowered.startswith("mode"):
        parts = line.split(maxsplit=1)
        if len(parts) == 2:
            name = resolve_mode_alias(parts[1].strip())
            try:
                save_mode(OperatingMode(name))
            except ValueError:
                return f"Unknown mode {parts[1]!r}. Try save, auto, balanced, quality, local.", True
        return f"mode={load_mode().value}", True
    if lowered in {"plugins", "plugin"}:
        from aihq.plugins import format_plugins

        return format_plugins(), True
    if lowered.startswith("plugins "):
        from aihq.plugins import disable_plugin, enable_plugin, format_plugin, format_plugins

        parts = line.split()
        action = parts[1] if len(parts) > 1 else "list"
        name = parts[2] if len(parts) > 2 else ""
        if action == "show" and name:
            return format_plugin(name), True
        if action == "enable" and name:
            payload = enable_plugin(name)
            return format_plugins() if payload.get("ok") else str(payload.get("error")), True
        if action == "disable" and name:
            disable_plugin(name)
            return format_plugins(), True
        if action == "create" and name:
            from aihq.plugins import create_plugin, format_created_plugin

            return format_created_plugin(create_plugin(name)), True
        return format_plugins(), True
    if lowered in {"settings"}:
        from aihq.product import format_settings

        return format_settings(), True
    if lowered in {"showcase"}:
        from aihq.showcase import format_showcase

        session.awaiting = "showcase"
        return format_showcase(), True
    if lowered in {"demo"}:
        from aihq.showcase import format_demo

        return format_demo(), True
    if lowered in {"demo project"}:
        from aihq.demo_project import format_demo_project

        return format_demo_project(), True
    if lowered in {"demo prompt"}:
        from aihq.coach import format_demo_prompt

        return format_demo_prompt(), True
    if lowered in {"demo need"}:
        from aihq.coach import format_demo_need

        return format_demo_need(), True
    if lowered in {"demo audit"}:
        from aihq.coach import format_demo_audit

        return format_demo_audit(), True
    if lowered in {"learn"}:
        from aihq.product import format_learn

        return format_learn(), True
    if lowered.startswith("learn "):
        from aihq.product import format_learn

        return format_learn(line.split(" ", 1)[1]), True
    if lowered in {"build"}:
        from aihq.product import format_builder

        return format_builder(), True
    if lowered in {"agents"}:
        from aihq.product import format_agents

        return format_agents(session.last_plan.as_dict() if session.last_plan else None), True
    if lowered.startswith("models "):
        from aihq.model_catalog import filter_models, format_models

        return format_models(filter_models(line.split(" ", 1)[1].strip())), True
    if lowered.startswith("compare "):
        from aihq.model_catalog import format_compare

        parts = line.split()[1:]
        left = parts[0] if parts else ""
        right = parts[1] if len(parts) > 1 else ""
        extra = parts[2] if len(parts) > 2 else ""
        return format_compare(left, right, extra), True
    if lowered.startswith("skills create"):
        from aihq.skill_builder import create_skill, format_created

        rest = line[13:].strip()
        if not rest:
            return "Usage: skills create <id>\nOr: python -m aihq skills create --name <id> --goal \"...\"", True
        return format_created(create_skill(name=rest, goal=f"User skill {rest}")), True
    if lowered.startswith("skills search "):
        from aihq.skills import format_skill_search

        return format_skill_search(line.split(" ", 2)[2]), True
    if lowered.startswith("skills recommend "):
        from aihq.skills import format_skill_recommend

        return format_skill_recommend(line.split(" ", 2)[2]), True
    if lowered in {"skills stats"}:
        from aihq.skills import format_skill_stats

        return format_skill_stats(), True
    if lowered in {"research"}:
        from aihq.product import format_research

        return format_research(), True
    if lowered.startswith("research "):
        from aihq.product import format_research

        return format_research(line.split(" ", 1)[1]), True
    if lowered in {"wizard", "local wizard"}:
        from aihq.hardware import format_recommend

        return format_recommend(), True
    if lowered.startswith("ask "):
        return _ask(session, line[4:].strip()), True
    if lowered.startswith("route "):
        return _route(session, line[6:].strip()), True
    if session.awaiting == "ask":
        session.awaiting = "confirm"
        return _ask(session, line), True
    if session.awaiting == "route":
        session.awaiting = None
        return _route(session, line), True
    if session.awaiting == "confirm":
        return _ask(session, line), True
    return _ask(session, line), True


def _finish_paste(session: Session, text: str) -> str:
    kind = session.awaiting
    session.awaiting = None
    if kind == "need-in":
        from aihq.coach import format_need_ai, need_ai

        return format_need_ai(need_ai(text))
    if kind == "prompt-in":
        from aihq.prompt_opt import format_prompt_opt, optimize_prompt

        session.state["prompt_opt"] = optimize_prompt(text)
        session.awaiting = "prompt" if session.last_plan else None
        return format_prompt_opt(session.state["prompt_opt"])
    if kind == "context-in":
        from aihq.prompt_opt import format_context_opt, optimize_context

        return format_context_opt(optimize_context(text))
    if kind == "inspect-in":
        from aihq.coach import format_inspect, inspect_response

        return format_inspect(inspect_response(text))
    from aihq.coach import compile_workflow, format_compiled

    return format_compiled(compile_workflow(text))


def _skills_for_plan(session: Session) -> str:
    if not session.last_plan:
        return format_skills()
    from aihq.skills import format_plan_skills

    return format_plan_skills(session.last_plan)


def _ask(session: Session, text: str) -> str:
    plan_mod = _plan_mod()
    session.last_plan = plan_mod.plan_task(text)
    session.awaiting = "confirm"
    dash = render_dashboard(session.refresh(), last_plan=session.last_plan.as_dict())
    return dash + "\n\n" + plan_mod.format_plan(session.last_plan)


def _route(session: Session, text: str) -> str:
    plan_mod = _plan_mod()
    session.last_plan = plan_mod.plan_task(text)
    session.awaiting = None
    return plan_mod.format_plan(session.last_plan) + "\n\n" + _why_mod().format_route_why(session.last_plan.as_dict())


def run_tui(*, stdin: TextIO | None = None, stdout: TextIO | None = None, once: bool = False) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    inp = stdin or sys.stdin
    out = stdout or sys.stdout
    session = Session()
    from aihq.paths import tests_offline
    from aihq.product import format_onboarding, format_status_bar, onboarded
    from aihq.terminal import contextual_footer

    show_onboard = bool(inp.isatty()) and not tests_offline() and not onboarded()
    if show_onboard:
        session.awaiting = "onboard"
        out.write(format_onboarding() + "\n")
    else:
        out.write(render_dashboard(session.refresh()) + "\n")
        out.write(format_status_bar(session.state) + "\n")
    out.write("AI HQ >\n")
    out.flush()
    if once or not inp.isatty():
        out.write(help_text() + "\n")
        out.flush()
        if once:
            return 0
        if inp is sys.stdin and not inp.isatty():
            data = inp.read()
            if not data.strip():
                return 0
            for raw in data.splitlines():
                text, cont = handle_command(session, raw)
                out.write(text + "\n")
                if not cont:
                    break
            out.flush()
            return 0
    while True:
        try:
            prompt = "Ask HQ > " if session.awaiting in {"ask", "route"} else ("confirm > " if session.awaiting == "confirm" else "AI HQ > ")
            raw = input(prompt) if inp is sys.stdin else inp.readline()
        except (EOFError, KeyboardInterrupt):
            out.write("\nbye\n")
            return 0
        if inp is not sys.stdin:
            if not raw:
                return 0
        text, cont = handle_command(session, raw)
        out.write(text + "\n")
        out.write(contextual_footer(session.awaiting, has_plan=session.last_plan is not None) + "\n")
        out.flush()
        if not cont:
            return 0
    return 0
