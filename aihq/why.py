"""Human-readable route explanations. Trust feature, not marketing."""

from __future__ import annotations

from typing import Any

from aihq.observe import format_why as format_trace_why


def _skill_line(skills: list[str], limit: int = 8) -> str:
    if not skills:
        return "-"
    shown = list(skills[:limit])
    extra = len(skills) - limit
    text = ", ".join(shown)
    if extra > 0:
        text += f"  (+{extra} more)"
    return text


def format_route_why(plan: dict[str, Any]) -> str:
    route = plan.get("route") or {}
    spec = plan.get("spec") or {}
    cost = plan.get("cost") or {}
    skills = plan.get("skills") or []
    reasons = plan.get("reasons") or []
    escalation = plan.get("escalation") or ""
    understanding = plan.get("understanding") or {}
    context = plan.get("context") or {}
    policies = plan.get("policies") or []
    gate = plan.get("gate") or {}
    lines = [
        "WHY THIS ROUTE?",
        f"Model: {route.get('model') or '-'}",
        f"Provider: {route.get('provider') or '-'}",
        f"Classification: {spec.get('task_class') or understanding.get('primary') or '-'}"
        + (f"  also {', '.join(plan.get('labels') or [])}" if plan.get("labels") else ""),
        f"Skill: {_skill_line(skills)}",
        f"Effort: {spec.get('effort') or '-'}",
        f"Quality: {spec.get('quality') or '-'}",
        f"Budget sensitivity: {spec.get('budget_sensitivity') or '-'}",
        f"Context budget: {context.get('budget') or '-'} tokens  remaining={context.get('remaining') or '-'}",
        "",
        "Because:",
    ]
    for reason in reasons:
        lines.append(f"• {reason}")
    if not reasons:
        lines.append(f"• {route.get('reason') or 'No extra rationale recorded.'}")
    if understanding.get("deterministic"):
        lines.append(f"• Deterministic {understanding.get('deterministic_kind') or 'tool'} path — do not use AI.")
    if cost:
        basis = cost.get("basis") or "UNKNOWN"
        lines.append("")
        lines.append("Cost reasoning:")
        lines.append(f"• basis={basis}")
        if cost.get("estimated_eur") is not None:
            kind = "Measured EUR" if basis == "MEASURED" else "Estimated EUR"
            extra = "" if basis == "MEASURED" else " (catalog rates × estimated tokens; not an invoice)"
            lines.append(f"• {kind}: {cost.get('estimated_eur')}{extra}")
        else:
            lines.append("• Cost basis unknown. Usage will still be tracked.")
        if cost.get("premium_equivalent_eur") is not None:
            lines.append(f"• Premium-equivalent estimate: {cost.get('premium_equivalent_eur')} (same token guess on the max-quality catalog row)")
        if cost.get("saving_eur") is not None:
            lines.append(f"• Estimated saving vs premium: {cost.get('saving_eur')} (estimate only)")
        if cost.get("note"):
            lines.append(f"• {cost['note']}")
    lines.append("")
    lines.append("Quality reasoning:")
    lines.append(f"• required quality {spec.get('quality') or '-'} on a {spec.get('effort') or '-'} pass")
    if gate:
        lines.append(f"• gate {gate.get('required')}  threshold={gate.get('threshold')}  review_level={gate.get('review_level')}")
    else:
        lines.append("• no extra gate recorded for this plan")
    if policies:
        lines.append("")
        lines.append("Policy applied:")
        for hit in policies[:6]:
            lines.append(f"• {hit.get('id')}: {hit.get('reason')} ({hit.get('effect') or 'prefer'})")
    fallback = route.get("fallback") or ((route.get("alternative") or {}).get("model"))
    lines.append("")
    lines.append(f"Fallback: {fallback or 'hq-offline'}")
    alt = route.get("alternative") or {}
    selected = str(route.get("model") or "")
    cheaper = alt.get("model")
    lines.append("")
    lines.append("Why not cheaper?")
    if understanding.get("deterministic"):
        lines.append("• This path already uses no model.")
    elif cheaper and cheaper != selected:
        lines.append(f"• {cheaper} is the cheapest sufficient catalog row.")
        if alt.get("reason"):
            lines.append(f"• {alt.get('reason')}")
        lines.append("• HQ stayed on the selected route unless that row is already selected.")
    else:
        lines.append("• Already on the cheapest sufficient route HQ can justify.")
    lines.append("")
    lines.append("Why not stronger?")
    if understanding.get("deterministic"):
        lines.append("• Premium reasoning is unnecessary for a local tool.")
    else:
        lines.append("• Stronger models wait on a failed gate, not on task importance.")
        if spec.get("quality") in {"low", "normal"}:
            lines.append("• Required quality is not high/critical.")
        lines.append("• Better context usually beats a larger model.")
    if escalation:
        lines.append("")
        lines.append("Escalate if:")
        lines.append(escalation)
    rejected = route.get("rejected") or []
    if rejected:
        lines.append("")
        lines.append("Rejected:")
        for item in rejected[:8]:
            lines.append(f"• {item}")
    if alt.get("model"):
        lines.append("")
        lines.append(f"Alternative: {alt.get('model')} ({alt.get('provider')})")
        if alt.get("reason"):
            lines.append(str(alt["reason"]))
    return "\n".join(lines)


def format_why_not_premium(plan: dict[str, Any]) -> str:
    from aihq.capabilities import choose_max_quality_model
    from aihq.types import TaskClass

    route = plan.get("route") or {}
    spec = plan.get("spec") or {}
    understanding = plan.get("understanding") or {}
    selected = str(route.get("model") or "-")
    provider = str(route.get("provider") or "-")
    premium = {"id": "unknown", "provider": "unknown"}
    try:
        task = TaskClass(str(spec.get("task_class") or understanding.get("primary") or "coding"))
    except ValueError:
        task = TaskClass.CODING
    row = choose_max_quality_model(task, paid_ok=True)
    if row:
        premium = {"id": str(row.get("id") or "unknown"), "provider": str(row.get("provider") or "unknown")}
    lines = [
        "WHY NOT PREMIUM?",
        "",
        f"Premium:     {premium.get('id')} ({premium.get('provider')})",
        f"Selected:    {selected} ({provider})",
        "",
        "Reason:",
    ]
    if understanding.get("deterministic"):
        lines.append("Current evidence indicates a local tool is sufficient. Premium reasoning is unused work.")
    elif selected == premium.get("id"):
        lines.append("HQ already selected the max-quality catalog row it can justify for this class.")
    else:
        lines.append("Current evidence indicates the selected route is sufficient.")
        lines.append("Premium is an escalation, not a default.")
    lines.extend(
        [
            "",
            "Premium becomes worthwhile if:",
            "- tests fail",
            "- task complexity rises",
            "- architecture uncertainty increases",
            "",
            str(plan.get("escalation") or "Escalate only after verification fails."),
        ]
    )
    return "\n".join(lines)


def format_why_ai(plan: dict[str, Any]) -> str:
    understanding = plan.get("understanding") or {}
    route = plan.get("route") or {}
    spec = plan.get("spec") or {}
    gate = plan.get("gate") or {}
    tool = str(understanding.get("deterministic_kind") or "").strip()
    if understanding.get("deterministic"):
        kind = tool or "local tool"
        if kind in {"percent", "arithmetic", "conversion"}:
            kind = "calculator"
        return "\n".join(
            [
                "WHY AI?",
                "",
                "It wasn't needed.",
                "",
                f"Local tool:    {kind}",
                "AI usage:      NONE",
                "Result:        exact",
                "",
                "AI HQ saved an AI call by not using AI.",
            ]
        )
    reasons = []
    task = str(spec.get("task_class") or understanding.get("primary") or "")
    if task in {"coding", "debugging", "refactoring", "architecture", "research", "deep_research", "learning", "comparison"}:
        reasons.append("reasoning required")
    if (plan.get("context") or {}).get("budget"):
        reasons.append("context interpretation required")
    if gate:
        reasons.append("verification required")
    if not reasons:
        reasons.append("the task is not a closed-form local tool")
    lines = ["WHY AI?", "", "Needed because:"]
    for item in reasons:
        lines.append(f"- {item}")
    lines.extend(["", f"Task class:    {task or '—'}", f"AI usage:      planned ({route.get('model') or '—'})"])
    return "\n".join(lines)


def format_why_this_model(plan: dict[str, Any]) -> str:
    route = plan.get("route") or {}
    understanding = plan.get("understanding") or {}
    spec = plan.get("spec") or {}
    selected = str(route.get("model") or "—")
    provider = str(route.get("provider") or "—")
    if understanding.get("deterministic"):
        return "\n".join(
            [
                "WHY THIS MODEL?",
                "",
                "Selected:      none",
                "Local tool:    " + str(understanding.get("deterministic_kind") or "tool"),
                "",
                "Not stronger because: a model is not required.",
                "Not cheaper because: this path already costs €0.00 MEASURED for software.",
                "Escalation:    none",
            ]
        )
    samples = 0
    try:
        from aihq.learning import summarize_outcomes

        samples = int((summarize_outcomes() or {}).get("samples") or 0)
    except (OSError, TypeError, ValueError):
        samples = 0
    history = "insufficient evidence" if samples < 8 else "heuristic"
    alt = route.get("alternative") or {}
    lines = [
        "WHY THIS MODEL?",
        "",
        f"Selected:      {selected} ({provider})",
        "",
        "Not stronger because:",
        "this task does not justify premium reasoning as a default.",
        "",
        "Not cheaper because:",
    ]
    cheaper = alt.get("model")
    if cheaper and cheaper != selected:
        lines.append(f"a cheaper catalog row exists ({cheaper}); HQ stayed on the sufficient route.")
        lines.append(f"History: {history}.")
    else:
        lines.append("already on the cheapest sufficient route HQ can justify.")
        lines.append(f"History: {history}.")
    lines.extend(
        [
            "",
            f"Escalation:    {plan.get('escalation') or 'only if verification fails.'}",
            f"Quality floor: {spec.get('quality') or '—'}",
        ]
    )
    return "\n".join(lines)


def format_spend_comparison(prompt: str) -> str:
    from aihq.experiment import compare_modes
    from aihq.plan import plan_task
    from aihq.types import OperatingMode

    plan = plan_task(prompt, operating_mode=OperatingMode.SMART)
    payload = compare_modes(prompt)
    lines = [
        "WHAT WOULD YOU HAVE SPENT?",
        "",
        "TASK ROUTING",
        "",
    ]
    understanding = plan.understanding or {}
    cost = plan.cost or {}
    if understanding.get("deterministic"):
        basis = cost.get("basis") or "MEASURED"
        eur = cost.get("estimated_eur")
        money = f"€{eur:.2f}" if isinstance(eur, (int, float)) else "€0.00"
        lines.append(f"Tool/local       {money} {basis}")
    else:
        lines.append("Tool/local       —  (not a tool path)")
    labels = {"local": "Local", "cheap": "Cheap", "balanced": "Balanced", "premium": "Premium"}
    for row in payload.get("routes") or []:
        name = labels.get(str(row.get("mode") or ""), str(row.get("mode") or "").title())
        eur = row.get("estimated_eur")
        basis = row.get("cost_basis") or "UNKNOWN"
        if eur is None or basis == "UNKNOWN":
            money = "UNKNOWN"
        else:
            money = f"€{eur}"
        lines.append(f"{name:<16} {money} {basis}")
    lines.extend(
        [
            "",
            "Only valid values are shown. Subscription economics stay UNKNOWN.",
            "HQ does not manufacture euro savings.",
        ]
    )
    return "\n".join(lines)


def format_last_why() -> str:
    from aihq.local_setup import explain_last

    return explain_last()


def format_trace(raw: dict[str, Any]) -> str:
    return format_trace_why(raw)
