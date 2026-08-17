"""Stdlib terminal rendering. No extra TUI dependency."""

from __future__ import annotations

import re
import shutil
from typing import Any

from aihq.dashboard import dashboard_state, suggested_action
from aihq.product import format_status_bar
from aihq.theme import IDENTITY, PIPELINE, TAGLINE, color_enabled, glyph, paint

_ANSI_RE = re.compile(r"\033\[[0-9;]*m")


def term_size() -> tuple[int, int]:
    try:
        size = shutil.get_terminal_size(fallback=(78, 24))
    except OSError:
        return 78, 24
    width = max(48, min(120, int(size.columns or 78)))
    height = max(12, int(size.lines or 24))
    return width, height


def box(title: str, lines: list[str], width: int | None = None) -> str:
    if width is None:
        width, _ = term_size()
    inner = width - 2
    if title:
        top = "╭" + _fit(f" {title} ", inner, fill="─") + "╮"
    else:
        top = "╭" + ("─" * inner) + "╮"
    body: list[str] = []
    for line in lines:
        if line == "─":
            body.append("├" + ("─" * inner) + "┤")
        else:
            body.append(f"│{_fit(line, inner)}│")
    bottom = "╰" + ("─" * inner) + "╯"
    return "\n".join([top, *body, bottom])


def _fit(text: str, width: int, fill: str = " ") -> str:
    text = text.replace("\t", " ")
    visible = _visible_len(text)
    if visible > width:
        return _truncate(text, width)
    return text + (fill * (width - visible))


def _visible_len(text: str) -> int:
    return len(_ANSI_RE.sub("", text))


def _truncate(text: str, width: int) -> str:
    if _visible_len(text) <= width:
        return text
    buf = []
    visible = 0
    i = 0
    while i < len(text) and visible < width - 1:
        if text[i] == "\033":
            end = text.find("m", i)
            if end == -1:
                break
            buf.append(text[i : end + 1])
            i = end + 1
            continue
        buf.append(text[i])
        visible += 1
        i += 1
    return "".join(buf) + "…"


def _money(value: Any) -> str:
    try:
        return f"{float(value or 0):.2f}"
    except (TypeError, ValueError):
        return "0.00"


def _spark(values: list[float], width: int = 16) -> str:
    if not values:
        return ""
    blocks = "▁▂▃▄▅▆▇█"
    hi = max(values) or 1.0
    return "".join(blocks[min(7, int(v / hi * 7))] for v in values[-width:])


def _header_line(mode: str, status: str, *, color: bool) -> str:
    left = paint(IDENTITY, "title", enabled=color)
    right = f"{mode}  {paint(glyph('ok') + ' ' + status, 'ok', enabled=color)}"
    pad = max(1, 74 - _visible_len(left) - _visible_len(right))
    return left + (" " * pad) + right


def render_dashboard(state: dict[str, Any] | None = None, *, last_plan: dict[str, Any] | None = None) -> str:
    state = state or dashboard_state()
    color = color_enabled()
    today = state.get("today") or {}
    usage = state.get("usage") or {}
    remaining = (state.get("budget") or {}).get("limits") or {}
    monthly = remaining.get("monthly_eur")
    daily_cap = remaining.get("daily_eur")
    used_m = float((state.get("spend") or {}).get("month") or 0)
    used_d = float(today.get("measured_eur") or 0)
    if monthly not in (None, "", 0, "null"):
        try:
            cap = float(monthly)
            left = cap - used_m
            budget_line = f"€{_money(cap)} / month     €{_money(used_m)} used     €{_money(max(0, left))} remaining"
        except (TypeError, ValueError):
            budget_line = f"uncapped month   €{_money(used_d)} measured today"
    elif daily_cap not in (None, "", 0, "null"):
        budget_line = f"€{_money(daily_cap)} daily cap   €{_money(used_d)} measured today"
    else:
        budget_line = f"uncapped   €{_money(used_d)} measured today"
    mode = state.get("budget_mode") or "-"
    status = "READY"
    score = state.get("hq_score") or {}
    eff = usage.get("efficiency_score")
    quality = score.get("quality")
    health_ok = state.get("health_ok")
    health_total = state.get("health_total") or 0
    health_txt = f"{health_ok}/{health_total}" if health_total else "unmeasured"
    local = state.get("local") or {}
    header_line = _header_line(str(mode), status, color=color)
    eff_txt = str(eff) if eff is not None else "unmeasured"
    quality_txt = str(quality) if quality is not None else "unmeasured"
    lines = [
        header_line,
        TAGLINE,
        "─",
        "BUDGET                          EFFICIENCY                 SYSTEM",
        f"{budget_line}",
        f"score {eff_txt:>10} / 100          quality {quality_txt:<12} {health_txt} configured",
        f"LOCAL  {local.get('ready', 0)}/{local.get('total', 0)} ready            PROVIDERS  {health_ok}/{health_total} configured  (live unknown until --live)",
        "─",
    ]
    pressure = (state.get("budget") or {}).get("actions") or []
    if pressure:
        lines.append("⚠ BUDGET PRESSURE")
        for action in pressure[:3]:
            lines.append(str(action))
        lines.append("─")
    if last_plan:
        spec = last_plan.get("spec") or {}
        route = last_plan.get("route") or {}
        cost = last_plan.get("cost") or {}
        lines.append("CURRENT TASK")
        lines.append(f"> {last_plan.get('user_text')}")
        lines.append("")
        lines.append("ROUTE")
        lines.append(f"{route.get('model')} · {spec.get('task_class')} · {', '.join((last_plan.get('skills') or [])[:3]) or 'no skill'}")
        if route.get("confidence") is not None:
            lines.append(f"Confidence {int(float(route['confidence']) * 100)}%  (heuristic from path/class, not a vendor score)")
        basis = cost.get("basis") or "UNKNOWN"
        if cost.get("estimated_eur") is not None:
            label = "Measured" if basis == "MEASURED" else "Estimated"
            lines.append(f"{label}: €{cost.get('estimated_eur')}  ({basis})")
        else:
            lines.append(f"Cost basis unknown. Usage will still be tracked. ({basis})")
        lines.append("")
        lines.append("WHY")
        for reason in (last_plan.get("reasons") or [])[:3]:
            lines.append(reason)
        if last_plan.get("escalation"):
            lines.append(str(last_plan.get("escalation")))
        alert = last_plan.get("waste_alert")
        if alert:
            lines.append("")
            lines.append("⚠ " + str(alert.get("warning")))
    else:
        lines.append("COACH")
        lines.append("[N] Do I need AI?     [P] Optimize a prompt     [A] Audit my workflow")
        lines.append("─")
        lines.append("ASK HQ")
        lines.append("> Ask HQ anything.")
        lines.append("")
        lines.append("AI HQ will decide:")
        lines.append(PIPELINE)
        lines.append("")
        lines.append("CURRENT TASK")
        lines.append("(type a task to plan; nothing runs yet)")
        lines.append("")
        lines.append("NEXT")
        lines.append(suggested_action(state))
    lines.append("─")
    recent = state.get("recent") or []
    width, height = term_size()
    if height >= 20:
        lines.append("RECENT")
        if recent:
            for row in recent[:4]:
                mark = "✓" if row.get("ok", True) else "✗"
                eur = row.get("eur")
                money = f"€{eur}" if eur is not None else row.get("basis") or "UNKNOWN"
                lines.append(f"{mark} {row.get('task')}   {row.get('model')}   {money}   {row.get('path')}")
        else:
            latest = state.get("latest")
            if latest:
                lines.append(f"✓ {latest.get('task')}   {latest.get('model')}   {latest.get('cost_basis')}   {latest.get('path')}")
            else:
                lines.append("(none yet)")
        lines.append("─")
    lines.append(format_status_bar(state))
    width, height = term_size()
    if width < 60:
        lines.append("[N] need  [P] prompt  [A] audit  [K]  [Q]")
    elif last_plan:
        lines.append("[Enter] run   [W] why   [R] route   [O] optimize   [P] prompt   [K] commands   [?] help   [Q] quit")
    else:
        lines.append("[N] need AI   [P] prompt   [A] audit   [K] commands   [?] help   [Q] quit")
    return box("", lines)


def help_text() -> str:
    return f"""{IDENTITY} — {PIPELINE}

COACH (no model call, no API keys)
  n / need       do I need AI?
  p / prompt     prompt optimizer
  a / audit      workflow audit
  context        compress pasted context
  inspect        inspect a pasted AI response
  coach          one or two habit improvements
  stack          recorded providers/models
  recipes        coding / research / learning / …
  missions       evidence-backed goals (no XP)
  compile        research → plan → implement → test → verify
  cheap / best   cheapest sufficient / best reasonable quality
  experiment     local / cheap / balanced / premium

PLAN
  type a task     classify → skills → route → cost preview → WHY
  route / 2       plan only

k / palette  command palette
demo         need | prompt | audit | project
showcase     GitHub-ready walkthrough
help         product help
quit         exit
"""


def contextual_footer(awaiting: str | None, *, has_plan: bool) -> str:
    if awaiting == "confirm":
        return "[Enter] execute   [W] why   [R] reroute   [O] optimize   [P] prompt   [C] cost   [X] cancel"
    if awaiting == "optimize":
        return "[Enter] use optimized   [N] keep current   [W] why"
    if awaiting == "prompt":
        return "[Enter] use improved   [C] concise   [A] coding-agent   [R] reasoning   [N] keep"
    if awaiting in {"need-in", "prompt-in", "context-in", "inspect-in", "compile-in"}:
        return "[Enter] analyze   [Q] back"
    if awaiting == "palette":
        return "type an action name   [Esc] back"
    if awaiting in {"ask", "route"}:
        return "[Enter] plan   [Esc] back"
    if awaiting == "showcase":
        return "[S] save report   [M] markdown   [Q] quit"
    if awaiting == "onboard":
        return "[1] need AI   [2] prompt   [3] audit   [Enter] home   [Q] quit"
    if has_plan:
        return "[Enter] home   [W] why   [T] trace   [O] optimize   [P] prompt   [K] commands   [Q] quit"
    return "[N] need AI   [P] prompt   [A] audit   [K] commands   [?] help   [Q] quit"
