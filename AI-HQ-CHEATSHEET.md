# AI-HQ Cheat Sheet

Canonical workflow: `AI-SESSION-PROTOCOL.md`  ·  routes: `AI-TOOL-ROUTING.md`

| Need | Route |
|---|---|
| Tiny | Cursor Tab |
| Known narrow edit | Cursor Inline / Ctrl+K |
| Unknown | `/scout` + Auto |
| Normal | `/build` + Auto |
| Hard | Codex GPT-5.6 Terra Medium; Sol Medium is the lower-usage fallback |
| Long/system/audit | Codex CLI |
| Current research | ChatGPT or Codex `research` |
| Free / multi-model job | `python orchestrator/ai_router.py route "..." --shadow` |
| Model status | `python orchestrator/ai_router.py health` |
| Available models | `python orchestrator/ai_router.py models` |
| Check route | `python orchestrator/ai_router.py route "..."` |
| Live free benchmark | `python orchestrator/ai_router.py benchmark --live --budget 26` |
| HQ chat (identity layer) | `python -m aihq chat "..."` |
| Why did HQ do that? | `python -m aihq why` |
| Economy / cache / mode | `python -m aihq economy` · `python -m aihq cache` · `python -m aihq mode smart` |
| Economy benchmark | `python -m aihq eval --economy` |
| Memory / providers / eval | `python -m aihq memory list` · `python -m aihq providers` · `python -m aihq eval` |
| HQ control center | `python -m aihq hq` |
| Connect Codex profile | `python -m aihq connect --provider codex --profile new_codex` |
| Persona / routing / feedback | `python -m aihq persona` · `python -m aihq routing` · `python -m aihq feedback good` |
| Personality / communication eval | `python -m aihq eval --personality` · `python -m aihq eval --communication` |

**New goal:** fresh chat  ·  **Resume:** read the compact handoff

**Context:** symbol → lines → file → related files → targeted search → broader only with proof.

**Specialist:** invoke only the matching skill. A simple rename needs none.

**Test:** local/static → targeted → related → typecheck/build → full suite at a milestone.

**Fail:** classify the cause, collect new evidence, change the hypothesis or route; never repeat blindly.

**Done:** inspect diff → verify acceptance → report uncertainty → stop.

**Safety:** workspace-scoped writes by default. Confirm deletion, personal-file changes, secrets, credentials, resets, publishing, paid actions, and system-wide installs.
