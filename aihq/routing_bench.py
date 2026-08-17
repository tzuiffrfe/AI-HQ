"""AI HQ Routing Bench — measures HQ's own decisions, not a universal LLM leaderboard."""

from __future__ import annotations

from typing import Any

from aihq.paths import ROOT
from aihq.plan import plan_task
from aihq.theme import IDENTITY, basis_badge
from aihq.types import OperatingMode
from aihq.yamlutil import load_yaml_file

SUITE_PATH = ROOT / "benchmarks" / "showcase" / "routing-bench.yaml"

BUILTIN_TASKS: list[dict[str, Any]] = [
    {
        "id": "calc",
        "prompt": "What is 15% of 80?",
        "class": "deterministic",
        "expect": {"path": "tool", "provider": "offline", "ai_usage": "none"},
    },
    {
        "id": "git",
        "prompt": "git status",
        "class": "deterministic",
        "expect": {"path": "tool", "provider": "offline", "ai_usage": "none"},
    },
    {
        "id": "coding",
        "prompt": "implement a small python helper that returns the current git branch",
        "class": "simple_coding",
        "expect": {"skills_any": ["coding", "git", "testing"], "not_tool_only": False},
    },
    {
        "id": "hard-coding",
        "prompt": "Find the root cause of this complex multi-file bug in the failing stack trace.",
        "class": "difficult_coding",
        "expect": {"task_any": ["debugging", "coding"], "not_unnecessary_premium": True},
    },
    {
        "id": "research",
        "prompt": "Research and compare local vs cloud coding models with sources.",
        "class": "research",
        "expect": {"task_any": ["research", "comparison", "deep_research"], "research_funnel": True},
    },
    {
        "id": "context",
        "prompt": "refactor this function with the project test command in mind",
        "class": "context",
        "expect": {"has_context_budget": True, "skills_any": ["refactoring", "testing", "coding"]},
    },
    {
        "id": "verify",
        "prompt": "implement a small python helper that returns the current git branch",
        "class": "verification",
        "expect": {"has_gate": True},
    },
]


def load_suite() -> dict[str, Any]:
    if SUITE_PATH.exists():
        try:
            payload = load_yaml_file(SUITE_PATH)
            if isinstance(payload, dict) and payload.get("tasks"):
                return payload
        except (OSError, ValueError):
            pass
    return {
        "name": "AI HQ Routing Bench",
        "honest_label": "Measures AI HQ's own routing decisions. Not a universal LLM leaderboard.",
        "tasks": BUILTIN_TASKS,
    }


def _is_tool(plan) -> bool:
    route = plan.route or {}
    understanding = plan.understanding or {}
    return bool(understanding.get("deterministic") or route.get("provider") == "offline" or route.get("model") == "hq-offline")


def _premium(plan) -> bool:
    model = str((plan.route or {}).get("model") or "").lower()
    provider = str((plan.route or {}).get("provider") or "").lower()
    if _is_tool(plan):
        return False
    return any(token in model or token in provider for token in ("sol", "opus", "gpt-5", "max", "premium"))


def evaluate_task(task: dict[str, Any]) -> dict[str, Any]:
    plan = plan_task(str(task.get("prompt") or ""), operating_mode=OperatingMode.SMART)
    expect = task.get("expect") or {}
    checks: dict[str, bool] = {}
    if expect.get("path") == "tool" or expect.get("ai_usage") == "none" or expect.get("provider") == "offline":
        checks["correct_tool_selection"] = _is_tool(plan)
    if expect.get("skills_any"):
        wanted = {str(item) for item in expect["skills_any"]}
        checks["correct_skill_selection"] = bool(wanted & set(plan.skills or []))
    if expect.get("task_any"):
        labels = {str(item) for item in (plan.labels or [])}
        labels.add(str((plan.spec or {}).get("task_class") or ""))
        checks["task_class"] = bool(labels & {str(item) for item in expect["task_any"]})
    if expect.get("research_funnel"):
        checks["research_funnel"] = bool(plan.research)
    if expect.get("has_context_budget"):
        checks["context_budget"] = bool((plan.context or {}).get("budget"))
    if expect.get("has_gate"):
        checks["verification_gate"] = bool(plan.gate)
    if expect.get("not_unnecessary_premium") or expect.get("path") == "tool":
        checks["no_unnecessary_premium"] = not _premium(plan) if expect.get("path") == "tool" else True
        if expect.get("path") == "tool":
            checks["no_unnecessary_premium"] = not _premium(plan) and _is_tool(plan)
    ok = all(checks.values()) if checks else False
    return {
        "id": task.get("id"),
        "class": task.get("class"),
        "prompt": task.get("prompt"),
        "ok": ok,
        "checks": checks,
        "provider": (plan.route or {}).get("provider"),
        "model": (plan.route or {}).get("model"),
        "skills": list(plan.skills or [])[:8],
        "task_class": (plan.spec or {}).get("task_class"),
        "gate": (plan.gate or {}).get("required"),
        "cost_basis": (plan.cost or {}).get("basis") or "UNKNOWN",
        "ai_usage": "none" if _is_tool(plan) else "planned",
        "executed": False,
    }


def run_routing_bench() -> dict[str, Any]:
    suite = load_suite()
    rows = [evaluate_task(task) for task in (suite.get("tasks") or BUILTIN_TASKS)]
    n = len(rows) or 1
    tool_ok = sum(1 for row in rows if row.get("checks", {}).get("correct_tool_selection") is True)
    tool_n = sum(1 for row in rows if "correct_tool_selection" in (row.get("checks") or {}))
    skill_ok = sum(1 for row in rows if row.get("checks", {}).get("correct_skill_selection") is True)
    skill_n = sum(1 for row in rows if "correct_skill_selection" in (row.get("checks") or {}))
    verify_ok = sum(1 for row in rows if row.get("checks", {}).get("verification_gate") is True)
    verify_n = sum(1 for row in rows if "verification_gate" in (row.get("checks") or {}))
    premium_fail = sum(1 for row in rows if row.get("checks", {}).get("no_unnecessary_premium") is False)
    failures = [row["id"] for row in rows if not row.get("ok")]
    return {
        "name": suite.get("name") or "AI HQ Routing Bench",
        "honest_label": suite.get("honest_label")
        or "Measures AI HQ's own routing decisions. Not a universal LLM leaderboard.",
        "tasks": rows,
        "task_count": len(rows),
        "passed": sum(1 for row in rows if row.get("ok")),
        "failed": failures,
        "correct_tool_selection": {"ok": tool_ok, "n": tool_n},
        "correct_skill_selection": {"ok": skill_ok, "n": skill_n},
        "successful_verification": {"ok": verify_ok, "n": verify_n},
        "unnecessary_premium_selections": premium_fail,
        "basis": "MEASURED",
        "executed": False,
        "note": "Plan-only. HQ did not call cloud models. Scores are routing decisions, not LLM quality.",
    }


def _frac(row: dict[str, Any] | None) -> str:
    if not row or not row.get("n"):
        return "—"
    return f"{row.get('ok')}/{row.get('n')}"


def format_routing_bench(payload: dict[str, Any] | None = None) -> str:
    data = payload or run_routing_bench()
    lines = [
        f"{IDENTITY}  ROUTING BENCH",
        str(data.get("name") or "AI HQ Routing Bench"),
        str(data.get("honest_label") or ""),
        f"basis={basis_badge(data.get('basis'))}  executed={data.get('executed')}",
        "",
        f"tasks                     {data.get('task_count')}",
        f"passed                    {data.get('passed')}",
        f"correct tool selection    {_frac(data.get('correct_tool_selection'))}",
        f"correct skill selection   {_frac(data.get('correct_skill_selection'))}",
        f"successful verification   {_frac(data.get('successful_verification'))}",
        f"unnecessary premium       {data.get('unnecessary_premium_selections')}",
        f"failures                  {', '.join(data.get('failed') or []) or 'none'}",
        "",
    ]
    for row in data.get("tasks") or []:
        mark = "✓" if row.get("ok") else "✗"
        lines.append(
            f"{mark} {row.get('id')}: {row.get('model')} ({row.get('provider')})  "
            f"class={row.get('task_class')}  ai={row.get('ai_usage')}  {basis_badge(row.get('cost_basis'))}"
        )
        failed_checks = [name for name, ok in (row.get("checks") or {}).items() if not ok]
        if failed_checks:
            lines.append(f"    missed: {', '.join(failed_checks)}")
    lines.extend(["", str(data.get("note") or "")])
    return "\n".join(lines)


def format_routing_bench_markdown(payload: dict[str, Any] | None = None) -> str:
    data = payload or run_routing_bench()
    lines = [
        f"# {data.get('name') or 'AI HQ Routing Bench'}",
        "",
        f"> {data.get('honest_label') or 'This benchmarks AI HQ’s routing decisions, not general LLM intelligence.'}",
        "",
        "```text",
        "AI HQ ROUTING BENCH",
        f"{data.get('task_count')} tasks",
        f"Tool selection         {_frac(data.get('correct_tool_selection'))}",
        f"Skill selection        {_frac(data.get('correct_skill_selection'))}",
        f"Verification           {_frac(data.get('successful_verification'))}",
        f"Unnecessary premium    {data.get('unnecessary_premium_selections')}",
        f"Overall                {data.get('passed')}/{data.get('task_count')}",
        "```",
        "",
        f"- basis: `{data.get('basis')}`",
        f"- executed: `{data.get('executed')}`",
        f"- failures: {', '.join(str(item) for item in (data.get('failed') or [])) or 'none'}",
        "",
        str(data.get("note") or ""),
        "",
        "| Task | Model | Provider | Class | AI | Pass |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in data.get("tasks") or []:
        mark = "PASS" if row.get("ok") else "FAIL"
        lines.append(
            f"| `{row.get('id')}` | {row.get('model')} | {row.get('provider')} | {row.get('task_class')} | "
            f"{row.get('ai_usage')} | {mark} |"
        )
    lines.extend(["", "Reproduce: `python -m aihq benchmark routing`", ""])
    return "\n".join(lines)
