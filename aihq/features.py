"""What AI HQ can do — short explanations and example commands."""

from __future__ import annotations

from aihq.theme import IDENTITY, PIPELINE, PROMISE

FEATURES: dict[str, dict[str, str]] = {
    "COACH": {
        "blurb": "Need-AI check, prompt optimizer, workflow audit — useful even when you are not executing a task.",
        "example": "python -m aihq demo need",
    },
    "ROUTING": {
        "blurb": "Classify the task, try a deterministic tool first, then pick the cheapest sufficient model.",
        "example": 'python -m aihq route "What is 15% of 80?"',
    },
    "SKILLS": {
        "blurb": "YAML skills constrain prompts and verification. They do not hijack the process.",
        "example": "python -m aihq skills recommend \"refactor a React app\"",
    },
    "AGENTS": {
        "blurb": "One agent by default. Parallel work only when independent workstreams exist. Stop when done.",
        "example": "python -m aihq agents",
    },
    "PROJECTS": {
        "blurb": "Local AI profile: stack, tests, skills, budget, sessions — no cloud scan at home screen.",
        "example": "python -m aihq projects inspect",
    },
    "RESEARCH": {
        "blurb": "Cheap extract before premium synthesis. Citations are not invented.",
        "example": 'python -m aihq route "Research local vs cloud coding models with sources."',
    },
    "LEARNING": {
        "blurb": "Teach-by-building: explain, example, challenge, you build, review.",
        "example": "python -m aihq learn sqlite indexes",
    },
    "LOCAL AI": {
        "blurb": "Hardware wizard and local runtimes when installed. Opening HQ does not start servers.",
        "example": "python -m aihq local recommend",
    },
    "EFFICIENCY": {
        "blurb": "Decide whether AI is needed at all. Cache, tools, then cheapest sufficient model.",
        "example": "python -m aihq optimize --all",
    },
    "BENCHMARKS": {
        "blurb": "Personal snapshots, the AI HQ Routing Bench, and the naive-vs-HQ evidence report. Not a fake LLM leaderboard.",
        "example": "python -m aihq benchmark evidence",
    },
    "PLUGINS": {
        "blurb": "Local extensions with declared permissions. Python is not imported until you load.",
        "example": "python -m aihq plugins",
    },
    "PROMPT OPTIMIZER": {
        "blurb": "Paste a prompt. HQ flags ambiguity, repetition, and missing constraints, then writes improved / concise / coding-agent / reasoning versions.",
        "example": 'python -m aihq prompt "fix my code and stuff"',
    },
    "CONTEXT": {
        "blurb": "Compress pasted project context. Character reduction is MEASURED. Token reduction stays UNKNOWN without a tokenizer.",
        "example": "python -m aihq context",
    },
    "INSPECT": {
        "blurb": "Paste an AI response. HQ checks clarity, evidence, missing requirements, verbosity, and hallucination risk — then offers a tighter rewrite.",
        "example": "python -m aihq inspect",
    },
    "RECIPES": {
        "blurb": "Reusable playbooks for coding, research, learning, debugging, hardware, game development, and writing.",
        "example": "python -m aihq recipes coding",
    },
    "MISSIONS": {
        "blurb": "Evidence-backed goals from your log. No gamification.",
        "example": "python -m aihq missions",
    },
    "MEMORY": {
        "blurb": "Layered memory with locks. Injection is per-task, not a dump of the store.",
        "example": "python -m aihq memory list",
    },
    "VERIFICATION": {
        "blurb": "Named checks and review levels. Escalate only after a gate fails.",
        "example": 'python -m aihq route "implement a small python helper"',
    },
}


def format_features(topic: str | None = None) -> str:
    if topic:
        key = topic.strip().upper().replace("_", " ")
        aliases = {"LOCAL": "LOCAL AI", "PLUGIN": "PLUGINS", "SKILL": "SKILLS", "BENCH": "BENCHMARKS", "PRIVACY": "EFFICIENCY"}
        key = aliases.get(key, key)
        row = FEATURES.get(key)
        if not row:
            return format_features() + f"\n\nUnknown category {topic!r}."
        return "\n".join(
            [
                f"{key}",
                row["blurb"],
                "",
                f"Example: {row['example']}",
            ]
        )
    lines = [
        f"{IDENTITY}",
        PROMISE,
        f"Pipeline: {PIPELINE}",
        "",
        "WHAT CAN AI HQ DO?",
        "",
    ]
    for name, row in FEATURES.items():
        lines.append(f"{name}")
        lines.append(f"  {row['blurb']}")
        lines.append(f"  {row['example']}")
        lines.append("")
    lines.append("python -m aihq features routing")
    return "\n".join(lines)
