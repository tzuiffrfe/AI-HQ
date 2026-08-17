from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from aihq.memory import MemoryStore
from aihq.paths import DATA, PERSONALITY_DIR, PROMPTS_PATH, ROOT, ECONOMY_POLICY, ROUTING_DIR, SKILLS_PATH
from aihq.secrets import redact, redact_mapping
from aihq.skills import catalog_summary


def export_bundle(store: MemoryStore | None = None, dest: Path | None = None) -> Path:
    store = store or MemoryStore()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = dest or (DATA / "exports" / f"aihq-export-{stamp}.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    memories = []
    for row in store.list():
        payload = redact_mapping({**row.__dict__, "layer": row.layer.value, "extra": row.extra})
        payload["content"] = redact(str(payload.get("content") or ""))
        memories.append(payload)
    bundle = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "root": str(ROOT),
        "personality_core": redact((PERSONALITY_DIR / "core.yaml").read_text(encoding="utf-8")) if (PERSONALITY_DIR / "core.yaml").exists() else "",
        "prompt_version": redact(PROMPTS_PATH.read_text(encoding="utf-8")[:4000]) if PROMPTS_PATH.exists() else "",
        "skills": catalog_summary(),
        "economy_policy": redact(ECONOMY_POLICY.read_text(encoding="utf-8")[:4000]) if ECONOMY_POLICY.exists() else "",
        "routing_learning": redact((ROUTING_DIR / "learning.yaml").read_text(encoding="utf-8")[:2000]) if (ROUTING_DIR / "learning.yaml").exists() else "",
        "skills_file": redact(SKILLS_PATH.read_text(encoding="utf-8")[:4000]) if SKILLS_PATH.exists() else "",
        "memory": memories,
        "note": "Secrets redacted. This is a local backup, not a provider dump.",
    }
    dest.write_text(json.dumps(bundle, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    return dest
