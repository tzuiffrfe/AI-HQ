from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aihq.learning import summarize_outcomes
from aihq.paths import MODEL_SCORES, ORCHESTRATOR_CONFIG, PROVIDER_REGISTRY, ROOT
from aihq.types import BudgetPolicy, Complexity, TaskClass

if str(ROOT / "orchestrator") not in sys.path:
    sys.path.insert(0, str(ROOT / "orchestrator"))

from ai_router import build_route, infer_class, load_state  # type: ignore  # noqa: E402


TASK_TO_LEGACY_MODE = {
    TaskClass.CASUAL: "FAST",
    TaskClass.CONVERSATION: "FAST",
    TaskClass.BRAINSTORM: "BUILD",
    TaskClass.CREATIVE: "BUILD",
    TaskClass.RESEARCH: "RESEARCH",
    TaskClass.DEEP_RESEARCH: "RESEARCH",
    TaskClass.CODING: "BUILD",
    TaskClass.DEBUGGING: "HARD",
    TaskClass.ARCHITECTURE: "DEEP",
    TaskClass.PLANNING: "BUILD",
    TaskClass.SUMMARIZATION: "REVIEW",
    TaskClass.AGENTIC_EXECUTION: "DEEP",
    TaskClass.DATA_ANALYSIS: "BUILD",
    TaskClass.CLASSIFICATION: "FAST",
    TaskClass.EXTRACTION: "FAST",
    TaskClass.TRANSLATION: "FAST",
    TaskClass.TRIVIAL: "FAST",
    TaskClass.EXPLANATION: "FAST",
    TaskClass.CALCULATION: "FAST",
    TaskClass.LOOKUP: "FAST",
    TaskClass.TRANSFORMATION: "FAST",
    TaskClass.WRITING: "BUILD",
    TaskClass.REFACTORING: "BUILD",
    TaskClass.TESTING: "BUILD",
    TaskClass.SECURITY: "DEEP",
    TaskClass.DEPENDENCY_ANALYSIS: "BUILD",
    TaskClass.DOCUMENTATION: "REVIEW",
    TaskClass.SYNTHESIS: "RESEARCH",
    TaskClass.COMPARISON: "RESEARCH",
    TaskClass.LEARNING: "BUILD",
    TaskClass.HARDWARE: "DEEP",
    TaskClass.ELECTRONICS: "DEEP",
    TaskClass.ROBOTICS: "DEEP",
    TaskClass.GAME_DEVELOPMENT: "BUILD",
    TaskClass.UI_UX: "BUILD",
    TaskClass.IMAGE_ANALYSIS: "BUILD",
    TaskClass.DOCUMENT_ANALYSIS: "REVIEW",
    TaskClass.REPOSITORY_ANALYSIS: "BUILD",
    TaskClass.AUTOMATION: "BUILD",
    TaskClass.LOCAL_OFFLINE: "FAST",
}


@dataclass
class RouteDecision:
    task_class: TaskClass
    legacy_route: dict[str, Any]
    provider_id: str
    model: str
    reason: str
    fallback_provider: str
    fallback_model: str
    budget: BudgetPolicy
    thinker_model: str | None
    communicator_model: str | None
    rejected: list[str]
    score: float = 0.0
    profile: str = ""
    fallbacks: list[str] = field(default_factory=list)
    explanation: dict[str, Any] = field(default_factory=dict)


_STATE_CACHE: dict[str, Any] = {"stamp": None, "state": None}


def _cached_state() -> tuple[dict[str, Any], dict[str, Any]]:
    """load_state() parses two JSON files; routing calls it per request. Cache
    keyed on file mtimes so registry edits still take effect immediately."""
    try:
        stamp = (ORCHESTRATOR_CONFIG.stat().st_mtime_ns, PROVIDER_REGISTRY.stat().st_mtime_ns)
    except OSError:
        return load_state()
    if _STATE_CACHE["state"] is not None and _STATE_CACHE["stamp"] == stamp:
        return _STATE_CACHE["state"]
    state = load_state()
    _STATE_CACHE["stamp"] = stamp
    _STATE_CACHE["state"] = state
    return state


def legacy_route(task: str, task_class: TaskClass, budget: BudgetPolicy) -> dict[str, Any]:
    _, registry = _cached_state()
    policy = {
        BudgetPolicy.CHEAP: "FREE_PREFERRED",
        BudgetPolicy.BALANCED: "BALANCED",
        BudgetPolicy.QUALITY: "QUALITY_FIRST",
        BudgetPolicy.MAXIMUM_QUALITY: "PREMIUM_ONLY",
    }[budget]
    mode = TASK_TO_LEGACY_MODE.get(task_class, "BUILD")
    return build_route(task, mode, policy, registry)


def minimal_route(task_class: TaskClass, complexity: Complexity, budget: BudgetPolicy) -> RouteDecision:
    """Stub when gates or amplification resolve before model routing."""
    return RouteDecision(
        task_class=task_class,
        legacy_route={},
        provider_id="offline",
        model="hq-offline",
        reason="Routing skipped: non-model inference path.",
        fallback_provider="offline",
        fallback_model="hq-offline",
        budget=budget,
        thinker_model=None,
        communicator_model="hq-offline",
        rejected=["Routing skipped: gate or amplification resolved without model path."],
        explanation={
            "routing_skipped": True,
            "task": task_class.value,
            "complexity": complexity.value,
            "selected": "hq-offline",
            "provider": "offline",
            "why": "Routing skipped: non-model inference path.",
        },
    )


def select_route(
    user_text: str,
    task_class: TaskClass,
    complexity: Complexity,
    budget: BudgetPolicy,
    preferred_provider: str | None = None,
    *,
    operating_mode: str | None = None,
    live_codex_models: list[str] | None = None,
    profile: str | None = None,
    preview: bool = False,
) -> RouteDecision:
    from aihq.capabilities import (
        choose_cheapest_capable_model,
        choose_cheapest_reliable_model,
        choose_expected_value_model,
        choose_max_quality_model,
        task_quality_floor,
    )
    from aihq.types import OperatingMode

    rejected: list[str] = []
    legacy = legacy_route(user_text, task_class, budget)
    provider = preferred_provider or str(legacy.get("selectedProvider") or "offline")
    model = str(legacy.get("selectedModel") or "hq-offline")
    if provider in {"UNKNOWN", "subscription"}:
        provider = "offline" if budget == BudgetPolicy.CHEAP else "codex" if task_class in {TaskClass.DEBUGGING, TaskClass.ARCHITECTURE, TaskClass.AGENTIC_EXECUTION} else "offline"
        if provider == "codex":
            model = str(legacy.get("selectedModel") or "gpt-5.6-sol")
        else:
            model = "hq-offline"
    learned = summarize_outcomes() if preferred_provider is None else {}
    multipliers = learned.get("multipliers") or {}
    if preferred_provider is None and budget != BudgetPolicy.MAXIMUM_QUALITY:
        if provider in multipliers and multipliers[provider] < 0.9 and "offline" in multipliers:
            if multipliers.get("offline", 1.0) >= multipliers[provider]:
                reason = f"{legacy.get('why')} Learned multiplier {multipliers[provider]:.2f} favors a cheaper healthy engine."
            else:
                reason = str(legacy.get("why") or "HQ routing")
        else:
            reason = str(legacy.get("why") or "HQ routing")
    else:
        reason = str(legacy.get("why") or "HQ routing")
    mode = OperatingMode(operating_mode) if operating_mode else None
    if mode == OperatingMode.CHEAP:
        mode = OperatingMode.ULTRA_FREE
    if mode == OperatingMode.PRIVATE:
        mode = OperatingMode.LOCAL
    learned_mult = multipliers if preferred_provider is None else {}
    floor = task_quality_floor(task_class, complexity)
    prefer_fast = operating_mode == OperatingMode.FAST.value
    if prefer_fast and preferred_provider is None:
        rejected.append("Slow engines deprioritized: FAST mode.")
    from aihq.budgetctl import budget_pressure

    pressure = budget_pressure(complexity=complexity.value)
    if pressure.get("actions") and preferred_provider is None:
        rejected.extend(str(item) for item in pressure["actions"])
    if mode in {OperatingMode.FREE, OperatingMode.ULTRA_FREE, OperatingMode.FAST} and preferred_provider is None and mode != OperatingMode.FAST:
        rejected.append("Paid rejected: operating mode blocks billed engines.")
        cheapest = choose_cheapest_reliable_model(task_class, floor, paid_ok=False, multipliers=learned_mult) or choose_cheapest_capable_model(
            task_class, [], 0.0, paid_ok=False
        )
        provider = str((cheapest or {}).get("provider") or "offline")
        model = str((cheapest or {}).get("id") or "hq-offline")
        reason = f"{reason} Economy {mode.value}: paid blocked; cheapest reliable free/local {model} (floor {floor:.2f})."
    elif mode == OperatingMode.FREE_MAX and preferred_provider is None:
        rejected.append("Paid rejected: free_max uses deterministic + local + legitimate free only.")
        local = _measured_local(user_text, task_class, complexity, min(floor, 0.45))
        if local:
            provider = str(local.get("runtime_provider") or "offline")
            model = str(local.get("model") or "hq-offline")
            reason = f"{reason} FREE_MAX selected measured local {model} with quality amplification."
        else:
            cheapest = choose_cheapest_reliable_model(task_class, floor, paid_ok=False, multipliers=learned_mult) or choose_cheapest_capable_model(
                task_class, [], 0.0, paid_ok=False
            )
            provider = str((cheapest or {}).get("provider") or "offline")
            model = str((cheapest or {}).get("id") or "hq-offline")
            reason = f"{reason} FREE_MAX: no promoted local; free catalog {model}."
    elif mode == OperatingMode.LOCAL and preferred_provider is None:
        rejected.append("Cloud rejected: local mode uses deterministic, cache, and local models only.")
        local = _measured_local(user_text, task_class, complexity, min(floor, 0.4))
        if local:
            provider = str(local.get("runtime_provider") or "offline")
            model = str(local.get("model") or "hq-offline")
            reason = f"{reason} Local mode selected measured {model} for {task_class.value} (floor {min(floor, 0.4):.2f})."
        else:
            provider = "offline"
            model = "hq-offline"
            reason = f"{reason} Local mode: no measured local model clears the task floor → offline."
    elif mode in {
        OperatingMode.UNLIMITED_LOCAL,
        OperatingMode.LOCAL_QUALITY,
        OperatingMode.LOCAL_FAST,
        OperatingMode.LOCAL_MAX,
        OperatingMode.QWEN,
        OperatingMode.MUSE,
        OperatingMode.UNSLOTH,
    } and preferred_provider is None:
        from aihq.local_optimizer import schedule_model

        rejected.append("Paid rejected: unlimited-local profile blocks billed engines.")
        force = {
            OperatingMode.QWEN: "qwen",
            OperatingMode.MUSE: "muse",
            OperatingMode.LOCAL_FAST: None,
        }.get(mode)
        start_local = not preview
        if mode == OperatingMode.UNSLOTH:
            from aihq.local_setup import unsloth_status

            us = unsloth_status() if start_local else {"running": False}
            if us.get("running"):
                provider = "local-unsloth"
                model = "unsloth-local"
                reason = f"{reason} Unsloth mode: studio endpoint active."
            else:
                sched = schedule_model(task_class, complexity, force=force, interactive=start_local, preview=preview)
                provider = str(sched.get("provider") or "local-llamacpp")
                model = str(sched.get("model") or "hq-offline")
                reason = f"{reason} Unsloth not running; fell back to {model} ({sched.get('reason')})."
        else:
            sched = schedule_model(task_class, complexity, force=force, interactive=start_local, preview=preview)
            if sched.get("action") == "run":
                provider = str(sched.get("provider") or "local-llamacpp")
                model = str(sched.get("model") or "hq-offline")
                reason = f"{reason} {mode.value} mode → {model} ({sched.get('reason')})."
            else:
                provider = "offline"
                model = "hq-offline"
                reason = f"{reason} {mode.value} mode: scheduler queued {sched.get('target')}."
    elif mode == OperatingMode.MAX_QUALITY and preferred_provider is None:
        best = choose_max_quality_model(task_class, paid_ok=True)
        if best:
            if str(best.get("provider")) != "offline" and complexity == Complexity.SIMPLE:
                rejected.append(f"Max-quality {best.get('id')} skipped: simple task stays local.")
            else:
                provider = str(best.get("provider") or provider)
                model = str(best.get("id") or model)
                reason = f"{reason} Max-quality overlay selected {model}."
    elif mode == OperatingMode.FAST and preferred_provider is None:
        from aihq.score import required_capabilities, score_model
        from aihq.capabilities import capability_table
        from aihq.telemetry import health_for

        needed = required_capabilities(task_class, user_text)
        scored: list[tuple[float, dict]] = []
        for row in capability_table().get("models") or []:
            if row.get("auto_route") is False:
                continue
            if not row.get("free"):
                continue
            health = health_for(str(row.get("provider") or ""), str(row.get("id") or ""))
            if health.get("disabled"):
                rejected.append(f"{row.get('id')} temporarily disabled ({health.get('success')} success).")
                continue
            scored.append((score_model(row, task=task_class, complexity=complexity, needed=needed, prefer_fast=True, health=health), row))
        scored.sort(key=lambda item: item[0], reverse=True)
        if scored:
            provider = str(scored[0][1].get("provider") or "offline")
            model = str(scored[0][1].get("id") or "hq-offline")
            reason = f"{reason} FAST overlay selected {model} (score {scored[0][0]:.2f})."
        else:
            provider = "offline"
            model = "hq-offline"
            reason = f"{reason} FAST overlay: no capable free model → offline."
    elif mode == OperatingMode.BEST and preferred_provider is None:
        from aihq.economy import policy as economy_policy
        from aihq.optimize import choose_best_available

        spillover = bool((economy_policy() or {}).get("paid_spillover"))
        paid_ok = spillover and bool(pressure.get("paid_ok", True)) and not pressure.get("local_only")
        privacy = operating_mode == OperatingMode.PRIVATE.value
        pick, skip, tier = choose_best_available(
            task_class,
            complexity,
            user_text,
            paid_ok=paid_ok,
            privacy=privacy,
            prefer_fast=False,
            floor=floor,
        )
        for item in skip:
            rejected.append(f"{item.get('id')}: {item.get('reason')}")
        if pick:
            provider = str(pick.get("provider") or "offline")
            model = str(pick.get("id") or "hq-offline")
            reason = f"{reason} BEST overlay selected {model} (tier {tier}, floor {floor:.2f})."
        else:
            provider = "offline"
            model = "hq-offline"
            reason = f"{reason} BEST overlay: no capable policy-allowed model → offline."
        local = _measured_local(user_text, task_class, complexity, floor)
        if local and (not pick or pick.get("free")):
            provider = str(local.get("runtime_provider") or provider)
            model = str(local.get("model") or model)
            reason = f"{reason} Measured local {model} used for BEST."
    elif mode in {OperatingMode.SMART, OperatingMode.BALANCED} and preferred_provider is None and complexity == Complexity.SIMPLE:
        rejected.append("Frontier rejected: simple task does not meet the quality-spend bar.")
        rejected.append("Paid reasoning rejected: deterministic/local path is enough.")
        provider = "offline"
        model = "hq-offline"
        reason = f"{reason} Economy smart: simple task → local, paid reasoning unnecessary."
    elif mode in {OperatingMode.SMART, OperatingMode.BALANCED} and preferred_provider is None:
        # 4.2: SMART overlay collapsed to cheapest reliable capable. EV matched this pick
        # on the free catalog; keeping both formulas was unused complexity.
        pick = choose_cheapest_reliable_model(task_class, floor, paid_ok=False, multipliers=learned_mult) or choose_cheapest_capable_model(
            task_class, [], floor, paid_ok=False
        )
        if pick:
            provider = str(pick.get("provider") or provider)
            model = str(pick.get("id") or model)
            reason = f"{reason} Simple-smart overlay selected cheapest reliable {model} (floor {floor:.2f})."
        else:
            rejected.append(f"No free/local model clears quality floor {floor:.2f}; paid spillover remains off.")
            provider = "offline"
            model = "hq-offline"
            reason = f"{reason} Floor unmet without spillover → local {model}."
        local = _measured_local(user_text, task_class, complexity, floor)
        if local:
            provider = str(local.get("runtime_provider") or provider)
            model = str(local.get("model") or model)
            reason = f"{reason} Measured local {model} clears the task floor."
    elif mode == OperatingMode.QUALITY and preferred_provider is None:
        paid_ok = bool(pressure.get("paid_ok", True))
        value = choose_expected_value_model(task_class, floor, paid_ok=paid_ok, multipliers=learned_mult)
        if value and (value.get("free") or complexity == Complexity.COMPLEX):
            provider = str(value.get("provider") or provider)
            model = str(value.get("id") or model)
            reason = f"{reason} Quality overlay selected {model} (floor {floor:.2f})."
    if pressure.get("local_only") and preferred_provider is None and provider not in {"offline", "local-ollama", "local-unsloth", "local-llamacpp", "local-openai"}:
        provider = "offline"
        model = "hq-offline"
        reason = f"{reason} Budget ceiling forced local {model}."
    if profile and preferred_provider is None:
        from aihq.yamlutil import load_yaml_file
        from aihq.paths import ROUTING_PROFILES_PATH

        catalog = load_yaml_file(ROUTING_PROFILES_PATH) if ROUTING_PROFILES_PATH.exists() else {}
        spec = (catalog.get("profiles") or {}).get(profile) or {}
        if spec:
            family = str(spec.get("family") or "")
            local_only = bool(spec.get("local_only"))
            from aihq.capabilities import capability_table

            matches = []
            for row in capability_table().get("models") or []:
                blob = f"{row.get('id')} {row.get('provider')} {row.get('family') or ''} {row.get('catalog_id') or ''}".lower()
                if family and family not in blob:
                    continue
                if local_only and not (row.get("free") or str(row.get("provider") or "").startswith(("offline", "local"))):
                    continue
                matches.append(row)
            if matches:
                matches.sort(key=lambda row: (0 if row.get("auto_route") is not False else 1, 0 if str(row.get("provider") or "").startswith("local") else 1))
                provider = str(matches[0].get("provider") or provider)
                model = str(matches[0].get("id") or model)
                reason = f"{reason} Profile {profile} resolved to {model}."
            else:
                rejected.append(f"Profile {profile} has no live/catalog match; kept {model}.")
    if live_codex_models and provider == "codex" and model not in live_codex_models:
        rejected.append(f"Catalog lists {len(live_codex_models)} Codex ids; {model} is not auto-swapped to an untested discovery.")
    thinker = None
    communicator = "hq-offline"
    from aihq.thinking import select_thinker
    from aihq.model_team import plan_model_team

    think_plan = select_thinker(task_class, complexity, primary_model=model, difficulty=complexity.value, user_text=user_text)
    team_plan = plan_model_team(task_class, complexity, mode or OperatingMode.SMART, primary_model=model, primary_provider=provider)
    if think_plan.thinker_model and think_plan.budget.value not in {"none", "minimal"}:
        thinker = think_plan.thinker_model
    elif complexity == Complexity.COMPLEX and mode in {OperatingMode.QUALITY, OperatingMode.MAX_QUALITY}:
        thinker = model
    explanation = {
        "task": task_class.value,
        "complexity": complexity.value,
        "selected": model,
        "provider": provider,
        "why": reason,
        "fallback": "offline / hq-offline",
        "profile": profile or "",
        "mode": getattr(mode, "value", operating_mode),
        "floor": floor,
        "rejected": rejected[:12],
        "thinking": think_plan.to_dict(),
        "model_team": team_plan.to_dict(),
        "tier": (
            "STRONG_MODEL"
            if complexity == Complexity.COMPLEX and mode in {OperatingMode.QUALITY, OperatingMode.MAX_QUALITY}
            else "LOCAL_MODEL"
        ),
    }
    return RouteDecision(
        task_class=task_class,
        legacy_route=legacy,
        provider_id=provider,
        model=model,
        reason=reason,
        fallback_provider="offline",
        fallback_model="hq-offline",
        budget=budget,
        thinker_model=thinker,
        communicator_model=communicator,
        rejected=rejected,
        profile=profile or "",
        fallbacks=["offline"],
        explanation=explanation,
    )


def _measured_local(user_text: str, task_class: TaskClass, complexity: Any, floor: float) -> dict[str, Any] | None:
    from aihq.local_lab import TASK_TO_SKILL, best_local_model, load_warming

    caps: list[str] = []
    lower = user_text.lower()
    if any(token in lower for token in ("screenshot", "image", "photo", "video", "chart", "diagram", "ui mock")):
        caps.append("vision")
    skill = TASK_TO_SKILL.get(task_class, "conversation")
    return best_local_model(
        skill,
        {
            "quality_floor": floor,
            "capabilities": caps,
            "warm_model": (load_warming() or {}).get("primary"),
            "complexity": getattr(complexity, "value", complexity),
        },
    )


def record_outcome(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def load_scores() -> dict[str, Any]:
    if not MODEL_SCORES.exists():
        return {}
    return json.loads(MODEL_SCORES.read_text(encoding="utf-8"))


def load_orchestrator_config() -> dict[str, Any]:
    return json.loads(ORCHESTRATOR_CONFIG.read_text(encoding="utf-8"))


def registry_health() -> list[dict[str, Any]]:
    data = json.loads(PROVIDER_REGISTRY.read_text(encoding="utf-8"))
    return [
        {
            "id": row.get("id"),
            "health": row.get("health"),
            "autoRoute": row.get("autoRoute"),
            "billingMode": row.get("billingMode"),
            "authStatus": row.get("authStatus"),
        }
        for row in data.get("providers", [])
    ]
