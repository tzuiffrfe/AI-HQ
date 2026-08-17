# AI-HQ Orchestration Hardening — 2026-08-16

Maximum-depth engineering pass over the request path. Evidence-first: a
before/after benchmark harness (`benchmarks/request_path_benchmark.py`,
reports in `data/benchmarks/request-path-{before,after}.json`) with a
pinned offline backend so numbers isolate orchestration overhead from
generation speed.

## Defects fixed

1. **Quality-amplification honesty** (`aihq/quality_engine.py`): when no
   local engine answered, every workflow generation silently fell back to
   the offline template provider and the canned text was shipped as
   `quality_amplify`, bypassing routing entirely. Now `amplify_if_local`
   returns `None` when zero generations came from a live local engine and
   the pipeline routes normally. Live local engines amplify exactly as
   before.
2. **Per-generate provider health probes** (`aihq/providers.py`):
   `generate_with_fallback` called `adapter.health()` before every
   generation — a `codex --version` subprocess (measured 231–1740 ms) or a
   live `/models` HTTP call per request. Removed; generate failures were
   already classified and cascaded.
3. **Research cache waste** (`aihq/research.py`): every research-flavored
   request rewrote the whole cache file and appended a duplicate row (223
   rows, 7 unique queries in production data). Now: one row per distinct
   query, append-only writes with compaction at 2× cap, reversed lookup,
   and an explicit `ResearchState` model (not_needed / available /
   required / attempted_failed / unavailable / partial).
4. **Codex prompt loss** (`aihq/providers.py`): `CodexProvider.generate`
   passed only the last message, so the entire compiled assembly
   (memories, skill policy, research notes, history) never reached the
   model. `_codex_prompt` now flattens system context + recent turns +
   the verbatim user task under a 16k command-line budget.
5. **Repeated port probing** (`LocalCompatProvider._base`): dead local
   runtimes were re-probed (1 s timeout per URL) on every generate;
   negative results are now cached for 15 s.

## Efficiency changes (before → after, same machine, pinned offline backend)

- `select_route` ×100: 5098 ms → 564 ms (~51 ms → ~5.6 ms per routing call)
  — router state cached by file mtime, outcomes tail-read, capability
  table cached by overlay mtime
- `summarize_outcomes` (2000 rows ×10): 170 ms → 41 ms — parses only the
  recent window (256 KB tail) instead of the full JSONL
- semantic cache lookup (3000 rows ×50): 152 ms → 40 ms — L1 match pushed
  into SQL (`normalized=?` + index); sqlite connections now closed
- research same query ×20: 322 ms / 20 rows → 22 ms / 1 row
- request medians (offline matrix): smart 39.8→31.0 ms, naive 52.7→37.8,
  ultra_free 24.9→20.3, quality 1033→19.2 (quality no longer runs
  multi-step template "amplification" when no local engine is up)

## Other changes

- Response cache: expired-row eviction sweep every 20 stores (entries
  previously lived forever), lookup index added.
- Pipeline: task state loaded once per request (was twice on the model
  path), `judged` flag recorded at decision time instead of recomputing
  `skip_llm_judge` + `naturalness_flags`, weighted quality score computed
  once and reused across outcome record / cache store / trace.
- Telemetry: `load_telemetry` cached by file stat; writers keep the cache
  in sync.
- Dead code removed: `cache.jaccard`/`cache.tokens`, deprecated
  `economy.expected_cost_eur`.

## Tests

`tests/test_orchestration_hardening.py` (22 tests) covers each fix:
amplification honesty (dead engine → routing, live engine → amplification),
no health probe before generate, research dedup/state/compaction, cache
eviction + SQL L1 + TTL, learning tail semantics, router/capability/
telemetry cache invalidation on file change, codex prompt flattening and
cap, single task-state load per request.

`scripts/golden_offline.py` reruns the golden behavioral suite in the
configuration of its recorded green baseline (offline-served, smart mode):
21/0 passing after these changes. Running golden under local modes against
live llama-server models (as a full-suite pytest pass does when
`data/operating-mode.json` says local_max) makes the string expectations
depend on live model output — that condition has no green baseline in any
code era. `tests/test_calibration.py` was already failing before this pass
(promoted local overlay from 2026-08-15 legitimately wins the SMART
debugging route); its assertion was updated to the intended invariant:
never a paid/subscription engine, offline or measured-local only.
