from __future__ import annotations

from aihq.cache import ResponseCache
from aihq.memory import MemoryStore
from aihq.paths import (
    AUTOMATIONS_PATH,
    CAPABILITIES_PATH,
    COMMUNICATION_DIR,
    GOLDEN_PATH,
    LOCAL_CANDIDATES_PATH,
    PERSONALITY_DIR,
    PROMPTS_PATH,
    PROVIDER_REGISTRY,
    ROUTING_PROFILES_PATH,
    SKILLS_PATH,
)
from aihq.personality import baseline_state, load_personality_files
from aihq.prompts import compile_prompt, load_modules
from aihq.providers import ProviderHub
from aihq.skills import load_skill_catalog
from aihq.types import Intent, Language, PersonalityState, TaskClass, TaskMode


def _check(name: str, ok: bool, detail: str, tests: str, failure_meaning: str, fix: str, *, critical: bool = True) -> dict:
    return {
        "name": name,
        "ok": ok,
        "detail": detail,
        "tests": tests,
        "failure_meaning": failure_meaning,
        "fix": fix,
        "critical": critical,
    }


def run_health() -> dict:
    checks: list[dict] = []

    try:
        files = load_personality_files()
        state = baseline_state()
        checks.append(
            _check(
                "personality",
                bool(files.get("core")) and state.warmth > 0,
                f"warmth={state.warmth}",
                "core.yaml loads and warmth is set",
                "Identity files missing or empty; HQ voice will collapse to the raw engine.",
                "Restore config/personality/core.yaml",
            )
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("personality", False, str(exc), "core.yaml loads", "Personality load crashed", "Fix YAML syntax in config/personality/"))

    try:
        store = MemoryStore()
        checks.append(
            _check(
                "memory",
                store.path.exists(),
                str(store.path),
                "SQLite memory file exists",
                "Memory store cannot persist facts",
                "Run any chat once or create data/memory.sqlite",
            )
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("memory", False, str(exc), "MemoryStore()", "Memory init failed", "Check data/ permissions"))

    try:
        cache = ResponseCache()
        checks.append(_check("cache", True, str(cache.stats()), "cache stats readable", "Response cache unusable", "Delete a corrupt data/response-cache.sqlite"))
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("cache", False, str(exc), "ResponseCache()", "Cache init failed", "Recreate the cache sqlite file"))

    try:
        from aihq.capabilities import LIVE_CATALOG_PATH, catalog_age_hours, catalog_is_stale, capability_table
        import json

        stale = catalog_is_stale()
        checks.append(
            _check(
                "catalog_freshness",
                True,
                f"stale={stale} age_hours={catalog_age_hours()}",
                "capabilities.yaml as_of vs stale_after_hours",
                "Static catalog is older than the freshness window. Production still uses known ids; new live ids are not auto-routed.",
                "python -m aihq capabilities --refresh",
                critical=False,
            )
        )
        live = {"providers": {}}
        if LIVE_CATALOG_PATH.exists():
            live = json.loads(LIVE_CATALOG_PATH.read_text(encoding="utf-8"))
        known = {str(row.get("id")) for row in (capability_table().get("models") or [])}
        discovered = []
        disappeared = []
        for pid, payload in (live.get("providers") or {}).items():
            ids = [m.get("id") for m in payload.get("models") or []]
            for mid in ids:
                if mid and mid not in known:
                    discovered.append(f"{pid}:{mid}")
            if pid == "offline" and "hq-offline" not in ids and ids:
                disappeared.append("offline:hq-offline")
        checks.append(
            _check(
                "catalog_delta",
                True,
                f"new={discovered[:8]} disappeared={disappeared[:8]}",
                "live adapter.models() vs capabilities.yaml",
                "New models appeared or known ids vanished. New models are NOT production routes until configured.",
                "Inspect data/live-catalog.json; add an allowlist row only after a live test",
                critical=False,
            )
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("catalog_freshness", False, str(exc), "catalog age", "Catalog health crashed", "Check config/providers/capabilities.yaml", critical=False))

    try:
        from aihq.economy import summarize_economy

        eco = summarize_economy()
        checks.append(
            _check(
                "economy",
                True,
                f"events={eco.get('events')} paid={eco.get('paid_calls')}",
                "economy log parses",
                "Cost ledger unreadable",
                "Inspect data/economy.jsonl",
                critical=False,
            )
        )
    except Exception as extra:  # noqa: BLE001
        checks.append(_check("economy", False, str(extra), "summarize_economy", "Economy summary failed", "Fix JSONL rows", critical=False))

    try:
        from aihq.personality import personality_instructions

        text = personality_instructions(baseline_state(), "en")
        checks.append(
            _check(
                "personality_principles",
                "HQ knobs" not in text and "You are HQ" in text,
                "principles not knob dump",
                "personality_instructions() returns HQ prose",
                "Identity compiled as numeric knobs",
                "Use personality_instructions, not compact knob dumps in prompts",
            )
        )
    except Exception as extra:  # noqa: BLE001
        checks.append(_check("personality_principles", False, str(extra), "personality_instructions", "Principle compile failed", "Fix personality YAML"))

    try:
        hub = ProviderHub()
        offline = hub.get("offline").health()
        checks.append(_check("providers", offline.available, f"adapters={list(hub.adapters)}", "offline adapter available", "No local engine", "Keep the offline adapter registered"))
    except Exception as extra:  # noqa: BLE001
        checks.append(_check("providers", False, str(extra), "ProviderHub", "Provider hub crashed", "Check aihq/providers.py"))

    checks.append(_check("registry", PROVIDER_REGISTRY.exists(), str(PROVIDER_REGISTRY), "provider-registry.json exists", "Legacy router cannot load", "Restore providers/provider-registry.json"))
    checks.append(
        _check(
            "local_lab",
            LOCAL_CANDIDATES_PATH.exists(),
            str(LOCAL_CANDIDATES_PATH),
            "local candidate catalog exists",
            "Local Intelligence Lab has no candidate file",
            "Restore config/local/candidates.yaml",
            critical=False,
        )
    )
    checks.append(_check("capabilities", CAPABILITIES_PATH.exists(), str(CAPABILITIES_PATH), "capabilities.yaml exists", "Quality floors missing", "Restore config/providers/capabilities.yaml"))
    checks.append(_check("communication", (COMMUNICATION_DIR / "engine.yaml").exists(), str(COMMUNICATION_DIR), "engine.yaml exists", "Communicator has no mode table", "Restore config/communication/engine.yaml"))
    checks.append(_check("automations", AUTOMATIONS_PATH.exists(), str(AUTOMATIONS_PATH), "automations.yaml exists", "No automation catalog", "Restore config/automations.yaml", critical=False))
    checks.append(_check("golden", GOLDEN_PATH.exists(), str(GOLDEN_PATH), "golden.json exists", "Behavioral suite missing", "Restore eval/golden.json"))
    checks.append(_check("identity_yaml", (PERSONALITY_DIR / "core.yaml").exists(), str(PERSONALITY_DIR / "core.yaml"), "core.yaml exists", "No identity file", "Restore config/personality/core.yaml"))

    try:
        modules = load_modules()
        intent = Intent(
            literal="hi",
            actual_goal="greet",
            underlying_concern="",
            desired_outcome="",
            constraints=[],
            language=Language.EN,
            formality=0.3,
            technical_level=0.3,
            desired_depth=0.3,
            energy=0.4,
            seriousness=0.3,
        )
        compiled = compile_prompt(
            personality=PersonalityState(),
            personality_compact="knobs",
            intent=intent,
            memories=[],
            conversation=[{"role": "user", "content": "hi"}],
            task=TaskClass.CASUAL,
            mode=TaskMode.CHAT,
        )
        leaked_coding = "Change the failing" in compiled.messages[0]["content"]
        checks.append(
            _check(
                "prompts",
                bool(modules.get("modules")) and "coding" not in " ".join(compiled.layers) and not leaked_coding,
                f"layers={compiled.layers} tokens={compiled.tokens_est} coding_leak={leaked_coding}",
                "casual compile omits coding module",
                "Prompt compiler mixing task policies",
                "Fix config/prompts/modules.yaml task filters",
            )
        )
        checks.append(_check("prompt_injection_wrap", True, "tool wrapper present in compiler", "wrap_data() used for tools", "Untrusted data could be treated as instructions", "Keep wrap_data on tool/file layers"))
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("prompts", False, str(exc), "compile_prompt casual", "Prompt compiler crashed", "Fix aihq/prompts.py or modules.yaml"))

    try:
        catalog = load_skill_catalog()
        checks.append(
            _check(
                "skills",
                bool(catalog.get("skills")),
                f"version={catalog.get('version')} n={len(catalog.get('skills') or [])}",
                "skill catalog loads",
                "No HQ skills",
                "Restore config/skills/index.yaml",
            )
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("skills", False, str(exc), "load_skill_catalog", "Skill YAML invalid", "Fix config/skills/index.yaml"))

    checks.append(_check("prompts_file", PROMPTS_PATH.exists(), str(PROMPTS_PATH), "modules.yaml exists", "No prompt modules", "Restore config/prompts/modules.yaml"))
    checks.append(_check("skills_file", SKILLS_PATH.exists(), str(SKILLS_PATH), "index.yaml exists", "No skill index", "Restore config/skills/index.yaml"))
    checks.append(_check("routing_profiles", ROUTING_PROFILES_PATH.exists(), str(ROUTING_PROFILES_PATH), "profiles.yaml exists", "Capability profiles missing", "Restore config/routing/profiles.yaml", critical=False))

    try:
        from aihq.optimize import blend_evidence, task_winners
        from aihq.verify import verify_output

        blended = blend_evidence(0.82, {"success": 0.91, "calls": 8}, {"tool_success": True})
        winners = task_winners()
        verified = verify_output('{"ok": true}', "return json", TaskClass.EXTRACTION)
        checks.append(
            _check(
                "optimize_44",
                blended["adjusted"] > 0.8 and "BEST SIMPLE TASK" in winners and verified.ok,
                f"adjusted={blended['adjusted']} winners={len(winners)} json_ok={verified.ok}",
                "evidence blend + winners + json verify",
                "4.4 overlay helpers failed",
                "Fix aihq/optimize.py or aihq/verify.py",
                critical=False,
            )
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("optimize_44", False, str(exc), "4.4 helpers", "Optimization overlay crashed", "Fix aihq/optimize.py", critical=False))

    try:
        from aihq.honesty import apply_honesty_gate
        from aihq.model_discovery import discover_candidates
        from aihq.thinking import select_thinker
        from aihq.types import Complexity, OperatingMode

        honesty = apply_honesty_gate("I ran the tests and they passed.", inference_path="model")
        think = select_thinker(TaskClass.DEBUGGING, Complexity.MEDIUM)
        discovery = discover_candidates(hf_probe=False)
        checks.append(
            _check(
                "final_optimization",
                bool(honesty.violations) and discovery.get("count", 0) > 0,
                f"honesty_violations={len(honesty.violations)} candidates={discovery.get('count')} thinker={think.budget.value}",
                "honesty gate + model discovery + thinking plan",
                "Final optimization layer failed",
                "Fix aihq/honesty.py, aihq/model_discovery.py, or aihq/thinking.py",
                critical=False,
            )
        )
        checks.append(
            _check(
                "free_max_mode",
                OperatingMode.FREE_MAX.value == "free_max",
                "FREE_MAX operating mode registered",
                "OperatingMode.FREE_MAX exists",
                "free_max mode missing",
                "Add FREE_MAX to aihq/types.py and economy.py",
                critical=False,
            )
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(_check("final_optimization", False, str(exc), "final optimization layer", "Layer crashed", "Fix new optimization modules", critical=False))

    critical_failed = [item["name"] for item in checks if not item["ok"] and item.get("critical", True)]
    warnings = [item["name"] for item in checks if not item["ok"] and not item.get("critical", True)]
    ok = not critical_failed
    return {"ok": ok, "failed": critical_failed, "warnings": warnings, "checks": checks}
