"""Sanitized public reports. No secrets, private paths, or account identifiers."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from aihq import __version__
from aihq.audit import collect_findings, format_audit
from aihq.features import FEATURES, format_features
from aihq.paths import ROOT
from aihq.routing_bench import format_routing_bench, run_routing_bench
from aihq.scorecard import format_score, personal_score
from aihq.secrets import redact
from aihq.showcase import format_showcase, showcase_summary
from aihq.theme import IDENTITY, PIPELINE, PROMISE

HOME = str(Path.home())


def sanitize(text: str) -> str:
    cleaned = redact(text)
    cleaned = cleaned.replace(str(ROOT), "<repo>")
    cleaned = cleaned.replace(str(ROOT).replace("\\", "/"), "<repo>")
    if HOME:
        cleaned = cleaned.replace(HOME, "<home>")
        cleaned = cleaned.replace(HOME.replace("\\", "/"), "<home>")
    cleaned = re.sub(r"(?i)(sk-|ghp_|github_pat_|xox[baprs]-)[A-Za-z0-9_\-]{8,}", "[REDACTED]", cleaned)
    cleaned = re.sub(r"[A-Za-z]:\\\\Users\\\\[^\\\\]+", "<home>", cleaned)
    cleaned = re.sub(r"/Users/[^/]+", "<home>", cleaned)
    return cleaned


def environment_class() -> dict[str, str]:
    return {
        "os": os.name,
        "platform": os.getenv("OS") or os.name,
        "python": f"{os.sys.version_info.major}.{os.sys.version_info.minor}",
        "tty": "unknown",
        "note": "Environment class only. No username, hostname, or home path.",
    }


def public_report() -> dict[str, Any]:
    from aihq.plugins import discover_plugins
    from aihq.skills import catalog_summary

    bench = run_routing_bench()
    findings = collect_findings()
    plugins = [{"id": row.id, "name": row.name, "kind": row.kind, "enabled": row.enabled} for row in discover_plugins()]
    skills = [row.get("id") for row in (catalog_summary().get("skills") or [])]
    return {
        "product": IDENTITY,
        "version": __version__,
        "promise": PROMISE,
        "pipeline": PIPELINE,
        "environment_class": environment_class(),
        "telemetry": "OFF",
        "features": list(FEATURES),
        "routing_bench": {
            "name": bench.get("name"),
            "passed": bench.get("passed"),
            "task_count": bench.get("task_count"),
            "unnecessary_premium_selections": bench.get("unnecessary_premium_selections"),
            "failures": bench.get("failed"),
            "basis": bench.get("basis"),
            "honest_label": bench.get("honest_label"),
        },
        "score": {k: personal_score().get(k) for k in ("efficiency", "routing", "quality", "reliability", "local_usage", "waste_pct", "events")},
        "audit": {
            "strengths": findings.get("strengths"),
            "weaknesses": findings.get("weaknesses"),
            "top": [row.get("title") for row in (findings.get("findings") or [])[:5]],
        },
        "extensions": {"plugins": plugins, "skills": skills[:40]},
        "philosophy": [
            "USE AI WHEN IT HELPS.",
            "DON'T USE AI WHEN IT DOESN'T.",
            "MEASURED / ESTIMATED / HEURISTIC / UNKNOWN — never invent invoices.",
        ],
        "omitted": ["API keys", "private paths", "account identifiers", "personal data", "private repository names"],
        "coach": {
            "need": "python -m aihq need \"What is 15% of 80?\"",
            "prompt": "python -m aihq demo prompt",
            "audit": "python -m aihq demo audit",
        },
    }


def format_report_markdown(payload: dict[str, Any] | None = None) -> str:
    data = payload or public_report()
    env = data.get("environment_class") or {}
    bench = data.get("routing_bench") or {}
    score = data.get("score") or {}
    audit = data.get("audit") or {}
    lines = [
        f"# {data.get('product')}",
        "",
        f"> {data.get('promise')}",
        "",
        f"Version `{data.get('version')}`. Pipeline: `{data.get('pipeline')}`.",
        "",
        "## Environment class",
        "",
        f"- OS family: `{env.get('os')}`",
        f"- Python: `{env.get('python')}`",
        f"- Telemetry: `{data.get('telemetry')}`",
        "",
        str(env.get("note") or ""),
        "",
        "## Routing examples",
        "",
        "See `python -m aihq showcase` (offline, no API keys).",
        "",
        "## AI HQ Routing Bench",
        "",
        str(bench.get("honest_label") or ""),
        "",
        f"- tasks: {bench.get('task_count')}",
        f"- passed: {bench.get('passed')}",
        f"- unnecessary premium selections: {bench.get('unnecessary_premium_selections')}",
        f"- failures: {', '.join(bench.get('failures') or []) or 'none'}",
        f"- basis: {bench.get('basis')}",
        "",
        "## Score (recorded evidence only)",
        "",
        f"- events: {score.get('events')}",
        f"- efficiency: {score.get('efficiency') if score.get('efficiency') is not None else 'UNKNOWN'}",
        f"- routing: {score.get('routing') if score.get('routing') is not None else 'UNKNOWN'}",
        f"- reliability: {score.get('reliability') if score.get('reliability') is not None else 'UNKNOWN'}",
        "",
        "Missing values stay UNKNOWN. They are not written as 0.",
        "",
        "## Workflow audit",
        "",
        "Strengths:",
        *[f"- {item}" for item in (audit.get("strengths") or ["—"])],
        "",
        "Weaknesses:",
        *[f"- {item}" for item in (audit.get("weaknesses") or ["—"])],
        "",
        "Top improvements:",
        *[f"- {item}" for item in (audit.get("top") or ["—"])],
        "",
        "## Coach tools (offline)",
        "",
        "- `python -m aihq demo need` — Do I need AI? DEMO DATA labeled.",
        "- `python -m aihq demo prompt` — Prompt optimizer. DEMO DATA labeled.",
        "- `python -m aihq demo audit` — Workflow audit. DEMO DATA labeled.",
        "",
        "Before/after numbers appear only when personal snapshots exist. Otherwise UNKNOWN.",
        "",
        "## Efficiency philosophy",
        "",
        *[f"- {item}" for item in (data.get("philosophy") or [])],
        "",
        "## Extensions",
        "",
        f"- plugins: {len(((data.get('extensions') or {}).get('plugins') or []))}",
        f"- skills listed: {len(((data.get('extensions') or {}).get('skills') or []))}",
        "",
        "## Omitted",
        "",
        *[f"- {item}" for item in (data.get("omitted") or [])],
        "",
    ]
    return sanitize("\n".join(lines))


def format_report_json(payload: dict[str, Any] | None = None) -> str:
    return sanitize(json.dumps(payload or public_report(), indent=2, default=str))


def write_public_report(path: Path | None = None) -> Path:
    dest = path or (ROOT / "ai-hq-report.md")
    dest.write_text(format_report_markdown() + "\n", encoding="utf-8")
    return dest


def format_full_cli_report(*, markdown: bool = False) -> str:
    from aihq.privacy import format_privacy

    if markdown:
        return format_report_markdown() + "\n\n## Showcase\n\n```text\n" + sanitize(format_showcase(include_home=False)) + "\n```\n"
    return sanitize(
        "\n\n".join(
            [
                format_score(),
                format_audit(),
                format_routing_bench(),
                format_features(),
                format_privacy(),
            ]
        )
    )


def format_showcase_markdown() -> str:
    summary = showcase_summary()
    body = format_showcase(include_home=False)
    lines = [
        f"# {IDENTITY} showcase",
        "",
        f"> {PROMISE}",
        "",
        "Offline. No API keys. DEMO DATA is labeled. Plans are real HQ plans.",
        "",
        f"- tasks: {summary.get('tasks')}",
        f"- deterministic: {summary.get('deterministic')}",
        f"- routed: {summary.get('routed')}",
        f"- optimized: {summary.get('optimized')}",
        "",
        "Principle:",
        "",
        "USE AI WHEN IT HELPS.",
        "DON'T USE AI WHEN IT DOESN'T.",
        "",
        "```text",
        sanitize(body),
        "```",
        "",
    ]
    return "\n".join(lines)
