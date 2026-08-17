"""Audit the recorded AI workflow. Recommendations are explainable; savings are never invented."""

from __future__ import annotations

import json
from typing import Any

from aihq.paths import DATA, ECONOMY_LOG, FALLBACKS_PATH, SKILLS_PATH
from aihq.product import load_product_settings
from aihq.scorecard import format_before_after, personal_score, workflow_metrics
from aihq.theme import IDENTITY, basis_badge
from aihq.usage_engine import usage_efficiency

PENDING_PATH = DATA / "last-optimize.json"


def _load_jsonl(path, limit: int = 400) -> list[dict[str, Any]]:
    from aihq.usage_engine import _load_jsonl as load

    return load(path, limit)


def _rec(
    *,
    rid: str,
    title: str,
    why: str,
    evidence: str,
    impact: str,
    band: str,
    safe_apply: dict[str, Any] | None = None,
    count: int | None = None,
) -> dict[str, Any]:
    return {
        "id": rid,
        "title": title,
        "why": why,
        "evidence": evidence,
        "impact": impact,
        "band": band,
        "safe_apply": safe_apply,
        "count": count,
        "basis": "MEASURED" if count is not None else "HEURISTIC",
    }


def collect_findings() -> dict[str, Any]:
    usage = usage_efficiency()
    workflow = workflow_metrics()
    settings = load_product_settings()
    events = int(usage.get("events") or 0)
    rows = _load_jsonl(ECONOMY_LOG, 400) if events else []
    findings: list[dict[str, Any]] = []
    strengths: list[str] = []
    weaknesses: list[str] = []

    if not settings.get("telemetry"):
        strengths.append("telemetry off by default")
    if settings.get("local_first"):
        strengths.append("local-first setting on")
    if int(settings.get("max_parallel_agents") or 1) <= 1:
        strengths.append("parallel agents limited to 1")

    cheap_rate = float(usage.get("cheap_path_rate") or 0) if events else None
    if cheap_rate is not None and cheap_rate >= 0.5:
        strengths.append("deterministic-first / cheap-path usage is visible in the log")
    if events and int(usage.get("avoidable_retries") or 0) == 0:
        strengths.append("no attributed identical-retry waste in the recent window")

    paid_simple = int(usage.get("paid_on_simple") or 0) if events else None
    if paid_simple:
        findings.append(
            _rec(
                rid="deterministic-tools",
                title=f"Use deterministic tools for {paid_simple} simple paid tasks",
                why="Recorded paid calls on complexity=simple. Calculator/git/status work does not need a premium model.",
                evidence=f"{paid_simple} economy rows with paid_calls>0 and complexity=simple",
                impact="cheaper / faster",
                band="quick",
                count=paid_simple,
            )
        )
        weaknesses.append("unnecessary premium/paid usage on simple tasks")

    retries = int(usage.get("avoidable_retries") or 0) if events else None
    if retries:
        findings.append(
            _rec(
                rid="retry-intelligence",
                title="Stop identical retries; compress or re-route after failure",
                why="Attributed retries repeat the same failing call. HQ should change context, model, or tools first.",
                evidence=f"{retries} rows with retry in error_attribution",
                impact="safer / cheaper",
                band="quick",
                count=retries,
            )
        )
        weaknesses.append("excessive retries")

    flags = usage.get("waste_flag_counts") or {}
    if flags.get("context_repeat") or flags.get("repeated_context"):
        n = int(flags.get("context_repeat") or flags.get("repeated_context") or 0)
        findings.append(
            _rec(
                rid="context-cache",
                title="Cache project context",
                why="Repeated context flags mean the same project blob is being re-sent.",
                evidence=f"waste_flags context_repeat/repeated_context count={n}",
                impact="cheaper",
                band="quick",
                count=n,
            )
        )
        weaknesses.append("context repetition")

    if events:
        parallel = sum(1 for row in rows if int(row.get("agents") or row.get("parallel_agents") or 1) > 1)
        if parallel:
            findings.append(
                _rec(
                    rid="limit-parallel",
                    title="Limit parallel agents to 1",
                    why="Recorded runs used more than one agent without evidence that independent workstreams existed.",
                    evidence=f"{parallel} economy rows with agents>1",
                    impact="cheaper / safer",
                    band="medium",
                    count=parallel,
                    safe_apply={"max_parallel_agents": 1},
                )
            )
            weaknesses.append("unnecessary parallel agents")

        dup = sum(1 for row in rows if row.get("duplicate") or "duplicate" in str(row.get("waste_flags") or "").lower())
        if dup:
            findings.append(
                _rec(
                    rid="duplicate-tasks",
                    title="Reuse cache or last answer for duplicate tasks",
                    why="Near-duplicate prompts were recorded. Re-running them wastes context and retries.",
                    evidence=f"{dup} rows flagged duplicate",
                    impact="cheaper",
                    band="quick",
                    count=dup,
                )
            )

        local_capable = int(workflow.get("local_capable_tasks") or 0)
        if local_capable and paid_simple:
            findings.append(
                _rec(
                    rid="prefer-local",
                    title="Prefer local/offline for simple tasks",
                    why="Simple recorded tasks are local-capable. Cloud is optional.",
                    evidence=f"{local_capable} simple-complexity rows",
                    impact="cheaper / private",
                    band="medium",
                    count=local_capable,
                    safe_apply={"local_first": True},
                )
            )
            weaknesses.append("low local usage")

        research_rows = [
            row
            for row in rows
            if str(row.get("task_class") or row.get("task") or "").lower() in {"research", "deep_research", "comparison"}
        ]
        if research_rows:
            from collections import Counter

            keys = Counter(str(row.get("text") or row.get("prompt") or row.get("user_text") or "")[:120] for row in research_rows)
            repeated = sum(count - 1 for count in keys.values() if count > 1)
            if repeated:
                findings.append(
                    _rec(
                        rid="repeat-research",
                        title="Reuse cached research extracts instead of repeating the same query",
                        why="The same research prompt was recorded more than once. Re-extracting wastes context.",
                        evidence=f"{repeated} extra research row(s) with duplicate prompt text",
                        impact="cheaper",
                        band="medium",
                        count=repeated,
                    )
                )
                weaknesses.append("repeated research")

        premium = sum(
            1
            for row in rows
            if int(row.get("paid_calls") or 0) > 0
            and str(row.get("path") or "") not in {"deterministic", "cache", "transform", "offline"}
            and str(row.get("operating_mode") or row.get("mode") or "").lower() in {"quality", "max_quality", "best", "premium"}
        )
        if premium and paid_simple:
            findings.append(
                _rec(
                    rid="premium-overuse",
                    title="Stop defaulting to premium mode for routine work",
                    why="Quality/premium operating mode appeared on paid simple work.",
                    evidence=f"{premium} paid rows with quality/premium mode",
                    impact="cheaper",
                    band="quick",
                    count=premium,
                )
            )
            weaknesses.append("premium overuse")

    from aihq.capabilities import catalog_is_stale

    if catalog_is_stale():
        findings.append(
            _rec(
                rid="refresh-catalog",
                title="Refresh model metadata",
                why="The local capabilities catalog is older than its stale_after_hours threshold.",
                evidence="catalog_is_stale() is true",
                impact="safer routing",
                band="quick",
            )
        )
        weaknesses.append("stale model information")

    from aihq.cache import ResponseCache

    try:
        stats = ResponseCache().stats()
    except Exception:  # noqa: BLE001
        stats = {}
    if events and not int((stats.get("entries") if isinstance(stats, dict) else 0) or 0):
        findings.append(
            _rec(
                rid="enable-cache",
                title="Enable context / response cache",
                why="Tasks were recorded but the response cache has no entries. Cache-first avoids repeat billed calls.",
                evidence="economy events exist; cache stats entries=0",
                impact="cheaper",
                band="quick",
            )
        )

    from aihq.plugins import discover_plugins

    unused_skills = _unused_skills(rows) if events else None
    if unused_skills:
        findings.append(
            _rec(
                rid="unused-skills",
                title=f"Review unused skills ({len(unused_skills)})",
                why="Catalog skills never appeared on recorded tasks. They may be fine — this is not a deletion order.",
                evidence="skill ids in catalog minus ids on economy/outcome rows",
                impact="clarity",
                band="optional",
                count=len(unused_skills),
            )
        )

    plugins = discover_plugins()
    enabled = [row for row in plugins if row.enabled]
    if enabled:
        strengths.append(f"{len(enabled)} plugin(s) enabled with declared permissions")

    if FALLBACKS_PATH.exists():
        strengths.append("fallback table present")
    else:
        findings.append(
            _rec(
                rid="fallback-gaps",
                title="Check fallback coverage",
                why="config/routing/fallbacks.yaml is missing, so provider failure may have nowhere to go.",
                evidence=str(FALLBACKS_PATH),
                impact="reliability",
                band="medium",
            )
        )
        weaknesses.append("possible fallback gaps")

    providers = _provider_concentration(rows) if events else {}
    if providers:
        top, share = max(providers.items(), key=lambda item: item[1])
        if share >= 0.8 and len(providers) > 1:
            findings.append(
                _rec(
                    rid="provider-concentration",
                    title=f"Provider concentration on {top}",
                    why="One provider accounts for most recorded calls. A fallback gap hurts more.",
                    evidence=f"{top} share={round(100 * share, 1)}% of {events} events",
                    impact="reliability",
                    band="optional",
                )
            )
            weaknesses.append("provider concentration")

    if int(settings.get("max_parallel_agents") or 1) > 1:
        findings.append(
            _rec(
                rid="policy-parallel",
                title="Policy: max parallel agents is above 1",
                why="Settings allow more than one agent. HQ's default is one unless independent workstreams exist.",
                evidence=f"max_parallel_agents={settings.get('max_parallel_agents')}",
                impact="cheaper / safer",
                band="quick",
                safe_apply={"max_parallel_agents": 1},
            )
        )
        weaknesses.append("poorly configured agent policy")

    if events and usage.get("good_routing_decisions_pct") is not None and float(usage["good_routing_decisions_pct"]) >= 80:
        strengths.append("strong routing outcomes in the recent window")

    from aihq.skills import load_skill_catalog

    catalog = load_skill_catalog().get("skills") or []
    if any(str(row.get("id")) == "stop-when-done" for row in catalog):
        strengths.append("stop-when-done skill is in the catalog")

    if not events:
        findings.append(
            _rec(
                rid="record-usage",
                title="Record a few real tasks so audit can measure waste",
                why="Without economy.jsonl rows, premium share, retries, and local usage stay UNKNOWN.",
                evidence="events=0",
                impact="measurability",
                band="optional",
            )
        )

    ranked = _rank(findings)
    return {
        "events": events,
        "usage": usage,
        "workflow": workflow,
        "score": personal_score(),
        "strengths": strengths,
        "weaknesses": weaknesses,
        "findings": ranked,
        "unused_skills": unused_skills or [],
        "plugins_enabled": [row.id for row in enabled],
        "skills_path": str(SKILLS_PATH),
        "note": "Recommendations cite recorded evidence. Missing measurements stay UNKNOWN. No invented EUR savings.",
    }


def _unused_skills(rows: list[dict[str, Any]]) -> list[str]:
    from aihq.skills import load_skill_catalog

    used: set[str] = set()
    for row in rows:
        for skill in row.get("skills") or []:
            used.add(str(skill))
    catalog = [str(row.get("id")) for row in (load_skill_catalog().get("skills") or []) if row.get("id")]
    return [sid for sid in catalog if sid not in used][:24]


def _provider_concentration(rows: list[dict[str, Any]]) -> dict[str, float]:
    from collections import Counter

    counts = Counter(str(row.get("provider") or "unknown") for row in rows)
    total = sum(counts.values()) or 1
    return {key: value / total for key, value in counts.items()}


def _rank(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {"quick": 0, "medium": 1, "optional": 2}
    return sorted(findings, key=lambda row: (order.get(str(row.get("band")), 9), -(row.get("count") or 0)))


def format_audit(payload: dict[str, Any] | None = None) -> str:
    data = payload or collect_findings()
    demo = "  [DEMO DATA]" if data.get("demo") else ""
    lines = [
        f"{IDENTITY}  AUDIT MY WORKFLOW{demo}",
        "",
        "YOUR AI WORKFLOW",
        "",
        "Strengths",
    ]
    strengths = data.get("strengths") or []
    if strengths:
        for item in strengths:
            lines.append(f"✓ {item}")
    else:
        lines.append("—  (none measured yet)")
    lines.extend(["", "Weaknesses"])
    weaknesses = data.get("weaknesses") or []
    if weaknesses:
        for item in weaknesses:
            lines.append(f"⚠ {item}")
    else:
        lines.append("—  (none measured, or not enough log)")
    findings = data.get("findings") or []
    lines.extend(["", "TOP 5 IMPROVEMENTS", ""])
    if not findings:
        lines.append("No ranked improvements. Record tasks, then audit again.")
    else:
        for idx, row in enumerate(findings[:5], start=1):
            count = f" ({row['count']})" if row.get("count") is not None and str(row.get("count")) not in str(row.get("title") or "") else ""
            lines.append(f"{idx}. {row.get('title')}{count}")
            lines.append(f"   why: {row.get('why')}")
            lines.append(f"   evidence: {row.get('evidence')}  [{basis_badge(row.get('basis'))}]")
    best = findings[0]["title"] if findings else "Record a real task so HQ can measure waste."
    best_why = findings[0].get("why") if findings else "Recommendations need recorded evidence."
    lines.extend(
        [
            "",
            "TOP RECOMMENDATION",
            "",
            f"“{best}”",
            f"Reason: {best_why}",
            "",
            f"Best next improvement: {best}",
            "",
            str(data.get("note") or ""),
            "python -m aihq optimize --all",
        ]
    )
    return "\n".join(lines)


def optimize_all() -> dict[str, Any]:
    data = collect_findings()
    findings = data.get("findings") or []
    bands = {"quick": [], "medium": [], "optional": []}
    for row in findings:
        bands.setdefault(str(row.get("band") or "optional"), []).append(row)
    payload = {
        "kind": "optimize-all",
        "events": data.get("events"),
        "quick": bands.get("quick") or [],
        "medium": bands.get("medium") or [],
        "optional": bands.get("optional") or [],
        "findings": findings,
        "destructive": False,
        "note": "No destructive changes. Use --preview, --apply, explain <id>, or ignore <id>.",
    }
    DATA.mkdir(parents=True, exist_ok=True)
    PENDING_PATH.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    return payload


def format_optimize_all(payload: dict[str, Any] | None = None) -> str:
    data = payload or optimize_all()
    lines = [
        "OPTIMIZE EVERYTHING  (local audit, no cloud probes)",
        "Nothing is changed until you apply a safe recommendation.",
        "",
        "QUICK WINS",
    ]
    _emit_band(lines, data.get("quick") or [])
    lines.extend(["", "MEDIUM IMPROVEMENTS"])
    _emit_band(lines, data.get("medium") or [])
    lines.extend(["", "OPTIONAL EXPERIMENTS"])
    _emit_band(lines, data.get("optional") or [])
    lines.extend(
        [
            "",
            "[apply]  python -m aihq optimize --all --apply",
            "[preview] python -m aihq optimize --all --preview",
            "[explain] python -m aihq optimize --explain <id>",
            "[ignore]  python -m aihq optimize --ignore <id>",
            str(data.get("note") or ""),
        ]
    )
    return "\n".join(lines)


def _emit_band(lines: list[str], rows: list[dict[str, Any]]) -> None:
    if not rows:
        lines.append("— none from recorded evidence")
        return
    for row in rows:
        apply = "  [safe apply]" if row.get("safe_apply") else ""
        lines.append(f"• {row.get('id')}: {row.get('title')}{apply}")
        lines.append(f"  {row.get('why')}")


def explain_recommendation(rec_id: str) -> str:
    payload = _load_pending()
    row = next((item for item in (payload.get("findings") or []) if item.get("id") == rec_id), None)
    if not row:
        data = collect_findings()
        row = next((item for item in (data.get("findings") or []) if item.get("id") == rec_id), None)
    if not row:
        return f"Unknown recommendation {rec_id!r}. python -m aihq optimize --all"
    return "\n".join(
        [
            f"EXPLAIN  {row.get('id')}",
            f"Title: {row.get('title')}",
            f"Why: {row.get('why')}",
            f"Evidence: {row.get('evidence')}",
            f"Expected effect: {row.get('impact')}  ({basis_badge(row.get('basis'))})",
            f"Safe apply: {row.get('safe_apply') or 'none (preview only)'}",
        ]
    )


def ignore_recommendation(rec_id: str) -> dict[str, Any]:
    payload = _load_pending() or optimize_all()
    ignored = list(payload.get("ignored") or [])
    if rec_id not in ignored:
        ignored.append(rec_id)
    payload["ignored"] = ignored
    payload["findings"] = [row for row in (payload.get("findings") or []) if row.get("id") != rec_id]
    for key in ("quick", "medium", "optional"):
        payload[key] = [row for row in (payload.get(key) or []) if row.get("id") != rec_id]
    PENDING_PATH.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    return {"ok": True, "ignored": rec_id}


def apply_safe(rec_id: str | None = None) -> dict[str, Any]:
    from aihq.product import save_product_settings

    payload = _load_pending() or optimize_all()
    ignored = set(payload.get("ignored") or [])
    applied: list[dict[str, Any]] = []
    skipped: list[str] = []
    for row in payload.get("findings") or []:
        if rec_id and row.get("id") != rec_id:
            continue
        if row.get("id") in ignored:
            skipped.append(str(row.get("id")))
            continue
        patch = row.get("safe_apply")
        if not patch:
            skipped.append(str(row.get("id")))
            continue
        save_product_settings(patch)
        applied.append({"id": row.get("id"), "applied": patch})
        if rec_id:
            break
    return {"ok": True, "applied": applied, "skipped": skipped, "destructive": False}


def preview_apply(rec_id: str | None = None) -> str:
    payload = _load_pending() or optimize_all()
    lines = ["PREVIEW  (no files changed except this report)"]
    for row in payload.get("findings") or []:
        if rec_id and row.get("id") != rec_id:
            continue
        patch = row.get("safe_apply")
        if not patch:
            lines.append(f"• {row.get('id')}: no automatic change — {row.get('title')}")
            continue
        lines.append(f"• {row.get('id')}: would set {patch}")
    if len(lines) == 1:
        lines.append("Nothing to preview.")
    return "\n".join(lines)


def _load_pending() -> dict[str, Any]:
    if not PENDING_PATH.exists():
        return {}
    try:
        payload = json.loads(PENDING_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def format_audit_with_loop() -> str:
    data = collect_findings()
    recs = [str(row.get("title")) for row in (data.get("findings") or [])[:6]]
    return format_audit(data) + "\n\n" + format_before_after(recommendations=recs)
