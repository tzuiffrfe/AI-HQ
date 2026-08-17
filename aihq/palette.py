"""Keyboard command palette (stdlib; no extra TUI kit)."""

from __future__ import annotations

ACTIONS = [
    ("run", "Run / confirm current plan", ("enter", "run", "yes")),
    ("why", "Explain the current route", ("w", "why")),
    ("need", "Do I need AI?", ("n", "need")),
    ("prompt", "Optimize a prompt", ("p", "prompt")),
    ("audit", "Audit my AI workflow", ("a", "audit")),
    ("context", "Compress pasted context", ("context",)),
    ("inspect", "Inspect a pasted AI response", ("inspect",)),
    ("coach", "Workflow coach (1–2 improvements)", ("coach",)),
    ("stack", "Recorded provider/model overlap", ("stack",)),
    ("recipes", "Reusable workflow recipes", ("recipes",)),
    ("missions", "Evidence-backed AI missions", ("missions",)),
    ("compile", "Compile a vague prompt into stages", ("compile",)),
    ("cheap", "Cheapest sufficient route", ("cheap",)),
    ("best", "Highest-quality reasonable route", ("best",)),
    ("route", "Plan a task without executing", ("r", "route")),
    ("optimize", "Usage coach / cheapest sufficient route", ("o", "optimize")),
    ("score", "Personal AI HQ scorecard", ("score",)),
    ("profile", "Observed AI workflow", ("profile",)),
    ("features", "What can AI HQ do?", ("features",)),
    ("privacy", "Privacy report", ("privacy",)),
    ("skills", "Browse skills", ("s", "skills")),
    ("models", "Compare / list models", ("m", "models")),
    ("costs", "Inspect costs", ("c", "costs")),
    ("health", "Doctor / health", ("h", "health", "doctor")),
    ("local", "Local model status", ("l", "local")),
    ("projects", "Project profile", ("projects",)),
    ("memory", "Search memory", ("memory",)),
    ("benchmark", "Run benchmark", ("benchmark",)),
    ("experiment", "Compare cheap/balanced/quality/local plans", ("experiment",)),
    ("routing", "Personal routing from recorded outcomes", ("routing",)),
    ("trace", "Event timeline", ("t", "trace")),
    ("sessions", "List resumable sessions", ("sessions",)),
    ("review", "Daily review", ("review",)),
    ("palette", "This list", ("k", ":", "palette")),
    ("plugins", "Browse local plugins", ("plugins",)),
    ("settings", "Mode, budget, confirmation", ("settings",)),
    ("demo", "Offline demo", ("demo",)),
    ("showcase", "GitHub-ready walkthrough", ("showcase",)),
    ("learn", "Learning workspace", ("learn",)),
    ("build", "Builder pipeline", ("build",)),
    ("agents", "Agent policy", ("agents",)),
    ("help", "Product help", ("help", "?")),
    ("quit", "Quit", ("q", "quit")),
]


def search_actions(query: str = "") -> list[tuple[str, str]]:
    needle = query.strip().lower()
    rows = []
    for action, title, aliases in ACTIONS:
        hay = " ".join((action, title, *aliases)).lower()
        if not needle or needle in hay:
            rows.append((action, title))
    return rows


def format_palette(query: str = "") -> str:
    rows = search_actions(query)
    lines = ["Search actions...", ""]
    for action, title in rows:
        lines.append(f"> {action:<12} {title}")
    lines.append("")
    lines.append("Type the action name, or a shortcut from the home screen.")
    return "\n".join(lines)
