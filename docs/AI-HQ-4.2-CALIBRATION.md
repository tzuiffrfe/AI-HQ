# AI HQ 4.2 calibration report

Evidence labels: **VERIFIED** (tests/code), **MEASURED** (this pass), **ESTIMATED**, **UNKNOWN**.

Offline battery: 48 workflow tasks in `benchmarks/workflows-42.json` via `aihq.calibration`. Engine: `hq-offline` unless noted.

Live Codex: one ping after the battery (`Reply with the single word pong.`).

## WHAT WAS MEASURED

- 48 representative workflows (coding, debug, architecture, research, creative, casual, rewrite, planning, continuation, memory, tools, Cursor/Codex questions). **MEASURED** offline.
- Router comparison: legacy vs SMART overlay vs cheapest-reliable. n=10. Overlay = simple-smart **1.0**. EV = simple-smart **1.0**. **MEASURED** on the static catalog.
- Memory retrieval on 7 seeded queries. Precision 0.571, recall 0.667, ~12 token overhead. Quality delta vs no-memory **0.0** on the offline heuristic. **MEASURED**.
- Prompt compile vs dumping module lines: compiled coding prompt 327 words vs 196 module-only words (compiled includes personality principles). **MEASURED** word counts, not live quality.
- Communication changed 4.2% of workflow outputs. Heuristic rewrite 0%. Judge ran on 6.2%. **MEASURED**.
- Zero-inference rate 31.2%. Cache hit rate 0% on unique tasks. Paid call rate 0% after spillover fix. **MEASURED**.
- Live Codex ping succeeded, model `gpt-5.6-sol`, latency ~4024 ms, usage `{}`, cost **UNKNOWN**. **MEASURED**.
- Unit tests: 77 passed. **VERIFIED**.

An earlier calibration run inherited legacy Codex for three high-floor tasks before the spillover fix. Those calls are **UNKNOWN** cost, not zero. After the fix, the same battery stays on `offline` and average latency fell from ~378 ms to ~45 ms (**MEASURED** on this machine; the first number included those Codex calls).

## WHAT IMPROVED

- SMART no longer inherits Codex/legacy when no free model clears the quality floor.
- L2 semantic cache gone; only L0/L1.
- Communication/judge skipped when they do not change the draft.
- Memory no longer injects unmatched core rows; injection phrases are blocked.
- Research text is an honest unavailable cache.
- Health checks include `tests` / `failure_meaning` / `fix`; catalog delta is a warning.
- Routing learning: min 8 samples, recent window, rollback.
- Codex banner strips `warning:` lines.
- Golden eval uses an isolated cache so stale L0 hits cannot fake personality.

## WHAT GOT WORSE

- Architecture/debug under SMART now stay on the offline template unless the user picks a provider. That is correct for spillover-off, but **offline quality is not Codex quality**. **VERIFIED** behavior, **UNKNOWN** live quality delta.
- Compiled prompts can be larger than a raw module dump because personality principles are included. Do not treat “fewer tokens” as better. **MEASURED**.
- `escalation_rate` in the KPI dump is **1.0** because SMART always records rejection reasons (“frontier rejected”). That is not model escalation. Real rewrite/retry rate is **0**. Treat the KPI field as misleading until renamed.

## WHAT WAS REMOVED

- L2 Jaccard cache hits.
- Always-on `capability_policy` prompt module (pipeline already owns the order).
- Automatic Codex mini swap from live catalog discovery.
- Knowledge-graph framing of the claim log.

## WHAT WAS SIMPLIFIED

- SMART/BALANCED overlay → cheapest reliable capable, else local. Outcome **B**.
- Research → query cache with `RESEARCH_UNAVAILABLE`.
- Communication style pass → conditional.
- Heuristic rewrite → rarer.
- Health catalog freshness → warning, not outage.

## WHAT WAS INVENTED

- `benchmarks/workflows-42.json` + `aihq.calibration` + `python -m aihq eval --calibration|--ci|--live`.
- Memory `value_score` boost (seeded; not yet a live ranking loop).
- Test suites: fast/ci = unittest; normal = golden; full = calibration; live = Codex ping.

## WHAT REMAINED UNPROVEN

- Live coding task completion / test pass rate / iteration counts on real repos. **UNKNOWN** this pass (daily coding stays in Cursor/Codex per `AI-TOOL-ROUTING.md`).
- Cheap→tests→escalate vs strong-first on real coding. **UNKNOWN**.
- Estimated vs invoiced EUR error. **UNKNOWN** (no billed provider returned usage+price together).
- Human personality review of live Codex/OpenRouter samples beyond the ping. **UNKNOWN**.
- Whether keyword memory fails enough to justify vectors. Current misses (2/6 relevant queries) are phrasing, not semantic collapse. **Vector DB not justified.**
- Multi-agent benefit. **Not tested; not added.**

## Overlay survival

Outcome **B**: keep a thin overlay.

The overlay still does work the legacy router does not: simple→local, spillover off, floor rejection, QUALITY/MAX special cases. Expected-value vs cheapest-reliable **did not disagree** on this catalog (**MEASURED** 1.0). Keeping both SMART formulas was unused complexity.

It is allowed to lose to legacy on live Codex quality. That comparison was **not** run as a live A/B (would spend quota). Offline HQ quality is not a proxy for Terra/Sol.

## KPI snapshot (offline battery, n=48)

| KPI | 4.1-ish / before this pass | 4.2 after spillover fix | Evidence |
| --- | --- | --- | --- |
| QUALITY (heuristic) | ~same templates | 0.824 | MEASURED |
| COST | Codex spillover UNKNOWN | 0 EUR MEASURED offline; Codex ping UNKNOWN | MEASURED / UNKNOWN |
| LATENCY | ~378 ms including 3 Codex leaks | 44.71 ms all-offline | MEASURED |
| ROUTING | EV+cheapest on SMART; floor miss inherited Codex | cheapest reliable; floor miss → offline | VERIFIED |
| MEMORY precision/recall | keyword | 0.571 / 0.667 | MEASURED |
| PERSONALITY | golden still green | 77 tests; live identity UNKNOWN | VERIFIED / UNKNOWN |
| PROMPT | extra always-on economy lines | dropped; coding compile 327 words | MEASURED |
| CODING | Cursor/Codex daily | unchanged | VERIFIED policy |
| RESEARCH | stub notes | unavailable cache | VERIFIED |
| SECURITY | redact + untrusted wrap | + memory injection block + secret tests | VERIFIED |

Economic: zero_inference 0.312, cache_hit 0.0 (unique tasks), paid_call 0.0, quality_per_euro null (no non-zero MEASURED EUR).

Intelligence: path_ok 1.0 vs expected deterministic/transform paths; rewrite 0; judge 0.062.

Personality: offline golden **VERIFIED**. Live Codex ping text still mixed CLI chrome before the warning strip; post-fix parse is **VERIFIED** in unit tests, not re-pinged.

Memory: answer_quality_delta 0 on the heuristic. Tokens added 0 on the SQLite-decision pair because the offline judge barely uses retrieved facts. **MEASURED**, weak signal.

## Stop-condition answers

If 20% were removed, users would notice identity, deterministic exits, cost basis honesty, and Cursor/Codex daily routing. They would not notice a second EV formula on SMART, L2 cache, or a fake research graph. Those are gone.

Biggest wasted inference: SMART inheriting legacy Codex when the floor was unmet. **Fixed.**

Biggest quality problem: Codex CLI warnings leaking into the user answer. **Parser fixed; live re-ping not repeated.**

Biggest leftover complexity: two routers still exist (legacy `ai_router` + thin overlay). That is intentional: daily coding stays in the legacy/Cursor path. Folding them (outcome C) would be a behavior change for `orchestrator/ai_router.py` without live evidence.

Does the system need anything else right now? **No.** Do not start 5.0.

## Ideas not implemented

| Idea | EV | Complexity | Keep? |
| --- | --- | --- | --- |
| Vector memory | Low until recall fails on real projects | High | No |
| Knowledge graph | Low | High | No |
| Multi-agent | Unmeasured | High | No |
| Fake live pricing | Negative | Low | No |
| Rename escalation_rate | Medium hygiene | Low | Later |
| Live repo coding battery | High for coding KPI | High quota | Later, on demand |
