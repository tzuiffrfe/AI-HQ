"""Plan a task without executing a model call."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from aihq.accountant import billing_class
from aihq.capabilities import choose_max_quality_model, model_prices, task_quality_floor
from aihq.context import complexity_budget, task_mode_for
from aihq.context_plan import plan_context
from aihq.economy import estimate_tokens, load_mode, mode_to_budget, output_token_budget, try_no_model
from aihq.forecast import forecast
from aihq.gates import gate_from_plan
from aihq.intent import analyze_intent
from aihq.interpreter import understand
from aihq.optimizer import agent_count_policy, cheapest_sufficient, compare_routes
from aihq.paths import CONVERSATION_STATE
from aihq.playbook import playbook_policy_text, research_stages, should_escalate
from aihq.policy import evaluate
from aihq.routing import minimal_route, select_route
from aihq.skills import select_skills
from aihq.task_graph import build_graph
from aihq.task_spec import build_spec
from aihq.types import BudgetPolicy, OperatingMode, TaskClass
from aihq.waste import pre_execution_alert
from aihq.why import format_route_why


def _skill_line(skills: list[str], limit: int = 8) -> str:
    if not skills:
        return "-"
    shown = list(skills[:limit])
    extra = len(skills) - limit
    text = ", ".join(shown)
    if extra > 0:
        text += f"  (+{extra} more)"
    return text


@dataclass
class TaskPlan:
    user_text: str
    spec: dict[str, str]
    skills: list[str]
    route: dict[str, Any]
    cost: dict[str, Any]
    reasons: list[str]
    escalation: str
    duplicate: dict[str, Any] | None = None
    research: list[str] = field(default_factory=list)
    playbook: str = ""
    operating_mode: str = "smart"
    understanding: dict[str, Any] = field(default_factory=dict)
    labels: list[str] = field(default_factory=list)
    gate: dict[str, Any] = field(default_factory=dict)
    optimize: dict[str, Any] = field(default_factory=dict)
    waste_alert: dict[str, Any] | None = None
    forecast: dict[str, Any] = field(default_factory=dict)
    policies: list[dict[str, Any]] = field(default_factory=list)
    graph: dict[str, Any] = field(default_factory=dict)
    context: dict[str, Any] = field(default_factory=dict)
    agents: dict[str, Any] = field(default_factory=dict)
    confidence: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _duplicate(user_text: str) -> dict[str, Any] | None:
    prior = ""
    from aihq.paths import TRACE_DIR

    latest = TRACE_DIR / "latest.json"
    if latest.exists():
        try:
            raw = json.loads(latest.read_text(encoding="utf-8"))
            intent = raw.get("intent") or {}
            prior = str(intent.get("literal") or "")
        except (OSError, json.JSONDecodeError):
            prior = ""
    if not prior and CONVERSATION_STATE.exists():
        try:
            payload = json.loads(CONVERSATION_STATE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        prior = str(payload.get("current_goal") or "")
    if not prior:
        return None
    a = set(re.findall(r"[a-z0-9]{3,}", user_text.lower()))
    b = set(re.findall(r"[a-z0-9]{3,}", prior.lower()))
    if not a or not b:
        return None
    overlap = len(a & b) / len(a | b)
    if overlap >= 0.82:
        return {"overlap": round(overlap, 3), "prior": prior[:180], "action": "reuse_cache_or_last_answer"}
    return None


def _cost_preview(provider: str, model: str, user_text: str, task: TaskClass, complexity) -> dict[str, Any]:
    tokens_in = estimate_tokens(user_text)
    tokens_out = output_token_budget(complexity, task)
    klass = billing_class(provider)
    note = ""
    estimated = None
    premium = None
    saving = None
    basis = "UNKNOWN"
    if klass == "local":
        estimated = 0.0
        basis = "MEASURED"
        note = "Local/offline route: software EUR is MEASURED 0."
    elif klass == "subscription":
        note = "Subscription/quota engine: no EUR invoice in this adapter."
    else:
        prices = model_prices(provider, model)
        if prices.get("input") is None or prices.get("output") is None:
            note = "Catalog prices are UNKNOWN for this model. No EUR estimate."
        else:
            estimated = round((tokens_in * float(prices["input"]) + tokens_out * float(prices["output"])) / 1_000_000, 6)
            basis = "ESTIMATED"
            note = "EUR from catalog $/1M rates and estimated tokens. Not an invoice."
    premium_row = choose_max_quality_model(task, paid_ok=True)
    if premium_row and klass == "local":
        p_prices = model_prices(str(premium_row.get("provider") or ""), str(premium_row.get("id") or ""))
        if p_prices.get("input") is not None and p_prices.get("output") is not None:
            premium = round((tokens_in * float(p_prices["input"]) + tokens_out * float(p_prices["output"])) / 1_000_000, 6)
            if premium <= 0:
                premium = None
                note += " Premium-equivalent EUR not shown (comparison model is also unpriced or free)."
            elif estimated is not None:
                saving = round(premium - estimated, 6)
        else:
            note += " Premium-equivalent EUR unknown (catalog prices missing)."
    pct = None
    if saving is not None and premium:
        pct = round(100 * saving / premium)
    return {
        "basis": basis,
        "estimated_eur": estimated,
        "premium_equivalent_eur": premium,
        "saving_eur": saving,
        "saving_pct_estimate": pct,
        "tokens_in_est": tokens_in,
        "tokens_out_est": tokens_out,
        "note": note.strip(),
    }


def plan_task(
    user_text: str,
    *,
    mode: str | None = None,
    budget: BudgetPolicy | None = None,
    operating_mode: OperatingMode | None = None,
    profile: str | None = None,
    preferred_provider: str | None = None,
) -> TaskPlan:
    op_mode = operating_mode or load_mode()
    resolved_budget = budget if budget is not None else mode_to_budget(op_mode)
    intent = analyze_intent(user_text)
    understanding = understand(user_text, mode=mode)
    task = understanding.primary
    complexity = complexity_budget(task, intent, user_text)
    understanding.complexity = complexity.value
    spec = build_spec(task, complexity, user_text, op_mode.value)
    skill_rows = select_skills(task, user_text, labels=understanding.labels)
    skill_ids = [str(row.get("id")) for row in skill_rows]
    det = try_no_model(user_text)
    if det is not None:
        route = minimal_route(task, complexity, resolved_budget)
    else:
        route = select_route(
            user_text,
            task,
            complexity,
            resolved_budget,
            preferred_provider,
            operating_mode=op_mode.value,
            profile=profile,
            preview=True,
        )
    from aihq.budgetctl import budget_pressure

    pressure = budget_pressure(complexity=complexity.value)
    facts = {
        "task": {"type": task.value, "complexity": complexity.value},
        "budget": {"remaining_ratio": pressure.get("remaining_ratio", 1.0)},
        "provider": {"status": "ok"},
    }
    hits = evaluate(facts)
    quality_hold = op_mode in {OperatingMode.QUALITY, OperatingMode.MAX_QUALITY, OperatingMode.BEST}
    if any(hit.prefer == "local" for hit in hits) and preferred_provider is None and not quality_hold:
        route = minimal_route(task, complexity, resolved_budget)
        reasons_policy = [f"Policy {hit.id}: {hit.reason}" for hit in hits]
    else:
        reasons_policy = [f"Policy {hit.id}: {hit.reason}" for hit in hits]
    cost = _cost_preview(route.provider_id, route.model, user_text, task, complexity)
    optimized = cheapest_sufficient(
        user_text,
        task,
        complexity,
        current={"provider": route.provider_id, "model": route.model},
        operating_mode=op_mode.value,
    )
    comparison = compare_routes({"provider": route.provider_id, "model": route.model}, optimized)
    alert = pre_execution_alert(task, route.provider_id, route.model, cost)
    ctx = plan_context(task, complexity, task_tokens=estimate_tokens(user_text))
    graph = build_graph(task, user_text)
    agents = agent_count_policy(task, complexity, user_text)
    reasons = [
        f"{task.value} task, {complexity.value} complexity, {spec.quality} required quality",
        f"Operating mode {op_mode.value} with {spec.budget_sensitivity.replace('_', ' ')}",
        f"Quality floor {task_quality_floor(task, complexity):.2f}",
    ]
    if understanding.labels[1:]:
        reasons.append("Also classified as: " + ", ".join(understanding.labels[1:6]))
    if det is not None:
        reasons.append(f"Deterministic {det.kind} path — do not use AI")
        reasons.append("Premium reasoning unnecessary")
    if route.model in {"hq-offline"} or route.provider_id == "offline":
        reasons.append("Sufficient quality does not require a premium model")
    if spec.quality in {"low", "normal"} and spec.effort != "deep":
        reasons.append("No evidence that maximum reasoning is necessary")
    if skill_ids:
        reasons.append("Skills: " + ", ".join(skill_ids[:6]))
    reasons.extend(reasons_policy)
    duplicate = _duplicate(user_text)
    if duplicate:
        reasons.append(f"Possible duplicate (token overlap {duplicate['overlap']}); prefer cache reuse")
    escalation = "Stay on the selected route unless a named check fails."
    if should_escalate(quality=spec.quality, complexity=complexity, failed=False, tests_failed=False):
        escalation = "Quality is critical and complexity is high; a stronger model is already justified."
    else:
        escalation = "Escalate only if verification fails or architecture uncertainty remains."
    research = research_stages(spec.quality, spec.effort) if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH, TaskClass.COMPARISON, TaskClass.SYNTHESIS} else []
    confidence = 0.93 if det else (0.78 if spec.quality in {"low", "normal"} else 0.7)
    return TaskPlan(
        user_text=user_text,
        spec=spec.as_dict(),
        skills=skill_ids,
        route={
            "provider": route.provider_id,
            "model": route.model,
            "reason": route.reason,
            "rejected": route.rejected[:12],
            "profile": route.profile,
            "task_mode": task_mode_for(task).value,
            "explanation": route.explanation,
            "alternative": {"provider": optimized.get("provider"), "model": optimized.get("model"), "reason": optimized.get("reason")},
            "confidence": confidence,
        },
        cost=cost,
        reasons=reasons,
        escalation=escalation,
        duplicate=duplicate,
        research=research,
        playbook=playbook_policy_text(task, skill_ids),
        operating_mode=op_mode.value,
        understanding=understanding.as_dict(),
        labels=understanding.labels,
        gate=gate_from_plan(spec.quality, complexity, deterministic=det is not None),
        optimize=comparison,
        waste_alert=alert,
        forecast=forecast(user_text, task, complexity, {"provider": route.provider_id, "model": route.model}),
        policies=[{"id": hit.id, "reason": hit.reason, "effect": hit.effect} for hit in hits],
        graph=graph.as_dict(),
        context=ctx.as_dict(),
        agents=agents,
        confidence=confidence,
    )


def format_plan(plan: TaskPlan) -> str:
    spec = plan.spec
    route = plan.route
    cost = plan.cost
    ctx = plan.context or {}
    det = (plan.understanding or {}).get("deterministic")
    lines = [
        "TASK PLAN",
        plan.user_text,
        "",
        "CLASS",
        f"{spec.get('task_class')}  quality={spec.get('quality')}  effort={spec.get('effort')}",
        f"Labels: {', '.join(plan.labels) or spec.get('task_class')}",
        "",
        "SKILLS",
        _skill_line(plan.skills),
    ]
    if plan.skills:
        lines.append("Chain: " + " → ".join(plan.skills[:6]))
    lines.extend(
        [
            "",
            "CONTEXT",
            f"budget {ctx.get('budget') or '-'} tokens  remaining={ctx.get('remaining') or '-'}",
            "",
            "ROUTE",
            f"{route.get('model')} ({route.get('provider')})  {plan.operating_mode}",
        ]
    )
    if det:
        lines.append("TOOL ROUTE  AI usage: none")
    if plan.confidence is not None:
        lines.append(f"Confidence {int(float(plan.confidence) * 100)}%  (heuristic from path/class)")
    lines.extend(["", "WHY"])
    for item in plan.reasons[:6]:
        lines.append(f"- {item}")
    if plan.research:
        lines.extend(["", "Research funnel: " + " → ".join(plan.research)])
    gate = plan.gate or {}
    lines.extend(
        [
            "",
            "COMPLETION CONDITION:",
            f"{gate.get('required') or 'named check'} + review {gate.get('review_level') or 'passes'}",
        ]
    )
    from aihq.prompt_opt import context_efficiency, format_context_efficiency

    lines.extend(["", format_context_efficiency(context_efficiency(plan.as_dict()))])
    lines.append("")
    lines.append("ESTIMATED USAGE")
    basis = cost.get("basis") or "UNKNOWN"
    if cost.get("estimated_eur") is not None:
        extra = ""
        if cost.get("saving_pct_estimate") is not None:
            extra = f"  estimated saving vs priced premium {cost.get('saving_pct_estimate')}%"
        label = "Measured" if basis == "MEASURED" else "Estimated"
        lines.append(f"{label}: €{cost.get('estimated_eur')}  basis={basis}{extra}")
    else:
        lines.append("Cost basis unknown. Usage will still be tracked.")
        if cost.get("note"):
            lines.append(str(cost["note"]))
    if plan.forecast:
        from aihq.forecast import format_forecast

        lines.extend(["", format_forecast(plan.forecast)])
    if plan.waste_alert:
        lines.extend(["", "⚠ COST-AWARE ROUTING", str(plan.waste_alert.get("warning")), f"Suggested: {plan.waste_alert.get('suggested')}"])
    alt = (plan.route or {}).get("alternative") or {}
    if alt.get("model") and alt.get("model") != route.get("model"):
        lines.extend(["", f"Cheaper alternative: {alt.get('model')} — {alt.get('reason')}"])
    lines.extend(["", "[ENTER] execute  [R] re-route  [O] optimize  [P] prompt  [W] why  [C] cost  [S] skills  [X] cancel"])
    return "\n".join(lines)


def format_result(result) -> str:
    trace = result.trace
    explanation = trace.explanation or {}
    efficiency = explanation.get("efficiency") or {}
    lines = [
        "RESULT",
        f"path={trace.inference_path}  provider={result.provider}  model={result.model}",
        f"task={trace.task_class}  skills={', '.join(trace.skills or []) or '-'}",
        f"calls model={trace.model_calls} paid={trace.paid_calls} local={trace.local_calls} cache={trace.cache_hit}",
        f"cost basis={trace.cost_basis} reportable=€{trace.actual_cost_eur}",
    ]
    if trace.cost_basis != "MEASURED":
        lines.append("EUR is not an invoice unless basis=MEASURED.")
    if efficiency:
        lines.append(f"efficiency flags={efficiency.get('waste_flags') or []}")
    from aihq.observe import format_agent_report

    lines.extend(["", format_agent_report(trace.__dict__ if hasattr(trace, "__dict__") else {})])
    done = str(getattr(trace, "inference_path", "") or "") in {"deterministic", "cache", "transform"} or not getattr(trace, "error_attribution", None)
    if done and not getattr(trace, "error_attribution", None):
        lines.extend(["", "✓ stopping — task complete"])
    lines.extend(["", result.text.strip(), "", "[R] review  [N] new task  [W] why"])
    return "\n".join(lines)


def execute_plan(plan: TaskPlan, *, hq=None):
    from aihq.pipeline import Headquarters
    from aihq.types import OperatingMode

    engine = hq or Headquarters()
    try:
        mode = OperatingMode(plan.operating_mode)
    except ValueError:
        mode = None
    from aihq.sessions import checkpoint, create_session

    session = create_session(plan.user_text, plan=plan.as_dict())
    result = engine.run(plan.user_text, operating_mode=mode)
    checkpoint(session["id"], "executed", extra={"path": result.trace.inference_path, "model": result.model})
    return result


def plan_and_explain(user_text: str) -> str:
    plan = plan_task(user_text)
    return format_plan(plan) + "\n\n" + format_route_why(plan.as_dict())
