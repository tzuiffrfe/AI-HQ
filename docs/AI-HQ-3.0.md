# AI HQ 3.0

Layer on top of 2.1. Identity, memory, communication, judging, traces, and `orchestrator/ai_router.py` are unchanged in role. Paid spillover remains **off** (`orchestrator/config.json`).

Canonical operator notes: [AI-HQ.md](AI-HQ.md).

## ARCHITECTURE

HQ still owns the turn. 3.0 inserts an inference gate in `Headquarters.run` before `hub.generate`:

deterministic → L0/L1/L2 cache → transform of `last_answer` → local/free/cheap/strong via `select_route`.

New modules: `aihq/cache.py`, `aihq/economy.py`, `aihq/capabilities.py`. Policy: `config/economy/policy.yaml`. Overlay: `config/providers/capabilities.yaml`. Default mode: **smart** (`data/operating-mode.json`).

## CACHING

SQLite `data/response-cache.sqlite`. Keys: request + context fingerprint + policy/personality versions. No wall-clock in the key. TTL by task class. News/price/`latest` tokens refuse long reuse. Preferred-provider runs skip lookup so engine swaps stay honest.

## CONTEXT OPTIMIZATION

`aihq/context.py` keeps static prefix + compact personality first; memories, tools, and conversation last. History beyond six turns is compressed. Memory skip when the ask has no plausible memory dependency.

## LOCAL MODEL USAGE

Offline engine remains the local solver. SIMPLE smart turns force `offline`. Arithmetic is `ast`-evaluated, not generated.

## FREE MODEL USAGE

`choose_cheapest_capable_model(..., paid_ok=False)` reads the overlay plus `discoveredFreeModels` from the provider registry. `python -m aihq capabilities --refresh` stamps `data/market-overlay.json`. Catalog is not hard-coded as live truth.

## ROUTING

Legacy `build_route` still runs. Economy wraps it: ultra_free/free block paid; smart SIMPLE → local; Codex mini only if `models()` lists a 5.4 mini id (current Codex adapter lists sol/terra only — mini **not** selected). Thinker extra pass only in quality/max_quality × COMPLEX.

## COST OPTIMIZATION

`max_tokens` from task/complexity. Local judge skipped for cache/deterministic/short SIMPLE. Communicator stays the existing **deterministic** HQ pass (not a paid second model). Loop: three provider attempts, fail-count circuit at 3.

## CODEX QUOTA OPTIMIZATION

Live `models()` is checked before a mini route. Not verified as available in this adapter list. Quota weight 0.3 in overlay is documentation, not a measurement.

## COMMUNICATION OPTIMIZATION

Personality in the prefix is compact knobs. Full prose identity still lives in YAML. “Make that shorter” transforms `last_answer` instead of re-solving.

## MEMORY OPTIMIZATION

Retrieve formula: overlap + importance + usefulness + confidence + project + recency − staleness. No LLM reranker. SIMPLE/classify/translate skips retrieve.

## TOOL OPTIMIZATION

Research notes still only when depth > 0. Project health stays deterministic JSON. No repo dump.

## AUTOMATION OPTIMIZATION

Automations remain suggest-only YAML. No polling frontier model. No second daemon.

## BENCHMARK RESULTS

Workload: 8 prompts (arithmetic ×2, opinion, model-choice ×2, shorten, coding, research). Engine: **offline**. Command: `python -m aihq eval --economy`.

| mode | model calls MEASURED | cache hits MEASURED | tokens_out MEASURED | paid calls MEASURED | € ESTIMATED |
|---|---|---|---|---|---|
| naive | 8 | 0 | 158 | 0 | 0 |
| smart | 4 | 1 (L1) | 126 | 0 | 0 |
| ultra_free | 4 | 1 | 126 | 0 | 0 |
| quality | 4 | 1 | 126 | 0 | 0 |

Smart vs naive: **8 → 4 model calls** (−50%). Arithmetic returned `408` with 0 calls. Duplicate wording hit L1. Transform reused facts.

## COST BEFORE / AFTER

ESTIMATED € is 0 on both sides because the benchmark never left the offline engine. A $3/$15 per 1M token overlay is recorded for paid routes only. **Not an invoice. Not “almost free” for live Codex/OpenRouter.**

## TOKENS BEFORE / AFTER

158 → 126 output tokens MEASURED on that workload (naive vs smart). Input usage from offline is 0 (engine does not count prompt tokens).

## MODEL CALLS BEFORE / AFTER

8 → 4 MEASURED.

## CACHE HIT RATE

1/8 = 12.5% on this short mixed set (plus 2/8 deterministic, 1/8 transform). Not a production hit-rate.

## KNOWN LIMITATIONS

- L2 is token Jaccard, not embeddings.
- No live billed OpenRouter/Codex economy run in this pass.
- Codex 5.4 mini is overlay-only until `models()` lists it.
- Provider prompt-cache/session APIs are flagged, not wired into HTTP payloads (avoid inventing vendor fields).
- Quality vs smart did not differ on this offline set (thinker still one generate).
- Auto-tuning of routing weights is still human-gated; no self-modifying policy files.
- Tests: `python -m unittest discover -s tests -v` → **40/40**. Golden included.
