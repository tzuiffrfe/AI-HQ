# AI HQ 4.4 architecture

Date: 2026-08-14. Overlay on calibrated 4.2 plus the 4.3 local/capability layer. Not a rewrite.

## Architecture

The request still walks the 4.2 lifecycle:

```text
task → deterministic gate → classify → context → candidates →
health/cost/privacy → capability scoring → execute → verify →
repair/escalate → telemetry → bounded learning
```

4.4 adds mechanism, not a second OS:

- **BEST** mode: highest expected quality per second among *policy-allowed* engines
- evidence blend: hand-authored prior + lab profile + telemetry
- lab CLI: discover / benchmark / compare / promote / demote / winners
- deterministic extras: path exists (repo-scoped), env presence (no secret values), JSON key sort
- program verification for JSON and Python fences (no extra model call)
- task-scoped tool index
- quality-aware budget pressure (80% blocks paid on simple/medium; 100% is local-only)
- explainable rejected list on every route
- control-center ops + Why this model?

SMART remains cheapest-reliable-capable with paid spillover off. BEST does not secretly bill.

## Routing

| Mode | Paid | Pick |
| --- | --- | --- |
| cheap / ultra_free / local / private / fast | no | free/local or offline |
| SMART / BALANCED | spillover off | cheapest reliable free/local that clears the floor; measured promoted local if it fits |
| BEST | only if `paid_spillover: true` | evidence-adjusted quality ÷ latency among allowed engines |
| QUALITY | yes, subject to budget | expected value |
| MAX_QUALITY | yes, subject to budget | highest floor except simple tasks stay local |

Task winners are computed from measured local-lab profiles when they exist; otherwise `hq-offline`. There is still no global “best model” constant.

## Qwen 3.8

Catalog ids: `qwen3.8-cloud` (DashScope, `auto_route: false`) and `qwen3.8-local` (Unsloth/OpenAI-compat, discovered until promoted).

Reasoning map is unchanged: simple → thinking off / low; medium → on / low; hard debug/architecture/agent → xhigh with `chat_template_kwargs` on local servers.

Hosted Qwen3.8-27B is not assumed. Probe `/v1/models`. 27B BF16 still does not fit a 16 GB envelope.

## Muse Glimmer

`muse-glimmer-local` stays discovered until a viable lab profile is promoted. Intended jobs after promotion: classification, summarization, cheap agent loops. Architecture stays off-limits unless measurement says otherwise.

## Unsloth

Unsloth is a **runtime**, not a personality. Prefer `llama-server` on 8001 for OpenAI tools. Studio `:8888` is a UI proxy, not HQ’s tool-calling server. The local-backend manager scores Unsloth / Ollama / llama.cpp / generic OpenAI-local by live `/models` and measured tok/s.

## Local AI

Keep a runtime only if `python -m aihq lab discover` shows it running **and** `lab benchmark` writes a viable profile. Catalog rows alone are not production routes.

## Performance / quality / economy

**MEASURED on this machine (2026-08-14):** AMD Ryzen 5 5600G (6c/12t), 13.9 GB RAM, 5.2 GB free, Radeon iGPU (~2 GB adapter RAM), acceleration `igpu_or_unknown`.

Ollama is **running** with **zero loaded models**. Unsloth, llama.cpp, and generic OpenAI-local are **absent**. Qwen 3.8 27B Q4 estimate 18.0 GB and Muse Glimmer 30B Q4 estimate 19.0 GB — both **do not fit**. Lab safe recommendation: **3B–8B Q4**; 27B/30B stay DISCOVERED, not promoted.

Offline economy (same 8-prompt fixture as 4.3): SMART **4** model calls vs naive **8**, **126** vs **158** output tokens, **0** paid, **1** cache hit. Cost basis MEASURED €0. Do not treat as an invoice delta.

Live Qwen/Glimmer/Unsloth tok/s: **not measured** — endpoints were not serving weights.

## SMART vs BEST

SMART: calibrated cheapest reliable. BEST: same policy gates, different score (prior + measured + latency). Promotion still requires EXPERIMENTAL → explicit `lab promote`. TRUSTED is optional after PROMOTED.

## Reliability

Classified fallbacks unchanged. Verification is deterministic. Health includes a non-critical `optimize_44` check.

## Commands

```powershell
python -m aihq mode best
python -m aihq lab discover
python -m aihq lab benchmark
python -m aihq lab compare
python -m aihq lab winners
python -m aihq lab promote <id>
python -m aihq lab demote <id>
python -m aihq why
```
