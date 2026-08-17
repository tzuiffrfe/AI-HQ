"""Human-readable traces. JSON is available; this is the default engineer view."""

from __future__ import annotations

from typing import Any


def format_why(raw: dict[str, Any]) -> str:
    intent = raw.get("intent") or {}
    cost_basis = raw.get("cost_basis") or "UNKNOWN"
    measured = raw.get("measured_cost_eur")
    estimated = raw.get("estimated_cost_eur")
    cost_line = f"basis={cost_basis} measured={measured} estimated={estimated} reportable={raw.get('actual_cost_eur')}"
    if cost_basis != "MEASURED":
        cost_line += "  (not an invoice; do not claim euro savings)"
    lines = [
        f"task={raw.get('task_class')} work={raw.get('coding_work') or '-'} complexity={raw.get('complexity')}",
        f"goal={intent.get('actual_goal')}",
        f"concern={intent.get('underlying_concern')}",
        f"route={raw.get('provider')} {raw.get('model')} path={raw.get('inference_path')} mode={raw.get('economy_mode')}",
        f"why={raw.get('gate_reason')}",
        f"rejected={raw.get('rejected_routes')}",
        f"quality_floor={raw.get('quality_floor')} skills={raw.get('skills')}",
        f"memory={raw.get('memories')} skipped={raw.get('memory_skipped')}",
        f"tools={raw.get('tools_used')} cache={raw.get('cache_hit')}",
        f"prompt={raw.get('prompt_version')} layers={raw.get('prompt_layers')} dropped={raw.get('prompt_dropped')} conflicts={raw.get('prompt_conflicts')} tokens_est={raw.get('prompt_tokens_est')}",
        f"calls model={raw.get('model_calls')} paid={raw.get('paid_calls')} free={raw.get('free_calls')} local={raw.get('local_calls')}",
        f"tokens in={raw.get('tokens_in')} cached={raw.get('cached_tokens')} out={raw.get('tokens_out')} reasoning={raw.get('reasoning_tokens')}",
        f"cost {cost_line}",
        f"judge={raw.get('judged')} rewrite={raw.get('rewrite_performed')} reasons={raw.get('rewrite_reasons')}",
        f"validation={raw.get('error_attribution')} confidence={raw.get('confidence')}",
        f"latency_ms={raw.get('stage_ms')}",
    ]
    explanation = raw.get("explanation") or {}
    if explanation:
        lines.append(
            f"router task={explanation.get('task')} selected={explanation.get('selected')} "
            f"why={explanation.get('why')} fallback={explanation.get('fallback')} mode={explanation.get('mode')} "
            f"tier={explanation.get('tier')}"
        )
        rejected = explanation.get("rejected") or raw.get("rejected_routes") or []
        if rejected:
            lines.append("rejected=" + "; ".join(str(item) for item in rejected[:8]))
    timeline = format_timeline(raw)
    if timeline:
        lines.extend(["", timeline])
    return "\n".join(lines)


def format_timeline(raw: dict[str, Any]) -> str:
    stages = raw.get("stage_ms") or {}
    events = raw.get("timeline") or raw.get("events") or []
    lines = ["TRACE"]
    if events:
        for event in events[:24]:
            if isinstance(event, dict):
                stamp = event.get("at") or event.get("ts") or ""
                name = event.get("name") or event.get("stage") or "event"
                ok = "✓" if event.get("ok", True) else "✗"
                lines.append(f"{stamp}  {name:<22} {ok}")
            else:
                lines.append(str(event))
    elif isinstance(stages, dict) and stages:
        elapsed = 0.0
        order = ("classify", "deterministic", "skills", "context", "route", "execute", "verify", "economy")
        keys = [key for key in order if key in stages] + [key for key in stages if key not in order]
        for key in keys:
            try:
                elapsed += float(stages[key] or 0)
            except (TypeError, ValueError):
                pass
            lines.append(f"{key:<22} ✓  {stages[key]} ms")
        lines.append(f"elapsed_ms={elapsed}")
    else:
        path = raw.get("inference_path") or "-"
        lines.append(f"classify              ✓  {raw.get('task_class') or '-'}")
        if path in {"deterministic", "offline", "cache"}:
            lines.append("deterministic check   ✓")
        lines.append(f"route                 ✓  {raw.get('provider')} {raw.get('model')}")
        lines.append(f"execute               ✓  path={path}")
        lines.append("record economy        ✓")
    return "\n".join(lines)


def format_agent_report(raw: dict[str, Any]) -> str:
    steps = raw.get("model_calls")
    tools = raw.get("tools_used") or raw.get("tool_calls")
    retries = raw.get("retries")
    escalations = raw.get("escalations") or raw.get("rewrite_performed")
    tokens_in = raw.get("tokens_in")
    cached = raw.get("cached_tokens")
    elapsed = raw.get("stage_ms")
    time_ms = None
    if isinstance(elapsed, dict) and elapsed:
        try:
            time_ms = round(sum(float(v or 0) for v in elapsed.values()), 1)
        except (TypeError, ValueError):
            time_ms = None
    tool_n = len(tools) if isinstance(tools, list) else tools
    esc = escalations if not isinstance(escalations, bool) else (1 if escalations else 0)
    lines = [
        "AGENT REPORT",
        f"{_cell(steps)} steps",
        f"{_cell(tool_n)} tool calls",
        f"{_cell(esc)} escalation",
        f"{_cell(retries)} duplicate retries",
        f"context in={_cell(tokens_in)} cached={_cell(cached)}",
        f"time_ms={_cell(time_ms)}",
        f"cost basis={raw.get('cost_basis') or 'UNKNOWN'}",
    ]
    if raw.get("cost_basis") != "MEASURED":
        lines.append("EUR omitted unless MEASURED. No invented cost.")
    if str(raw.get("inference_path") or "") in {"deterministic", "cache", "transform"}:
        lines.append("tests/tool path completed without a billed model")
    return "\n".join(lines)


def _cell(value: Any) -> str:
    return "—" if value is None or value == "" else str(value)


def format_cost_trace(raw: dict[str, Any] | None = None) -> str:
    if raw is None:
        import json

        from aihq.paths import TRACE_DIR

        latest = TRACE_DIR / "latest.json"
        if not latest.exists():
            return "WHY WAS THIS MORE EXPENSIVE?\nNo trace yet."
        try:
            raw = json.loads(latest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return "WHY WAS THIS MORE EXPENSIVE?\nTrace unreadable."
    reasons: list[str] = []
    tokens_in = raw.get("tokens_in") or raw.get("prompt_tokens_est")
    if tokens_in:
        try:
            if float(tokens_in) >= 4000:
                label = "MEASURED" if raw.get("tokens_in") is not None else "ESTIMATED"
                reasons.append(f"long context ({tokens_in} tokens in)  [{label}]")
        except (TypeError, ValueError):
            pass
    model = str(raw.get("model") or "")
    if any(token in model.lower() for token in ("sol", "opus", "gpt-5", "premium")):
        reasons.append(f"premium model ({model})")
    if int(raw.get("paid_calls") or 0) > 1:
        reasons.append(f"multiple paid calls ({raw.get('paid_calls')})")
    if "retry" in str(raw.get("error_attribution") or "").lower() or int(raw.get("retries") or 0):
        reasons.append("retries")
    if int(raw.get("agents") or 0) > 1:
        reasons.append("parallel agents")
    tools = raw.get("tools_used") or []
    if isinstance(tools, list) and len(tools) >= 6:
        reasons.append(f"tool overhead ({len(tools)} tools)")
    if str(raw.get("task_class") or "") in {"research", "deep_research"}:
        reasons.append("research breadth")
    basis = raw.get("cost_basis") or "UNKNOWN"
    lines = [
        "WHY WAS THIS MORE EXPENSIVE?",
        f"route={raw.get('provider')} {raw.get('model')}  path={raw.get('inference_path')}",
        f"cost basis={basis}",
        "",
    ]
    if reasons:
        lines.append("Drivers:")
        for item in reasons:
            lines.append(f"• {item}")
    else:
        lines.append("No expensive-path drivers recorded on the last trace.")
        lines.append("If EUR is UNKNOWN, HQ will not invent a reason that looks like an invoice.")
    if basis != "MEASURED":
        lines.append("")
        lines.append("EUR is not claimed. This is a usage-shape explanation.")
    return "\n".join(lines)
