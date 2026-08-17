from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


def _running_unit_tests() -> bool:
    if os.environ.get("AIHQ_TEST", "").strip().lower() in {"1", "true", "yes"}:
        return True
    argv0 = str(sys.argv[0] or "").replace("\\", "/").lower()
    if "unittest" in argv0 or argv0.endswith("/pytest") or argv0.endswith("/pytest.exe"):
        return True
    if "-m" in sys.argv:
        try:
            idx = sys.argv.index("-m")
        except ValueError:
            idx = -1
        if idx >= 0 and idx + 1 < len(sys.argv) and sys.argv[idx + 1].startswith(("unittest", "pytest")):
            return True
    return False


def tests_offline() -> bool:
    return _running_unit_tests()


def _discover_root() -> Path:
    home = os.environ.get("AIHQ_HOME")
    if home:
        return Path(home).expanduser().resolve()
    here = Path(__file__).resolve().parent
    repo = here.parent
    if (repo / "config" / "skills" / "index.yaml").exists():
        return repo
    for parent in here.parents:
        if (parent / "config" / "skills" / "index.yaml").exists():
            return parent
    return repo


def _discover_data(root: Path) -> Path:
    override = os.environ.get("AIHQ_DATA")
    if override:
        return Path(override).expanduser().resolve()
    if tests_offline():
        tmp = Path(tempfile.mkdtemp(prefix="aihq-tests-"))
        os.environ["AIHQ_TEST"] = "1"
        os.environ["AIHQ_DATA"] = str(tmp)
        return tmp
    return root / "data"


ROOT = _discover_root()
CONFIG = ROOT / "config"
PERSONALITY_DIR = CONFIG / "personality"
COMMUNICATION_DIR = CONFIG / "communication"
ROUTING_DIR = CONFIG / "routing"
MEMORY_DIR = CONFIG / "memory"
ACCOUNTS_PATH = CONFIG / "accounts.yaml"
ACCOUNTS_EXAMPLE_PATH = CONFIG / "accounts.example.yaml"
PROJECTS_PATH = CONFIG / "projects.yaml"
AUTOMATIONS_PATH = CONFIG / "automations.yaml"
GOLDEN_PATH = ROOT / "eval" / "golden.json"
DATA = _discover_data(ROOT)
MEMORY_DB = DATA / "memory.sqlite"
TRACE_DIR = DATA / "traces"
OUTCOMES_PATH = DATA / "routing-outcomes.jsonl"
FEEDBACK_PATH = DATA / "feedback.jsonl"
CACHE_DB = DATA / "response-cache.sqlite"
ECONOMY_LOG = DATA / "economy.jsonl"
MODE_PATH = DATA / "operating-mode.json"
HEALTH_PROBE_PATH = DATA / "last-health-probe.json"
CAPABILITIES_PATH = CONFIG / "providers" / "capabilities.yaml"
ECONOMY_POLICY = CONFIG / "economy" / "policy.yaml"
MARKET_OVERLAY = DATA / "market-overlay.json"
PROMPTS_PATH = CONFIG / "prompts" / "modules.yaml"
SKILLS_PATH = CONFIG / "skills" / "index.yaml"
SKILLS_DIR = CONFIG / "skills"
PLAYBOOK_PATH = CONFIG / "skills" / "playbook.yaml"
ROUTING_PROFILES_PATH = ROUTING_DIR / "profiles.yaml"
FALLBACKS_PATH = ROUTING_DIR / "fallbacks.yaml"
AGENTS_PATH = CONFIG / "agents" / "policies.yaml"
TOOLS_CATALOG_PATH = CONFIG / "tools" / "catalog.yaml"
TELEMETRY_PATH = DATA / "model-telemetry.json"
CONVERSATION_STATE = DATA / "conversation-state.json"
EXPORT_DIR = DATA / "exports"
BENCHMARK_DIR = DATA / "benchmarks"
LOCAL_CANDIDATES_PATH = CONFIG / "local" / "candidates.yaml"
LOCAL_LAB_DIR = DATA / "local-lab"
ORCHESTRATOR_CONFIG = ROOT / "orchestrator" / "config.json"
PROVIDER_REGISTRY = ROOT / "providers" / "provider-registry.json"
MODEL_SCORES = ROOT / "models" / "model-scores.json"
