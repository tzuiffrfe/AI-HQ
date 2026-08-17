# AI HQ 4.2

AI HQ owns identity, memory, communication, prompting, judging, skills, traces, and inference accounting.

Models are replaceable engines. There is no Codex personality or OpenRouter personality. There is only HQ, expressed through whatever engine is healthy.

Daily coding routes stay in `AI-TOOL-ROUTING.md`. The recommendation CLI stays `orchestrator/ai_router.py`. Paid spillover stays off.

This document describes **actual** 4.2 behavior after calibration. 4.3 added local-lab and capability scoring. **4.4** is the evidence/BEST overlay — see `docs/AI-HQ-4.4-ARCHITECTURE.md`. It is not a wishlist.

## What 4.2 decided

Measured on the offline HQ engine plus the static capability catalog (see `python -m aihq eval --calibration`):

- **SMART/BALANCED overlay simplified** to cheapest reliable capable model that clears the task floor. If none does, HQ stays **offline** (spillover remains off). Expected-value routing matched cheapest-reliable on the free catalog. Outcome **B**.
- **L2 semantic cache removed.** L0 exact and L1 normalized remain. Jaccard near-misses were not precise enough to keep.
- **Unmatched core memories are no longer injected.** Retrieval requires keyword/key overlap. No vector database.
- **Research is an honest query cache**, not a knowledge graph. Live source retrieval is not validated.
- **Communication and heuristic rewrite run only when they change something** (canned flags, non-technical tasks, or complex work).
- **New live catalog ids are not auto-routed.** Health can report them; production still uses configured ids.
- **Routing multipliers need 8 samples**, a recent window, and rollback if quality drops.

## Request lifecycle

```text
user
→ ingest / language / intent / emotion / constraints / coding-work class
→ conversation state
→ transform reuse (only if the transform actually changes the text)
→ deterministic (arithmetic, percent, units, sha256, json, git metadata, mode lookup, memory lookup)
→ cache (L0 exact, L1 normalized)
→ memory + project context (only if likely relevant and overlapping)
→ skill select (task-matched composition, not the whole catalog)
→ prompt compile (principles, conflict resolve, trust wrap, budget)
→ route (legacy HQ router for why + simple-smart overlay on SMART/BALANCED)
→ execute (fallback preserves HQ identity/context)
→ communication engine (skipped on clean technical drafts)
→ quality gate / targeted rewrite (skipped when no canned flags and not complex)
→ learn + trace + cost ledger
```

Simple asks should exit before a model call. Complex asks may use a thinker model in quality modes. HQ still owns the voice.

Naive mode skips cache and deterministic exits on purpose, as a baseline.

## Prompt compiler

Modules live in `config/prompts/modules.yaml`. `aihq/prompts.py`:

1. injects core policy and identity always
2. injects only the matching task/communication module
3. injects personality as principles, not a knob dump
4. wraps tool output as untrusted data
5. resolves concise vs exhaustive, and formal vs casual, from intent
6. drops low-priority layers if the word budget is exceeded

The always-on “prefer no model…” capability module was removed in 4.2; the pipeline already enforces that order.

Priority: safety → task correctness → tools/environment → user request → project → communication prefs → personality → style.

Personality never overrides correctness. Cursor inherits identity from `.cursor/rules/ai-hq-identity.mdc`, not the memory database.

```powershell
python -m aihq eval --prompt
python -m aihq eval --skills
```

## Personality and communication

Versioned YAML in `config/personality/`. Numeric knobs still adapt warmth/directness/humor internally. The compiled prompt uses `personality_instructions()`, not `HQ knobs w=0.72`.

`config/communication/engine.yaml` owns conversation modes. The communicator preserves code fences and tool JSON, strips canned openers, and does not invent facts. Clean coding/debug/architecture drafts skip the style pass.

4.2 did not add personality features. Offline golden tests still measure HQ behavior. Live vendor identity is only as good as the last live sample; do not treat offline naturalness scores as Codex quality.

## Memory

SQLite at `data/memory.sqlite`. Layers: core, project, conversation, episodic, temporary. Origins: explicit, inferred, derived, system, project. Explicit outranks inferred. Updates keep `previous_content` when a fact is superseded.

Retrieval is metadata/project filter then keyword overlap, with an optional `value_score` boost. Untrusted “ignore previous instructions” text is not stored. There is no vector database; keyword search is still the measured path.

```powershell
python -m aihq memory list
python -m aihq memory edit <id> --content "..."
python -m aihq memory forget <id>
python -m aihq memory export
python -m aihq export
```

## Skills

Compact HQ policies in `config/skills/index.yaml`. These are not a second copy of Cursor/Codex Agent Skills. The orchestrator still lazy-loads `skills/` for coding tools.

HQ selects skills by task class and may compose several (coding + git + testing). Only `prompt_policy` is injected.

```powershell
python -m aihq skills
```

## Routing and economy

Order: no call → cache → reuse/transform → deterministic → local → free → cheap → strong → frontier.

A request earns expensive inference. SMART/BALANCED keep paid spillover off. If no free/local model clears the task quality floor, HQ records that rejection and stays local rather than silently billing.

Quality floors are calibrated to **this catalog** (offline templates sit near 0.55). They are not a 0–100 marketing scale.

SMART/BALANCED use cheapest reliable capable. **BEST** uses evidence-adjusted quality per second among policy-allowed engines and still honors `paid_spillover`. QUALITY still uses expected-value (`quality × reliability × task-fit / cost`) when paid is allowed. MAX_QUALITY still prefers the highest floor except on simple tasks.

```powershell
python -m aihq mode smart
python -m aihq chat "What is 17×24?"
python -m aihq mode best
python -m aihq lab discover
python -m aihq why
python -m aihq why --json
python -m aihq costs
python -m aihq health
python -m aihq eval --economy
python -m aihq eval --calibration
python -m aihq eval --ci
```

`try_no_model` covers arithmetic, percents, unit conversions, sha256, JSON pretty-print/sort, repo-scoped path existence, env-var presence (names only), exact git branch/status phrases (including “what branch am I on”), and operating-mode lookup. Translation is **not** faked as a transform.

Cost ledger (`aihq/accountant.py`) records model/paid/free/local calls, tokens, cached tokens, reasoning tokens, and:

| basis | meaning |
| --- | --- |
| MEASURED | known zero (local/cache/deterministic) or a provider `usage.cost` field |
| ESTIMATED | catalog $/1M rates × returned token counts |
| UNKNOWN | no usable prices (typical for Codex quota) |

`actual_cost_eur` is the reportable number for MEASURED or ESTIMATED. It is **not** an invoice. Do not say “we saved €X” from ESTIMATED or UNKNOWN. Do not report Codex live tests as zero cost.

Modes: `ultra_free`, `free`, `smart` (default), `balanced`, `best`, `quality`, `max_quality`, `local`, `cheap`, `fast`, `private`, `naive`.

## Providers

Adapters in `aihq/providers.py`. Personality never imports a vendor SDK.

Adding a provider should be: one adapter (or the OpenAI-compatible HTTP class), one registry/config entry, one capabilities row. Do not teach twelve subsystems about a vendor.

`adapter.models()` is live when the provider allows it: OpenAI-compatible `/models`, Ollama `/api/tags`. Codex CLI `codex models` opens a TUI and is not used for discovery. Otherwise the adapter returns a **fallback** list and sets `catalog_source=fallback`.

```powershell
python -m aihq connect --provider codex --profile new_codex
python -m aihq providers --test codex
python -m aihq capabilities --refresh
```

A live Codex request was verified in 4.1 via `python -m aihq providers --test codex` (CLI 0.147.0, banner model `gpt-5.6-sol`). Usage/pricing were empty, so Codex cost stays UNKNOWN. Re-run `--live` to refresh that sample; do not invent prices.

Hot-swap (`--provider openrouter`) changes the engine, not memory, personality YAML, or routing policy files. If provider A fails, HQ falls back toward offline while keeping compiled identity and task context.

## Observability

`python -m aihq why` is an engineer summary: task, goal, route, floor, skills, memory, tools, cache, prompt budget, cost basis, judge/rewrite. Pass `--json` for the full redacted trace. No chain-of-thought dump.

`python -m aihq health` flags personality, memory, cache, stale catalog, catalog delta, economy log, prompt injection wrap, and skills. Each check states what it tests, what failure means, and how to fix it. Catalog staleness is a warning, not a production outage.

## Evaluation

```powershell
python -m unittest discover -s tests -v
python -m aihq eval --ci
python -m aihq eval
python -m aihq eval --personality
python -m aihq eval --communication
python -m aihq eval --economy
python -m aihq eval --prompt
python -m aihq eval --skills
python -m aihq eval --calibration
python -m aihq eval --live
python orchestrator/ai_router.py route "Find where promotion logic lives."
```

Suites: `fast`/`--ci` = unit tests; `normal` = golden eval; `full`/`--calibration` = workflow battery; `live` = Codex ping if the CLI is present.

Economy eval compares naive / smart / ultra_free / balanced / quality on the **offline** engine. That measures call avoidance, not live Codex quality or EUR invoices.

Calibration workflows live in `benchmarks/workflows-42.json` (~48 representative tasks). They measure HQ routing/memory/communication on the offline engine unless `--live` is passed.

## Adding things

- Prompt module: `config/prompts/modules.yaml` (block lists only; the YAML loader does not parse `[inline]` arrays)
- HQ skill: `config/skills/index.yaml` + optional golden case
- Personality mode: `config/personality/modes.yaml`
- Provider: registry row + adapter if not OpenAI-compatible HTTP + capabilities row
- Automation: `config/automations.yaml` (no second daemon). Approval maps to autonomy: suggest=L1, ask=L2, auto=L3

## What 4.2 did not replace

The legacy orchestrator, provider registry, circuit breakers, communication engine, hierarchical memory, and Cursor/Codex daily engines remain the production path. 4.2 calibrates and simplifies the overlay on that path.

## Subsystem verdicts

| Subsystem | Verdict | Why |
| --- | --- | --- |
| Legacy router | KEEP | Production coding routes and `ai_router.py` still own daily recommendations |
| SMART overlay | SIMPLIFY | Collapsed to cheapest reliable capable; EV kept for QUALITY only |
| Expected-value formula | KEEP (narrow) | Useful when paid engines exist; redundant on an all-free SMART catalog |
| L0/L1 cache | KEEP | Exact and normalized hits avoid real calls |
| L2 semantic cache | REMOVE | Near-duplicate questions are not the same question |
| Deterministic gate | KEEP | Arithmetic/units/json/git/mode are free and correct |
| Hierarchical memory | KEEP | Explicit facts retrieve; injection blocked |
| Vector memory | DO NOT ADD | Keyword retrieval has not failed enough to justify it |
| Communication engine | SIMPLIFY | Conditional on canned/technical skip |
| Heuristic judge | SIMPLIFY | Skip rewrite when flags are empty and task is not complex |
| Prompt compiler | KEEP | Task-matched modules beat a static dump |
| Personality YAML | KEEP | No new knobs |
| Research notes | SIMPLIFY | Honest cache; not a graph |
| Claim/knowledge graph | DEPRECATE | JSONL query cache only |
| Multi-agent layer | DO NOT ADD | No benchmark evidence |
| Paid spillover | KEEP OFF | SMART must not silently bill |
| Cost basis enum | KEEP | MEASURED / ESTIMATED / UNKNOWN stay separate |
| Health | KEEP | Real checks with fix text |
| `why` human view | KEEP | JSON remains opt-in |
| Automations file | KEEP | No second daemon |
| HQ skills YAML | KEEP | Adding a skill is catalog + optional golden |

## Known limits

- Offline HQ is a local template engine, not a frontier model. Golden tests measure HQ behavior, not Codex quality.
- Codex EUR cost is UNKNOWN unless the CLI starts returning usage and prices. A successful live ping is not zero cost.
- Live `providers --test codex` / `eval --live` is only true after the official CLI is installed and authenticated.
- Research infrastructure exists; live source retrieval is not currently validated.
- No vector memory. No invented translation. No paid spillover in SMART.
- Estimation error vs provider invoices is UNKNOWN until a billed provider returns both usage and catalog prices on the same call.
- Human personality review of live Codex/OpenRouter samples remains a manual gap unless `--live` is run and read by a person.

4.2 remains the calibrated SMART overlay. 4.3 adds capability scoring, classified fallbacks, budget pressure, CHEAP/FAST/PRIVATE modes, and first-class Qwen 3.8 / Muse Glimmer / Unsloth Studio backends without auto-routing unmeasured models.

## 4.3 overlay

Capability routing lives in `aihq/score.py` and `config/routing/profiles.yaml`. Failure-class fallbacks live in `aihq/fallback.py`. Budgets in `config/economy/policy.yaml` stay null (unlimited) unless you set them. The Model Control Center is `python -m aihq hq` → http://127.0.0.1:8787.

Adding a model: capabilities row + provider adapter (OpenAI-compat HTTP if possible) + optional local-lab candidate. Do not edit SMART overlay conditionals for a new vendor.

Qwen 3.8, Muse Glimmer, and Unsloth setup: `docs/LOCAL-AI.md`.

## Disk cleanup

Conservative filesystem cleanup lives in `aihq/cleanup.py`. It never deletes by default.

```powershell
python -m aihq cleanup --scan
python -m aihq cleanup --safe
python -m aihq cleanup --safe --dry-run
```

`--scan` (or `python -m aihq cleanup` with no mode flag) writes `cleanup-report.md` and performs no deletion.

`--safe` removes only explicitly disposable items:

- Windows Recycle Bin
- `cursor-sandbox-cache` under `%LOCALAPPDATA%\Temp`
- temp **files** older than 7 days in `%LOCALAPPDATA%\Temp` (not whole profile folders)
- npm and pip caches via official cache-clean commands

### Never deleted by `--safe`

- project repositories, source code, `.git`, credentials, SSH keys
- `data/memory.sqlite`, personality config, routing policy, provider config
- `data/benchmarks/baseline-4.1.json`, `data/benchmarks/baseline-4.2.json`, `data/benchmarks/latest.json`
- model weights (Ollama, Hugging Face, local checkpoints) unless manually approved
- `node_modules`, Android SDK/AVD, browser profiles, installed applications
- Windows system directories outside supported temp/cache paths

### Review-only examples

- old benchmark run folders under `data/benchmarks/runs/` (keep latest)
- `uv` cache, Playwright browsers, Rust `target/`, Godot `.godot/`, project `artifacts/`
- Downloads installers/archives, duplicate large media, Android emulator images
- Cursor `state.vscdb`, Codex session archives, pc-overhaul backups

Report output: `cleanup-report.md` at repo root (override with `--out`).
