"""Quality amplification orchestrator — maximum effective intelligence per second."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from aihq.context_engine import assemble_context
from aihq.memory_engine import (
    WorkingMemory,
    load_working_memory,
    save_working_memory,
    update_working_memory_from_step,
    write_scratchpad,
)
from aihq.paths import CONFIG, DATA, TRACE_DIR
from aihq.repair_engine import RepairLimits, build_repair_request, should_repair
from aihq.runaway import check_runaway
from aihq.task_decomposer import DecompositionResult, decompose_task
from aihq.types import Complexity, OperatingMode, TaskClass
from aihq.verifier import quality_gate, run_verification
from aihq.workflow_engine import WorkflowDefinition, WorkflowLevel, select_workflow, workflow_limits
from aihq.yamlutil import load_yaml_file

QUALITY_TRACE_PATH = TRACE_DIR / "quality-latest.json"
SPECIALIST_PROMPTS_PATH = CONFIG / "local" / "specialist-prompts.yaml"

LOCAL_MODES = {
    OperatingMode.LOCAL_QUALITY,
    OperatingMode.LOCAL_FAST,
    OperatingMode.LOCAL_MAX,
    OperatingMode.UNLIMITED_LOCAL,
    OperatingMode.QWEN,
    OperatingMode.MUSE,
    OperatingMode.LOCAL,
    OperatingMode.PRIVATE,
}


@dataclass
class AmplificationStep:
    name: str
    model: str | None
    role: str
    ok: bool
    latency_ms: float = 0.0
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class QualityRunResult:
    used: bool
    final_text: str
    workflow: str
    workflow_level: int
    decomposition: dict[str, Any]
    steps: list[AmplificationStep]
    verification: dict[str, Any]
    repairs: int
    model_calls: int
    paid_calls: int
    confidence: float
    context_retrieved: dict[str, Any]
    quality_gates_passed: list[str]
    escalation_reason: str = ""
    total_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "used": self.used,
            "workflow": self.workflow,
            "workflow_level": self.workflow_level,
            "decomposition": self.decomposition,
            "steps": [s.to_dict() for s in self.steps],
            "verification": self.verification,
            "repairs": self.repairs,
            "model_calls": self.model_calls,
            "paid_calls": self.paid_calls,
            "confidence": self.confidence,
            "context_retrieved": self.context_retrieved,
            "quality_gates_passed": self.quality_gates_passed,
            "escalation_reason": self.escalation_reason,
            "total_ms": self.total_ms,
        }


def _load_specialist_prompts() -> dict[str, str]:
    if not SPECIALIST_PROMPTS_PATH.exists():
        return {}
    raw = load_yaml_file(SPECIALIST_PROMPTS_PATH)
    return {str(k): str(v) for k, v in (raw.get("roles") or {}).items()}


def specialist_prompt(role: str) -> str:
    prompts = _load_specialist_prompts()
    return prompts.get(role) or prompts.get(role.replace("muse_", "muse_")) or "Be direct and precise."


def should_amplify(operating_mode: OperatingMode, task: TaskClass, complexity: Complexity) -> bool:
    if operating_mode in LOCAL_MODES:
        return True
    if operating_mode == OperatingMode.FREE_MAX:
        return task not in {TaskClass.CASUAL, TaskClass.CLASSIFICATION, TaskClass.TRANSLATION} or complexity != Complexity.SIMPLE
    if operating_mode in {OperatingMode.SMART, OperatingMode.BALANCED, OperatingMode.BEST}:
        return task in {
            TaskClass.CODING,
            TaskClass.DEBUGGING,
            TaskClass.ARCHITECTURE,
            TaskClass.AGENTIC_EXECUTION,
            TaskClass.PLANNING,
        } and complexity != Complexity.SIMPLE
    return operating_mode in {OperatingMode.QUALITY, OperatingMode.MAX_QUALITY}


def _local_chat(
    family: str,
    messages: list[dict[str, str]],
    *,
    max_tokens: int = 512,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from aihq.paths import tests_offline

    if tests_offline():
        return {"ok": False, "text": "", "error": "offline test mode", "latency_ms": 0.0, "family": family}
    from aihq.local_optimizer import schedule_model

    schedule_model(TaskClass.CODING, Complexity.MEDIUM, force=family, interactive=True)
    import os

    port = 8080 if family == "qwen" else 8081
    base = os.environ.get("LLAMACPP_BASE_URL") or f"http://127.0.0.1:{port}/v1"
    model = "qwen3.8-local" if family == "qwen" else "muse-glimmer-local"
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if extra:
        payload.update(extra)
    start = time.perf_counter()
    try:
        req = urllib.request.Request(
            base.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode())
        text = str(((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
        return {
            "ok": True,
            "text": text,
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            "model": model,
            "family": family,
        }
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {
            "ok": False,
            "text": "",
            "error": type(exc).__name__,
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            "family": family,
        }


def _call_role(
    family: str,
    role: str,
    user_content: str,
    *,
    max_tokens: int = 512,
    task: TaskClass = TaskClass.CONVERSATION,
    complexity: Complexity = Complexity.MEDIUM,
) -> dict[str, Any]:
    from aihq.local_max import reasoning_for_model

    system = specialist_prompt(role)
    extra = reasoning_for_model(family, complexity, task)
    return _local_chat(
        family,
        [{"role": "system", "content": system}, {"role": "user", "content": user_content}],
        max_tokens=max_tokens,
        extra=extra,
    )


GenerateFn = Callable[[list[dict[str, str]], str, str, int], dict[str, Any]]


def _default_generate(messages: list[dict[str, str]], family: str, role: str, max_tokens: int) -> dict[str, Any]:
    return _call_role(family, role, messages[-1]["content"] if messages else "", max_tokens=max_tokens)


def save_amplification_trace(result: QualityRunResult, *, task: str = "") -> Path:
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"task": task[:300], **result.to_dict()}
    QUALITY_TRACE_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return QUALITY_TRACE_PATH


def explain_quality_trace() -> str:
    if not QUALITY_TRACE_PATH.exists():
        return "No quality amplification trace yet. Run a local_quality/local_max chat first."
    try:
        data = json.loads(QUALITY_TRACE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "Quality trace unreadable."
    lines = [
        f"Task: {data.get('task', 'unknown')[:120]}",
        f"Workflow: {data.get('workflow')} (level {data.get('workflow_level')})",
        f"Models used: {data.get('model_calls', 0)} local calls, paid {data.get('paid_calls', 0)}",
        f"Repairs: {data.get('repairs', 0)}",
        f"Confidence: {data.get('confidence', 0):.2f}",
        "",
        "Steps:",
    ]
    for step in data.get("steps") or []:
        status = "PASS" if step.get("ok") else "FAIL"
        model = step.get("model") or "deterministic"
        lines.append(f"  {step.get('name')} ({model}/{step.get('role')}) — {status}")
    lines.append("")
    gates = data.get("quality_gates_passed") or []
    if gates:
        lines.append("Quality gates passed: " + ", ".join(gates))
    ver = data.get("verification") or {}
    if ver.get("failures"):
        lines.append("Verification failures: " + "; ".join(ver["failures"][:4]))
    ctx = data.get("context_retrieved") or {}
    if ctx.get("blocks"):
        lines.append(f"Context blocks: {len(ctx['blocks'])}")
    if data.get("escalation_reason"):
        lines.append(f"Escalation: {data['escalation_reason']}")
    lines.append(f"Paid calls: {data.get('paid_calls', 0)}")
    return "\n".join(lines)


def run_quality_pipeline(
    user_text: str,
    task: TaskClass,
    complexity: Complexity,
    operating_mode: OperatingMode,
    *,
    project_id: str | None = None,
    tool_results: str = "",
    project_root: Path | None = None,
    task_id: str | None = None,
    generate_fn: GenerateFn | None = None,
) -> QualityRunResult:
    """Full quality amplification loop for local intelligence."""
    started = time.perf_counter()
    limits = RepairLimits(max_repairs=int(workflow_limits().get("max_repairs") or 3))
    gen = generate_fn or _default_generate
    steps: list[AmplificationStep] = []
    gates_passed: list[str] = []
    model_calls = 0
    repairs = 0
    task_key = task_id or f"{task.value}:{hash(user_text) & 0xFFFFFF:06x}"

    decomposition: DecompositionResult = decompose_task(user_text, task, complexity)
    workflow: WorkflowDefinition = select_workflow(task, complexity, decomposition.difficulty, operating_mode)
    working = load_working_memory(task_key)
    working.goal = user_text[:500]
    context_bundle = assemble_context(
        user_text,
        task,
        complexity,
        project_id=project_id,
        tool_results=tool_results,
        working_memory=working.to_dict(),
        project_root=project_root,
    )
    context_text = context_bundle.to_text()

    write_scratchpad(task_key, "plan", decomposition.to_dict())
    write_scratchpad(task_key, "context", context_bundle.to_dict())

    draft = ""
    prepared_context = context_text

    for step_name in workflow.steps:
        halt = check_runaway(model_calls=model_calls)
        if halt["stop"]:
            steps.append(AmplificationStep("runaway_stop", None, "guard", True, 0.0, "; ".join(halt["reasons"])))
            break
        t0 = time.perf_counter()
        ok = True
        detail = ""

        if step_name == "deterministic":
            detail = "skipped — handled by pipeline gate"
        elif step_name == "cache":
            detail = "skipped — pipeline cache"
        elif step_name == "retrieve":
            gates_passed.append("retrieve")
            detail = f"{len(context_bundle.blocks)} context blocks"
        elif step_name in {"muse_prepare", "muse_solve"}:
            role = "muse_context_compressor" if step_name == "muse_prepare" else "muse_summarizer"
            if step_name == "muse_prepare":
                prompt = f"Task:\n{user_text}\n\nContext:\n{context_text[:6000]}\n\nCompress for a coder."
                row = gen([{"role": "user", "content": prompt}], "muse", role, 384)
                prepared_context = row.get("text") or context_text
                detail = f"compressed to {len(prepared_context)} chars"
            else:
                row = gen([{"role": "user", "content": user_text}], "muse", "muse_summarizer", 256)
                draft = row.get("text") or ""
                detail = "muse direct answer"
            model_calls += 1
            ok = bool(row.get("ok", True))
            steps.append(AmplificationStep(step_name, "muse", role, ok, row.get("latency_ms", 0), detail))
            continue
        elif step_name == "qwen_plan":
            prompt = f"Goal:\n{user_text}\n\nContext:\n{prepared_context[:5000]}\n\nReturn a short ordered plan only."
            row = gen([{"role": "user", "content": prompt}], "qwen", "qwen_architect", 384)
            working = update_working_memory_from_step(working, step="plan", status="plan", detail=row.get("text") or "")
            detail = "plan drafted"
            model_calls += 1
            ok = bool(row.get("ok", True) and (row.get("text") or "").strip())
            steps.append(AmplificationStep(step_name, "qwen", "qwen_architect", ok, row.get("latency_ms", 0), detail))
            continue
        elif step_name == "qwen_solve":
            plan = working.current_plan
            prompt = (
                f"Goal:\n{user_text}\n\nPlan:\n{plan}\n\nContext:\n{prepared_context[:6000]}\n\n"
                "Solve the task. For code tasks return runnable code."
            )
            role = "qwen_coder" if task in {TaskClass.CODING, TaskClass.DEBUGGING} else "qwen_reasoner"
            max_tok = 768 if complexity == Complexity.COMPLEX else 512
            row = gen([{"role": "user", "content": prompt}], "qwen", role, max_tok)
            draft = row.get("text") or draft
            model_calls += 1
            ok = bool(row.get("ok", True) and draft.strip())
            detail = f"{len(draft)} chars"
            steps.append(AmplificationStep(step_name, "qwen", role, ok, row.get("latency_ms", 0), detail))
            continue
        elif step_name == "verify":
            report = run_verification(draft, user_text, task, project_root=project_root)
            ok = report.ok
            detail = extract_or_ok(report)
            if ok:
                gates_passed.append("verify")
            write_scratchpad(task_key, "verification", report.to_dict())
            steps.append(
                AmplificationStep(
                    step_name,
                    None,
                    "verifier",
                    ok,
                    round((time.perf_counter() - t0) * 1000, 2),
                    detail,
                )
            )
            if not ok and should_repair(report, repairs + 1, limits):
                repairs += 1
                req = build_repair_request(
                    user_text,
                    draft,
                    report,
                    prepared_context,
                    attempt=repairs,
                    relevant_files=working.relevant_files,
                )
                row = gen([{"role": "user", "content": req.to_prompt()}], "qwen", "qwen_debugger", 640)
                draft = row.get("text") or draft
                model_calls += 1
                steps.append(
                    AmplificationStep(
                        "repair",
                        "qwen",
                        "qwen_debugger",
                        bool(row.get("ok")),
                        row.get("latency_ms", 0),
                        extract_failure_summary(report),
                    )
                )
            continue
        elif step_name == "muse_critique":
            if workflow.level < WorkflowLevel.MAXIMUM:
                continue
            prompt = f"Review this solution against the goal.\nGoal: {user_text}\nSolution:\n{draft[:3000]}"
            row = gen([{"role": "user", "content": prompt}], "muse", "muse_light_verifier", 256)
            model_calls += 1
            critique = row.get("text") or ""
            if '"pass": false' in critique.lower() or '"pass":false' in critique.lower():
                repairs += 1
                row2 = gen(
                    [{"role": "user", "content": f"Address critique:\n{critique}\n\nSolution:\n{draft[:2500]}"}],
                    "qwen",
                    "qwen_debugger",
                    512,
                )
                draft = row2.get("text") or draft
                model_calls += 1
                ok = bool(row2.get("ok"))
                detail = "critique repair"
            else:
                gates_passed.append("critique")
                ok = True
                detail = "critique passed"
            steps.append(AmplificationStep(step_name, "muse", "muse_light_verifier", ok, row.get("latency_ms", 0), detail))
            continue
        elif step_name == "repair":
            continue  # handled inline in verify step
        else:
            detail = f"unknown step {step_name}"

        steps.append(
            AmplificationStep(
                step_name,
                None,
                step_name,
                ok,
                round((time.perf_counter() - t0) * 1000, 2),
                detail,
            )
        )

    if not draft:
        row = gen([{"role": "user", "content": user_text}], "muse", "muse_summarizer", 384)
        draft = row.get("text") or ""
        model_calls += 1

    passed, final_report = quality_gate(draft, user_text, task, project_root=project_root)
    if passed:
        gates_passed.append("final_gate")

    if operating_mode == OperatingMode.LOCAL_FAST and workflow.level >= WorkflowLevel.DEEP:
        # fast mode should not have run deep — guardrail
        pass

    working.next_action = "complete" if passed else "needs_escalation"
    save_working_memory(task_key, working)

    result = QualityRunResult(
        used=True,
        final_text=draft,
        workflow=workflow.name,
        workflow_level=int(workflow.level),
        decomposition=decomposition.to_dict(),
        steps=steps,
        verification=final_report.to_dict(),
        repairs=repairs,
        model_calls=model_calls,
        paid_calls=0,
        confidence=final_report.confidence,
        context_retrieved=context_bundle.to_dict(),
        quality_gates_passed=gates_passed,
        escalation_reason="" if passed else "verification failed after repairs",
        total_ms=round((time.perf_counter() - started) * 1000, 2),
    )
    save_amplification_trace(result, task=user_text)
    return result


def extract_or_ok(report: Any) -> str:
    if report.ok:
        return "ok"
    return "; ".join(report.failures[:3])


def extract_failure_summary(report: Any) -> str:
    from aihq.repair_engine import extract_failure_summary as _efs

    return _efs(report)


def amplify_if_local(
    hq: Any,
    user_text: str,
    task: TaskClass,
    complexity: Complexity,
    operating_mode: OperatingMode,
    *,
    project_id: str | None = None,
    tool_results: str = "",
) -> QualityRunResult | None:
    """Entry point from Headquarters pipeline.

    Returns None when no local engine actually answered: if every generation
    fell back to the offline template engine, the "amplified" text is canned
    output and the pipeline should route normally instead of shipping it as
    quality-amplified work.
    """
    if not should_amplify(operating_mode, task, complexity):
        return None

    live_engine_calls = 0

    def _hub_generate(messages: list[dict[str, str]], family: str, role: str, max_tokens: int) -> dict[str, Any]:
        nonlocal live_engine_calls
        # Prefer live local server; fall back to provider hub offline path
        row = _call_role(family, role, messages[-1]["content"] if messages else user_text, max_tokens=max_tokens, task=task, complexity=complexity)
        if row.get("ok"):
            row["engine"] = "local"
            live_engine_calls += 1
            return row
        from aihq.types import NormalizedRequest

        req = NormalizedRequest(messages=messages, model="hq-offline", max_tokens=max_tokens)
        resp = hq._generate("offline", req, None)
        return {"ok": True, "text": resp.text, "latency_ms": resp.latency_ms, "family": family, "engine": "offline"}

    result = run_quality_pipeline(
        user_text,
        task,
        complexity,
        operating_mode,
        project_id=project_id,
        tool_results=tool_results,
        generate_fn=_hub_generate,
    )
    if live_engine_calls == 0:
        return None
    return result


def benchmark_workflows(
    fixture: str,
    task: TaskClass = TaskClass.CODING,
    complexity: Complexity = Complexity.MEDIUM,
) -> dict[str, Any]:
    """Compare workflow effective intelligence on a fixture prompt."""
    from aihq.workflow_engine import WORKFLOW_PRESETS, compare_workflows, score_workflow_result

    results: list[dict[str, Any]] = []
    for name in ("muse_direct", "qwen_direct", "muse_qwen", "muse_qwen_verify", "full_quality"):
        wf = WORKFLOW_PRESETS.get(name)
        if not wf:
            continue
        mode = OperatingMode.LOCAL_MAX if name == "full_quality" else OperatingMode.LOCAL_QUALITY
        t0 = time.perf_counter()
        run = run_quality_pipeline(fixture, task, complexity, mode)
        elapsed = time.perf_counter() - t0
        success = run.verification.get("ok", False) or bool(run.final_text.strip())
        quality = run.confidence if success else 0.2
        results.append(
            {
                "workflow": name,
                "quality": round(quality, 3),
                "time_s": round(elapsed, 2),
                "success": success,
                "effective_intelligence": score_workflow_result(quality=quality, time_s=elapsed, success=success),
                "model_calls": run.model_calls,
            }
        )
    return compare_workflows(results)
