"""Product surfaces: help, settings, onboarding, errors, workspace, status."""

from __future__ import annotations

import json
from typing import Any

from aihq.paths import DATA
from aihq.theme import IDENTITY, PIPELINE, PROMISE, TAGLINE, basis_badge

ONBOARD_PATH = DATA / "onboarded.json"
SETTINGS_PATH = DATA / "settings.json"

DEFAULT_SETTINGS = {
    "local_first": True,
    "telemetry": False,
    "premium_escalation": "cautious",
    "max_parallel_agents": 1,
    "confirmation": "smart",
}


HELP_TOPICS: dict[str, str] = {
    "what": f"""WHAT IS AI HQ?

{PROMISE}

HQ is a local control layer, not a chatbot wrapper. You give it a task.
It classifies the work, checks for a deterministic tool, selects skills,
builds a bounded context plan, picks a sufficient route, and waits for
you to confirm before any billed call.

Pipeline: {PIPELINE}
""",
    "routing": """HOW DOES ROUTING WORK?

1. Classify the task (multiple labels when they apply)
2. Try a deterministic/local tool first
3. Select skills that constrain the prompt
4. Build a context budget
5. Choose the cheapest sufficient model for the quality floor
6. Preview usage with MEASURED / ESTIMATED / UNKNOWN
7. Confirm, then execute
8. Verify, explain WHY, record the outcome

Premium models are an escalation, not a default.
""",
    "skill": """WHAT IS A SKILL?

A skill is YAML under config/skills/. It is not a plugin that hijacks
the process. It names when to use it, which tools it needs, a prompt
policy, verification, fallback, and a cost strategy.

python -m aihq skills
python -m aihq skills create --name my-skill --goal "..." --trigger coding
""",
    "cost": """HOW IS COST CALCULATED?

MEASURED   — local/cache/deterministic (EUR 0 for software) or a provider-supplied cost
ESTIMATED  — catalog rates × estimated tokens; not an invoice
UNKNOWN    — subscription/quota engines where marginal EUR cannot be derived
HEURISTIC  — quality or savings guesses, never presented as measured money

HQ will not invent invoices. Subscription usage is usage pressure, not euros.
""",
    "unknown": """WHAT DOES UNKNOWN MEAN?

The adapter cannot derive a euro amount. Typical cases: ChatGPT/Codex
subscription, many Claude plans, missing catalog prices.

Usage is still logged. UNKNOWN is more honest than a fake €0.00 or a
made-up invoice.
""",
    "provider": """HOW DO I ADD A PROVIDER?

1. Implement aihq.plugins.ProviderPlugin (AIProvider)
2. Register it in providers/provider-registry.json
3. Put credentials in .env, never in YAML
4. python -m aihq connect --provider <name>   (helpers exist for some adapters)
5. python -m aihq providers     (local snapshot)
   python -m aihq health --live (explicit probe)

See docs/EXTENDING.md.
""",
    "plugin": """HOW DO I ADD A PLUGIN?

Plugins live under extensions/ with a plugin.yaml manifest. HQ lists them
without importing Python. Enable one explicitly:

python -m aihq plugins
python -m aihq plugins enable git

Capabilities (filesystem, network, shell, credentials) are declared in
the manifest and shown before enable. HQ does not silently import random
files on startup.
""",
    "skill-create": """HOW DO I CREATE A SKILL?

python -m aihq skills create --name review-diffs --goal "Review the changed path" --trigger coding --cost cheap

Or type `skills create` in the TUI. HQ writes YAML under config/skills/
and merges it with the catalog. No code change required.
""",
    "audit": """HOW DO I AUDIT MY WORKFLOW?

python -m aihq audit
python -m aihq demo audit
python -m aihq optimize --all
python -m aihq score
python -m aihq benchmark personal
python -m aihq benchmark personal --after

Recommendations cite recorded evidence. Missing measurements stay UNKNOWN.
""",
    "prompt": """HOW DO I OPTIMIZE A PROMPT?

python -m aihq prompt "your prompt"
python -m aihq demo prompt

HQ analyzes ambiguity, repetition, and missing constraints, then produces
improved / concise / coding-agent / reasoning versions. Character counts are
MEASURED. Token savings stay UNKNOWN unless a tokenizer ran.
""",
    "need": """DO I NEED AI?

python -m aihq need "What is 15% of 80?"
python -m aihq demo need

HQ tries a deterministic tool first. If a calculator, git, or transform path
exists, the answer is no. Cloud is a last resort.
""",
    "privacy": """PRIVACY

Telemetry is OFF by default. There is no phone-home channel.
python -m aihq privacy
""",
}


def load_product_settings() -> dict[str, Any]:
    payload = dict(DEFAULT_SETTINGS)
    if SETTINGS_PATH.exists():
        try:
            extra = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(extra, dict):
                payload.update(extra)
        except (OSError, json.JSONDecodeError):
            pass
    return payload


def save_product_settings(updates: dict[str, Any]) -> dict[str, Any]:
    payload = load_product_settings()
    payload.update(updates)
    DATA.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def onboarded() -> bool:
    return ONBOARD_PATH.exists()


def mark_onboarded() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    ONBOARD_PATH.write_text(json.dumps({"ok": True, "version": "5.2"}), encoding="utf-8")


def format_onboarding() -> str:
    return f"""WELCOME TO {IDENTITY}

{PROMISE}

HQ manages your AI workflow on this machine. Cloud accounts are optional.

TRY THIS
[1] Do I need AI?              (instant, offline — see how HQ saves AI calls)
[2] Optimize a prompt
[3] Audit my workflow

1. detect local capabilities
2. inspect providers (no live probes)
3. set a budget when you want a ceiling
4. keep mode AUTO unless you have a reason
5. create a project profile when you enter a repo

[Enter] continue to the command center
[L]     local hardware wizard
[?]     help
[Q]     quit

Telemetry stays off. Nothing billed until you confirm a plan.
"""


def format_help(topic: str | None = None) -> str:
    if not topic:
        lines = [
            f"{IDENTITY}  —  {TAGLINE}",
            PROMISE,
            "",
            "HELP",
            "  what          What is AI HQ?",
            "  routing       How does routing work?",
            "  skill         What is a skill?",
            "  cost          How is cost calculated?",
            "  unknown       What does UNKNOWN mean?",
            "  provider      How do I add a provider?",
            "  plugin        How do I add a plugin?",
            "  skill-create  How do I create a skill?",
            "  audit         How do I audit my workflow?",
            "  prompt        How do I optimize a prompt?",
            "  need          Do I need AI?",
            "  privacy       What does HQ store and send?",
            "",
            "python -m aihq help routing",
            "In the TUI:  ?  or  help <topic>",
        ]
        return "\n".join(lines)
    key = topic.strip().lower().replace(" ", "-")
    aliases = {
        "hq": "what",
        "ai-hq": "what",
        "skills": "skill",
        "costs": "cost",
        "economy": "cost",
        "providers": "provider",
        "plugins": "plugin",
        "create": "skill-create",
        "skills-create": "skill-create",
        "workflow": "audit",
        "private": "privacy",
        "need-ai": "need",
        "prompts": "prompt",
    }
    key = aliases.get(key, key)
    if key not in HELP_TOPICS:
        return format_help() + f"\n\nUnknown topic {topic!r}. Pick one of: " + ", ".join(HELP_TOPICS)
    return HELP_TOPICS[key].strip()


def format_error(*, title: str, message: str, fix: str, detail: str | None = None, sent: bool = False) -> str:
    lines = [
        title.upper(),
        "",
        message,
        "",
        f"Fix: {fix}",
    ]
    if not sent:
        lines.append("No request was sent.")
    if detail:
        lines.extend(["", "Technical detail:", detail])
    return "\n".join(lines)


def format_settings() -> str:
    from aihq.budgetctl import spend_windows
    from aihq.control_level import load_control
    from aihq.dashboard import budget_label
    from aihq.economy import load_mode, policy
    from aihq.optimizer import agent_count_policy
    from aihq.types import Complexity, TaskClass

    mode = load_mode()
    control = load_control()
    settings = load_product_settings()
    limits = (policy().get("budgets") or {}) if callable(policy) else {}
    monthly = limits.get("monthly_eur")
    spend = spend_windows()
    agents = agent_count_policy(TaskClass.CODING, Complexity.MEDIUM, "settings")
    budget_txt = "uncapped" if monthly in (None, "", 0) else f"€{monthly} / month"
    lines = [
        "SETTINGS",
        "",
        f"MODE                 {budget_label(mode.value)}",
        f"BUDGET               {budget_txt}",
        f"MEASURED THIS MONTH  €{float(spend.get('month') or 0):.2f}",
        f"LOCAL FIRST          {'ON' if settings.get('local_first') else 'OFF'}",
        f"CONFIRMATION         {control.value.upper()}",
        f"TELEMETRY            {'ON' if settings.get('telemetry') else 'OFF'}",
        f"PREMIUM ESCALATION   {str(settings.get('premium_escalation') or 'cautious').upper()}",
        f"MAX PARALLEL AGENTS  {settings.get('max_parallel_agents') or agents.get('agents') or 1}",
        "",
        "python -m aihq mode auto|save|balanced|quality|local",
        "python -m aihq control smart|manual|auto|strict",
        "Telemetry is local model-health signals in data/, not a phone-home channel.",
    ]
    return "\n".join(lines)


def format_status_bar(state: dict[str, Any] | None = None, *, awaiting: str | None = None) -> str:
    state = state or {}
    mode = state.get("budget_mode") or "AUTO"
    today = state.get("today") or {}
    used = today.get("measured_eur")
    if used is None:
        used = (state.get("spend") or {}).get("day")
    try:
        budget = f"€{float(used or 0):.2f} measured today"
    except (TypeError, ValueError):
        budget = "budget unknown"
    local = state.get("local") or {}
    health_ok = state.get("health_ok")
    health_total = state.get("health_total") or 0
    task = "confirm" if awaiting == "confirm" else ("ask" if awaiting in {"ask", "route"} else "idle")
    return (
        f"{mode} · {budget} · local {local.get('ready', 0)}/{local.get('total', 0)} "
        f"· providers {health_ok}/{health_total} · task {task}"
    )


def format_workspace(plan: dict[str, Any], *, stage: str = "ready") -> str:
    spec = plan.get("spec") or {}
    route = plan.get("route") or {}
    cost = plan.get("cost") or {}
    skills = plan.get("skills") or []
    stages = ["PLAN", "CONTEXT", "IMPLEMENT", "TEST", "REVIEW"]
    current = {
        "ready": "PLAN",
        "context": "CONTEXT",
        "execute": "IMPLEMENT",
        "test": "TEST",
        "review": "REVIEW",
        "done": "REVIEW",
    }.get(stage, "PLAN")
    lines = [
        f"TASK  {plan.get('user_text') or spec.get('task_class') or 'task'}",
        "",
    ]
    for name in stages:
        if name == current and stage not in {"done", "ready"}:
            mark = "▶"
        elif stages.index(name) < stages.index(current) or stage == "done":
            mark = "✓"
        else:
            mark = "·"
        lines.append(f"{mark}  {name}")
    lines.extend(
        [
            "",
            f"MODEL     {route.get('model') or '-'}",
            f"SKILLS    {', '.join(skills[:4]) or '-'}",
            f"BUDGET    {basis_badge(cost.get('basis'))}"
            + (f"  €{cost.get('estimated_eur')}" if cost.get("estimated_eur") is not None else ""),
            "",
            "[W] why   [T] trace   [X] stop",
        ]
    )
    return "\n".join(lines)


def format_learn(topic: str = "") -> str:
    title = topic.strip() or "(type a topic, or plan a task that starts with 'teach me')"
    return "\n".join(
        [
            "LEARN",
            f"Topic: {title}",
            "",
            "01  Explain",
            "02  Example",
            "03  Challenge",
            "04  You build",
            "05  Review",
            "06  Next concept",
            "",
            "HQ uses the teacher / practice / socratic-tutor skills.",
            "Type: teach me " + (topic.strip() or "<topic>"),
        ]
    )


def format_builder() -> str:
    return "\n".join(
        [
            "BUILD",
            "idea",
            "↓ feasibility",
            "↓ architecture",
            "↓ plan",
            "↓ implement",
            "↓ test",
            "↓ review",
            "↓ ship",
            "",
            "Type a concrete artifact. HQ chains builder-pipeline skills",
            "and stops when the asked slice is done.",
            "Example: build a CLI that prints git status",
        ]
    )


def format_research(query: str = "") -> str:
    from aihq.research import lookup_research_cache, maybe_research
    from aihq.types import TaskClass

    q = query.strip()
    lines = ["RESEARCH"]
    if not q:
        lines.extend(
            [
                "Query: (type: research <question>)",
                "",
                "Stages: search → extract → compare → synthesis → citation audit",
                "Cache is local. Live retrieval is not claimed.",
                "python -m aihq route \"Research … with sources.\"",
            ]
        )
        return "\n".join(lines)
    prior = lookup_research_cache(q)
    maybe_research(TaskClass.RESEARCH, 1, q, for_prompt=True)
    prior = lookup_research_cache(q) or prior
    lines.append(f"Query: {q}")
    lines.append("")
    if prior:
        lines.append(f"Cache date     {prior.get('date') or 'unknown'}")
        lines.append(f"Confidence     {prior.get('confidence')}")
        lines.append(f"State          cached / {prior.get('state') or 'unknown'}")
        note = str(prior.get("note") or "")[:240]
        if note:
            lines.append(note)
    else:
        lines.append("Sources        0  (no live retrieval in this build)")
        lines.append("High quality   unmeasured")
        lines.append("Conflicts      unknown")
    lines.extend(
        [
            "",
            "Stage",
            "search     ·  not executed (plan a research task to route)",
            "extract    ·",
            "compare    ·",
            "synthesis  pending",
            "",
            "HQ will not invent citations. RESEARCH_UNAVAILABLE stays visible.",
        ]
    )
    return "\n".join(lines)


def format_agents(plan: dict[str, Any] | None = None) -> str:
    agents = (plan or {}).get("agents") or {}
    count = agents.get("agents") or 1
    return "\n".join(
        [
            "AGENTS",
            f"Default: {count}  ({agents.get('reason') or 'one agent unless independent workstreams exist'})",
            "",
            "Roles (used only when a graph needs them):",
            "  planner · implementer · tester · reviewer · researcher · debugger",
            "",
            "Runaway protection stops repeated tool calls, identical retries,",
            "budget danger, and finished work. Destructive actions stay behind",
            "confirmation. HQ never auto-commits.",
        ]
    )
