from __future__ import annotations

from functools import lru_cache
from typing import Any

from aihq.paths import SKILLS_DIR, SKILLS_PATH
from aihq.types import TaskClass
from aihq.yamlutil import load_yaml_file

PROMPT_SKILL_CAP = 4
CORE_PROMPT_ORDER = (
    "git",
    "testing",
    "coding",
    "debugging",
    "architecture",
    "research",
    "planning",
    "writing",
    "cost-aware-coding",
    "context-compression",
    "local-first",
    "cheap-first",
    "escalation",
    "repository-onboarding",
    "stop-when-done",
    "retry-intelligence",
    "deterministic-first",
    "cache-first",
)

CHAIN_TEMPLATES: dict[str, tuple[str, ...]] = {
    "coding": ("repository-onboarding", "git", "coding", "testing", "code-review"),
    "refactoring": ("git", "refactoring", "testing", "code-review"),
    "debugging": ("git", "debugging", "testing"),
    "research": ("research", "source-verification", "contradiction-check", "citation-audit"),
    "deep_research": ("research", "deep-research", "source-verification", "contradiction-check", "citation-audit"),
    "learning": ("teacher", "teach-by-building", "practice", "socratic-tutor"),
    "architecture": ("repository-onboarding", "architecture", "feasibility"),
    "planning": ("feasibility", "builder-pipeline", "planning"),
}


def compose_skills(rows: list[dict]) -> list[dict]:
    """Stable order: cheaper/local constraints before expensive specialist skills."""
    order = {name: idx for idx, name in enumerate(CORE_PROMPT_ORDER)}
    return sorted(rows, key=lambda row: (order.get(str(row.get("id")), 50), str(row.get("id"))))


@lru_cache(maxsize=1)
def load_skill_catalog() -> dict:
    catalog: dict[str, Any] = {"version": "0", "skills": []}
    if SKILLS_PATH.exists():
        catalog = load_yaml_file(SKILLS_PATH)
        catalog.setdefault("skills", [])
    if SKILLS_DIR.exists():
        for path in sorted(SKILLS_DIR.glob("*.yaml")):
            if path.name in {"index.yaml", "playbook.yaml"}:
                continue
            payload = load_yaml_file(path)
            extra = payload.get("skills") if isinstance(payload, dict) else None
            if extra:
                existing = {str(row.get("id")) for row in catalog["skills"]}
                for row in extra:
                    sid = str(row.get("id") or "")
                    if sid and sid not in existing:
                        catalog["skills"].append(row)
                        existing.add(sid)
    return catalog


def select_skills(task: TaskClass, user_text: str = "", labels: list[str] | None = None) -> list[dict]:
    catalog = load_skill_catalog()
    lower = (user_text or "").lower()
    wanted = {task.value, *(labels or [])}
    chosen = []
    seen: set[str] = set()
    for row in catalog.get("skills") or []:
        skill_id = str(row.get("id") or "")
        when = row.get("when_to_use") or []
        names = {str(item) for item in when} if isinstance(when, list) else set()
        tokens = [str(item).lower() for item in (row.get("trigger_tokens") or [])]
        token_hit = bool(tokens) and any(token in lower for token in tokens)
        if "all" in names or wanted & names or token_hit:
            if skill_id and skill_id not in seen:
                seen.add(skill_id)
                chosen.append(row)
    return compose_skills(chosen)


def skill_policy_text(task: TaskClass, user_text: str = "", labels: list[str] | None = None) -> tuple[list[str], str]:
    rows = select_skills(task, user_text, labels=labels)
    prompt_rows = rows[:PROMPT_SKILL_CAP]
    ids = [str(row.get("id")) for row in rows]
    lines = [str(row.get("prompt_policy") or "") for row in prompt_rows if row.get("prompt_policy")]
    return ids, " ".join(lines).strip()


def catalog_summary() -> dict:
    catalog = load_skill_catalog()
    return {
        "version": catalog.get("version"),
        "skills": [
            {
                "id": row.get("id"),
                "purpose": row.get("purpose"),
                "when_to_use": row.get("when_to_use"),
                "cost_profile": row.get("cost_profile"),
                "default_model": (row.get("strategy") or {}).get("default_model") if isinstance(row.get("strategy"), dict) else None,
                "escalation_model": (row.get("strategy") or {}).get("escalation_model") if isinstance(row.get("strategy"), dict) else None,
            }
            for row in (catalog.get("skills") or [])
        ],
    }


def skill_chain(task: TaskClass, selected: list[str] | None = None) -> list[str]:
    selected = selected or [str(row.get("id")) for row in select_skills(task)]
    wanted = CHAIN_TEMPLATES.get(task.value, tuple(selected))
    selected_set = set(selected)
    ordered = [item for item in wanted if item in selected_set]
    for item in selected:
        if item not in ordered:
            ordered.append(item)
    return ordered[:8]


def format_chain(task: TaskClass, selected: list[str] | None = None) -> str:
    chain = skill_chain(task, selected)
    if not chain:
        return "SKILL CHAIN\n(none)"
    return "SKILL CHAIN\n" + " → ".join(chain)


def format_skills(rows: list[dict] | None = None) -> str:
    catalog = rows if rows is not None else (load_skill_catalog().get("skills") or [])
    lines = ["SKILLS"]
    for row in catalog:
        strategy = row.get("strategy") if isinstance(row.get("strategy"), dict) else {}
        lines.append(
            f"- {row.get('id')}: {row.get('purpose')} "
            f"[{row.get('cost_profile') or 'n/a'}] "
            f"default={strategy.get('default_model') or '-'} "
            f"escalate={strategy.get('escalation_model') or '-'}"
        )
    return "\n".join(lines)


def search_skills(query: str) -> list[dict[str, Any]]:
    needle = query.strip().lower()
    hits: list[dict[str, Any]] = []
    if not needle:
        return hits
    for row in load_skill_catalog().get("skills") or []:
        hay = " ".join(
            [
                str(row.get("id") or ""),
                str(row.get("purpose") or ""),
                " ".join(str(item) for item in (row.get("when_to_use") or [])),
                " ".join(str(item) for item in (row.get("trigger_tokens") or [])),
            ]
        ).lower()
        if needle in hay:
            hits.append(row)
    return hits


def recommend_skills(task_text: str) -> list[dict[str, Any]]:
    from aihq.intent import classify_task

    task = classify_task(task_text)
    selected = select_skills(task, task_text)
    chain = skill_chain(task, [str(row.get("id")) for row in selected])
    by_id = {str(row.get("id")): row for row in (load_skill_catalog().get("skills") or [])}
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sid in [*chain, *[str(row.get("id")) for row in selected]]:
        if sid in seen:
            continue
        seen.add(sid)
        row = by_id.get(sid)
        if row:
            why = row.get("purpose") or f"Matches {task.value}"
            when = row.get("when_to_use") or []
            ordered.append({**row, "why": f"{why} (when: {', '.join(str(item) for item in when) or task.value})"})
    return ordered[:8]


def format_skill_search(query: str) -> str:
    hits = search_skills(query)
    lines = [f"SKILL SEARCH  {query!r}", ""]
    if not hits:
        lines.append("No matching skills in the local catalog.")
        return "\n".join(lines)
    for row in hits:
        lines.append(f"- {row.get('id')}: {row.get('purpose')}")
    return "\n".join(lines)


def format_skill_recommend(task_text: str) -> str:
    rows = recommend_skills(task_text)
    lines = [f"SKILLS RECOMMENDED  for {task_text!r}", ""]
    if not rows:
        lines.append("No skill matched. HQ still routes without a skill overlay.")
        return "\n".join(lines)
    for row in rows:
        lines.append(str(row.get("id")))
        lines.append(f"  why: {row.get('why')}")
    return "\n".join(lines)


def skill_stats(limit: int = 400) -> dict[str, Any]:
    from collections import Counter, defaultdict

    from aihq.paths import OUTCOMES_PATH
    from aihq.usage_engine import _load_jsonl

    rows = _load_jsonl(OUTCOMES_PATH, limit)
    if not rows:
        return {"skills": [], "note": "No recorded skill outcomes yet. Stats stay unlabeled."}
    uses: Counter[str] = Counter()
    success: dict[str, list[bool]] = defaultdict(list)
    classes: dict[str, Counter[str]] = defaultdict(Counter)
    models: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        ok = row.get("success") is True or str(row.get("result") or "") in {"ok", "success"}
        task = str(row.get("task") or row.get("task_class") or "")
        model = str(row.get("model") or "")
        for skill in row.get("skills") or []:
            sid = str(skill)
            uses[sid] += 1
            success[sid].append(bool(ok))
            if task:
                classes[sid][task] += 1
            if model:
                models[sid][model] += 1
    out = []
    for sid, count in uses.most_common():
        trials = success.get(sid) or []
        rate = round(100 * sum(1 for item in trials if item) / len(trials), 1) if trials else None
        common_class = classes[sid].most_common(1)[0][0] if classes[sid] else None
        common_model = models[sid].most_common(1)[0][0] if models[sid] else None
        out.append(
            {
                "id": sid,
                "use_count": count,
                "success_rate": rate,
                "average_task_class": common_class,
                "common_models": [item for item, _n in models[sid].most_common(3)] or None,
                "common_model": common_model,
                "user_feedback": None,
                "basis": "MEASURED",
            }
        )
    return {"skills": out, "note": "Only skills that appear in routing-outcomes.jsonl. Unused catalog skills are omitted, not shown as 0%."}


def format_skill_stats(payload: dict[str, Any] | None = None) -> str:
    data = payload or skill_stats()
    lines = ["SKILL STATS  (recorded evidence only)", ""]
    rows = data.get("skills") or []
    if not rows:
        lines.append(str(data.get("note") or "UNKNOWN"))
        return "\n".join(lines)
    for row in rows[:24]:
        rate = f"{row.get('success_rate')}%" if row.get("success_rate") is not None else "—"
        klass = row.get("average_task_class") or "—"
        models = ", ".join(row.get("common_models") or []) or "—"
        lines.append(f"{row.get('id')}: uses={row.get('use_count')}  success={rate}  class={klass}  models={models}")
    lines.append(str(data.get("note") or ""))
    return "\n".join(lines)


def format_plan_skills(plan) -> str:
    skills = list(getattr(plan, "skills", None) or [])
    spec = getattr(plan, "spec", None) or {}
    labels = list(getattr(plan, "labels", None) or [])
    task = str(spec.get("task_class") or "")
    by_id = {str(row.get("id")): row for row in (load_skill_catalog().get("skills") or [])}
    lines = ["SKILLS", ""]
    if not skills:
        lines.append("—  no skill overlay for this plan")
    for sid in skills:
        row = by_id.get(sid) or {}
        purpose = str(row.get("purpose") or f"Matches {task or 'this task'}")
        when = ", ".join(str(item) for item in (row.get("when_to_use") or [])) or task or "—"
        lines.append(sid)
        lines.append(f"  why: {purpose} (when: {when})")
        if labels:
            overlap = set(labels) & {str(item) for item in (row.get("when_to_use") or [])}
            if overlap:
                lines.append(f"  labels: {', '.join(sorted(overlap))}")
    lines.extend(
        [
            "",
            "[W] why this skill?   [D] details   [C] change   [X] remove",
            "Change/remove are plan overlays for the next confirm; they do not rewrite the catalog.",
        ]
    )
    return "\n".join(lines)
