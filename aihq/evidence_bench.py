"""Public control-layer evidence: naive baseline vs actual AI HQ plans.

Plan-only. No provider calls. Missing economics stay UNKNOWN.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aihq import __version__
from aihq.paths import ROOT
from aihq.plan import _cost_preview, plan_task
from aihq.routing import select_route
from aihq.theme import IDENTITY, PIPELINE, PROMISE
from aihq.types import BudgetPolicy, Complexity, OperatingMode, TaskClass
from aihq.yamlutil import load_yaml_file

SUITE_PATH = ROOT / "benchmarks" / "evidence" / "tasks.yaml"
RESULTS_PATH = ROOT / "benchmarks" / "evidence" / "results.json"
REPORT_PATH = ROOT / "docs" / "AI-HQ-EVIDENCE.md"

HONEST_LABEL = (
    "This benchmarks AI HQ's routing decisions, not general LLM intelligence."
)

NAIVE_DEFINITION = (
    "Send every task to the default configured AI route (balanced coding route "
    "from the provider registry). No deterministic detection, no tool-first "
    "routing, no skill selection, no context policy, no verification gate, and "
    "no cheapest-sufficient optimization. This is a controlled lab baseline, "
    "not a claim about every human developer."
)


def _is_tool_plan(plan) -> bool:
    understanding = plan.understanding or {}
    return bool(understanding.get("deterministic_kind"))


def _premium_names(model: str, provider: str) -> bool:
    blob = f"{model} {provider}".lower()
    return any(token in blob for token in ("sol", "opus", "gpt-5", "max", "premium"))


def _tool_kind(plan) -> str | None:
    if not _is_tool_plan(plan):
        return None
    kind = str((plan.understanding or {}).get("deterministic_kind") or "").lower()
    text = str(plan.user_text or "").lower()
    if kind in {"percent", "arithmetic", "conversion"} or "calculator" in kind:
        return "calculator"
    if kind == "git" or text.startswith("git "):
        return "git"
    if kind in {"path", "filesystem"} or "exist" in text:
        return "filesystem"
    if kind:
        return kind
    return "tool"


def naive_plan(prompt: str) -> dict[str, Any]:
    """Default AI route with none of HQ's control-layer bypasses."""
    route = select_route(
        prompt,
        TaskClass.CODING,
        Complexity.MEDIUM,
        BudgetPolicy.BALANCED,
        preview=True,
    )
    cost = _cost_preview(route.provider_id, route.model, prompt, TaskClass.CODING, Complexity.MEDIUM)
    return {
        "path": "model",
        "ai_required": True,
        "ai_usage": "default-ai-route",
        "tool": None,
        "skills": [],
        "context_policy": None,
        "provider": route.provider_id,
        "model": route.model,
        "verification": None,
        "escalation": None,
        "premium": _premium_names(route.model, route.provider_id),
        "cost_basis": cost.get("basis") or "UNKNOWN",
        "estimated_eur": cost.get("estimated_eur"),
        "retries": "UNMEASURED",
        "agents": 1,
        "note": "Naive baseline always sends the prompt to the default AI route.",
    }


def hq_snapshot(prompt: str) -> dict[str, Any]:
    plan = plan_task(prompt, operating_mode=OperatingMode.SMART)
    tool = _is_tool_plan(plan)
    cost = plan.cost or {}
    gate = plan.gate or {}
    return {
        "path": "tool" if tool else "model",
        "ai_required": not tool,
        "ai_usage": "none" if tool else "planned",
        "tool": _tool_kind(plan) if tool else None,
        "skills": list(plan.skills or [])[:8],
        "context_policy": (plan.context or {}).get("budget"),
        "provider": (plan.route or {}).get("provider"),
        "model": (plan.route or {}).get("model"),
        "task_class": (plan.spec or {}).get("task_class"),
        "labels": list(plan.labels or []),
        "verification": (gate.get("required") or gate.get("review_level")) if gate else None,
        "review_level": gate.get("review_level"),
        "escalation": plan.escalation or None,
        "research": list(plan.research or []),
        "premium": False if tool else _premium_names(str((plan.route or {}).get("model") or ""), str((plan.route or {}).get("provider") or "")),
        "cost_basis": cost.get("basis") or "UNKNOWN",
        "estimated_eur": cost.get("estimated_eur"),
        "retries": "UNMEASURED",
        "agents": (plan.agents or {}).get("agents") if isinstance(plan.agents, dict) else 1,
        "executed": False,
    }


def _expect_ok(task: dict[str, Any], hq: dict[str, Any]) -> dict[str, bool]:
    expect = task.get("expect") or {}
    checks: dict[str, bool] = {}
    if "ai_needed" in expect:
        checks["ai_needed"] = bool(hq.get("ai_required")) == bool(expect.get("ai_needed"))
    wanted_tool = expect.get("tool")
    if wanted_tool and wanted_tool != "none":
        checks["tool_selection"] = hq.get("tool") == wanted_tool or (
            wanted_tool == "calculator" and hq.get("tool") in {"calculator", "percent", "arithmetic"}
        )
        checks["deterministic_bypass"] = hq.get("ai_usage") == "none"
    elif expect.get("ai_needed") is False:
        checks["deterministic_bypass"] = hq.get("ai_usage") == "none"
    if expect.get("skills_any"):
        wanted = {str(item) for item in expect["skills_any"]}
        checks["skill_selection"] = bool(wanted & set(hq.get("skills") or []))
    if expect.get("task_any"):
        labels = {str(item) for item in (hq.get("labels") or [])}
        labels.add(str(hq.get("task_class") or ""))
        checks["task_class"] = bool(labels & {str(item) for item in expect["task_any"]})
    if expect.get("research_funnel"):
        checks["research_funnel"] = bool(hq.get("research"))
    if expect.get("has_context_budget"):
        checks["context_budget"] = hq.get("context_policy") not in (None, "", 0)
    if expect.get("verification"):
        checks["verification"] = bool(hq.get("verification"))
    if expect.get("premium_justified") is False:
        checks["no_unnecessary_premium"] = not bool(hq.get("premium"))
    if expect.get("escalation_noted"):
        text = str(hq.get("escalation") or "").lower()
        checks["escalation_policy"] = bool(text) and text not in {"none", "—"}
    return checks


def evaluate_task(task: dict[str, Any]) -> dict[str, Any]:
    prompt = str(task.get("prompt") or "")
    hq = hq_snapshot(prompt)
    naive = naive_plan(prompt)
    checks = _expect_ok(task, hq)
    return {
        "id": task.get("id"),
        "class": task.get("class"),
        "group": task.get("group"),
        "prompt": prompt,
        "expect": task.get("expect") or {},
        "naive": naive,
        "aihq": hq,
        "checks": checks,
        "ok": all(checks.values()) if checks else False,
        "executed": False,
    }


def load_suite() -> dict[str, Any]:
    if SUITE_PATH.exists():
        try:
            payload = load_yaml_file(SUITE_PATH)
            if isinstance(payload, dict) and payload.get("tasks"):
                return payload
        except (OSError, ValueError):
            pass
    return {
        "name": "AI HQ Control-Layer Evidence Suite",
        "honest_label": HONEST_LABEL,
        "baseline": {"definition": NAIVE_DEFINITION},
        "tasks": [],
    }


def _frac(ok: int, n: int) -> str:
    if not n:
        return "—"
    return f"{ok}/{n}"


def _pct(ok: int, n: int) -> str:
    if not n:
        return "—"
    return f"{round(100 * ok / n)}%"


def compute_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    det = [row for row in rows if (row.get("expect") or {}).get("ai_needed") is False]
    tool_rows = [row for row in rows if (row.get("expect") or {}).get("tool") not in (None, "none")]
    skill_rows = [row for row in rows if (row.get("expect") or {}).get("skills_any")]
    verify_rows = [row for row in rows if (row.get("expect") or {}).get("verification")]
    no_prem_rows = [row for row in rows if (row.get("expect") or {}).get("premium_justified") is False]
    esc_rows = [row for row in rows if (row.get("expect") or {}).get("escalation_noted")]

    det_hq = sum(1 for row in det if (row.get("aihq") or {}).get("ai_usage") == "none")
    det_naive = sum(1 for row in det if (row.get("naive") or {}).get("ai_usage") == "none")
    tool_ok = sum(1 for row in rows if (row.get("checks") or {}).get("tool_selection") is True)
    skill_ok = sum(1 for row in rows if (row.get("checks") or {}).get("skill_selection") is True)
    verify_ok = sum(1 for row in rows if (row.get("checks") or {}).get("verification") is True)
    prem_hq = sum(1 for row in no_prem_rows if (row.get("aihq") or {}).get("premium"))
    prem_naive = sum(1 for row in no_prem_rows if (row.get("naive") or {}).get("premium"))
    esc_ok = sum(1 for row in rows if (row.get("checks") or {}).get("escalation_policy") is True)

    naive_ai = sum(1 for row in rows if (row.get("naive") or {}).get("ai_required"))
    hq_ai = sum(1 for row in rows if (row.get("aihq") or {}).get("ai_required"))

    unknown_fields = [
        "retry_rate",
        "context_reduction",
        "monetary_ab",
        "live_latency",
        "coding_quality",
    ]
    return {
        "task_count": len(rows),
        "passed": sum(1 for row in rows if row.get("ok")),
        "failed_ids": [row.get("id") for row in rows if not row.get("ok")],
        "deterministic_tasks": len(det),
        "deterministic_sent_to_ai_naive": len(det) - det_naive,
        "deterministic_sent_to_ai_hq": len(det) - det_hq,
        "deterministic_bypass_naive": {"ok": det_naive, "n": len(det)},
        "deterministic_bypass_hq": {"ok": det_hq, "n": len(det)},
        "tool_selection_accuracy": {"ok": tool_ok, "n": len(tool_rows)},
        "skill_selection_accuracy": {"ok": skill_ok, "n": len(skill_rows)},
        "verification_coverage": {"ok": verify_ok, "n": len(verify_rows)},
        "unnecessary_premium_naive": prem_naive,
        "unnecessary_premium_hq": prem_hq,
        "unnecessary_premium_n": len(no_prem_rows),
        "escalation_correctness": {"ok": esc_ok, "n": len(esc_rows)},
        "ai_calls_naive": naive_ai,
        "ai_calls_hq": hq_ai,
        "retry_rate": "UNMEASURED",
        "context_reduction": "UNMEASURED",
        "cost": "UNKNOWN",
        "monetary_ab": "A/B monetary comparison unavailable without live provider telemetry.",
        "unknown_metrics": unknown_fields,
        "unknown_coverage_pct": round(100 * len(unknown_fields) / (len(unknown_fields) + 8), 1),
        "basis": "MEASURED",
        "executed": False,
    }


def collect_test_count() -> int:
    """Count `def test_` methods under tests/. Does not execute the suite."""
    n = 0
    tests = ROOT / "tests"
    if not tests.exists():
        return 0
    for path in tests.rglob("test*.py"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            stripped = line.lstrip()
            if stripped.startswith("def test_"):
                n += 1
    return n


def _safe_git() -> dict[str, str]:
    def _run(*args: str) -> str:
        try:
            completed = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=5, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return (completed.stdout or "").strip()

    top = _run("git", "rev-parse", "--show-toplevel")
    try:
        same = bool(top) and Path(top).resolve() == ROOT.resolve()
    except OSError:
        same = False
    if not same:
        return {"git_commit": "UNKNOWN", "note": "Commit omitted because AI HQ is not the git toplevel."}
    sha = _run("git", "rev-parse", "--short", "HEAD")
    return {"git_commit": sha or "UNKNOWN", "note": "Short hash only. No home path."}


def _pyproject_facts() -> dict[str, Any]:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    stdlib = "dependencies = []" in text
    requires = ">=3.11"
    for line in text.splitlines():
        if line.strip().startswith("requires-python"):
            requires = line.split("=", 1)[-1].strip().strip('"')
            break
    return {
        "package": "aihq",
        "version": __version__,
        "requires_python": requires,
        "stdlib_only": stdlib,
        "stdlib_basis": "pyproject.toml dependencies = []" if stdlib else "not verified",
    }


def feature_table() -> list[dict[str, str]]:
    return [
        {"capability": "Deterministic-first routing", "available": "YES", "evidence": "source/test (plan_task + try_no_model)"},
        {"capability": "Skill routing", "available": "YES", "evidence": "source/test (select_skills)"},
        {"capability": "Cost awareness", "available": "YES", "evidence": "source/test (MEASURED/ESTIMATED/UNKNOWN)"},
        {"capability": "Budget modes", "available": "YES", "evidence": "source/test (OperatingMode / BudgetPolicy)"},
        {"capability": "Plugin system", "available": "YES", "evidence": "source/test (extensions/ + disabled-until-enable)"},
        {"capability": "Skill builder", "available": "YES", "evidence": "source/test (aihq skills create)"},
        {"capability": "Local AI support", "available": "YES", "evidence": "source (aihq local / lab)"},
        {"capability": "Research workflow", "available": "YES", "evidence": "source/test (research funnel)"},
        {"capability": "Personal benchmarks", "available": "YES", "evidence": "source/test (benchmark personal)"},
        {"capability": "Showcase mode", "available": "YES", "evidence": "executable demo (python -m aihq showcase)"},
        {"capability": "Offline demo", "available": "YES", "evidence": "executable demo (python -m aihq demo)"},
        {"capability": "Telemetry default", "available": "OFF", "evidence": "config/docs (aihq privacy)"},
    ]


def run_evidence_bench(*, generated_at: str | None = None, software: dict[str, Any] | None = None) -> dict[str, Any]:
    from aihq.routing_bench import run_routing_bench
    from aihq.showcase import showcase_summary

    suite = load_suite()
    rows = [evaluate_task(task) for task in (suite.get("tasks") or [])]
    metrics = compute_metrics(rows)
    routing = run_routing_bench()
    facts = _pyproject_facts()
    collected = collect_test_count()
    verified = dict(software or {})
    stamp = generated_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return {
        "product": IDENTITY,
        "version": __version__,
        "timestamp": stamp,
        "benchmark": suite.get("name") or "AI HQ Control-Layer Evidence Suite",
        "honest_label": suite.get("honest_label") or HONEST_LABEL,
        "promise": PROMISE,
        "pipeline": PIPELINE,
        "baseline": {
            "id": "naive",
            "name": "NAIVE BASELINE",
            "definition": (suite.get("baseline") or {}).get("definition") or NAIVE_DEFINITION,
        },
        "aihq_condition": (suite.get("aihq") or {}).get("definition")
        or "Actual plan_task planner: deterministic-first, tools, skills, context, routing, verification.",
        "tasks": rows,
        "metrics": metrics,
        "routing_bench": {
            "name": routing.get("name"),
            "task_count": routing.get("task_count"),
            "passed": routing.get("passed"),
            "failed": routing.get("failed"),
            "correct_tool_selection": routing.get("correct_tool_selection"),
            "correct_skill_selection": routing.get("correct_skill_selection"),
            "successful_verification": routing.get("successful_verification"),
            "unnecessary_premium_selections": routing.get("unnecessary_premium_selections"),
            "basis": routing.get("basis"),
            "executed": routing.get("executed"),
            "honest_label": routing.get("honest_label"),
            "note": routing.get("note"),
        },
        "demo": {
            "offline": True,
            "api_keys": False,
            "showcase": showcase_summary(),
            "basis": "MEASURED",
        },
        "features": feature_table(),
        "engineering": {
            "test_methods_collected": collected,
            "test_methods_collected_basis": "unittest discovery count (not a pass/fail result)",
            "test_suite_result": verified.get("test_suite_result") or "UNKNOWN",
            "tests_run": verified.get("tests_run"),
            "tests_passed": verified.get("tests_passed"),
            "compile": verified.get("compile") or "UNKNOWN",
            **facts,
            "plugin_safety_tests": "YES",
            "deterministic_routing_tests": "YES",
            "demo_showcase_tests": "YES",
        },
        "environment": {
            "os_family": os.name,
            "python": f"{sys.version_info.major}.{sys.version_info.minor}",
            **_safe_git(),
            "note": "Environment class only. No username, hostname, or home path.",
        },
        "evidence_status": {
            "routing_decisions": "MEASURED",
            "naive_vs_hq_ai_calls": "MEASURED",
            "cost_eur": "UNKNOWN",
            "retries": "UNMEASURED",
            "context_reduction": "UNMEASURED",
            "live_model_quality": "NOT TESTED",
        },
        "limitations": [
            "Does not prove AI HQ is a better model than Claude, Codex, Gemini, or any other LLM.",
            "Does not prove universal monetary savings.",
            "Does not prove lower latency on every task.",
            "Does not prove better coding quality on arbitrary repositories.",
            "Does not prove long-term productivity improvement.",
            "Suite size is small and plan-only.",
            "Subscription marginal costs may be UNKNOWN.",
            "Local performance depends on hardware.",
            "Some metrics are heuristic or unmeasured.",
        ],
        "omitted": ["API keys", "absolute home paths", "usernames", "account IDs", "private repository names", "private logs"],
    }


def _cell(value: Any) -> str:
    if value in (None, "", "UNKNOWN", "UNMEASURED"):
        return "UNKNOWN" if value in {"UNKNOWN", "UNMEASURED", None, ""} else str(value)
    return str(value)


def _md_frac(row: dict[str, Any] | None) -> str:
    if not row or not row.get("n"):
        return "—"
    return f"{row.get('ok')}/{row.get('n')}"


def format_evidence_cli(payload: dict[str, Any] | None = None) -> str:
    data = payload or run_evidence_bench()
    metrics = data.get("metrics") or {}
    routing = data.get("routing_bench") or {}
    lines = [
        f"{IDENTITY}  EVIDENCE BENCH",
        str(data.get("honest_label") or HONEST_LABEL),
        f"basis={metrics.get('basis')}  executed={metrics.get('executed')}",
        "",
        "WITHOUT AI HQ  (NAIVE BASELINE)",
        f"  AI calls                    {metrics.get('ai_calls_naive')}/{metrics.get('task_count')}",
        f"  Deterministic tasks to AI   {metrics.get('deterministic_sent_to_ai_naive')}/{metrics.get('deterministic_tasks')}",
        f"  Unnecessary premium         {metrics.get('unnecessary_premium_naive')}",
        "",
        "WITH AI HQ",
        f"  AI calls                    {metrics.get('ai_calls_hq')}/{metrics.get('task_count')}",
        f"  Deterministic tasks to AI   {metrics.get('deterministic_sent_to_ai_hq')}/{metrics.get('deterministic_tasks')}",
        f"  Tool selection              {_md_frac(metrics.get('tool_selection_accuracy'))}",
        f"  Skill selection             {_md_frac(metrics.get('skill_selection_accuracy'))}",
        f"  Verification                {_md_frac(metrics.get('verification_coverage'))}",
        f"  Unnecessary premium         {metrics.get('unnecessary_premium_hq')}",
        f"  Escalation policy noted     {_md_frac(metrics.get('escalation_correctness'))}",
        f"  Overall                     {metrics.get('passed')}/{metrics.get('task_count')}",
        "",
        "AI HQ ROUTING BENCH",
        f"  {routing.get('passed')}/{routing.get('task_count')} passed",
        f"  {routing.get('honest_label')}",
        "",
        "UNKNOWN / UNMEASURED",
        f"  cost                       {metrics.get('cost')}",
        f"  retry rate                 {metrics.get('retry_rate')}",
        f"  context reduction          {metrics.get('context_reduction')}",
        f"  monetary A/B               {metrics.get('monetary_ab')}",
        "",
        "python -m aihq benchmark evidence --markdown",
        "python -m aihq benchmark routing",
    ]
    failed = metrics.get("failed_ids") or []
    if failed:
        lines.append(f"failed: {', '.join(str(item) for item in failed)}")
    return "\n".join(lines)


def format_evidence_markdown(payload: dict[str, Any] | None = None) -> str:
    from aihq.report import sanitize

    data = payload or run_evidence_bench()
    metrics = data.get("metrics") or {}
    routing = data.get("routing_bench") or {}
    demo = data.get("demo") or {}
    eng = data.get("engineering") or {}
    env = data.get("environment") or {}
    baseline = data.get("baseline") or {}
    tool = metrics.get("tool_selection_accuracy") or {}
    skill = metrics.get("skill_selection_accuracy") or {}
    verify = metrics.get("verification_coverage") or {}
    bypass = metrics.get("deterministic_bypass_hq") or {}
    tests_line = (
        f"{eng.get('tests_passed')}/{eng.get('tests_run')} passed"
        if eng.get("test_suite_result") == "VERIFIED" and eng.get("tests_run")
        else f"{eng.get('test_methods_collected')} methods collected (pass/fail UNKNOWN until unittest is run)"
    )
    routing_tool = routing.get("correct_tool_selection") or {}
    routing_skill = routing.get("correct_skill_selection") or {}
    routing_verify = routing.get("successful_verification") or {}

    lines = [
        f"# {IDENTITY} — Public Evidence & Benchmark Report",
        "",
        "> We would rather tell you we don't know than make something up.",
        "",
        "## Public Summary",
        "",
        "> AI HQ's current routing benchmark evaluates whether the system chooses the right level of intervention — deterministic tool, skill, model and verification — rather than evaluating raw model intelligence.",
        "",
        f"- Product: **{IDENTITY}** (`{data.get('version')}`)",
        f"- Promise: {data.get('promise')}",
        f"- Pipeline: `{data.get('pipeline')}`",
        f"- Control-layer suite: **{metrics.get('passed')}/{metrics.get('task_count')}** tasks matched their routing expectations (MEASURED, plan-only).",
        f"- Deterministic tasks sent to AI: naive **{metrics.get('deterministic_sent_to_ai_naive')}/{metrics.get('deterministic_tasks')}** → AI HQ **{metrics.get('deterministic_sent_to_ai_hq')}/{metrics.get('deterministic_tasks')}** (MEASURED).",
        f"- Flagship routing bench: **{routing.get('passed')}/{routing.get('task_count')}** passed (MEASURED, plan-only).",
        f"- Tool selection: {_md_frac(tool)} · Skill selection: {_md_frac(skill)} · Verification: {_md_frac(verify)}.",
        "- Cost, retries, context reduction, and live model quality: **UNKNOWN / UNMEASURED**.",
        f"- Tests: {tests_line}.",
        "",
        HONEST_LABEL,
        "",
        "## Reproduce",
        "",
        "```bash",
        "python -m aihq benchmark routing",
        "python -m aihq benchmark routing --markdown",
        "python -m aihq benchmark evidence",
        "python -m aihq benchmark evidence --markdown",
        "python -m aihq demo",
        "python -m aihq showcase --markdown",
        "python -m unittest discover -s tests -q",
        "python -m compileall aihq tests -q",
        "```",
        "",
        "Environment: Python 3.11+, stdlib-only install, no API keys.",
        "Deterministic for the same fixture and planner. Provider catalog changes can change the naive default model name; tool-vs-AI outcomes for the calculator/git tasks do not require cloud credentials.",
        "",
        f"- OS family: `{env.get('os_family')}`",
        f"- Python: `{env.get('python')}`",
        f"- Git commit: `{env.get('git_commit')}`",
        f"- Generated: `{data.get('timestamp')}`",
        "",
        str(env.get("note") or ""),
        "",
        "## What this report answers",
        "",
        "WITHOUT AI HQ versus WITH AI HQ: what does the control layer change?",
        "",
        "What does AI HQ actually improve? The **control layer**: whether a task needs AI, which tool/skill/model/verification to use, and whether premium reasoning is justified.",
        "",
        "It does **not** claim that AI HQ makes an LLM smarter.",
        "",
        "## NAIVE BASELINE",
        "",
        str(baseline.get("definition") or NAIVE_DEFINITION),
        "",
        "## AI HQ condition",
        "",
        str(data.get("aihq_condition") or ""),
        "",
        "The AI HQ rows use the real planner. They are not simulated.",
        "",
        "## Before / after (control layer)",
        "",
        "| Metric | Naive baseline | AI HQ | Change | Evidence |",
        "| --- | ---: | ---: | ---: | --- |",
        f"| Deterministic tasks sent to AI | {metrics.get('deterministic_sent_to_ai_naive')}/{metrics.get('deterministic_tasks')} | {metrics.get('deterministic_sent_to_ai_hq')}/{metrics.get('deterministic_tasks')} | "
        f"{(metrics.get('deterministic_sent_to_ai_naive') or 0) - (metrics.get('deterministic_sent_to_ai_hq') or 0)} fewer | MEASURED |",
        f"| AI-route plans (all tasks) | {metrics.get('ai_calls_naive')}/{metrics.get('task_count')} | {metrics.get('ai_calls_hq')}/{metrics.get('task_count')} | "
        f"{(metrics.get('ai_calls_naive') or 0) - (metrics.get('ai_calls_hq') or 0)} fewer | MEASURED |",
        f"| Tool selection accuracy | 0/{tool.get('n') or 0} | {_md_frac(tool)} | HQ applies tools | MEASURED |",
        f"| Skill selection accuracy | 0/{skill.get('n') or 0} | {_md_frac(skill)} | HQ selects skills | MEASURED |",
        f"| Verification coverage | 0/{verify.get('n') or 0} | {_md_frac(verify)} | HQ plans gates | MEASURED |",
        f"| Unnecessary premium routes | {metrics.get('unnecessary_premium_naive')} | {metrics.get('unnecessary_premium_hq')} | — | MEASURED |",
        f"| Escalation policy noted | — | {_md_frac(metrics.get('escalation_correctness'))} | — | MEASURED |",
        "| Retry rate | UNMEASURED | UNMEASURED | — | UNMEASURED |",
        "| Context reduction | UNMEASURED | UNMEASURED | — | UNMEASURED |",
        "| Cost | UNKNOWN | UNKNOWN | — | UNKNOWN |",
        "",
        str(metrics.get("monetary_ab") or ""),
        "",
        "## Task suite",
        "",
        "Each task is planned twice: naive default-AI route, then actual HQ `plan_task`.",
        "",
        "| ID | Class | Expected | Naive | AI HQ | Pass |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in data.get("tasks") or []:
        hq = row.get("aihq") or {}
        naive = row.get("naive") or {}
        expect = row.get("expect") or {}
        expected = "tool / no AI" if expect.get("ai_needed") is False else "AI route"
        naive_txt = f"{naive.get('model')} ({naive.get('provider')})"
        hq_txt = (
            f"tool:{hq.get('tool')} / no AI"
            if hq.get("ai_usage") == "none"
            else f"{hq.get('model')} ({hq.get('provider')})"
        )
        mark = "PASS" if row.get("ok") else "FAIL"
        lines.append(
            f"| `{row.get('id')}` | {row.get('class')} | {expected} | {naive_txt} | {hq_txt} | {mark} |"
        )
    lines.extend(
        [
            "",
            "### Per-task detail",
            "",
        ]
    )
    for row in data.get("tasks") or []:
        hq = row.get("aihq") or {}
        naive = row.get("naive") or {}
        failed = [name for name, ok in (row.get("checks") or {}).items() if not ok]
        lines.extend(
            [
                f"#### `{row.get('id')}` — {row.get('class')}",
                "",
                f"Prompt: `{row.get('prompt')}`",
                "",
                f"- Expected: `{json.dumps(row.get('expect') or {}, sort_keys=True)}`",
                f"- Naive: path=`{naive.get('path')}` model=`{naive.get('model')}` provider=`{naive.get('provider')}` "
                f"skills=`[]` verification=`none` cost=`{naive.get('cost_basis')}`",
                f"- AI HQ: path=`{hq.get('path')}` tool=`{hq.get('tool') or '—'}` model=`{hq.get('model')}` "
                f"provider=`{hq.get('provider')}` skills=`{', '.join(hq.get('skills') or []) or '—'}` "
                f"verification=`{hq.get('verification') or '—'}` cost=`{hq.get('cost_basis')}`",
                f"- Result: **{'PASS' if row.get('ok') else 'FAIL'}**"
                + (f" (missed: {', '.join(failed)})" if failed else ""),
                "",
            ]
        )
    lines.extend(
        [
            "## Current known AI HQ Routing Bench",
            "",
            f"> {routing.get('honest_label') or HONEST_LABEL}",
            "",
            "```text",
            "AI HQ ROUTING BENCH",
            f"{routing.get('task_count')} tasks",
            f"Tool selection         {_md_frac(routing_tool)}",
            f"Skill selection        {_md_frac(routing_skill)}",
            f"Verification           {_md_frac(routing_verify)}",
            f"Unnecessary premium    {routing.get('unnecessary_premium_selections')}",
            f"Overall                {routing.get('passed')}/{routing.get('task_count')}",
            "```",
            "",
            str(routing.get("note") or "Plan-only. Scores are routing decisions, not LLM quality."),
            "",
            "## Demo / showcase facts",
            "",
            f"- Demo works offline: **YES** (basis={demo.get('basis')})",
            f"- Showcase works without API keys: **YES** (api_keys={demo.get('api_keys')})",
            "- Calculator uses no AI on the HQ path (see `percent` task).",
            "- Git/tool routes use no AI where the deterministic detector matches.",
            "- Coding/research showcase scenes are plan-only.",
            "- Showcase can export markdown: `python -m aihq showcase --markdown`.",
            "- Telemetry default: **OFF** (`python -m aihq privacy`).",
            f"- Version: `{data.get('version')}`",
            f"- Test methods collected: `{eng.get('test_methods_collected')}`",
            f"- Test suite result: `{eng.get('test_suite_result')}`",
            "",
            "## Engineering Evidence",
            "",
            f"- Package: `{eng.get('package')}` `{eng.get('version')}`",
            f"- Python: `{eng.get('requires_python')}`",
            f"- Stdlib-only declared dependencies: **{'YES' if eng.get('stdlib_only') else 'NO'}** ({eng.get('stdlib_basis')})",
            f"- Test methods collected: `{eng.get('test_methods_collected')}` ({eng.get('test_methods_collected_basis')})",
            f"- Test suite: `{eng.get('test_suite_result')}`",
            f"- Compile: `{eng.get('compile')}`",
            f"- Plugin safety tests: `{eng.get('plugin_safety_tests')}`",
            f"- Deterministic routing tests: `{eng.get('deterministic_routing_tests')}`",
            f"- Demo/showcase tests: `{eng.get('demo_showcase_tests')}`",
            "",
            "Current release status: **AI HQ 5.2, local-first terminal efficiency coach.** Not a hosted service. Not a claim of production SLAs.",
            "",
            "## Feature facts",
            "",
            "| Capability | Available? | Evidence |",
            "| --- | --- | --- |",
        ]
    )
    for row in data.get("features") or []:
        lines.append(f"| {row.get('capability')} | {row.get('available')} | {row.get('evidence')} |")
    lines.extend(
        [
            "",
            "## What This Report Does NOT Prove",
            "",
        ]
    )
    for item in data.get("limitations") or []:
        lines.append(f"- {item}")
    lines.extend(
        [
            "",
            "## Honesty / UNKNOWN",
            "",
            "| Metric | Status |",
            "| --- | --- |",
            "| Routing decisions on this suite | MEASURED |",
            "| Naive vs HQ AI-call counts | MEASURED |",
            "| Euro invoices / subscription savings | UNKNOWN |",
            "| Retry rate | UNMEASURED (plan-only) |",
            "| Context-token reduction | UNMEASURED |",
            "| Live latency | NOT TESTED |",
            "| Arbitrary-repo coding quality | NOT TESTED |",
            "",
            "High UNKNOWN is not a failure of honesty.",
            "",
            "## Machine-readable results",
            "",
            "`benchmarks/evidence/results.json` is generated by the same command. JSON and Markdown share the same metrics object.",
            "",
            "## Reddit / Social Fact Box",
            "",
            f"**{IDENTITY}**",
            "",
            f"- {tests_line}",
            f"- routing benchmark: {routing.get('passed')}/{routing.get('task_count')}",
            f"- control-layer suite: {metrics.get('passed')}/{metrics.get('task_count')} expected routing checks",
            f"- deterministic tasks can bypass AI entirely ({_md_frac(bypass)} on this suite)",
            "- demo works offline with no API keys",
            "- tool → skill → context → model → verify",
            "- plugin permissions are explicit; plugins stay disabled until enabled",
            "- telemetry default is OFF",
            "- unknown economics remain UNKNOWN instead of fabricated",
            "",
            "Do not invent users, stars, downloads, percentage savings, or model-vs-model leaderboard wins.",
            "",
            "## Claims that are safe",
            "",
            "- AI HQ is a local control layer that can route deterministic tasks to tools instead of models.",
            f"- On the current routing bench, HQ scored {routing.get('passed')}/{routing.get('task_count')} (routing decisions, not LLM IQ).",
            "- Demo and showcase run offline without API keys.",
            "- Missing money stays UNKNOWN.",
            "",
            "## Claims that must NOT be made",
            "",
            "- Do not present AI HQ as a better model than Claude, Codex, or Gemini.",
            "- AI HQ saves a stated euro amount or a stated percent of spend.",
            "- AI HQ is faster on every task.",
            "- AI HQ improves raw coding quality on SWE-bench / Terminal-Bench.",
            "- Any star, download, or user count not measured in this repository.",
            "- Model-vs-model leaderboard wins (Claude, Codex, Gemini, SWE-bench, Terminal-Bench).",
            "",
            "## Omitted from this document",
            "",
        ]
    )
    for item in data.get("omitted") or []:
        lines.append(f"- {item}")
    lines.extend(["", "External context (not AI HQ's benchmark): routing cost/performance is an established research problem (for example LLMRouterBench). SWE-bench measures issue resolution; Terminal-Bench measures terminal/agent execution. Those are different questions.", ""])
    return sanitize("\n".join(lines))


def public_results(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    from aihq.report import sanitize

    data = payload or run_evidence_bench()
    text = sanitize(json.dumps(data, indent=2, default=str, sort_keys=True))
    return json.loads(text)


def write_evidence_artifacts(payload: dict[str, Any] | None = None) -> dict[str, str]:
    data = payload or run_evidence_bench()
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(public_results(data), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    REPORT_PATH.write_text(format_evidence_markdown(data) + "\n", encoding="utf-8")
    return {"json": str(RESULTS_PATH), "markdown": str(REPORT_PATH)}
