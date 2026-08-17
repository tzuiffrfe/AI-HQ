"""Model team — specialized roles instead of one-model-fits-all."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from aihq.types import Complexity, OperatingMode, TaskClass


@dataclass
class ModelRole:
    role: str
    model: str | None
    provider: str | None
    reason: str


@dataclass
class ModelTeamPlan:
    roles: list[ModelRole] = field(default_factory=list)
    workflow: str = ""
    skipped: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow": self.workflow,
            "roles": [{"role": r.role, "model": r.model, "provider": r.provider, "reason": r.reason} for r in self.roles],
            "skipped": self.skipped,
        }


def plan_model_team(
    task: TaskClass,
    complexity: Complexity,
    operating_mode: OperatingMode,
    *,
    primary_model: str = "hq-offline",
    primary_provider: str = "offline",
) -> ModelTeamPlan:
    """Decide which specialized roles are necessary for this request."""
    plan = ModelTeamPlan()
    fast_model: str | None = None
    muse_model: str | None = None
    qwen_model: str | None = None
    thinker_model: str | None = None

    from aihq.local_lab import best_local_model

    muse_pick = best_local_model("summarization", {"quality_floor": 0.4})
    qwen_pick = best_local_model("coding", {"quality_floor": 0.55})
    plan_pick = best_local_model("planning", {"quality_floor": 0.55})
    if muse_pick:
        muse_model = str(muse_pick.get("model") or muse_pick.get("candidate_id"))
        fast_model = muse_model
    if qwen_pick:
        qwen_model = str(qwen_pick.get("model") or qwen_pick.get("candidate_id"))
    if plan_pick:
        thinker_model = str(plan_pick.get("model") or plan_pick.get("candidate_id"))

    if operating_mode == OperatingMode.LOCAL_FAST:
        plan.workflow = "fast_muse"
        plan.roles.append(ModelRole("classify", fast_model or primary_model, primary_provider, "FAST mode — minimal routing"))
        plan.roles.append(ModelRole("solve", muse_model or primary_model, primary_provider, "Muse for quick tasks"))
        return plan

    if task in {TaskClass.CASUAL, TaskClass.CONVERSATION, TaskClass.SUMMARIZATION} and complexity == Complexity.SIMPLE:
        plan.workflow = "fast_chat"
        plan.roles.append(ModelRole("solve", fast_model or primary_model, primary_provider, "Trivial chat — single fast model"))
        plan.skipped.extend(["thinker", "verify", "critic"])
        return plan

    if task in {TaskClass.RESEARCH, TaskClass.DEEP_RESEARCH}:
        plan.workflow = "research_pipeline"
        plan.roles.append(ModelRole("retrieve", None, "deterministic", "Live retrieval before synthesis"))
        plan.roles.append(ModelRole("extract", muse_model or primary_model, primary_provider, "Muse extraction"))
        plan.roles.append(ModelRole("synthesize", qwen_model or primary_model, primary_provider, "Qwen synthesis"))
        plan.roles.append(ModelRole("verify", None, "deterministic", "Claim/source check"))
        return plan

    if task in {TaskClass.CODING, TaskClass.DEBUGGING}:
        plan.workflow = "coding_pipeline"
        plan.roles.append(ModelRole("triage", muse_model or primary_model, primary_provider, "Muse repo triage"))
        if complexity != Complexity.SIMPLE:
            plan.roles.append(ModelRole("think", thinker_model, primary_provider, "Internal planning"))
        plan.roles.append(ModelRole("implement", qwen_model or primary_model, primary_provider, "Qwen implementation"))
        plan.roles.append(ModelRole("verify", None, "deterministic", "Tests/lint/typecheck"))
        if complexity == Complexity.COMPLEX:
            plan.roles.append(ModelRole("repair", qwen_model or primary_model, primary_provider, "Targeted repair"))
            plan.roles.append(ModelRole("review", qwen_model or primary_model, primary_provider, "Code review pass"))
        return plan

    if task in {TaskClass.ARCHITECTURE, TaskClass.PLANNING}:
        plan.workflow = "architecture_pipeline"
        plan.roles.append(ModelRole("think", thinker_model or qwen_model or primary_model, primary_provider, "Thinker for planning"))
        plan.roles.append(ModelRole("solve", qwen_model or primary_model, primary_provider, "Deep reasoning"))
        plan.roles.append(ModelRole("verify", None, "deterministic", "Consistency check"))
        return plan

    if task in {TaskClass.BRAINSTORM, TaskClass.CREATIVE}:
        plan.workflow = "creative_pipeline"
        plan.roles.append(ModelRole("generate", muse_model or primary_model, primary_provider, "Divergent options"))
        plan.roles.append(ModelRole("select", qwen_model or primary_model, primary_provider, "Selection/refinement"))
        plan.roles.append(ModelRole("critique", muse_model or primary_model, primary_provider, "Originality/coherence critique"))
        return plan

    plan.workflow = "default"
    plan.roles.append(ModelRole("solve", primary_model, primary_provider, "Default single-model path"))
    return plan
