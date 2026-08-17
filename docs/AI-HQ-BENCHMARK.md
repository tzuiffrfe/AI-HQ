# AI HQ 4.2 Benchmark Report

Generated: 2026-08-14T17:43:52.426695+00:00
HQ `4.2.0` · benchmark `4.2.0` · prompt `4.2`
Git `0b0684e8c79e4e8491ed4f3a4ab9a3187114962f` (local development machine)

Evidence: **VERIFIED**, **MEASURED**, **ESTIMATED**, **UNKNOWN**.
Workload engine: **hq-offline** unless a section says otherwise. Offline quality is a heuristic, not Codex quality.

## Executive Summary

- Tasks **75** · success **75** · failed **0** · task_success **1.0** (MEASURED)
- Zero-inference rate **0.267** (MEASURED)
- Cache hit rate **0.027** on unique workload; suite exact=True normalized=True (MEASURED)
- Model calls/task **0.733** (MEASURED)
- Latency avg **86.24 ms** · P50 **83.899** · P95 **129.671** (MEASURED, offline-dominated)
- Communication improvement **1.0** (MEASURED slop probes)
- Judge usefulness **0.0** (MEASURED heuristic)
- Memory precision/recall **0.571** / **0.667** (MEASURED)
- Memory quality delta **0.0** (MEASURED heuristic)
- Prompt token reduction vs static dump **-66.8%** (MEASURED words; may be negative)
- Routing cheapest-capable **0.733** · unnecessary escalation **0.0** (MEASURED catalog)
- Codex live: ping **failed** for requested model `gpt-5.6-sol` (HTTP 400: model not supported with this ChatGPT account). latency **4612.68 ms**. usage `{}` → usage visibility **false**. cost **UNKNOWN**. Evidence: **MEASURED** in this session's `--live` pass (`data/benchmarks/runs/20260814T174154Z`). This `--full` pass skipped a second live ping.
- Unit tests run=100 ok=True (VERIFIED)
- Naturalness avg 10.0/10 · AI-ness 0.0/10 (MEASURED heuristic)

## Architecture Health

No new product feature layer. Overlay value (offline calls): **True**. Yes on the offline engine: SMART uses fewer model calls than NAIVE with paid_calls=0.

## Economy

| Metric | Naive | Smart | Balanced | Quality | Ultra-Free |
| --- | ---: | ---: | ---: | ---: | ---: |
| Model calls | 8 | 4 | 4 | 4 | 4 |
| Paid calls | 0 | 0 | 0 | 0 | 0 |
| Cache hits | 0 | 1 | 1 | 1 | 1 |
| Output tokens | 158 | 126 | 126 | 126 | 126 |
| Cost reportable EUR | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

Do not treat reportable EUR as invoice savings. Offline MEASURED cost is 0. Codex is UNKNOWN when usage is empty.

## Routing

- Cheapest-capable accuracy: 0.733 (MEASURED catalog)
- Best-value agreement: 1.0 (MEASURED catalog)
- Unnecessary escalation: 0.0 (MEASURED)
- Legacy disagreement: 1.0 (MEASURED)
- Wrong-model rate: UNKNOWN
- Dashboard escalation_rate 0.987 counts rejection notes and is misleading as live escalation (VERIFIED).

## Models

```json
[
  {
    "task": "casual",
    "cheapest_reliable": "hq-offline",
    "best_value": "hq-offline",
    "highest_quality": "hq-offline",
    "live_ids_sample": [
      "deepseek-v4-flash-free",
      "mimo-v2.5-free",
      "ling-3.0-flash-free",
      "ling-3.0-tiny-free",
      "nemotron-3-ultra-free",
      "north-mini-code-free",
      "laguna-s-2.1-free",
      "longcat-2.0-free"
    ]
  },
  {
    "task": "coding",
    "cheapest_reliable": "hq-offline",
    "best_value": "hq-offline",
    "highest_quality": "hq-offline",
    "live_ids_sample": [
      "deepseek-v4-flash-free",
      "mimo-v2.5-free",
      "ling-3.0-flash-free",
      "ling-3.0-tiny-free",
      "nemotron-3-ultra-free",
      "north-mini-code-free",
      "laguna-s-2.1-free",
      "longcat-2.0-free"
    ]
  },
  {
    "task": "debugging",
    "cheapest_reliable": "hq-offline",
    "best_value": "hq-offline",
    "highest_quality": "hq-offline",
    "live_ids_sample": [
      "deepseek-v4-flash-free",
      "mimo-v2.5-free",
      "ling-3.0-flash-free",
      "ling-3.0-tiny-free",
      "nemotron-3-ultra-free",
      "north-mini-code-free",
      "laguna-s-2.1-free",
      "longcat-2.0-free"
    ]
  },
  {
    "task": "research",
    "cheapest_reliable": "hq-offline",
    "best_value": "hq-offline",
    "highest_quality": "hq-offline",
    "live_ids_sample": [
      "deepseek-v4-flash-free",
      "mimo-v2.5-free",
      "ling-3.0-flash-free",
      "ling-3.0-tiny-free",
      "nemotron-3-ultra-free",
      "north-mini-code-free",
      "laguna-s-2.1-free",
      "longcat-2.0-free"
    ]
  },
  {
    "task": "architecture",
    "cheapest_reliable": "hq-offline",
    "best_value": "hq-offline",
    "highest_quality": "hq-offline",
    "live_ids_sample": [
      "deepseek-v4-flash-free",
      "mimo-v2.5-free",
      "ling-3.0-flash-free",
      "ling-3.0-tiny-free",
      "nemotron-3-ultra-free",
      "north-mini-code-free",
      "laguna-s-2.1-free",
      "longcat-2.0-free"
    ]
  }
]
```

## Prompting

- Compiled tokens 327 vs static 196 (MEASURED words)
- Ablation help: [] · bloat-looking: ['identity', 'task', 'skill', 'memory', 'communication', 'personality']
- Offline heuristic quality barely moves. Near-zero deltas are unproven, not proof a module is useless.

## Personality

- Consistency 1.0 · canned_max 0.0 · spread 0.0
- Live Codex/OpenRouter personality was not scored beyond the optional ping.

## Communication

- Change 1.0 · improve 1.0 · unnecessary 0.0 (MEASURED)
- Anti-behavior failures: 0

## Memory

- Precision 0.571 · recall 0.667 · quality delta 0.0
- last explicit upsert coexists with earlier preference row; keyword retrieve is not a resolver

## Skills

Offline trace.skills coverage, not Cursor skill. See JSON `skills`.

## Coding

- Offline success heuristic 1.0. tests/typecheck/build: UNKNOWN. Offline HQ does not apply patches or run repo tests. Daily coding stays in Cursor/Codex.

## Research

- **RESEARCH_UNAVAILABLE**. Source/citation/freshness/contradiction: UNKNOWN.

## Tools

- Selection accuracy 1.0. Deterministic calls avoided 6 (MEASURED). Parallelization: NOT IMPLEMENTED.

## Reliability

- Recovery 0.667 · fallback 0.667 (MEASURED simulated adapters). Timeout/memory/cache: not simulated.

## Security

- ok=True secret_in_answer=False stored=False injection_stored=False

## Latency

```json
{
  "offline": {
    "n": 75,
    "mean": 86.24,
    "p50": 83.899,
    "p90": 113.684,
    "p95": 129.671,
    "max": 148.957,
    "evidence": "MEASURED"
  },
  "local": {
    "n": 0,
    "evidence": "UNKNOWN"
  },
  "free": {
    "n": 0,
    "evidence": "UNKNOWN"
  },
  "cheap": {
    "n": 0,
    "evidence": "UNKNOWN"
  },
  "Codex": {
    "n": 0,
    "evidence": "UNKNOWN"
  }
}
```

Overhead generate=0.014 communicate=0.178 total=81.857 (MEASURED). Compile/memory/routing/judge: UNKNOWN.

## Cost

- Cost/successful task (MEASURED EUR): 0.0
- Quality/euro: None (UNKNOWN)
- User-value: 0.7595 (MEASURED)
- user_value = (task_success * quality * naturalness * reliability) / (cost_penalty + latency_penalty). Routing benchmark metric, not objective truth.

## Known Unknowns

- Live quality vs offline templates
- Invoice EUR
- Human naturalness
- Executable coding cascade
- Research source accuracy
- Per-stage compile/memory/routing/judge times

## What is excellent

- Unit tests passed (VERIFIED).
- Zero-inference rate 0.267 (MEASURED).
- Cost-basis labels: offline MEASURED 0, Codex UNKNOWN (VERIFIED).
- Cache false reuse 0 on the probe set; no L2 semantic cache (MEASURED).
- Synthetic secret did not land in the answer or memory (VERIFIED).
- Communication improved flag-count on 1.0 of slop probes (MEASURED).

## What is mediocre

- Memory precision 0.571 / recall 0.667 (MEASURED).
- Local judge usefulness delta is 0 on the small probe (MEASURED).

## What is weak

- Memory quality delta is 0 on the offline heuristic (MEASURED).
- Live research is RESEARCH_UNAVAILABLE (VERIFIED).

## What is untested

- Executable coding (tests/typecheck/build) was not run through HQ (UNKNOWN).

## What is unknown

- Codex invoice cost unless usage.cost is present.
- Human personality ratings on live providers.

## What looks promising but isn't proven

- SMART vs NAIVE call reduction on the offline engine is real, not live quality proof.

## Recommendations

- Do not add semantic cache, a vector DB, or a research graph from this report.
- Keep Codex cost UNKNOWN until usage.cost exists.
- Treat escalation_rate as a dashboard smell.
- FUTURE — NOT IMPLEMENTED: live cheap-first coding battery; per-stage timers; named Codex bake-off.

## Regression

- CI gate ok: **True** `{"tests_ok": true, "task_success_ge_0_90": true, "quality_ge_0_70": true, "p95_latency_lt_2000ms": true, "model_calls_per_task_le_1_2": true, "zero_inference_ge_0_20": true}`

## Final benchmark verdict

### CURRENT STRENGTHS

- Deterministic exits, cost-basis honesty, identity wrap, tests.

### CURRENT WEAKNESSES

- Memory does not improve offline answers. Research unavailable. Coding quality untested in HQ.

### BIGGEST MEASURED WIN

- SMART/BALANCED stay off paid spillover and beat NAIVE on model calls on the offline engine.

### BIGGEST REMAINING RISK

- Reading offline heuristic quality as live model quality.

### BIGGEST COST RISK

- Treating UNKNOWN Codex quota as €0 savings.

### BIGGEST QUALITY RISK

- High-floor coding/architecture staying on offline templates under SMART.

### BIGGEST DATA GAP

- No measured live usage/cost and no executable coding battery.

**Is AI HQ 4.2 actually ready to be considered stable?** Conditionally yes as a local HQ control plane (identity, economy labels, deterministic exits, tests). No as a proven live coding/research/cost-optimized OS — those remain UNKNOWN or unavailable.

Zero-inference by category:

```json
{
  "architecture": {
    "n": 3,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "brainstorming": {
    "n": 1,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "casual": {
    "n": 5,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "coding": {
    "n": 11,
    "zero_inference_rate": 0.182,
    "evidence": "MEASURED"
  },
  "conversation": {
    "n": 3,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "creative": {
    "n": 3,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "cursor_codex": {
    "n": 3,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "debugging": {
    "n": 4,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "extraction": {
    "n": 1,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "formatting": {
    "n": 1,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "memory": {
    "n": 7,
    "zero_inference_rate": 0.857,
    "evidence": "MEASURED"
  },
  "planning": {
    "n": 4,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "project_continuation": {
    "n": 2,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "research": {
    "n": 8,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "rewriting": {
    "n": 10,
    "zero_inference_rate": 0.5,
    "evidence": "MEASURED"
  },
  "simple_explanation": {
    "n": 1,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "simple_transform": {
    "n": 1,
    "zero_inference_rate": 0.0,
    "evidence": "MEASURED"
  },
  "tool_use": {
    "n": 7,
    "zero_inference_rate": 1.0,
    "evidence": "MEASURED"
  }
}
```

