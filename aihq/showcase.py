"""Offline demo and showcase. No provider calls. Synthetic steps are labeled."""

from __future__ import annotations

from typing import Any

from aihq.experiment import compare_modes, format_experiment
from aihq.plan import format_plan, plan_task
from aihq.terminal import render_dashboard
from aihq.theme import IDENTITY, PIPELINE, PROMISE
from aihq.types import OperatingMode
from aihq.why import format_route_why, format_spend_comparison, format_why_ai, format_why_not_premium, format_why_this_model


def _banner() -> str:
    return "\n".join(
        [
            f"{IDENTITY}",
            PROMISE,
            f"Pipeline: {PIPELINE}",
            "",
            "SHOWCASE  —  30–60s deterministic walkthrough",
            "offline · no API keys · no cloud calls · safe to record for GitHub",
            "Plans below are real HQ plans. Layout-only lines say DEMO DATA.",
        ]
    )


def showcase_steps() -> list[dict[str, Any]]:
    calc = plan_task("What is 15% of 80?", operating_mode=OperatingMode.SMART)
    git = plan_task("git status", operating_mode=OperatingMode.SMART)
    coding = plan_task("refactor this function", operating_mode=OperatingMode.SMART)
    hard = plan_task(
        "Find the root cause of this complex multi-file bug in the failing stack trace.",
        operating_mode=OperatingMode.SMART,
    )
    coding_prompt = "implement a small python helper that returns the current git branch"
    expensive = plan_task(coding_prompt, operating_mode=OperatingMode.QUALITY)
    cheap = plan_task(coding_prompt, operating_mode=OperatingMode.SMART)
    return [
        {"id": "calculator", "title": "Scene 1  ·  EASY TASK", "plan": calc, "note": "What is 15% of 80?"},
        {"id": "git", "title": "Scene 2  ·  GIT TASK", "plan": git, "note": "git status"},
        {"id": "coding", "title": "Scene 3  ·  NORMAL CODING", "plan": coding, "note": "classify → skills → context → route → WHY → verify"},
        {"id": "hard", "title": "Scene 4  ·  HARD TASK", "plan": hard, "note": "Why a stronger model can become justified."},
        {"id": "optimize", "title": "Scene 5  ·  OPTIMIZATION", "plan": cheap, "expensive": expensive, "note": "CURRENT ROUTE → BETTER ROUTE"},
        {"id": "principle", "title": "Scene 6  ·  FINAL", "plan": calc, "note": PIPELINE},
    ]


def showcase_summary() -> dict[str, Any]:
    steps = showcase_steps()
    det = sum(1 for step in steps[:2] if (step["plan"].route or {}).get("model") == "hq-offline")
    return {
        "tasks": 6,
        "deterministic": det,
        "routed": 2,
        "optimized": 1,
        "principle": "USE AI WHEN IT HELPS. DON'T USE AI WHEN IT DOESN'T.",
        "demo_data": False,
        "api_keys": False,
        "offline": True,
    }


def _scene_optimize(plan, expensive) -> list[str]:
    chunks = ["CURRENT ROUTE", f"{expensive.route.get('model')} ({expensive.route.get('provider')})  mode=quality"]
    chunks.extend(["→", "BETTER ROUTE", f"{plan.route.get('model')} ({plan.route.get('provider')})  mode=smart", ""])
    same = str(expensive.route.get("model")) == str(plan.route.get("model")) and str(expensive.route.get("provider")) == str(
        plan.route.get("provider")
    )
    if same:
        chunks.extend(
            [
                "No cheaper distinct model exists in this catalog for this task.",
                "This is a capability / mode comparison, not a fake price delta.",
                "",
            ]
        )
    from aihq.optimizer import format_optimize

    chunks.append(format_optimize(plan.optimize or {}))
    chunks.append("")
    chunks.append(format_why_not_premium(plan.as_dict()))
    chunks.append("")
    chunks.append(format_experiment(compare_modes(plan.user_text)))
    return chunks


def format_showcase(*, include_home: bool = True) -> str:
    from aihq.dashboard import dashboard_state
    from aihq.prompt_opt import context_efficiency, format_context_efficiency

    chunks = [_banner()]
    if include_home:
        chunks.extend(["", render_dashboard(dashboard_state()), ""])
    for step in showcase_steps():
        plan = step["plan"]
        chunks.append("─" * 64)
        chunks.append(step["title"])
        chunks.append(str(step["note"]))
        chunks.append("")
        if step["id"] == "calculator":
            chunks.append("What is 15% of 80?")
            chunks.append("")
            chunks.append("TOOL ROUTE")
            chunks.append("calculator")
            chunks.append("AI: NOT NEEDED")
            chunks.append("AI usage: NONE")
            cost = plan.cost or {}
            chunks.append(f"Cost: €{cost.get('estimated_eur') if cost.get('estimated_eur') is not None else '0.00'}")
            chunks.append(f"Basis: {cost.get('basis') or 'MEASURED'}")
            chunks.append("")
            chunks.append("AI HQ saved an AI call by not using AI.")
            chunks.append("")
            chunks.append(format_plan(plan))
            chunks.append("")
            chunks.append(format_why_ai(plan.as_dict()))
            chunks.append("")
            chunks.append(format_spend_comparison(plan.user_text))
        elif step["id"] == "git":
            chunks.append("git status")
            chunks.append("")
            chunks.append("TOOL ROUTE")
            chunks.append("git")
            chunks.append("AI: NOT NEEDED")
            chunks.append("AI usage: NONE")
            chunks.append("")
            chunks.append(format_plan(plan))
            chunks.append("")
            chunks.append(format_why_ai(plan.as_dict()))
        elif step["id"] == "coding":
            chunks.append("classify")
            chunks.append("skills")
            chunks.append("context")
            chunks.append("route")
            chunks.append("WHY")
            chunks.append("execute")
            chunks.append("verify")
            chunks.append("")
            chunks.append(format_plan(plan))
            chunks.append("")
            chunks.append(format_why_ai(plan.as_dict()))
            chunks.append("")
            chunks.append(format_why_this_model(plan.as_dict()))
            chunks.append("")
            chunks.append(format_route_why(plan.as_dict()))
            chunks.append("")
            chunks.append(format_context_efficiency(context_efficiency(plan.as_dict())))
            gate = plan.gate or {}
            chunks.append("")
            chunks.append("COMPLETION CONDITION:")
            chunks.append(f"{gate.get('required') or 'named check'} + review {gate.get('review_level') or '-'}")
        elif step["id"] == "hard":
            chunks.append(format_plan(plan))
            chunks.append("")
            chunks.append(format_why_ai(plan.as_dict()))
            chunks.append("")
            chunks.append(format_why_this_model(plan.as_dict()))
            chunks.append("")
            chunks.append(str(plan.escalation or "Escalate only if verification fails."))
        elif step["id"] == "optimize":
            expensive = step.get("expensive")
            if expensive:
                chunks.extend(_scene_optimize(plan, expensive))
        else:
            chunks.append("TOOL")
            chunks.append("  ↓")
            chunks.append("SKILL")
            chunks.append("  ↓")
            chunks.append("CONTEXT")
            chunks.append("  ↓")
            chunks.append("MODEL")
            chunks.append("  ↓")
            chunks.append("VERIFY")
            chunks.append("")
            chunks.append("AI HQ")
            chunks.append("")
            chunks.append("TOOL → SKILL → CONTEXT → MODEL → VERIFY")
    summary = showcase_summary()
    chunks.extend(
        [
            "",
            "─" * 64,
            f"{IDENTITY}",
            "",
            f"{summary['tasks']} scenes",
            f"{summary['deterministic']} deterministic",
            f"{summary['routed']} routed",
            f"{summary['optimized']} optimized",
            "",
            "OFFLINE DEMO",
            "NO API KEYS",
            "",
            "Principle:",
            "USE AI WHEN IT HELPS.",
            "DON'T USE AI WHEN IT DOESN'T.",
            "",
            "[S] save report   [M] markdown   [Q] quit",
            "python -m aihq showcase --markdown",
            "python -m aihq report --markdown",
            "python -m aihq demo need | prompt | audit",
        ]
    )
    return "\n".join(chunks)


def format_demo() -> str:
    from aihq.dashboard import dashboard_state
    from aihq.prompt_opt import context_efficiency, format_context_efficiency

    calc = plan_task("What is 15% of 80?", operating_mode=OperatingMode.SMART)
    git = plan_task("git status", operating_mode=OperatingMode.SMART)
    coding = plan_task("refactor this function", operating_mode=OperatingMode.SMART)
    hard = plan_task(
        "Find the root cause of this complex multi-file bug in the failing stack trace.",
        operating_mode=OperatingMode.SMART,
    )
    coding_prompt = "implement a small python helper that returns the current git branch"
    expensive = plan_task(coding_prompt, operating_mode=OperatingMode.QUALITY)
    cheap = plan_task(coding_prompt, operating_mode=OperatingMode.SMART)
    cost = calc.cost or {}
    lines = [
        f"{IDENTITY} DEMO",
        "Offline. Deterministic. No API keys. Fast enough to record.",
        "Plans below are real HQ plans.",
        "",
        render_dashboard(dashboard_state()),
        "",
        "─ 1. EASY TASK ─",
        "What is 15% of 80?",
        "",
        "TOOL ROUTE",
        "calculator",
        "AI: NOT NEEDED",
        "AI usage: NONE",
        f"Cost: €{cost.get('estimated_eur') if cost.get('estimated_eur') is not None else '0.00'}",
        f"Basis: {cost.get('basis') or 'MEASURED'}",
        "",
        "AI HQ saved an AI call by not using AI.",
        "",
        format_why_ai(calc.as_dict()),
        "",
        "─ 2. GIT TASK ─",
        "git status",
        "",
        "TOOL ROUTE",
        "git",
        "AI: NOT NEEDED",
        "",
        format_why_ai(git.as_dict()),
        "",
        "─ 3. NORMAL CODING ─",
        "classify → skills → context → route → WHY → execute → verify",
        "",
        format_plan(coding),
        "",
        format_why_ai(coding.as_dict()),
        "",
        format_why_this_model(coding.as_dict()),
        "",
        format_context_efficiency(context_efficiency(coding.as_dict())),
        "",
        "─ 4. HARD TASK ─",
        format_plan(hard),
        "",
        format_why_this_model(hard.as_dict()),
        "",
        str(hard.escalation or "Escalate only if verification fails."),
        "",
        "─ 5. OPTIMIZATION ─",
        *_scene_optimize(cheap, expensive),
        "",
        "─ 6. FINAL ─",
        "TOOL",
        "  ↓",
        "SKILL",
        "  ↓",
        "CONTEXT",
        "  ↓",
        "MODEL",
        "  ↓",
        "VERIFY",
        "",
        "AI HQ",
        "",
            "python -m aihq showcase        longer walkthrough",
            "python -m aihq demo need       Do I need AI?  [DEMO DATA]",
            "python -m aihq demo prompt     prompt optimizer  [DEMO DATA]",
            "python -m aihq demo audit      workflow audit  [DEMO DATA]",
            "python -m aihq demo project    synthetic repo (failing test)",
            "python -m aihq                 interactive command center",
    ]
    return "\n".join(str(item) for item in lines)
