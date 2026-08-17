"""Personal AI HQ score and before/after snapshots. Missing values stay unlabeled."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from aihq.paths import DATA, ECONOMY_LOG
from aihq.theme import IDENTITY, basis_badge
from aihq.usage_engine import usage_efficiency

SNAPSHOT_PATH = DATA / "benchmarks" / "personal" / "snapshots.jsonl"


def _dash(value: Any, *, suffix: str = "") -> str:
    if value is None or value == "":
        return "—"
    return f"{value}{suffix}"


def _reliability() -> int | None:
    from aihq.paths import CAPABILITIES_PATH, PROVIDER_REGISTRY, SKILLS_PATH

    checks = [SKILLS_PATH.exists(), CAPABILITIES_PATH.exists(), PROVIDER_REGISTRY.exists()]
    if not checks:
        return None
    return round(100 * sum(1 for item in checks if item) / len(checks))


def personal_score() -> dict[str, Any]:
    usage = usage_efficiency()
    events = int(usage.get("events") or 0)
    reliability = _reliability()
    efficiency = usage.get("efficiency_score") if events else None
    routing = usage.get("good_routing_decisions_pct") if events else None
    quality = routing
    local_usage = round(100 * float(usage.get("cheap_path_rate") or 0), 1) if events else None
    waste = None
    waste_basis = "UNKNOWN"
    if events:
        paid_simple = int(usage.get("paid_on_simple") or 0)
        retries = int(usage.get("avoidable_retries") or 0)
        waste = round(100 * (paid_simple + retries) / events, 1)
        waste_basis = "MEASURED"
    return {
        "efficiency": efficiency,
        "routing": routing,
        "quality": quality,
        "reliability": reliability,
        "local_usage": local_usage,
        "waste_pct": waste,
        "events": events,
        "basis": {
            "efficiency": "HEURISTIC" if efficiency is not None else "UNKNOWN",
            "routing": "MEASURED" if routing is not None else "UNKNOWN",
            "quality": "MEASURED" if quality is not None else "UNKNOWN",
            "reliability": "MEASURED" if reliability is not None else "UNKNOWN",
            "local_usage": "MEASURED" if local_usage is not None else "UNKNOWN",
            "waste_pct": waste_basis if waste is not None else "UNKNOWN",
        },
        "explain": {
            "efficiency": "cheap-path rate minus recorded waste flags (derived, not a vendor score)",
            "routing": "routing-outcomes.jsonl success flags when present",
            "quality": "same as routing until a separate quality series exists",
            "reliability": "core config files present (skills, capabilities, provider registry)",
            "local_usage": "share of recorded events on deterministic/cache/transform paths",
            "waste_pct": "paid-on-simple plus attributed retries, as a share of recorded events",
        },
        "note": "Omitted fields are unmeasured. Missing never becomes 0.",
    }


def format_score(payload: dict[str, Any] | None = None) -> str:
    data = payload or personal_score()
    basis = data.get("basis") or {}
    lines = [
        "AI HQ PERFORMANCE",
        "",
        f"Efficiency       {_dash(data.get('efficiency')):>6}    {basis_badge(basis.get('efficiency'))}",
        f"Routing          {_dash(data.get('routing')):>6}    {basis_badge(basis.get('routing'))}",
        f"Quality          {_dash(data.get('quality')):>6}    {basis_badge(basis.get('quality'))}",
        f"Reliability      {_dash(data.get('reliability')):>6}    {basis_badge(basis.get('reliability'))}",
        f"Local usage      {_dash(data.get('local_usage'), suffix='%'):>6}    {basis_badge(basis.get('local_usage'))}",
        f"Waste            {_dash(data.get('waste_pct'), suffix='%'):>6}    {basis_badge(basis.get('waste_pct'))}",
        "",
        f"Recorded events: {data.get('events') or 0}",
        str(data.get("note") or ""),
        "",
        "Why these numbers:",
    ]
    explain = data.get("explain") or {}
    lines.extend(["", "HOW WAS THIS CALCULATED?", ""])
    for key in ("efficiency", "routing", "quality", "reliability", "local_usage", "waste_pct"):
        status = basis_badge(basis.get(key))
        value = data.get(key)
        shown = "—" if value is None else value
        lines.append(f"  {key}: {shown}  [{status}]")
        lines.append(f"    {explain.get(key)}")
    if not events_present(data):
        lines.append("  No economy log yet — scores stay — until HQ records real tasks.")
    lines.extend(["", "Unknown stays unknown. Missing never becomes 0."])
    return "\n".join(lines)


def events_present(payload: dict[str, Any] | None = None) -> bool:
    data = payload or {}
    return int(data.get("events") or 0) > 0


def workflow_metrics() -> dict[str, Any]:
    """Sparse workflow stats. None means UNKNOWN, never a fabricated 0-rate."""
    usage = usage_efficiency()
    events = int(usage.get("events") or 0)
    if not events:
        return {
            "events": 0,
            "premium_model_usage_pct": None,
            "context_repetition": None,
            "retry_rate_pct": None,
            "local_capable_tasks": None,
            "unknown_routing_pct": None,
            "basis": "UNKNOWN",
            "note": "No recorded workflow yet.",
        }
    from aihq.usage_engine import _load_jsonl

    rows = _load_jsonl(ECONOMY_LOG, 400)
    n = len(rows) or 1
    premium = sum(
        1
        for row in rows
        if str(row.get("path") or "") not in {"deterministic", "cache", "transform", "offline"}
        and int(row.get("paid_calls") or 0) > 0
    )
    retries = sum(1 for row in rows if "retry" in str(row.get("error_attribution") or "").lower())
    local_capable = sum(1 for row in rows if str(row.get("complexity") or "").lower() == "simple")
    unknown_route = sum(1 for row in rows if str(row.get("provider") or "").lower() in {"", "unknown"})
    duplicate_flags = sum(
        1
        for row in rows
        if "duplicate" in str(row.get("waste_flags") or "").lower() or "repeat" in str(row.get("waste_flags") or "").lower()
    )
    repetition = None
    if duplicate_flags:
        repetition = "HIGH" if duplicate_flags / n >= 0.2 else "LOW"
    return {
        "events": events,
        "premium_model_usage_pct": round(100 * premium / n, 1),
        "context_repetition": repetition,
        "retry_rate_pct": round(100 * retries / n, 1),
        "local_capable_tasks": local_capable,
        "unknown_routing_pct": round(100 * unknown_route / n, 1),
        "basis": "MEASURED",
        "note": "Derived from economy.jsonl. Empty fields stay UNKNOWN.",
    }


def capture_snapshot(kind: str = "current") -> dict[str, Any]:
    score = personal_score()
    metrics = workflow_metrics()
    row = {
        "kind": kind,
        "at": datetime.now(timezone.utc).isoformat(),
        "score": score,
        "workflow": metrics,
        "basis": metrics.get("basis") or "UNKNOWN",
    }
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SNAPSHOT_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, default=str) + "\n")
    return row


def load_snapshots(limit: int = 40) -> list[dict[str, Any]]:
    if not SNAPSHOT_PATH.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in SNAPSHOT_PATH.read_text(encoding="utf-8").splitlines()[-limit:]:
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def latest_of(kind: str) -> dict[str, Any] | None:
    rows = [row for row in load_snapshots() if row.get("kind") == kind]
    return rows[-1] if rows else None


def compare_snapshots(before: dict[str, Any] | None, after: dict[str, Any] | None) -> dict[str, Any]:
    if not before or not after:
        return {
            "ok": False,
            "note": "Need a before snapshot and an after snapshot. python -m aihq benchmark personal then optimize, then python -m aihq benchmark personal --after",
            "change_basis": "UNKNOWN",
        }
    b = before.get("workflow") or {}
    a = after.get("workflow") or {}
    fields = (
        "premium_model_usage_pct",
        "context_repetition",
        "retry_rate_pct",
        "local_capable_tasks",
        "unknown_routing_pct",
    )
    changes: dict[str, Any] = {}
    measured = b.get("basis") == "MEASURED" and a.get("basis") == "MEASURED"
    for field in fields:
        left, right = b.get(field), a.get(field)
        if left is None or right is None:
            changes[field] = {"before": left, "after": right, "delta": None, "basis": "UNKNOWN"}
            continue
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            changes[field] = {
                "before": left,
                "after": right,
                "delta": round(right - left, 1),
                "basis": "MEASURED" if measured else "ESTIMATED",
            }
        else:
            changes[field] = {"before": left, "after": right, "delta": None, "basis": "MEASURED" if measured else "HEURISTIC"}
    return {
        "ok": True,
        "before_at": before.get("at"),
        "after_at": after.get("at"),
        "changes": changes,
        "change_basis": "MEASURED" if measured else "UNKNOWN",
        "before_score": before.get("score"),
        "after_score": after.get("score"),
    }


def format_before_after(payload: dict[str, Any] | None = None, *, recommendations: list[str] | None = None) -> str:
    before = latest_of("before") or latest_of("current")
    after = latest_of("after")
    cmp = payload or compare_snapshots(before, after)
    lines = ["AI WORKFLOW AUDIT", ""]
    b = (before or {}).get("workflow") or {}
    lines.append("BEFORE")
    lines.append("─" * 29)
    if not before:
        lines.append("UNKNOWN  (no personal benchmark snapshot yet)")
        lines.append("No before/after measurement exists yet.")
    else:
        lines.append(f"Premium model usage       {_dash(b.get('premium_model_usage_pct'), suffix='%')}")
        lines.append(f"Context repetition        {_dash(b.get('context_repetition'))}")
        lines.append(f"Retry rate                {_dash(b.get('retry_rate_pct'), suffix='%')}")
        lines.append(f"Local-capable tasks       {_dash(b.get('local_capable_tasks'))}")
        lines.append(f"Unknown routing           {_dash(b.get('unknown_routing_pct'), suffix='%')}")
        lines.append(f"Change basis:             {basis_badge(b.get('basis'))}")
    lines.extend(["", "RECOMMENDATIONS", "─" * 29])
    recs = recommendations or []
    if recs:
        for item in recs[:8]:
            lines.append(str(item))
    else:
        lines.append("Run python -m aihq optimize --all  (no invented savings)")
    lines.extend(["", "AFTER", "─" * 29])
    a = (after or {}).get("workflow") or {}
    if not after:
        lines.append("UNKNOWN  (no --after snapshot yet)")
        lines.append("No before/after measurement exists yet.")
    else:
        lines.append(f"Premium model usage       {_dash(a.get('premium_model_usage_pct'), suffix='%')}")
        lines.append(f"Context repetition        {_dash(a.get('context_repetition'))}")
        lines.append(f"Retry rate                {_dash(a.get('retry_rate_pct'), suffix='%')}")
        lines.append(f"Local-capable tasks       {_dash(a.get('local_capable_tasks'))}")
        lines.append(f"Unknown routing           {_dash(a.get('unknown_routing_pct'), suffix='%')}")
    lines.append("")
    lines.append(f"Change basis: {basis_badge(cmp.get('change_basis'))}")
    if cmp.get("ok"):
        lines.append("")
        lines.append("MEASURED CHANGES")
        for field, row in (cmp.get("changes") or {}).items():
            delta = row.get("delta")
            delta_txt = "—" if delta is None else f"{delta:+}"
            lines.append(f"  {field}: {delta_txt}  ({basis_badge(row.get('basis'))})")
    elif cmp.get("note"):
        lines.append(str(cmp["note"]))
    return "\n".join(lines)


def format_personal_benchmark(*, after: bool = False) -> str:
    kind = "after" if after else "before"
    existing = load_snapshots()
    if not after and not any(row.get("kind") == "before" for row in existing):
        kind = "before"
    elif not after:
        kind = "current"
    snap = capture_snapshot(kind)
    lines = [
        f"{IDENTITY}  PERSONAL BENCHMARK",
        f"Snapshot: {snap.get('kind')}  {snap.get('at')}",
        f"Workflow basis: {basis_badge(snap.get('basis'))}",
        "",
        format_score(snap.get("score") or {}),
        "",
    ]
    if after:
        lines.append(format_before_after())
    else:
        wf = snap.get("workflow") or {}
        lines.append("BASELINE")
        lines.append(f"events={wf.get('events') or 0}  premium={_dash(wf.get('premium_model_usage_pct'), suffix='%')}  retries={_dash(wf.get('retry_rate_pct'), suffix='%')}")
        lines.append("Next: python -m aihq optimize   then   python -m aihq benchmark personal --after")
    return "\n".join(lines)


def _band(share: float | None) -> str:
    if share is None:
        return "—"
    if share >= 0.4:
        return "HIGH"
    if share >= 0.15:
        return "MEDIUM"
    if share > 0:
        return "LOW"
    return "—"


def ai_profile() -> dict[str, Any]:
    """Observed workflow from recorded logs. Unknown stays unlabeled."""
    from collections import Counter

    from aihq.usage_engine import _load_jsonl

    rows = _load_jsonl(ECONOMY_LOG, 400)
    if not rows:
        return {
            "events": 0,
            "bands": {
                "coding": None,
                "research": None,
                "learning": None,
                "local_ai_usage": None,
                "premium_usage": None,
            },
            "learned": [],
            "basis": "UNKNOWN",
            "note": "No recorded workflow yet. Values stay — until HQ records real tasks.",
        }
    n = len(rows)
    classes = Counter(str(row.get("task_class") or row.get("task") or "unknown") for row in rows)
    coding = sum(classes[k] for k in ("coding", "debugging", "refactoring", "testing", "architecture"))
    research = sum(classes[k] for k in ("research", "comparison", "deep_research", "synthesis"))
    learning = sum(classes[k] for k in ("learning", "explanation"))
    local = sum(1 for row in rows if str(row.get("path") or "") in {"deterministic", "cache", "transform", "offline"})
    premium = sum(
        1
        for row in rows
        if int(row.get("paid_calls") or 0) > 0
        and str(row.get("path") or "") not in {"deterministic", "cache", "transform", "offline"}
    )
    learned: list[str] = []
    if classes:
        top = ", ".join(f"{name} ({count})" for name, count in classes.most_common(4))
        learned.append(f"typical task classes: {top}")
    models = Counter(str(row.get("model") or "unknown") for row in rows if row.get("model"))
    if models:
        learned.append("successful models: " + ", ".join(f"{name}" for name, _ in models.most_common(3)) + " (recorded routes, not quality scores)")
    waste = Counter()
    for row in rows:
        for flag in row.get("waste_flags") or []:
            waste[str(flag)] += 1
    if waste:
        learned.append("frequent waste flags: " + ", ".join(f"{name}×{count}" for name, count in waste.most_common(3)))
    modes = Counter(str(row.get("operating_mode") or row.get("mode") or "") for row in rows if row.get("operating_mode") or row.get("mode"))
    if modes:
        learned.append("preferred modes: " + ", ".join(f"{name} ({count})" for name, count in modes.most_common(3)))
    projects = Counter(str(row.get("project") or "") for row in rows if row.get("project"))
    if projects:
        learned.append("project patterns: " + str(projects.most_common(1)[0][0]) + " (local name only; public reports sanitize)")
    skills = Counter()
    for row in rows:
        for skill in row.get("skills") or []:
            skills[str(skill)] += 1
    weak: list[str] = []
    if paid_simple_count := sum(1 for row in rows if int(row.get("paid_calls") or 0) > 0 and str(row.get("complexity") or "").lower() == "simple"):
        weak.append(f"paid simple tasks ×{paid_simple_count}")
    if waste:
        weak.append("waste flags: " + ", ".join(f"{name}×{count}" for name, count in waste.most_common(3)))
    routing = {
        "modes": dict(modes.most_common(4)) if modes else {},
        "paths": dict(Counter(str(row.get("path") or "unknown") for row in rows).most_common(4)),
    }
    if skills:
        learned.append("successful skills: " + ", ".join(f"{name} ({count})" for name, count in skills.most_common(4)))
    if weak:
        learned.append("weak habits: " + "; ".join(weak))
    if routing["paths"]:
        learned.append("routing behavior: " + ", ".join(f"{name} ({count})" for name, count in routing["paths"].items()))
    if not learned:
        learned.append("Not enough distinct fields yet to describe a workflow pattern.")
    return {
        "events": n,
        "bands": {
            "coding": _band(coding / n),
            "research": _band(research / n),
            "learning": _band(learning / n),
            "local_ai_usage": _band(local / n),
            "premium_usage": _band(premium / n),
        },
        "counts": {"coding": coding, "research": research, "learning": learning, "local": local, "premium": premium},
        "preferred_models": [name for name, _ in models.most_common(5)],
        "successful_skills": [name for name, _ in skills.most_common(5)],
        "weak_habits": weak,
        "routing_behavior": routing,
        "learned": learned,
        "basis": "MEASURED",
        "note": "Bands come from recorded economy.jsonl shares. Missing dimensions stay —.",
    }


def format_ai_profile(payload: dict[str, Any] | None = None) -> str:
    data = payload or ai_profile()
    bands = data.get("bands") or {}
    lines = [
        f"{IDENTITY}  YOUR AI PROFILE",
        "",
        "YOUR AI WORKFLOW",
        "",
        f"Coding             {bands.get('coding') or '—'}",
        f"Research           {bands.get('research') or '—'}",
        f"Learning           {bands.get('learning') or '—'}",
        f"Local AI usage     {bands.get('local_ai_usage') or '—'}",
        f"Premium usage      {bands.get('premium_usage') or '—'}",
        "",
        "TASK DISTRIBUTION / MODELS / SKILLS / HABITS",
        f"Preferred models   {', '.join(data.get('preferred_models') or []) or '—'}",
        f"Successful skills  {', '.join(data.get('successful_skills') or []) or '—'}",
        f"Weak habits        {'; '.join(data.get('weak_habits') or []) or '—'}",
        "",
        f"Recorded events: {data.get('events') or 0}  [{basis_badge(data.get('basis'))}]",
        "",
        "What AI HQ has learned about your workflow",
        "",
    ]
    learned = data.get("learned") or []
    if not learned:
        lines.append("—  nothing recorded yet")
    else:
        for item in learned:
            lines.append(f"- {item}")
    lines.extend(["", str(data.get("note") or ""), "Unknown values remain —. HQ does not invent a personality."])
    return "\n".join(lines)
