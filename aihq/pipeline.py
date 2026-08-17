from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict
from typing import Any
from uuid import uuid4

from aihq.accountant import account_call, billing_class, reportable_cost_eur
from aihq.attribution import attribute_failure
from aihq.automation import load_automations, project_health_suggestions
from aihq.cache import ResponseCache
from aihq.capabilities import live_model_ids, task_quality_floor
from aihq.communicate import communicate, response_length, targeted_rewrite
from aihq.context import compact_tool_results, compile_assembly, complexity_budget, context_token_budget, task_mode_for
from aihq.conversation import compact as compact_conversation
from aihq.conversation import load_state as load_conversation
from aihq.conversation import save_state as save_conversation
from aihq.conversation import update_state as update_conversation
from aihq.economy import (
    append_economy,
    apply_transform,
    cache_allowed,
    is_transform_request,
    load_mode,
    memory_likely,
    mode_to_budget,
    output_token_budget,
    paid_allowed,
    policy_version,
    skip_llm_judge,
    summarize_economy,
    try_no_model,
    ttl_for,
)
from aihq.intent import analyze_intent, classify_coding_work, classify_task, detect_emotion, disagreement_stance, research_depth, user_intent
from aihq.language import choose_format, naturalness_flags
from aihq.memory import MemoryStore, learn_from_turn, seed_projects
from aihq.paths import OUTCOMES_PATH, PROJECTS_PATH, TRACE_DIR
from aihq.personality import adapt_personality, compact_personality, personality_instructions
from aihq.providers import ProviderHub
from aihq.quality import judge, rewrite_decision
from aihq.research import maybe_research
from aihq.routing import minimal_route, record_outcome, select_route
from aihq.secrets import redact
from aihq.skills import skill_policy_text
from aihq.task_state import load_or_create, persist, task_id_for, update_from_turn
from aihq.types import (
    BudgetPolicy,
    Complexity,
    NormalizedRequest,
    NormalizedResponse,
    OperatingMode,
    PipelineResult,
    QualityScores,
    TaskClass,
    TaskMode,
    Trace,
)
from aihq.yamlutil import load_yaml_file


class Headquarters:
    def __init__(
        self,
        store: MemoryStore | None = None,
        hub: ProviderHub | None = None,
        cache: ResponseCache | None = None,
        operating_mode: OperatingMode | None = None,
    ) -> None:
        self.store = store or MemoryStore()
        self.hub = hub or ProviderHub()
        self.cache = cache or ResponseCache()
        self.operating_mode = operating_mode
        self.last_answer = ""
        self._fail_counts: dict[str, int] = {}
        self._last_provider_failed = False
        self._task_states: dict[str, Any] = {}
        if PROJECTS_PATH.exists():
            payload = load_yaml_file(PROJECTS_PATH)
            seed_projects(self.store, list(payload.get("projects") or []))
        TRACE_DIR.mkdir(parents=True, exist_ok=True)

    def run(
        self,
        user_text: str,
        *,
        mode: str | None = None,
        budget: BudgetPolicy | None = None,
        conversation: list[dict[str, str]] | None = None,
        project_id: str | None = None,
        style: str | None = None,
        preferred_provider: str | None = None,
        operating_mode: OperatingMode | None = None,
        profile: str | None = None,
    ) -> PipelineResult:
        started = time.perf_counter()
        self._last_provider_failed = False
        op_mode = operating_mode or self.operating_mode or load_mode()
        resolved_budget = budget if budget is not None else mode_to_budget(op_mode)
        history = list(conversation or [])
        intent = analyze_intent(user_text)
        emotion = detect_emotion(user_text)
        intensity = intent.emotion_intensity
        task = classify_task(user_text, mode)
        user_goal = user_intent(user_text, task)
        from aihq.assumptions import assumption_preamble, infer_assumptions

        assumption_set = infer_assumptions(user_text, task=task.value, project_id=project_id)
        stance = disagreement_stance(user_text)
        complexity = complexity_budget(task, intent, user_text)
        task_mode = TaskMode(mode) if mode and mode in TaskMode._value2member_map_ else task_mode_for(task)
        personality = adapt_personality(task, emotion, intent.seriousness, intent.formality, style)
        fmt = choose_format(task, user_text, emotion)
        versions = f"{policy_version()}|{compact_personality(personality)}"
        conv_path = self.store.path.parent / "conversation-state.json"
        conv_state = update_conversation(load_conversation(conv_path), user_text, intent, emotion)
        save_conversation(conv_state, conv_path)
        skill_ids, skill_policy = skill_policy_text(task, user_text)
        memory_skipped = not memory_likely(user_text, task, complexity)
        memories = [] if memory_skipped else self.store.retrieve(user_text, budget=6, project_id=project_id)
        depth = 0 if complexity == Complexity.SIMPLE else research_depth(task, user_text)
        tools: list[str] = []
        tool_results = ""
        if depth > 0:
            tool_results = maybe_research(task, depth, user_text, for_prompt=False)
            if tool_results:
                tools.append("research_note")
        if not memory_skipped:
            suggestions = project_health_suggestions([m for m in memories if m.project_id])
            if suggestions:
                tool_results = (tool_results + "\n" + json.dumps(suggestions[0], ensure_ascii=False)).strip()
                tools.append("project_health")
        tool_results = compact_tool_results(tool_results)
        context_fp = hashlib.sha256(
            f"{project_id or ''}|{tool_results[:240]}|{','.join(m.id for m in memories)}".encode("utf-8")
        ).hexdigest()[:24]

        gate_reason = ""
        inference_path = "model"
        cache_hit = None
        model_calls = 0
        paid_calls = 0
        draft: NormalizedResponse | None = None
        text = ""
        comm_ms = 0.0
        gen_ms = 0.0
        rewrite_done = False
        reasons: list[str] = []
        decision = "already_good"
        scores: QualityScores | None = None
        comm_mode = "skipped"
        raw_draft = ""
        normalized_draft = ""
        already_good = True

        compiled = None
        internal = None
        transform_kind = is_transform_request(user_text) if self.last_answer else None
        if op_mode != OperatingMode.NAIVE and transform_kind and self.last_answer:
            transformed = apply_transform(transform_kind, self.last_answer)
            if transformed is not None:
                text = transformed
                inference_path = "transform"
                gate_reason = f"Reuse last answer; {transform_kind} only."
                scores = judge(text, user_text, task, len(memories))
        if inference_path == "model" and op_mode != OperatingMode.NAIVE:
            remember = _memory_lookup(user_text, memories)
            if remember:
                text = remember
                inference_path = "deterministic"
                gate_reason = "No model: memory lookup."
                scores = judge(text, user_text, task, len(memories))
            else:
                det = try_no_model(user_text)
                if det:
                    text = det.text
                    inference_path = "deterministic"
                    gate_reason = f"No model: {det.kind}."
                    scores = judge(text, user_text, task, 0)
                elif cache_allowed(task, user_text, op_mode) and preferred_provider is None:
                    hit = self.cache.lookup(
                        user_text,
                        task=task,
                        context_fp=context_fp,
                        versions=versions,
                        project=project_id,
                        allow_semantic=True,
                    )
                    if hit:
                        text = hit.text
                        cache_hit = hit.level
                        inference_path = "cache"
                        gate_reason = f"{hit.level} cache hit. Paid reasoning unnecessary."
                        scores = judge(text, user_text, task, len(memories))
                        draft = NormalizedResponse(
                            text=text,
                            model=hit.model,
                            provider=hit.provider,
                            latency_ms=0.0,
                            usage={"input": 0, "output": len(text.split())},
                        )

        session_id = task_id_for(user_text, project_id, conv_state.topic)
        task_state = self._task_states.get(session_id) or load_or_create(session_id, goal=user_goal.value)
        self._task_states[session_id] = task_state

        route = None
        amplification: dict[str, Any] | None = None
        if inference_path == "model" and preferred_provider is None:
            from aihq.quality_engine import amplify_if_local

            amp = amplify_if_local(
                self,
                user_text,
                task,
                complexity,
                op_mode,
                project_id=project_id,
                tool_results=tool_results,
            )
            if amp and amp.used and amp.final_text.strip():
                text = amp.final_text
                inference_path = "quality_amplify"
                gate_reason = f"Quality pipeline: {amp.workflow} (level {amp.workflow_level}, {amp.model_calls} local calls)."
                scores = judge(text, user_text, task, len(memories))
                amplification = amp.to_dict()
                model_calls = amp.model_calls
                paid_calls = amp.paid_calls
                draft = NormalizedResponse(
                    text=text,
                    model=f"local-{amp.workflow}",
                    provider="local-llamacpp",
                    latency_ms=amp.total_ms,
                    usage={"input": 0, "output": len(text.split())},
                )
                raw_draft = text
                normalized_draft = text
                comm_mode = "quality_amplify"
                already_good = amp.confidence >= 0.7
                decision = "already_good" if already_good else "targeted"
                gen_ms = amp.total_ms

        if inference_path == "model":
            route = select_route(
                user_text,
                task,
                complexity,
                resolved_budget,
                preferred_provider,
                operating_mode=op_mode.value,
                live_codex_models=live_model_ids(self.hub, "codex") if task.value in {"coding", "debugging"} else None,
                profile=profile,
            )
            if not paid_allowed(op_mode) and billing_class(route.provider_id) != "local" and preferred_provider is None:
                route.provider_id = "offline"
                route.model = "hq-offline"
                route.thinker_model = None
                route.reason += " Paid/cloud blocked by operating mode."
        else:
            route = minimal_route(task, complexity, resolved_budget)

        if inference_path == "model":
            state_blob = compact_conversation(conv_state) if not memory_skipped else ""
            task_compact = task_state.compact()
            if task_compact:
                state_blob = (state_blob + "\n" + task_compact).strip() if state_blob else task_compact
            compiled = compile_assembly(
                personality=personality,
                personality_text=personality_instructions(personality, intent.language.value),
                intent=intent,
                memories=memories,
                conversation=history + [{"role": "user", "content": user_text}],
                task=task,
                mode=task_mode,
                tool_results=tool_results,
                skills=skill_ids,
                skill_policy=skill_policy,
                conversation_state=state_blob,
                token_budget=context_token_budget(complexity, task),
            )
            messages = compiled.messages
            max_tokens = output_token_budget(complexity, task)
            from aihq.local_lab import reasoning_extra_for

            extra = {"session_id": context_fp}
            extra.update(reasoning_extra_for(route.model if route.model != "UNKNOWN" else "hq-offline", complexity, task))
            from aihq.tools import openai_tool_schemas, select_tools

            selected_tools = select_tools(task, user_text)
            request = NormalizedRequest(
                messages=messages,
                model=route.model if route.model != "UNKNOWN" else "hq-offline",
                max_tokens=max_tokens,
                tools=openai_tool_schemas(task, user_text) if selected_tools else [],
                extra=extra,
            )
            gen_start = time.perf_counter()
            if complexity == Complexity.COMPLEX and route.thinker_model:
                think_req = NormalizedRequest(
                    messages=messages + [{"role": "user", "content": "Return facts, recommendation, and caveats only. No personality."}],
                    model=route.thinker_model,
                    max_tokens=max_tokens,
                )
                draft = self._generate(route.provider_id, think_req, route.fallback_provider)
                model_calls += 1
            else:
                draft = self._generate(route.provider_id, request, route.fallback_provider)
                model_calls += 1
            gen_ms = (time.perf_counter() - gen_start) * 1000
            if billing_class(draft.provider) == "billed":
                paid_calls += 1
            comm_start = time.perf_counter()
            comm = communicate(
                draft.text,
                user_text=user_text,
                personality=personality,
                task=task,
                emotion=emotion,
                intensity=intensity,
                stance=stance,
                format_mode=fmt,
                language=intent.language.value,
                memories=memories,
                desired_depth=intent.desired_depth,
            )
            text = comm.final_response
            raw_draft = comm.raw_draft
            normalized_draft = comm.normalized_draft
            comm_mode = comm.mode
            already_good = comm.already_good
            from aihq.honesty import apply_honesty_gate, derive_confidence
            from aihq.output_polish import polish_pass, should_polish
            from aihq.response_object import build_response_object
            from aihq.verify import verify_output

            verified = verify_output(text, user_text, task)
            if verified.repaired and not verified.failures:
                text = verified.repaired
            elif verified.failures:
                gate_reason = (gate_reason or route.reason) + f" Verify: {', '.join(verified.failures[:3])}."

            honesty = apply_honesty_gate(
                text,
                tools_used=tools,
                inference_path=inference_path,
                live_check=depth > 0 and bool(tool_results),
            )
            if honesty.rewritten:
                text = honesty.rewritten
            if should_polish(task, inference_path=inference_path, already_good=already_good):
                polish = polish_pass(text, user_text=user_text, task=task, style=personality.style_profile)
                if polish.changed:
                    text = polish.polished
            preamble = assumption_preamble(assumption_set)
            if preamble and preamble not in text and user_goal.value in {"building", "debugging"} and len(text) < 1200:
                text = f"{preamble}\n\n{text}"
            internal = build_response_object(
                text,
                honesty=honesty,
                confidence=derive_confidence(verification_ok=verified.ok, test_passed=False),
                tools_used=tools,
                verification={"ok": verified.ok, "failures": verified.failures},
                style_target=personality.style_profile,
                assumptions=assumption_set.to_dict(),
                model_team=route.explanation.get("model_team") if route.explanation else {},
                thinking=route.explanation.get("thinking") if route.explanation else {},
            )
            text = internal.render()
            scores = judge(text, user_text, task, len(memories))
            flags = naturalness_flags(text)
            judged = not skip_llm_judge(inference_path, complexity, text, op_mode, flags=flags)
            if judged:
                decision, reasons = rewrite_decision(scores, task)
                if decision in {"rewrite", "targeted", "regenerate"} and not comm.skipped_model_rewrite:
                    text = targeted_rewrite(text, reasons or comm.reasons, personality, intent.language.value, fmt)
                    scores = judge(text, user_text, task, len(memories))
                    rewrite_done = True
            else:
                decision = "already_good"
            already_good = decision == "already_good" or comm.already_good
            comm_ms = (time.perf_counter() - comm_start) * 1000
            gate_reason = gate_reason or route.reason
        else:
            if draft is None:
                draft = NormalizedResponse(
                    text=text,
                    model="hq-offline",
                    provider="offline",
                    latency_ms=0.0,
                    usage={"input": 0, "output": len(text.split())},
                )
            judged = False
            comm_mode = inference_path
            raw_draft = text
            normalized_draft = text

        assert draft is not None and scores is not None
        weighted_quality = scores.weighted({"correctness": 1, "naturalness": 1, "relevance": 1})
        learned: list[str] = []
        if not memory_skipped:
            learned = learn_from_turn(self.store, user_text, text, project_id)
        confidence = min(
            0.93,
            internal.confidence if internal is not None else 0.45 + scores.correctness * 0.3 + scores.relevance * 0.2,
        )
        if inference_path == "deterministic":
            confidence = 0.99
        if depth >= 3 and "unverified" in text.lower():
            confidence = min(confidence, 0.55)
        ledger = account_call(
            inference_path=inference_path,
            provider=draft.provider,
            model=draft.model,
            usage=draft.usage,
            latency_ms=draft.latency_ms,
            cache_hit=cache_hit,
            fallback_out_tokens=len(text.split()),
        )
        model_calls = ledger.model_calls
        paid_calls = ledger.paid_calls
        reportable = reportable_cost_eur(ledger)
        from aihq.efficiency import scorecard_from_trace

        verification_failures: list[str] = []
        if internal is not None:
            verification_failures = list((internal.verification or {}).get("failures") or [])
        task_state = update_from_turn(
            task_state,
            user_text=user_text,
            response_text=text,
            inference_path=inference_path,
            gate_reason=gate_reason,
            goal=user_goal.value,
            verification_failures=verification_failures,
        )
        self._task_states[session_id] = task_state
        if len(self._task_states) > 24:
            for key in list(self._task_states.keys())[:-24]:
                del self._task_states[key]
        persist(task_state)
        efficiency_card = scorecard_from_trace(
            type(
                "TmpTrace",
                (),
                {
                    "inference_path": inference_path,
                    "model_calls": model_calls,
                    "paid_calls": paid_calls,
                    "tokens_in": ledger.tokens_in,
                    "tokens_out": ledger.tokens_out,
                    "prompt_tokens_est": compiled.tokens_est if compiled else 0,
                    "stage_ms": {"total": round((time.perf_counter() - started) * 1000, 2)},
                    "actual_cost_eur": reportable,
                    "quality": scores,
                    "explanation": route.explanation if route else {},
                    "tools_used": tools,
                    "complexity": complexity.value,
                    "cache_hit": cache_hit,
                },
            )()
        )
        if cache_allowed(task, user_text, op_mode) and preferred_provider is None and inference_path == "model":
            self.cache.store(
                user_text,
                task=task,
                context_fp=context_fp,
                versions=versions,
                project=project_id,
                provider=draft.provider,
                model=draft.model,
                response=text,
                quality=weighted_quality,
                ttl=ttl_for(task, user_text),
                intent=intent.actual_goal,
            )
        trace = Trace(
            intent=asdict(intent),
            emotion=emotion.value,
            stance=stance.value,
            memories=[m.id for m in memories],
            task_class=task.value,
            task_mode=task_mode.value,
            complexity=complexity.value,
            format_mode=fmt.value,
            personality=asdict(personality),
            provider=draft.provider,
            model=draft.model,
            reasoning_level=complexity.value,
            tools_used=tools,
            response_style=personality.style_profile,
            quality=asdict(scores),
            rewrite_performed=rewrite_done,
            rewrite_reasons=reasons,
            memory_updated=learned,
            estimated_cost=ledger.cost_basis.value,
            language=intent.language.value,
            research_depth=depth,
            confidence=confidence,
            raw_draft=raw_draft,
            normalized_draft=normalized_draft,
            communication_mode=comm_mode,
            response_length=response_length(task, user_text, intent.desired_depth),
            emotion_intensity=intensity,
            already_good=already_good,
            stage_ms={"generate": round(gen_ms, 2), "communicate": round(comm_ms, 2), "total": round((time.perf_counter() - started) * 1000, 2)},
            cache_hit=cache_hit,
            inference_path=inference_path,
            economy_mode=op_mode.value,
            model_calls=ledger.model_calls,
            paid_calls=ledger.paid_calls,
            free_calls=ledger.free_calls,
            local_calls=ledger.local_calls,
            expected_cost_eur=round(ledger.estimated_cost_eur or 0.0, 6),
            actual_cost_eur=round(reportable, 6),
            estimated_cost_eur=ledger.estimated_cost_eur,
            measured_cost_eur=ledger.measured_cost_eur,
            cost_basis=ledger.cost_basis.value,
            tokens_in=ledger.tokens_in,
            cached_tokens=ledger.cached_tokens,
            tokens_out=ledger.tokens_out,
            reasoning_tokens=ledger.reasoning_tokens,
            quality_floor=task_quality_floor(task, complexity),
            coding_work=classify_coding_work(user_text) if task.value in {"coding", "debugging", "architecture"} else "",
            judged=judged,
            communicated=inference_path == "model",
            memory_skipped=memory_skipped,
            gate_reason=gate_reason,
            skills=skill_ids,
            prompt_version=compiled.version if compiled else policy_version(),
            prompt_tokens_est=compiled.tokens_est if compiled else 0,
            prompt_layers=compiled.layers if compiled else [],
            prompt_dropped=compiled.dropped if compiled else [],
            prompt_conflicts=compiled.conflicts if compiled else [],
            rejected_routes=list(route.rejected),
            error_attribution=attribute_failure(
                scores,
                inference_path=inference_path,
                rewrite=rewrite_done,
                task=task,
                provider_failed=self._last_provider_failed,
                malformed=text.lstrip().startswith("{") and "json" in user_text.lower() and "error" in text.lower(),
            ),
            conversation_topic=conv_state.topic,
            quality_per_eur=round(weighted_quality / max(reportable, 0.0001), 3)
            if ledger.cost_basis.value == "MEASURED" and reportable
            else None,
            autonomy_level="L0" if inference_path != "model" else "L1",
            explanation={**(route.explanation or {}), **({"quality_amplification": amplification} if amplification else {}), **({"internal_response": internal.to_dict()} if internal else {}), **({"efficiency": efficiency_card} if efficiency_card else {})},
        )
        TRACE_DIR.mkdir(parents=True, exist_ok=True)
        trace_id = str(uuid4())
        dumped = redact(json.dumps(asdict(trace), indent=2, ensure_ascii=False, default=str))
        (TRACE_DIR / f"{trace_id}.json").write_text(dumped, encoding="utf-8")
        (TRACE_DIR / "latest.json").write_text(
            redact(json.dumps({"id": trace_id, **asdict(trace)}, indent=2, ensure_ascii=False, default=str)),
            encoding="utf-8",
        )
        record_outcome(
            OUTCOMES_PATH,
            {
                "task": task.value,
                "provider": draft.provider,
                "model": draft.model,
                "route": route.legacy_route.get("route"),
                "quality": weighted_quality,
                "quality_score": weighted_quality,
                "latency_ms": draft.latency_ms,
                "cost": trace.estimated_cost,
                "rewrite_performed": rewrite_done,
                "inference_path": inference_path,
                "economy_mode": op_mode.value,
                "actual_cost_eur": reportable,
                "cost_basis": ledger.cost_basis.value,
                "rejected": list(route.rejected),
                "skills": skill_ids,
            },
        )
        append_economy(
            {
                "path": inference_path,
                "provider": draft.provider,
                "model": draft.model,
                "paid_calls": ledger.paid_calls,
                "free_calls": ledger.free_calls,
                "local_calls": ledger.local_calls,
                "model_calls": ledger.model_calls,
                "tokens_in": ledger.tokens_in,
                "cached_tokens": ledger.cached_tokens,
                "tokens_out": ledger.tokens_out,
                "reasoning_tokens": ledger.reasoning_tokens,
                "actual_cost_eur": reportable,
                "estimated_cost_eur": ledger.estimated_cost_eur,
                "measured_cost_eur": ledger.measured_cost_eur,
                "cost_basis": ledger.cost_basis.value,
                "cache_hit": cache_hit,
                "mode": op_mode.value,
                "task": task.value,
            }
        )
        self.last_answer = text
        return PipelineResult(text=text, trace=trace, provider=draft.provider, model=draft.model, latency_ms=draft.latency_ms, quality=scores)

    def _generate(self, provider_id: str, request: NormalizedRequest, fallback: str) -> NormalizedResponse:
        self._last_provider_failed = False
        if self._fail_counts.get(provider_id, 0) >= 3 and provider_id != "offline":
            self._last_provider_failed = True
            return self.hub.generate_with_fallback("offline", request, "offline")
        try:
            result = self.hub.generate_with_fallback(provider_id, request, fallback)
            if result.provider != provider_id and provider_id != "offline":
                self._last_provider_failed = True
            self._fail_counts[provider_id] = 0
            return result
        except Exception:
            self._fail_counts[provider_id] = self._fail_counts.get(provider_id, 0) + 1
            self._last_provider_failed = True
            return self.hub.generate_with_fallback("offline", request, "offline")

    def snapshot(self) -> dict:
        latest = TRACE_DIR / "latest.json"
        from aihq.control import control_center
        from aihq.learning import summarize_outcomes
        from aihq.personality import baseline_state
        from aihq.providers import load_accounts
        from aihq.skills import catalog_summary

        snap = {
            "identity": baseline_state().__dict__,
            "automations": [a.id for a in load_automations()],
            "skills": catalog_summary(),
            "prompt_version": policy_version(),
            "memories": len(self.store.list()),
            "memory_preview": [
                {"id": row.id, "layer": row.layer.value, "key": row.key, "origin": row.extra.get("origin_kind", row.origin), "confidence": row.confidence}
                for row in self.store.list()[:12]
            ],
            "latest_trace": json.loads(latest.read_text(encoding="utf-8")) if latest.exists() else None,
            "providers": {key: vars(value.health()) for key, value in self.hub.adapters.items()},
            "accounts": load_accounts(),
            "routing": summarize_outcomes(),
            "economy": summarize_economy(),
            "cache": self.cache.stats(),
            "operating_mode": (self.operating_mode or load_mode()).value,
        }
        snap["control"] = control_center(snap)
        return snap


def _memory_lookup(user_text: str, memories: list) -> str | None:
    lower = user_text.lower()
    if not any(
        token in lower
        for token in (
            "what do you remember",
            "what do we know about",
            "recall my",
            "remember about",
            "what did we decide",
            "what did i prefer",
            "what preference",
            "previous approach",
            "what problem did we already",
        )
    ):
        return None
    if not memories:
        return "I don't have a stored note that matches that. I won't invent one."
    lines = [f"- {row.key}: {row.content}" for row in memories[:6]]
    return "Stored notes:\n" + "\n".join(lines)
